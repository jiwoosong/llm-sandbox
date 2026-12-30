"""OpenCode follows the served model, and failed discovery preserves its old config."""
import importlib.util
import io
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def helper(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('opencode_local', ROOT / 'scripts/opencode-local.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, 'installed_v2', lambda: False)
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path))
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'data'))
    return module


def api(monkeypatch, helper, ids):
    def response(url, timeout):
        assert url == 'http://127.0.0.1:8006/v1/models'
        return io.StringIO(json.dumps({'data': [{'id': name} for name in ids]}))
    monkeypatch.setattr(helper.urllib.request, 'urlopen', response)


def test_switch_replaces_all_model_references_atomically(helper, monkeypatch):
    for model in ['salient-model', 'org/another-model']:
        api(monkeypatch, helper, [model])
        path, identity = helper.configure(model)
        config = json.loads(path.read_text())
        assert identity == config['model'] == config['small_model'] == f'dgx-local/{model}'
        provider = config['provider']['dgx-local']
        assert list(provider['models']) == [model]
        assert provider['options'] == {'baseURL': helper.BASE_URL, 'apiKey': 'EMPTY'}
        assert path.stat().st_mode & 0o777 == 0o600


def test_wrong_or_unavailable_model_keeps_previous_config(helper, monkeypatch):
    api(monkeypatch, helper, ['first'])
    path, _ = helper.configure()
    previous = path.read_bytes()
    api(monkeypatch, helper, ['second'])
    with pytest.raises(ValueError, match='Expected'):
        helper.configure('first')
    assert path.read_bytes() == previous
    def unavailable(*args, **kwargs):
        raise OSError('Connection refused')
    monkeypatch.setattr(helper.urllib.request, 'urlopen', unavailable)
    with pytest.raises(OSError): helper.configure()
    assert path.read_bytes() == previous


@pytest.mark.parametrize('payload', [None, {}, {'data': []}, {'data': [{'id': ''}]}])
def test_invalid_inventory_is_rejected(helper, payload):
    with pytest.raises(ValueError): helper.model_config(payload)


def test_ambiguous_inventory_requires_selection(helper):
    payload = {'data': [{'id': 'first'}, {'id': 'second'}]}
    with pytest.raises(ValueError, match='Multiple models'): helper.model_config(payload)
    assert helper.model_config(payload, 'second')['model'] == 'dgx-local/second'


def test_web_launch_uses_fresh_configuration(helper, monkeypatch, tmp_path):
    api(monkeypatch, helper, ['active-model'])
    monkeypatch.setattr(sys, 'argv', ['opencode-local.py'])
    monkeypatch.setattr(helper.shutil, 'which', lambda name: '/test/bin/opencode')
    monkeypatch.setattr(helper.Path, 'home', lambda: tmp_path)
    (tmp_path / 'opencode').mkdir()
    monkeypatch.setattr(helper.os, 'chdir', lambda directory: None)
    launches = []
    monkeypatch.setattr(helper.os, 'execve', lambda *args: launches.append(args))
    helper.main()
    binary, args, env = launches[0]
    assert binary == '/test/bin/opencode'
    assert args[1:] == ['web', '--hostname', '127.0.0.1', '--port', '4096']
    assert json.loads(Path(env['OPENCODE_CONFIG']).read_text())['model'] == 'dgx-local/active-model'


MODEL = 'qwen38-flash-next-125b-a6b-vllm-salient'


def test_reasoning_sampling_and_limits_are_model_specific(helper):
    profile = {'reasoning': 'low', 'temperature': 0.23, 'top_p': 0.87,
               'max_output_tokens': 128, 'context_tokens': 32768}
    payload = {'data': [{'id': MODEL, 'max_model_len': 262144}]}
    config = helper.model_config(payload, MODEL, {MODEL: profile})
    model = config['provider']['dgx-local']['models'][MODEL]
    assert model['options'] == {'chat_template_kwargs': {'enable_thinking': True, 'reasoning_effort': 'low'}}
    assert model['temperature'] is True
    assert model['limit'] == {'context': 32768, 'output': 128}
    assert config['agent']['build'] == {'temperature': 0.23, 'top_p': 0.87}
    off = helper.model_config(payload, MODEL, {MODEL: {'reasoning': 'off'}})
    assert off['provider']['dgx-local']['models'][MODEL]['options']['chat_template_kwargs'] == {'enable_thinking': False}
    other = helper.model_config({'data': [{'id': 'other'}]}, profiles={MODEL: profile})
    assert 'agent' not in other and 'options' not in other['provider']['dgx-local']['models']['other']


@pytest.mark.parametrize('profile', [
    {'reasoning': 'high'}, {'temperature': float('nan')}, {'temperature': -1},
    {'top_p': 2}, {'context_tokens': 300000}, {'max_output_tokens': 999999},
    {'context_tokens': 1000, 'max_output_tokens': 1000},
])
def test_invalid_profile_rejected(helper, profile):
    with pytest.raises(ValueError): helper.validate_profile(MODEL, profile, 262144)


def test_installed_opencode_transmits_settings(helper, tmp_path):
    import http.server
    import os
    import subprocess
    import threading
    if os.environ.get('OPENCODE_WIRE_TEST') != '1':
        pytest.skip('Set OPENCODE_WIRE_TEST=1 to probe the locally installed OpenCode with a fake API')
    binary = next((Path.home() / '.config/NVIDIA/Sync/model-launcher/deployments').glob('*/opencode/bin/opencode'), None)
    if binary is None: pytest.skip('OpenCode is not installed')
    requests = []
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b'{}')
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append(body)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
            chunk = {'id': 'probe', 'object': 'chat.completion.chunk', 'created': 1, 'model': MODEL,
                     'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': 'OK'}, 'finish_reason': None}]}
            self.wfile.write(('data: ' + json.dumps(chunk) + '\n\n').encode())
            chunk['choices'] = [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]
            self.wfile.write(('data: ' + json.dumps(chunk) + '\n\ndata: [DONE]\n\n').encode())
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    config = helper.model_config({'data': [{'id': MODEL, 'max_model_len': 262144}]}, MODEL,
                                {MODEL: {'reasoning': 'low', 'temperature': 0.23, 'top_p': 0.87,
                                         'context_tokens': 32768, 'max_output_tokens': 128}})
    config['provider']['dgx-local']['options']['baseURL'] = f'http://127.0.0.1:{server.server_port}/v1'
    path = tmp_path / 'probe.json'
    path.write_text(json.dumps(config))
    try:
        result = subprocess.run([str(binary), '--pure', 'run', '--model', f'dgx-local/{MODEL}', 'Reply OK only.'],
                                cwd=tmp_path, env=dict(os.environ, OPENCODE_CONFIG=str(path),
                                    XDG_CONFIG_HOME=str(tmp_path / 'config'), XDG_DATA_HOME=str(tmp_path / 'data')),
                                capture_output=True, text=True, timeout=35)
        assert result.returncode == 0, result.stderr
        assert any(body.get('temperature') == 0.23 and body.get('top_p') == 0.87 and
                   body.get('max_tokens') == 128 and body.get('chat_template_kwargs') ==
                   {'enable_thinking': True, 'reasoning_effort': 'low'} for body in requests)
    finally:
        server.shutdown(); server.server_close()


def test_pdf_config_survives_repeated_runtime_regeneration(helper, tmp_path, monkeypatch):
    api(monkeypatch, helper, [MODEL])
    extra = {'mcp': {'pdf': {'type': 'local', 'command': ['/usr/bin/python3', '/local/pdf.py'], 'enabled': True}},
             'plugin': ['file:///local/pdf-attachments.mjs']}
    directory = tmp_path / 'opencode'
    directory.mkdir()
    (directory / 'llm-sandbox-extra.json').write_text(json.dumps(extra))
    for _ in range(2):
        path, _ = helper.configure()
        config = json.loads(path.read_text())
        assert config['mcp'] == extra['mcp'] and config['plugin'] == extra['plugin']
        assert set(config['provider']['dgx-local']['models'][MODEL]['modalities']['input']) == {'text', 'image', 'pdf'}


def test_strata_key_only_follows_its_own_port(helper, monkeypatch, tmp_path):
    from unittest.mock import Mock
    name = 'qwen4-35b-a3b-strata-lab-ultra'
    key = tmp_path / 'data' / 'llm-sandbox' / name / 'state/api-key'
    key.parent.mkdir(parents=True)
    key.write_text('test-only-value')
    binding = Mock(stdout='127.0.0.1:8006\n')
    monkeypatch.setattr(helper.subprocess, 'run', Mock(return_value=binding))
    reply = io.StringIO(json.dumps({'data': [{'id': 'qwen4-35b-a3b-ultra', 'context_length': 131072}]}))
    reply.status = 200
    conn = Mock()
    conn.getresponse.return_value = reply
    monkeypatch.setattr(helper.http.client, 'HTTPConnection', Mock(return_value=conn))
    path, _ = helper.configure()
    conn.request.assert_called_once_with('GET', '/v1/models', headers={'Authorization': 'Bearer test-only-value'})
    saved = json.loads(path.read_text())['provider']['dgx-local']
    assert 'test-only-value' not in path.read_text()
    assert saved['options']['apiKey'] == '{file:' + str(key) + '}'
    entry = saved['models']['qwen4-35b-a3b-ultra']
    assert entry['limit']['context'] == 131072 and 'image' in entry['modalities']['input']
    binding.stdout = '127.0.0.1:8015'
    api(monkeypatch, helper, ['other'])
    path, _ = helper.configure()
    assert json.loads(path.read_text())['provider']['dgx-local']['options']['apiKey'] == 'EMPTY'
    assert conn.request.call_count == 1


def test_qwen4_vllm_vision_requires_advertised_support(helper):
    name = 'qwen4-35b-a3b-vllm-nvidia'
    item = {'id': name}
    for inputs in (None, ['text'], ['text', 'image']):
        if inputs:
            item['architecture'] = {'input_modalities': inputs}
        config = helper.model_config({'data': [item]})
        entry = config['provider']['dgx-local']['models'][name]
        assert entry.get('attachment', False) == ('image' in (inputs or []))


def test_unbound_vision_fallback_respects_explicit_modalities(helper):
    model = 'mistral5-nano-95b-a7b-basalt-lab-unbound'
    item = {'id': model}
    config = helper.model_config({'data': [item]})
    entry = config['provider']['dgx-local']['models'][model]
    assert entry['attachment'] and entry['modalities']['input'] == ['text', 'image']
    item['architecture'] = {'input_modalities': ['text']}
    config = helper.model_config({'data': [item]})
    assert not config['provider']['dgx-local']['models'][model].get('attachment')


def test_janght_1214_uses_recipe_kv_and_native_vision(helper):
    model = 'deepseek-v41-flash-1214-552b-a16b-janght-lab'
    payload = {'data': [{'id': model, 'max_model_len': 1048576}]}
    for effort in ('server', 'off', 'low', 'high', 'max'):
        config = helper.model_config(payload, profiles={model: {'reasoning': effort}})
        entry = config['provider']['dgx-local']['models'][model]
        assert entry['limit'] == {'context': 65536, 'output': 16384}
        assert entry['attachment'] and entry['modalities']['input'] == ['text', 'image']
        if effort == 'server':
            assert 'options' not in entry
        elif effort == 'off':
            assert entry['options']['chat_template_kwargs'] == {'enable_thinking': False}
        else:
            assert entry['options']['chat_template_kwargs'] == {
                'enable_thinking': True, 'reasoning_effort': effort}
    with pytest.raises(ValueError, match='65536'):
        helper.model_config(payload, profiles={model: {'context_tokens': 80000}})


def test_v2_configuration_follows_model_and_preserves_web_tools(helper, tmp_path, monkeypatch):
    directory = tmp_path / 'opencode'
    directory.mkdir()
    opt_in = tmp_path / 'llm-sandbox/enable-exa'
    opt_in.parent.mkdir()
    opt_in.touch()
    extra = {'mcp': {'pdf': {'enabled': True}, 'playwright': {'enabled': True}},
             'plugin': ['file:///local/pdf-attachments.mjs'], 'instructions': ['/local/research.md']}
    (directory / 'llm-sandbox-extra.json').write_text(json.dumps(extra))
    monkeypatch.delenv('OPENCODE_ENABLE_EXA', raising=False)
    for name, vision in [('mistral5-nano-95b-a7b-basalt-lab-unbound', True), ('text-only', False)]:
        api(monkeypatch, helper, [name])
        path, _ = helper.configure(v2=True)
        c = json.loads(path.read_text())
        assert c['model'] == c['small_model'] == 'dgx-local/' + name
        assert c['mcp'] == extra['mcp'] and c['instructions'] == extra['instructions']
        assert 'plugin' not in c and c['websearch'] == {'provider': 'exa'}
        assert c['plugins'][0]['options']['vision'] is vision
        assert (Path(c['plugins'][0]['package']) / 'index.ts').is_file()
        assert 'pdf' in c['provider']['dgx-local']['models'][name]['modalities']['input']
    opt_in.unlink()
    assert 'websearch' not in json.loads(helper.configure(v2=True)[0].read_text())


def test_v2_serve_uses_private_persistent_password(helper, tmp_path, monkeypatch):
    api(monkeypatch, helper, ['active-model'])
    monkeypatch.setattr(helper, 'installed_v2', lambda: True)
    monkeypatch.setattr(helper.shutil, 'which', lambda name: '/test/bin/opencode')
    monkeypatch.setattr(sys, 'argv', ['opencode-local.py'])
    monkeypatch.setattr(helper.Path, 'home', lambda: tmp_path)
    (tmp_path / 'opencode').mkdir()
    monkeypatch.setattr(helper.os, 'chdir', lambda directory: None)
    launches = []
    monkeypatch.setattr(helper.os, 'execve', lambda *args: launches.append(args))
    helper.main()
    (tmp_path / 'opencode/opencode.json').symlink_to('llm-sandbox.json')
    helper.main()
    password = tmp_path / 'llm-sandbox/opencode-password'
    assert password.stat().st_mode & 0o777 == 0o600
    assert password.read_text().strip()
    assert 'OPENCODE_CONFIG' not in launches[1][2]
    for binary, args, env in launches:
        assert args == [binary, 'serve', '--hostname', '127.0.0.1', '--port', '4096']
        assert env['OPENCODE_PASSWORD'] == password.read_text().strip()
        assert env['OPENCODE_PASSWORD'] not in (tmp_path / 'opencode/llm-sandbox.json').read_text()


def test_common_connections_survive_sync_regeneration(helper, monkeypatch):
    api(monkeypatch, helper, ['first'])
    path, _ = helper.configure(v2=True)
    previous = json.loads(path.read_text())
    saved = {'legacy': {'name': 'legacy connection'}, 'native': {'name': 'native connection'}}
    previous['provider']['llm-sandbox-legacy'] = saved['legacy']
    previous['providers'] = {'llm-sandbox-native': saved['native']}
    path.write_text(json.dumps(previous))
    api(monkeypatch, helper, ['second'])
    helper.configure('second', v2=True)
    current = json.loads(path.read_text())
    assert current['model'] == 'dgx-local/second'
    assert current['provider']['llm-sandbox-legacy'] == saved['legacy']
    assert current['providers']['llm-sandbox-native'] == saved['native']
    assert set(current['enabled_providers']) == {'dgx-local', 'llm-sandbox-legacy', 'llm-sandbox-native'}
