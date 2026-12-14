#!/usr/bin/env python3
"""Explicit model/client preparation; never build or start a serving workload."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile

DIR = Path(__file__).resolve().parent

def cache_root():
    return Path(os.environ.get('BASALT_DATA_DIR', str(Path.home() / '.cache/llm-sandbox/basalt'))).expanduser().resolve()

def verify(path, digest):
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != digest:
        raise ValueError('SHA-256 mismatch: ' + str(path))

def download(url, path, digest):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        verify(path, digest)
        return
    partial = path.with_name(path.name + '.part')
    result = subprocess.run(['curl', '--fail', '--location', '--retry', '5', '--continue-at', '-', '--output', str(partial), url])
    # curl 33 also occurs when a fully downloaded .part was interrupted before rename.
    if result.returncode not in (0, 33):
        result.check_returncode()
    verify(partial, digest)
    partial.replace(path)

def client_config(base_url, key, name, context):
    model = {'modelID': name, 'name': 'Qwen4-35B-A3B UD-IQ3_XXS',
        'capabilities': {'tools': True, 'reasoning': {'supported': True}, 'input': ['text'], 'output': ['text']},
        'compatibility': {'reasoningField': 'reasoning_content', 'maxTokensField': 'max_tokens'},
        'body': {'reasoning_effort': 'high', 'top_k': 20},
        'limit': {'context': context, 'output': 8192},
        'variants': [{'id': effort, 'body': {'reasoning_effort': effort}} for effort in ('off','low','high','xhigh')]}
    return {'$schema': 'https://opencode.ai/config.json', 'model': 'basalt/qwen4',
        'providers': {'basalt': {'name': name, 'package': '@opencode/ai/providers/openai-compatible',
            'settings': {'baseURL': base_url, 'apiKey': key}, 'models': {'qwen4': model}}}}

def convert_model(root, lock, model):
    downloads = root / 'downloads/qwen4-ud-iq3-xxs'
    source = 'https://huggingface.co/' + lock['repo'] + '/resolve/' + lock['revision'] + '/UD-IQ3_XXS/'
    shards = lock['shards']
    for filename, digest in shards.items():
        download(source + filename, downloads / filename, digest)

    converter = lock['converter']
    archive = downloads / 'Basalt-Ampere.tar.gz'
    download('https://codeload.github.com/dunkman/Basalt-Ampere/tar.gz/refs/tags/' + converter['tag'],
             archive, converter['sha256'])
    with tempfile.TemporaryDirectory(prefix='.qwen4-build-', dir=model.parent) as directory:
        work = Path(directory)
        with tarfile.open(archive) as tar:
            tar.extractall(work, filter='data')
        script = next(work.glob('Basalt-Ampere-*/tools/convert/convert.py'))
        output = work / model.name
        shard = downloads / next(iter(shards))
        subprocess.run([sys.executable, str(script), '--gguf', str(shard), '--compat-bf16',
                        '--no-vision', '--out', str(output)], check=True)
        verify(output, lock['sha256'])
        output.replace(model)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-file', type=Path, help='Reuse this exact model pack; verify before linking/copying')
    parser.add_argument('--clients-only', action='store_true', help='Generate credentials/client config without downloading weights')
    parser.add_argument('--opencode', action='store_true', help='Also download pinned OpenCode 2.5.1')
    parser.add_argument('--tailscale-dns', help='Generate a remote client template for this verified tailnet DNS name')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Run as the normal user; use BASALT_DOCKER_SUDO=1 for Docker operations')
    lock = json.loads((DIR / 'model.json').read_text())
    config = json.loads((DIR / 'basalt_config.json').read_text())
    root = cache_root(); root.mkdir(parents=True, exist_ok=True)
    key_file = root / 'api-key'
    if not key_file.exists():
        descriptor = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(os.environ.get('TOOL_EVAL_API_KEY') or secrets.token_urlsafe(48))
            stream.write('\n')
    key_file.chmod(0o600)
    existing = key_file.read_text().strip()
    if not existing or (os.environ.get('TOOL_EVAL_API_KEY') and os.environ['TOOL_EVAL_API_KEY'] != existing):
        raise ValueError('Existing key differs from TOOL_EVAL_API_KEY. Preserve it and export the key from ' + str(key_file))
    if not args.clients_only:
        model = root / 'models' / lock['filename']; model.parent.mkdir(exist_ok=True)
        if args.model_file and not model.exists():
            original = args.model_file.expanduser().resolve(); verify(original, lock['sha256'])
            if original.stat().st_size != lock['size']:
                raise ValueError('Unexpected model size')
            try:
                os.link(original, model)
            except OSError:
                with tempfile.NamedTemporaryFile(dir=model.parent, prefix='.model-copy-', delete=False) as target:
                    temporary = Path(target.name)
                    try:
                        with original.open('rb') as stream:
                            shutil.copyfileobj(stream, target)
                    except BaseException:
                        temporary.unlink(missing_ok=True)
                        raise
                temporary.replace(model)
        if not model.exists():
            convert_model(root, lock, model)
        else:
            verify(model, lock['sha256'])
        if model.stat().st_size != lock['size']:
            raise ValueError('Unexpected model size')
    name = config['models'][0]['alias']; context = config['models'][0]['max-context']
    clients = root / 'clients' / name; clients.mkdir(parents=True, exist_ok=True)
    endpoint = json.loads((DIR / 'client.json').read_text())['base_url']
    local = client_config(endpoint, '{file:' + str(key_file) + '}', name, context)
    (clients / 'opencode.json').write_text(json.dumps(local, indent=2) + '\n')
    if args.tailscale_dns:
        dns = args.tailscale_dns.rstrip('.')
        if not dns.endswith('.ts.net') or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-' for c in dns):
            parser.error('Supply a Tailscale DNS hostname ending in .ts.net')
        remote = client_config('https://' + dns + '/v1', '{env:LOCAL_QWEN_API_KEY}', name, context)
        (clients / 'opencode-remote.json').write_text(json.dumps(remote, indent=2) + '\n')
    if args.opencode:
        archive = root / 'downloads/opencode-linux-x64-v2.5.1.tar.gz'
        download('https://github.com/anomalyco/opencode/releases/download/v2.5.1/opencode-linux-x64.tar.gz', archive,
                 '44fb9fb3de611c98ea42a1f5b5fc016952044f69afafd392b86f867b64291def')
        target = root / 'tools/opencode-v2.5.1'; target.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive) as bundle:
            bundle.extractall(target, filter='data')
        (target / 'opencode').chmod(0o755)
    print('Prepared client config:', clients / 'opencode.json')
    print('Export TOOL_EVAL_API_KEY from this file before lab status/bench:', key_file)
    print('Model directory:', root / 'models')
    if not args.clients_only:
        print(f'이미지가 없으면 먼저 실행하세요.  ./lab build {DIR.name}')
        print(f'서버 시작  ./lab up {DIR.name} --follow')
        print('전체 순서  ./lab guide')

if __name__ == '__main__':
    main()
