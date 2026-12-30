#!/usr/bin/env python3
"""Point the installed OpenCode at the active Sync-port model, then optionally open it."""
import argparse
import http.client
import json
import os
import re
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.request

BASE_URL = 'http://127.0.0.1:8006/v1'
JANGHT_1214 = 'deepseek-v41-flash-1214-552b-a16b-janght-lab'


def settings_path():
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'opencode/llm-sandbox-settings.json'


def read_profiles():
    path = settings_path()
    profiles = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(profiles, dict) or any(not isinstance(p, dict) for p in profiles.values()):
        raise ValueError('Connection profiles must be a model-ID keyed object.')
    return profiles


def reasoning_choices(model):
    if model == JANGHT_1214:
        return ['server', 'off', 'low', 'high', 'max']
    # Verified against the pinned Qwen3.8 tokenizer template on this device.
    if 'qwen38-flash-next' in model.lower() and 'salient' in model.lower():
        return ['server', 'off', 'low', 'medium', 'xhigh']
    return ['server']


def validate_profile(model, profile, maximum=None):
    if profile.get('reasoning', 'server') not in reasoning_choices(model):
        raise ValueError('Unsupported reasoning level for this model.')
    for key, low, high in [('temperature', 0, 2), ('top_p', 0.000001, 1)]:
        if key in profile and (isinstance(profile[key], bool) or not isinstance(profile[key], (int, float)) or not low <= profile[key] <= high):
            raise ValueError(f'{key} must be between {low} and {high}.')
    for key in ['context_tokens', 'max_output_tokens']:
        if key in profile and (type(profile[key]) is not int or profile[key] < (128 if key == 'context_tokens' else 1)):
            raise ValueError(f'{key} must be a positive integer.')
    context = profile.get('context_tokens', maximum)
    if maximum and context and context > maximum:
        raise ValueError(f'Context exceeds server maximum {maximum}.')
    if profile.get('max_output_tokens', 0) >= (context or float('inf')):
        raise ValueError('Output limit must be smaller than context.')


def model_config(payload, expected=None, profiles=None):
    if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
        raise ValueError('Invalid model API response.')
    models = payload['data']
    ids = [m.get('id') for m in models if isinstance(m, dict)]
    if len(ids) != len(models) or not ids or any(not isinstance(m, str) or not m for m in ids):
        raise ValueError('Model API returned no valid model IDs.')
    if expected is not None:
        if expected not in ids:
            raise ValueError(f'Expected {expected}, but API serves {ids}.')
        model = expected
    elif len(ids) == 1:
        model = ids[0]
    else:
        raise ValueError('Multiple models returned; specify --model <model-id>.')
    profile = (profiles or {}).get(model, {})
    item = next(m for m in models if m.get('id') == model)
    maximum = item.get('max_model_len') or item.get('context_length')
    if type(maximum) is not int or maximum < 1:
        maximum = None
    if model == JANGHT_1214:
        # /models advertises the architecture limit. This one-slot recipe reserves 64K KV.
        maximum = min(maximum or 65536, 65536)
    validate_profile(model, profile, maximum)
    entry = {'name': model}
    arch = item.get('architecture')
    inputs = arch.get('input_modalities') if isinstance(arch, dict) else None
    vision = 'image' in inputs if isinstance(inputs, list) else model in {
        JANGHT_1214,
        'qwen38-flash-next-125b-a6b-vllm-salient', 'muse-glimmer15-30b-vllm-diffbot',
        'muse-glimmer15-30b-hyperflare-sparkarena',
        'hy41-flash-220b-a12b-warpgrid-cglab', 'qwen4-35b-a3b-basalt-lab',
        'qwen4-35b-a3b-ultra', 'mistral5-nano-95b-a7b-basalt-lab',
        'mistral5-nano-95b-a7b-basalt-lab-unbound',
    }
    if vision:
        entry.update(attachment=True, modalities={'input': ['text', 'image'], 'output': ['text']})
    if 'temperature' in profile:
        entry['temperature'] = True
    effort = profile.get('reasoning', 'server')
    if effort != 'server':
        kwargs = {'enable_thinking': effort != 'off'}
        if effort != 'off':
            kwargs['reasoning_effort'] = effort
        entry['options'] = {'chat_template_kwargs': kwargs}
        entry['reasoning'] = effort != 'off'
    context = profile.get('context_tokens', maximum)
    if context:
        entry['limit'] = {'context': context, 'output': profile.get('max_output_tokens', min(32000, context // 4))}
    elif 'max_output_tokens' in profile:
        entry['limit'] = {'output': profile['max_output_tokens']}
    identity = f'dgx-local/{model}'
    config = {
        '$schema': 'https://opencode.ai/config.json',
        'autoupdate': False,
        'enabled_providers': ['dgx-local'],
        'model': identity,
        'small_model': identity,
        'provider': {'dgx-local': {
            'name': 'DGX Local',
            'npm': '@ai-sdk/openai-compatible',
            'options': {'baseURL': BASE_URL, 'apiKey': 'EMPTY'},
            'models': {model: entry},
        }},
        'share': 'disabled',
    }
    sampling = {}
    if 'temperature' in profile:
        sampling['temperature'] = profile['temperature']
    if 'top_p' in profile:
        sampling['top_p'] = profile['top_p']
    if sampling:
        config['agent'] = {name: dict(sampling) for name in ['build', 'plan']}
    return config


def model_inventory():
    url = BASE_URL + '/models'
    name = 'qwen4-35b-a3b-strata-lab-ultra'
    key = Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'llm-sandbox' / name / 'state/api-key'
    # A previous Strata token must never be sent to the next model on port 8006.
    if key.is_file() and subprocess.run(
            ['docker', 'port', name, '8080/tcp'], text=True, capture_output=True,
            timeout=3).stdout.strip() == '127.0.0.1:8006':
        conn = http.client.HTTPConnection('127.0.0.1', 8006, timeout=5)
        try:
            conn.request('GET', '/v1/models', headers={'Authorization': 'Bearer ' + key.read_text().strip()})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f'Strata discovery returned HTTP {response.status}.')
            return json.load(response), '{file:' + str(key) + '}'
        finally:
            conn.close()
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.load(response), 'EMPTY'


def installed_v2():
    binary = shutil.which('opencode')
    if not binary:
        return False  # NVIDIA Sync bundles V1 on this host.
    version = subprocess.check_output([binary, '--version'], text=True, timeout=8)
    return bool(re.search(r'\bv?2\.\d+\.', version))


def server_password(path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), 'w') as f:
            f.write(secrets.token_urlsafe(32) + '\n')
    if path.stat().st_mode & 0o077:
        raise ValueError(f'OpenCode password file must be private: {path}')
    value = path.read_text().strip()
    if not value:
        raise ValueError('Empty OpenCode server password')
    return value


def configure(expected=None, *, v2=None):
    if v2 is None:
        v2 = installed_v2()
    payload, api_key = model_inventory()
    config = model_config(payload, expected, read_profiles())
    config['provider']['dgx-local']['options']['apiKey'] = api_key
    destination = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'opencode/llm-sandbox.json'
    # Explicit common connections survive NVIDIA Sync regenerating its selected model.
    # V2 accepts both namespaces during legacy migration; keep each provider's format intact.
    if destination.exists():
        previous = json.loads(destination.read_text())
        if not isinstance(previous, dict):
            raise ValueError('Existing generated OpenCode config must be an object.')
        for namespace in ('provider', 'providers'):
            saved = {name: entry for name, entry in previous.get(namespace, {}).items()
                     if name.startswith('llm-sandbox-')}
            if saved:
                config.setdefault(namespace, {}).update(saved)
                config['enabled_providers'].extend(name for name in saved
                                                  if name not in config['enabled_providers'])
    extra_path = destination.with_name('llm-sandbox-extra.json')
    if extra_path.exists():
        extra = json.loads(extra_path.read_text())
        if not isinstance(extra, dict) or any(key not in ('mcp', 'plugin', 'instructions', 'tools') for key in extra):
            raise ValueError('OpenCode extra config permits only mcp, plugin, instructions and tools.')
        config.update(extra)
        if extra.get('mcp', {}).get('pdf') and any(str(p).endswith('/pdf-attachments.mjs') for p in extra.get('plugin', [])):
            model_id = config['model'].split('/', 1)[1]
            entry = config['provider']['dgx-local']['models'][model_id]
            entry.setdefault('modalities', {'input': ['text'], 'output': ['text']})['input'].append('pdf')
            entry['attachment'] = True
            if v2:
                config['plugin'] = [p for p in extra['plugin'] if not str(p).endswith('/pdf-attachments.mjs')]
                if not config['plugin']:
                    del config['plugin']
                config['plugins'] = [{
                    'package': str(Path(__file__).resolve().with_name('pdf-attachments-v2')),
                    'options': {'vision': 'image' in entry['modalities']['input']},
                }]
    if v2 and (destination.parent.parent / 'llm-sandbox/enable-exa').is_file():
        if os.environ.get('OPENCODE_ENABLE_EXA', '1').lower() not in ('0', 'false', 'off'):
            config['websearch'] = {'provider': 'exa'}
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Readers see either the old or the complete new configuration.
    with tempfile.NamedTemporaryFile(mode='w', dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(config, handle, indent=2)
            handle.write('\n')
            handle.flush()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    return destination, config['model']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--configure-only', action='store_true')
    parser.add_argument('--model', help='Require this served model ID before updating configuration')
    args = parser.parse_args()
    v2 = installed_v2()
    config, model = configure(args.model, v2=v2)
    print(f'OpenCode configured: {model} ({BASE_URL}); config: {config}', flush=True)
    if args.configure_only:
        return
    binary = shutil.which('opencode')
    if binary is None:
        deployments = Path.home() / '.config/NVIDIA/Sync/model-launcher/deployments'
        binary = next((str(p) for p in sorted(deployments.glob('*/opencode/bin/opencode')) if os.access(p, os.X_OK)), None)
    if binary is None:
        raise RuntimeError('OpenCode is not installed. Install it through NVIDIA Sync first.')
    profile = read_profiles().get(model.split('/', 1)[1], {})
    workspace = Path(profile.get('workspace', str(Path.home() / 'opencode'))).expanduser().resolve()
    if not workspace.is_dir():
        raise RuntimeError(f'OpenCode workspace missing: {workspace}')
    os.chdir(workspace)
    env = dict(os.environ, OPENCODE_CONFIG=str(config))
    if v2:
        env['OPENCODE_PASSWORD'] = server_password(config.parent.parent / 'llm-sandbox/opencode-password')
        # The global CLI can share the generated profile through a symlink.
        if (config.parent / 'opencode.json').resolve() == config.resolve():
            env.pop('OPENCODE_CONFIG')
    os.execve(binary, [binary, 'serve' if v2 else 'web', '--hostname', '127.0.0.1', '--port', '4096'], env)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, http.client.HTTPException) as exc:
        print(f'OpenCode: {exc}\nStart the model on port 8006, wait for READY, then reopen OpenCode.', file=sys.stderr)
        sys.exit(1)
