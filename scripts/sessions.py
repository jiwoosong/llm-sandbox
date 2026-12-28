#!/usr/bin/env python3
"""Small app selector for the installed DGX services; model lifecycle stays in lab."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
SYNC = Path.home() / '.config/NVIDIA/Sync'
STATE = Path(os.environ.get('XDG_STATE_HOME', str(Path.home() / '.local/state'))) / 'llm-sandbox'
SPEC = importlib.util.spec_from_file_location('opencode_local', ROOT / 'scripts/opencode-local.py')
OC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(OC)
OLLAMA_PIDS = """import os, signal, sys
from pathlib import Path
for path in Path('/proc').glob('[0-9]*/cmdline'):
    try:
        args = path.read_bytes().split(b'\\0')
        if len(args) > 2 and args[0].split(b'/')[-1] == b'ollama' and args[1] == b'serve':
            pid = int(path.parent.name)
            if sys.argv[1] == 'stop': os.kill(pid, signal.SIGTERM)
            else: print(pid)
    except (FileNotFoundError, ProcessLookupError, PermissionError): pass
"""


def command(*args, check=True):
    return subprocess.run(args, text=True, capture_output=True, check=check)


def webui_running():
    result = command('docker', 'container', 'inspect', '-f', '{{.State.Running}}', 'open-webui', check=False)
    return result.returncode == 0 and result.stdout.strip() == 'true'


def opencode_running():
    try:
        with socket.create_connection(('127.0.0.1', 4096), timeout=1): return True
    except OSError: return False


def ollama_running():
    if not webui_running(): return False
    return bool(command('docker', 'exec', 'open-webui', 'python3', '-c', OLLAMA_PIDS, 'status').stdout.strip())


def status(app):
    return {'OpenCode': opencode_running, 'Open WebUI': webui_running, 'Ollama': ollama_running}[app]()


def managed_stop(record):
    if not record.exists(): return
    pgid = record.read_text().strip()
    if not pgid.isdigit(): raise ValueError(f'Invalid process claim: {record}')
    command('bash', str(SYNC / 'bin/nvsync-managed-port.sh'), 'stop', pgid, str(record))


def start(app):
    if status(app):
        print(f'{app} is already running. Stop first to apply connection settings.')
        return
    if app == 'OpenCode':
        # Never change a model server here; configure only from an existing ready API.
        OC.configure()
        STATE.mkdir(parents=True, exist_ok=True)
        command('bash', str(SYNC / 'bin/nvsync-managed-port.sh'), 'start-background',
                str(ROOT / 'scripts/opencode-sync.sh'), str(STATE / 'opencode.pgid'),
                str(STATE / 'opencode.out'), str(STATE / 'opencode.err'), str(uuid.uuid4()))
        print('OpenCode starting on port 4096. Use the Sync OpenCode item to forward/open it.')
    elif app == 'Open WebUI':
        command('docker', 'start', 'open-webui')
        print('Open WebUI starting on port 12000. Its current bundled image also starts Ollama.')
    else:
        if not webui_running():
            raise ValueError('Ollama lives inside open-webui. Start Open WebUI first.')
        command('docker', 'exec', '-d', 'open-webui', 'sh', '-c',
                'exec ollama serve >>/tmp/ollama-session.log 2>&1')
        print('Ollama starting inside open-webui; no model is downloaded or loaded automatically.')


def stop(app):
    if app == 'OpenCode':
        records = [STATE / 'opencode.pgid', SYNC / 'session/ports/port-4096.pgid']
        if not any(p.exists() for p in records) and opencode_running():
            raise ValueError('Port 4096 is active without a managed process claim; refusing to kill an unknown process.')
        for record in records: managed_stop(record)
    elif app == 'Open WebUI':
        command('docker', 'stop', '--time', '30', 'open-webui')
        print('Open WebUI and its bundled Ollama stopped. Volumes are retained.')
    elif webui_running():
        command('docker', 'exec', 'open-webui', 'python3', '-c', OLLAMA_PIDS, 'stop')
        print('Only Ollama stopped; Open WebUI stays running.')


def settings():
    payload, _ = OC.model_inventory()
    # Require an unambiguous active model; no guessed family or stale saved ID.
    config = OC.model_config(payload)
    model = config['model'].split('/', 1)[1]
    profiles = OC.read_profiles()
    old = profiles.get(model, {})
    profile = dict(old)
    print(f'Connection settings for {model}. Enter keeps current; "default" clears an override.')
    print('Reasoning choices:', ', '.join(OC.reasoning_choices(model)))
    value = input(f"Reasoning [{old.get('reasoning', 'server')}]: ").strip()
    if value: profile['reasoning'] = 'server' if value == 'default' else value
    for key, label, convert in [
        ('temperature', 'Temperature (0..2)', float), ('top_p', 'Top-p (0 < value <= 1)', float),
        ('context_tokens', 'Context tokens (client limit)', int),
        ('max_output_tokens', 'Maximum output tokens (includes thinking)', int),
        ('workspace', 'OpenCode working directory', str),
    ]:
        value = input(f"{label} [{old.get(key, 'server/default')}]: ").strip()
        if value == 'default': profile.pop(key, None)
        elif value: profile[key] = convert(value)
    item = next(m for m in payload['data'] if m['id'] == model)
    OC.validate_profile(model, profile, item.get('max_model_len'))
    if 'workspace' in profile and not Path(profile['workspace']).expanduser().is_dir():
        raise ValueError('Working directory does not exist.')
    profiles[model] = profile
    # Validate the complete resulting config before saving any settings.
    OC.model_config(payload, model, profiles)
    path = OC.settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(profiles, indent=2) + '\n')
    temporary.chmod(0o600)
    temporary.replace(path)
    OC.configure(model)
    print('Saved for this model. Stop/start OpenCode to apply; no model server restart is needed.')


def app_menu(app):
    while True:
        print(f'\n{app}: {"running" if status(app) else "stopped"}')
        print('1) Start  2) Stop  0) Back')
        if app == 'OpenCode': print('3) Connection settings (reasoning, sampling, token limits, workspace)')
        choice = input('Choose: ').strip()
        if choice == '0': return
        try:
            if choice == '1': start(app)
            elif choice == '2': stop(app)
            elif choice == '3' and app == 'OpenCode': settings()
            else: print('Choose a listed action.')
        except (OSError, ValueError, subprocess.SubprocessError, OC.http.client.HTTPException) as exc:
            print(exc.stderr if isinstance(exc, subprocess.CalledProcessError) else exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--status', action='store_true', help='Read-only status; never starts/stops services')
    args = parser.parse_args()
    apps = ['OpenCode', 'Ollama', 'Open WebUI']
    if args.status:
        for app in apps: print(f'{app}: {"running" if status(app) else "stopped"}')
        return
    while True:
        print('\n1) Model server')
        for index, app in enumerate(apps, 2):
            print(f'{index}) {app} [{"running" if status(app) else "stopped"}]')
        print('0) Close menu (keep running services)')
        choice = input('Choose app: ').strip()
        if choice == '0': return
        if choice == '1':
            subprocess.run(['bash', str(ROOT / 'scripts/nvidia-sync.sh')],
                           env=dict(os.environ, LAB_MODEL_MENU='1'))
        elif choice in ('2', '3', '4'): app_menu(apps[int(choice)-2])
        else: print('Choose a listed app.')


if __name__ == '__main__':
    try: main()
    except (EOFError, KeyboardInterrupt): print('\nMenu closed. Running services are retained.')
