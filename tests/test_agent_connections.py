from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('agent_connect', ROOT / 'scripts/connect.py')
connect = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(connect)
MUSE = 'muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx4090'


def run(*args, home, **env):
    return subprocess.run([str(ROOT / 'lab'), 'connect', *args], text=True, capture_output=True,
                          env={**os.environ, 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                               'HERMES_HOME': str(home / '.hermes'), **env}, timeout=15)


def test_every_recipe_renders_all_three_clients_offline(tmp_path):
    providers = set()
    for recipe in sorted((ROOT / 'recipes').glob('*/recipe.sh')):
        name = recipe.parent.name
        info = run(name, 'info', home=tmp_path)
        assert info.returncode == 0, info.stderr
        metadata = json.loads(info.stdout)
        assert metadata['provider'] not in providers
        providers.add(metadata['provider'])
        for client in ('opencode', 'hermes', 'pi'):
            result = run(name, client, home=tmp_path)
            assert result.returncode == 0, result.stderr
            patch = json.loads(result.stdout)
            entry = patch['providers'][metadata['provider']]
            if client == 'opencode':
                model = entry['models'][metadata['model']]
                assert model['modelID'] == metadata['model']
                assert model['limit']['context'] == metadata['context']
            elif client == 'hermes':
                assert entry['default_model'] == metadata['model']
            else:
                model = entry['models'][0]
                assert model['id'] == metadata['model']
                assert model['contextWindow'] == metadata['context']
        assert not (tmp_path / '.config').exists()
        assert not (tmp_path / '.hermes').exists()
    assert len(providers) >= 31


@pytest.mark.parametrize('original', [
    '{}',
    '{"model":"cloud/default", "providers":{}}',
    '{\n// keep this comment\n"model":"cloud/default",\n"providers":{/* other provider */ "cloud":{"url":"https://x//y"},},\n}',
    '{ /* only comments */ }',
])
def test_jsonc_preserves_other_settings_comments_symlink_and_idempotency(tmp_path, original):
    target = tmp_path / 'original.jsonc'
    target.write_text(original)
    link = tmp_path / 'link.jsonc'
    link.symlink_to(target)
    patch = {'providers': {'sandbox': {'settings': {'baseURL': 'http://localhost/v1'}}}}
    before = json.loads(connect.clean_jsonc(original))
    connect.write_json(link, patch)
    assert link.is_symlink()
    assert json.loads(connect.clean_jsonc(target.read_text())) == connect.merge(before, patch)
    if '// keep this comment' in original:
        assert '// keep this comment' in target.read_text()
        assert '/* other provider */' in target.read_text()
    backups = list(tmp_path.glob('original.jsonc.lab-backup-*'))
    assert len(backups) == 1 and backups[0].read_text() == original
    assert backups[0].stat().st_mode & 0o077 == 0
    text = target.read_text()
    connect.write_json(link, patch)
    assert target.read_text() == text
    assert len(list(tmp_path.glob('original.jsonc.lab-backup-*'))) == 1


def test_malformed_config_is_never_overwritten(tmp_path):
    target = tmp_path / 'broken.json'
    target.write_text('{"model":')
    with pytest.raises(ValueError):
        connect.write_json(target, {'providers': {'local': {}}})
    assert target.read_text() == '{"model":'
    assert not list(tmp_path.glob('*.lab-backup-*'))


def test_pi_keeps_other_models_and_custom_sampling(tmp_path):
    path = tmp_path / 'models.json'
    path.write_text(json.dumps({'providers': {'local': {'models': [
        {'id': 'a', 'samplingParams': {'temperature': 0.3}}, {'id': 'b'}
    ], 'headers': {'X-Example': 'keep'}}}, 'other': True}))
    patch = {'providers': {'local': {'models': [{'id': 'a', 'contextWindow': 1024}]}}}
    connect.write_json(path, patch)
    result = json.loads(path.read_text())
    assert result['providers']['local']['models'] == [
        {'id': 'a', 'samplingParams': {'temperature': 0.3}, 'contextWindow': 1024}, {'id': 'b'}]
    assert result['providers']['local']['headers'] == {'X-Example': 'keep'}
    assert result['other'] is True


def test_opencode_existing_v1_default_and_provider_allowlist_are_preserved(tmp_path):
    path = tmp_path / 'legacy.json'
    original = {'model': 'old/model', 'small_model': 'old/small',
                'provider': {'old': {'options': {'apiKey': '{env:OLD_KEY}'}}},
                'enabled_providers': ['old'], 'mcp': {'server': {'enabled': True}}}
    path.write_text(json.dumps(original))
    result = run(MUSE, 'opencode', '--config', str(path), '--write', home=tmp_path)
    assert result.returncode == 0, result.stderr
    registered = json.loads(path.read_text())
    for key in ('model', 'small_model', 'mcp'):
        assert registered[key] == original[key]
    assert registered['provider']['old'] == original['provider']['old']
    assert len(registered['enabled_providers']) == 2
    assert 'providers' not in registered


@pytest.mark.parametrize('client', ['opencode', 'hermes', 'pi'])
def test_auth_references_never_embed_secret_and_remote_requires_explicit_scope(tmp_path, client):
    result = run(MUSE, client, home=tmp_path, TOOL_EVAL_API_KEY='SECRET_MUST_NOT_APPEAR')
    assert result.returncode == 0, result.stderr
    assert 'SECRET_MUST_NOT_APPEAR' not in result.stdout + result.stderr
    remote = run(MUSE, client, '--url', 'https://gpu.example.test/v1', home=tmp_path)
    assert remote.returncode != 0 and 'explicitly scope' in remote.stderr
    scoped = run(MUSE, client, '--url', 'https://gpu.example.test/v1', '--key-env', 'LOCAL_KEY',
                 home=tmp_path, LOCAL_KEY='ANOTHER_SECRET')
    assert scoped.returncode == 0, scoped.stderr
    assert 'LOCAL_KEY' in scoped.stdout and 'ANOTHER_SECRET' not in scoped.stdout
    assert 'api-key' not in scoped.stdout


@pytest.mark.parametrize('url', ['file:///etc/passwd', 'http://user:pass@host/v1',
                               'https://host/v1?api_key=secret', 'http://host/v1\r\nHeader:value'])
def test_invalid_urls_cannot_receive_credentials(url):
    with pytest.raises(ValueError):
        connect.origin(url)


def test_connection_check_uses_bearer_without_post_and_blocks_wrong_model_before_write(tmp_path):
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.command, self.path, self.headers.get('Authorization')))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({'data': [{'id': MUSE, 'max_model_len': 524288}]}).encode())
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}/v1'
    target = tmp_path / 'opencode.json'
    key_file = tmp_path / "key with ' quote"
    key_file.write_text('test-secret\n')
    try:
        wrong = run(MUSE, 'opencode', '--url', url, '--key-file', str(key_file), '--model', 'wrong',
                    '--config', str(target), '--check', '--write', home=tmp_path)
        assert wrong.returncode != 0 and 'expected model' in wrong.stderr
        assert not target.exists()
        success = run(MUSE, 'opencode', '--url', url, '--key-file', str(key_file),
                      '--config', str(target), '--check', '--write', home=tmp_path)
        assert success.returncode == 0, success.stderr
        assert len(requests) == 2
        assert all(row == ('GET', '/v1/models', 'Bearer test-secret') for row in requests)
        assert 'test-secret' not in target.read_text() + success.stdout + success.stderr
        with pytest.raises(ValueError, match='Server context'):
            connect.check_endpoint(url, MUSE, str(key_file), None, 1048576)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_check_rejects_redirect_without_sending_auth_to_another_origin(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        count = 0
        def do_GET(self):
            Handler.count += 1
            self.send_response(302)
            self.send_header('Location', '/redirected')
            self.end_headers()
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(ValueError, match='HTTP 302'):
            connect.check_endpoint(f'http://127.0.0.1:{server.server_port}', MUSE, None, None, 1024)
        assert Handler.count == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_client_context_matches_existing_rtx_and_llamacpp_slots():
    for recipe in (ROOT / 'recipes').glob('*/recipe.sh'):
        directory = recipe.parent
        profile = json.loads((directory / 'client.json').read_text())
        if (directory / 'basalt_config.json').exists():
            config = json.loads((directory / 'basalt_config.json').read_text())
            assert profile['context'] == config['models'][0]['max-context']
        if (directory / 'serve.args').exists() and ('glimmer-turbo' in directory.name or 'turbo-256k' in directory.name):
            words = (directory / 'serve.args').read_text().splitlines()
            assert profile['context'] == int(words[words.index('--ctx-size') + 1])
    profile = json.loads((ROOT / 'recipes/qwen38-27b-llamacpp-lab-q4km/client.json').read_text())
    assert profile['context'] == 65536 // 4


def test_hermes_uses_native_writer_and_keeps_existing_model_auth_and_profile_scope(tmp_path, monkeypatch):
    path = tmp_path / 'config.yaml'
    path.write_text('# existing config with cloud default\n')
    provider = 'llm-sandbox-local'
    old = {'api_key': 'stale-secret', 'key_cmd': 'old-command',
           'models': {'served': {'sampling': 'keep'}}, 'extra_headers': {'X-Keep': 'yes'}}
    calls = []
    monkeypatch.setattr(connect.shutil, 'which', lambda name: '/test/bin/hermes')
    state = dict(old)
    def command(argv, **kwargs):
        nonlocal state
        calls.append((argv, kwargs))
        if argv[2] == 'get':
            return subprocess.CompletedProcess(argv, 0, json.dumps(state), '')
        state = json.loads(argv[-1])
        return subprocess.CompletedProcess(argv, 0, '', '')
    monkeypatch.setattr(connect.subprocess, 'run', command)
    entry = {'api': 'http://127.0.0.1:8888/v1', 'key_env': 'SCOPED_KEY',
             'default_model': 'served', 'models': {'served': {'context_length': 65536}}}
    connect.write_hermes(path, provider, entry)
    argv, kwargs = next(call for call in calls if call[0][2] == 'set')
    assert argv[2:4] == ['set', 'providers.' + provider]
    written = json.loads(argv[-1])
    assert written['key_env'] == 'SCOPED_KEY'
    assert 'api_key' not in written and 'key_cmd' not in written
    assert written['extra_headers'] == old['extra_headers']
    assert written['models']['served']['sampling'] == 'keep'
    assert kwargs['env']['HERMES_HOME'] == str(tmp_path)
    assert 'stale-secret' not in str(calls)
    assert not any(call[0][3] == 'model' for call in calls)


def test_hermes_initializes_only_new_config(tmp_path, monkeypatch):
    path = tmp_path / 'config.yaml'
    calls = []
    monkeypatch.setattr(connect.shutil, 'which', lambda name: '/test/bin/hermes')
    state = None
    def command(argv, **kwargs):
        nonlocal state
        calls.append(argv)
        if argv[2] == 'get':
            return subprocess.CompletedProcess(argv, 1 if state is None else 0, json.dumps(state), '')
        if argv[3].startswith('providers.'):
            state = json.loads(argv[-1])
        return subprocess.CompletedProcess(argv, 0, '', '')
    monkeypatch.setattr(connect.subprocess, 'run', command)
    connect.write_hermes(path, 'llm-sandbox-local', {'default_model': 'served', 'api_key': 'EMPTY'})
    setup = next(call for call in calls if call[2:4] == ['set', 'model'])
    assert json.loads(setup[-1]) == {'provider': 'custom:llm-sandbox-local', 'default': 'served'}


def test_json_provider_scalar_is_never_silently_replaced(tmp_path):
    path = tmp_path / 'config.json'
    path.write_text('{"providers":{"local":"invalid existing value"}}')
    with pytest.raises(ValueError, match='must be objects'):
        connect.write_json(path, {'providers': {'local': {'api': 'example'}}})
    assert path.read_text() == '{"providers":{"local":"invalid existing value"}}'
