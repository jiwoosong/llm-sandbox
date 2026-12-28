"""Service actions target only named containers and verified Sync process claims."""
import importlib.util
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sessions(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('sessions', ROOT / 'scripts/sessions.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, 'STATE', tmp_path / 'state')
    monkeypatch.setattr(module, 'SYNC', tmp_path / 'sync')
    return module


def test_unclaimed_opencode_process_is_never_killed(sessions, monkeypatch):
    monkeypatch.setattr(sessions, 'opencode_running', lambda: True)
    with pytest.raises(ValueError, match='unknown process'): sessions.stop('OpenCode')


def test_stop_uses_verified_sync_group_helper(sessions, monkeypatch):
    sessions.STATE.mkdir()
    record = sessions.STATE / 'opencode.pgid'
    record.write_text('12345\n')
    calls = []
    monkeypatch.setattr(sessions, 'command', lambda *args, **kwargs: calls.append(args))
    sessions.stop('OpenCode')
    assert calls == [('bash', str(sessions.SYNC / 'bin/nvsync-managed-port.sh'), 'stop', '12345', str(record))]


def test_ollama_stop_does_not_stop_webui_container(sessions, monkeypatch):
    monkeypatch.setattr(sessions, 'webui_running', lambda: True)
    calls = []
    monkeypatch.setattr(sessions, 'command', lambda *args, **kwargs: calls.append(args))
    sessions.stop('Ollama')
    assert calls[0][:5] == ('docker', 'exec', 'open-webui', 'python3', '-c')
    assert calls[0][-1] == 'stop'
    assert "args[1] == b'serve'" in calls[0][-2]
    assert not any(args[:2] == ('docker', 'stop') for args in calls)


def test_ollama_start_requires_user_to_start_parent_container(sessions, monkeypatch):
    monkeypatch.setattr(sessions, 'status', lambda app: False)
    monkeypatch.setattr(sessions, 'webui_running', lambda: False)
    with pytest.raises(ValueError, match='Start Open WebUI first'): sessions.start('Ollama')


def test_app_selection_exit_does_not_start_or_stop(sessions, monkeypatch):
    monkeypatch.setattr(sessions, 'status', lambda app: True)
    monkeypatch.setattr('builtins.input', lambda prompt: '0')
    monkeypatch.setattr(sessions.sys, 'argv', ['sessions.py'])
    monkeypatch.setattr(sessions, 'start', lambda app: pytest.fail('unexpected start'))
    monkeypatch.setattr(sessions, 'stop', lambda app: pytest.fail('unexpected stop'))
    sessions.main()


def test_opencode_start_only_configures_existing_model_and_manages_app(sessions, monkeypatch):
    monkeypatch.setattr(sessions, 'status', lambda app: False)
    configured, calls = [], []
    monkeypatch.setattr(sessions.OC, 'configure', lambda: configured.append(True))
    monkeypatch.setattr(sessions, 'command', lambda *args, **kwargs: calls.append(args))
    sessions.start('OpenCode')
    assert configured == [True]
    assert calls[0][2] == 'start-background'
    assert calls[0][3] == str(ROOT / 'scripts/opencode-sync.sh')
    assert not any('lab' in args or 'docker' in args for args in calls)


def test_connection_settings_save_and_apply_without_stopping_services(sessions, monkeypatch, tmp_path):
    import io, json
    model = 'qwen38-flash-next-125b-a6b-vllm-salient'
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path))
    payload = {'data': [{'id': model, 'max_model_len': 262144}]}
    monkeypatch.setattr(sessions.OC.urllib.request, 'urlopen', lambda *a, **k: io.StringIO(json.dumps(payload)))
    choices = iter(['low', '0.23', '0.87', '32768', '128', str(tmp_path)])
    monkeypatch.setattr('builtins.input', lambda prompt: next(choices))
    sessions.settings()
    profile = json.loads(sessions.OC.settings_path().read_text())[model]
    assert profile['reasoning'] == 'low' and profile['workspace'] == str(tmp_path)
    generated = json.loads((tmp_path / 'opencode/llm-sandbox.json').read_text())
    assert generated['provider']['dgx-local']['models'][model]['options']['chat_template_kwargs']['reasoning_effort'] == 'low'


def test_sync_web_environment_is_host_local(tmp_path):
    import os
    launcher = ROOT / 'scripts/opencode-sync.sh'
    env = dict(HOME=str(tmp_path), PATH=f'{tmp_path}:/usr/bin:/bin')
    for name, body in [('curl', 'exit 1'), ('python3', 'echo "${OPENCODE_ENABLE_EXA:-unset} ${VIRTUAL_ENV:-unset}"')]:
        executable = tmp_path / name
        executable.write_text('#!/bin/sh\n' + body + '\n')
        executable.chmod(0o700)

    def launch():
        return subprocess.check_output(['bash', str(launcher)], env=env, text=True).strip()

    assert launch() == 'unset unset'
    flag = tmp_path / '.config/llm-sandbox/enable-exa'
    flag.parent.mkdir(parents=True)
    flag.touch()
    venv = tmp_path / '.local/share/llm-sandbox/opencode-web'
    (venv / 'bin').mkdir(parents=True)
    (venv / 'bin/python3').symlink_to(tmp_path / 'python3')
    assert launch() == f'1 {venv}'
    env['OPENCODE_ENABLE_EXA'] = '0'
    assert launch() == f'0 {venv}'
