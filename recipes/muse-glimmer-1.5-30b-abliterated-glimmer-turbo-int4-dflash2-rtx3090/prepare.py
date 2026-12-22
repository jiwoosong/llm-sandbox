#!/usr/bin/env python3
"""Download official model/drafter/vision projector plus a pinned abliteration LoRA and prepare private client config; never launch a workload."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tarfile
import tempfile

DIR = Path(__file__).resolve().parent


def verify(path, expected):
    if path.stat().st_size != expected['size']:
        raise ValueError('Unexpected size: ' + str(path))
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected['sha256']:
        raise ValueError('SHA-256 mismatch: ' + str(path))


def fetch(url, path, expected):
    if path.exists():
        verify(path, expected)
        return
    partial = path.with_name(path.name + '.part')
    # A completed .part can survive an interruption between download and rename.
    if not partial.exists() or partial.stat().st_size != expected['size']:
        subprocess.run(['curl', '--fail', '--location', '--retry', '5', '--continue-at', '-',
                        '--output', str(partial), url], check=True)
    verify(partial, expected)
    partial.replace(path)


def client_config(name, base_url, key, context):
    model = {'modelID': name, 'name': 'Muse Glimmer 1.5 30B Abliterated INT4 + DFlash2 + Vision',
             'capabilities': {'tools': True, 'reasoning': {'supported': True}, 'input': ['text', 'image'], 'output': ['text']},
             'compatibility': {'reasoningField': 'reasoning_content', 'maxTokensField': 'max_tokens'},
             'limit': {'context': context, 'output': 8192},
             'body': {'reasoning_effort': 'high', 'temperature': 1.0, 'top_p': 0.95, 'top_k': 64},
             'variants': [{'id': level, 'body': {'reasoning_effort': level}}
                          for level in ('low', 'medium', 'high', 'xhigh')]}
    return {'$schema': 'https://opencode.ai/config.json', 'model': 'glimmer/muse',
            'providers': {'glimmer': {'name': name, 'package': '@opencode/ai/providers/openai-compatible',
                                     'settings': {'baseURL': base_url, 'apiKey': key}, 'models': {'muse': model}}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clients-only', action='store_true', help='Generate key/config without downloading weights')
    parser.add_argument('--model-dir', type=Path, help='Reuse official GGUFs; download the projector if absent from this directory')
    parser.add_argument('--opencode', action='store_true', help='Download pinned OpenCode 2.5.1 into the cache')
    parser.add_argument('--tailscale-dns', help='Generate a remote config for this tailnet DNS name')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Run as your normal user, without sudo')
    root = Path(os.environ.get('GLIMMER_DATA_DIR', str(Path.home() / '.cache/llm-sandbox/glimmer'))).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = json.loads((DIR / 'model.json').read_text())
    key_file = root / 'api-key'
    if not key_file.exists():
        descriptor = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w') as stream:
            stream.write((os.environ.get('TOOL_EVAL_API_KEY') or secrets.token_urlsafe(48)) + '\n')
    key_file.chmod(0o600)
    key = key_file.read_text().strip()
    if not key or (os.environ.get('TOOL_EVAL_API_KEY') and os.environ['TOOL_EVAL_API_KEY'] != key):
        raise ValueError('Keep the existing key; export TOOL_EVAL_API_KEY from ' + str(key_file))
    if not args.clients_only:
        models = root / 'models'; models.mkdir(exist_ok=True)
        for file in lock['files']:
            target = models / file['filename']
            # --model-dir can reuse official GGUFs; the third-party LoRA has its own source.
            if args.model_dir and not target.exists() and 'repo' not in file:
                original = args.model_dir.expanduser().resolve() / file['filename']
                # Existing imports may only contain the target and draft; fetch the new projector separately.
                if original.exists() or not file['filename'].startswith('mmproj-'):
                    verify(original, file)
                    try:
                        os.link(original, target)
                    except OSError:
                        with tempfile.NamedTemporaryFile(dir=models, prefix='.model-copy-', delete=False) as stream:
                            temporary = Path(stream.name)
                            try:
                                with original.open('rb') as source:
                                    shutil.copyfileobj(source, stream)
                            except BaseException:
                                temporary.unlink(missing_ok=True)
                                raise
                        temporary.replace(target)
            repo = file.get('repo', lock['repo'])
            revision = file.get('revision', lock['revision'])
            url = 'https://huggingface.co/' + repo + '/resolve/' + revision + '/' + file['filename']
            fetch(url, target, file)
    client = json.loads((DIR / 'client.json').read_text())
    words = [line.strip() for line in (DIR / 'serve.args').read_text().splitlines()
             if line.strip() and not line.lstrip().startswith('#')]
    context = int(words[words.index('--ctx-size') + 1])
    dest = root / 'clients' / client['name']; dest.mkdir(parents=True, exist_ok=True)
    local = client_config(client['name'], client['base_url'], '{file:' + str(key_file) + '}', context)
    (dest / 'opencode.json').write_text(json.dumps(local, indent=2) + '\n')
    if args.tailscale_dns:
        dns = args.tailscale_dns.rstrip('.')
        if not dns.endswith('.ts.net') or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-' for c in dns):
            parser.error('Supply a Tailscale DNS hostname ending in .ts.net')
        remote = client_config(client['name'], 'https://' + dns + '/v1', '{env:LOCAL_GLIMMER_API_KEY}', context)
        (dest / 'opencode-remote.json').write_text(json.dumps(remote, indent=2) + '\n')
    if args.opencode:
        binary = root / 'tools/opencode-v2.5.1'; binary.mkdir(parents=True, exist_ok=True)
        archive = root / 'opencode-linux-x64-v2.5.1.tar.gz'
        fetch('https://github.com/anomalyco/opencode/releases/download/v2.5.1/opencode-linux-x64.tar.gz', archive,
              {'size': 134247627, 'sha256': '44fb9fb3de611c98ea42a1f5b5fc016952044f69afafd392b86f867b64291def'})
        with tarfile.open(archive) as bundle:
            bundle.extractall(binary, filter='data')
        (binary / 'opencode').chmod(0o755)
    print('Prepared client config:', dest / 'opencode.json')
    print('Export TOOL_EVAL_API_KEY from:', key_file)
    print('Model directory:', root / 'models')


if __name__ == '__main__':
    main()
