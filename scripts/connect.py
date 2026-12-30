#!/usr/bin/env python3
"""Register a recipe in an agent's native configuration; never start inference."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request


def merge(old, new):
    """Keep user fields, including other Pi models, outside the supplied patch."""
    result = copy.deepcopy(old)
    for key, value in new.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        elif key == 'models' and isinstance(value, list) and isinstance(result.get(key), list):
            models = result[key]
            for model in value:
                match = next((i for i, m in enumerate(models) if m.get('id') == model['id']
                              and m.get('type', 'chat') == model.get('type', 'chat')), None)
                if match is None:
                    models.append(copy.deepcopy(model))
                else:
                    models[match] = merge(models[match], model)
        else:
            result[key] = copy.deepcopy(value)
    return result


def clean_jsonc(text, *, trailing=True):
    # Preserve character offsets so only our provider entry needs replacing.
    pattern = r'"(?:\\.|[^"\\])*"|/\*[\s\S]*?\*/|//[^\r\n]*'
    clean = re.sub(pattern, lambda m: m[0] if m[0].startswith('"') else
                   ''.join('\n' if c == '\n' else ' ' for c in m[0]), text)
    if not trailing:
        return clean
    return re.sub(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])',
                  lambda m: ' ' if m[0] == ',' else m[0], clean)


def object_members(clean):
    decoder = json.JSONDecoder()
    pos = clean.index('{') + 1
    members = {}
    while True:
        while clean[pos].isspace() or clean[pos] == ',':
            pos += 1
        if clean[pos] == '}':
            return members, pos
        key, pos = decoder.raw_decode(clean, pos)
        pos = clean.index(':', pos) + 1
        while clean[pos].isspace():
            pos += 1
        start = pos
        _, pos = decoder.raw_decode(clean, pos)
        members[key] = (start, pos)


def set_json_member(text, path, value):
    """Edit one JSON/JSONC member, preserving unrelated text and comments."""
    clean = clean_jsonc(text)
    members, end = object_members(clean)
    key, *rest = path
    if key in members:
        start, stop = members[key]
        rendered = (set_json_member(text[start:stop], rest, value) if rest else
                    json.dumps(value, ensure_ascii=False, indent=2))
        return text[:start] + rendered + text[stop:]
    for part in reversed(rest):
        value = {part: value}
    # A JSONC trailing comma already separates the previous member.
    before = clean_jsonc(text, trailing=False)[:end].rstrip()
    comma = ',' if members and not before.endswith(',') else ''
    entry = json.dumps(key) + ': ' + json.dumps(value, ensure_ascii=False, indent=2)
    return text[:end] + comma + '\n' + entry + '\n' + text[end:]


def read_json_config(path):
    text = path.read_text() if path.exists() else '{}\n'
    config = json.loads(clean_jsonc(text))
    if not isinstance(config, dict):
        raise ValueError(f'Configuration must be an object: {path}')
    return text, config


def backup(path):
    if not path.exists():
        return None
    data = path.read_bytes()
    dest = path.with_name(path.name + '.lab-backup-' + hashlib.sha256(data).hexdigest()[:12])
    if not dest.exists():
        with os.fdopen(os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
            stream.write(data)
    print(f'Backup: {dest}', file=sys.stderr)
    return dest


def write_json(path, patch):
    # Follow existing symlinks instead of replacing the user's config link.
    path = path.expanduser().resolve()
    original, config = read_json_config(path)
    for namespace in ('provider', 'providers'):
        if namespace in patch and namespace in config:
            if not isinstance(config[namespace], dict) or any(
                name in config[namespace] and not isinstance(config[namespace][name], dict)
                for name in patch[namespace]
            ):
                raise ValueError(f'Existing {namespace} entries must be objects in {path}')
    updated = merge(config, patch)
    if updated == config:
        print(f'Already registered: {path}', file=sys.stderr)
        return
    text = original
    for key, value in patch.items():
        if key in ('providers', 'provider'):
            for provider in value:
                text = set_json_member(text, [key, provider], updated[key][provider])
        else:
            text = set_json_member(text, [key], updated[key])
    if json.loads(clean_jsonc(text)) != updated:
        raise ValueError('Configuration edit failed validation; nothing written')
    path.parent.mkdir(parents=True, exist_ok=True)
    backup(path)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            os.chmod(temporary, 0o600)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    print(f'Registered: {path}', file=sys.stderr)


def write_hermes(path, provider, entry):
    """Use Hermes' own YAML reader/writer; no second YAML dependency or parser."""
    binary = shutil.which('hermes')
    if not binary:
        raise ValueError('Hermes is not installed/on PATH; preview the patch or install Hermes first')
    path = path.expanduser().resolve()
    if path.name != 'config.yaml':
        raise ValueError('Hermes --config must name a config.yaml inside a Hermes home/profile')
    fresh = not path.exists() or path.stat().st_size == 0
    env = dict(os.environ, HERMES_HOME=str(path.parent))
    command = [binary, 'config', 'get', 'providers.' + provider, '--json', '--raw']
    current = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
    auth_fields = set(entry) & {'key_cmd', 'key_env', 'api_key'}
    if current.returncode == 0:
        old = json.loads(current.stdout)
        if not isinstance(old, dict):
            raise ValueError('Existing Hermes provider must be an object')
        entry = merge(old, entry)
        # Never leave a higher-priority credential from a previous endpoint.
        for field in ('key_cmd', 'key_env', 'api_key'):
            if field not in auth_fields:
                entry.pop(field, None)
        if old == entry:
            print(f'Already registered: {path}', file=sys.stderr)
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    backup(path)
    result = subprocess.run([binary, 'config', 'set', 'providers.' + provider,
                             json.dumps(entry)], env=env, capture_output=True, text=True, timeout=30)
    if result.returncode:
        # Upstream diagnostics may echo config values; do not leak them here.
        raise ValueError('Hermes config set failed; existing backup retained. Run hermes doctor')
    if fresh:
        # Hermes' first-run guard does not count an unselected named provider.
        initial = {'provider': 'custom:' + provider, 'default': entry['default_model']}
        result = subprocess.run([binary, 'config', 'set', 'model', json.dumps(initial)],
                                env=env, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise ValueError('Provider registered, but Hermes first-run model setup failed; run hermes model')
        print('Initialized the first model in the new Hermes configuration', file=sys.stderr)
    applied = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
    if applied.returncode or json.loads(applied.stdout) != entry:
        raise ValueError('Hermes did not apply the provider configuration; inspect hermes doctor and the backup')
    print(f'Registered with Hermes native config writer: {path}', file=sys.stderr)


def expand_path(value):
    value = re.sub(r'\$\{([A-Za-z_][A-Za-z_0-9]*):-([^{}]*)}',
                   lambda m: os.environ.get(m[1]) or m[2], value)
    return str(Path(os.path.expandvars(value)).expanduser().absolute())


def origin(url):
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment
            or any(c.isspace() or ord(c) < 32 for c in url)):
        raise ValueError('URL must be an http(s) API base URL without credentials, query or fragment')
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def check_endpoint(url, model, key_file, key_env, context):
    key = Path(key_file).read_text().strip() if key_file else (
        os.environ.get(key_env, '') if key_env else '')
    if (key_file or key_env) and not key:
        raise ValueError('Configured API key is empty/unset')
    headers = {'Authorization': 'Bearer ' + key} if key else {}
    request = urllib.request.Request(url.rstrip('/') + '/models', headers=headers)
    # Do not forward a bearer to redirects or an ambient HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=8) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        raise ValueError(f'Model inventory returned HTTP {exc.code} at {url}') from None
    except (OSError, ValueError) as exc:
        raise ValueError(f'Cannot read model inventory at {url} ({type(exc).__name__})') from None
    rows = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError('Invalid /models response: expected a data array')
    item = next((m for m in rows if isinstance(m, dict) and m.get('id') == model), None)
    if item is None:
        raise ValueError(f'Endpoint does not serve expected model {model}; no configuration written')
    maximum = item.get('max_model_len') or item.get('context_length')
    if type(maximum) is int and maximum < context:
        raise ValueError(f'Server context is {maximum}; rerun with --context {maximum}')
    print(f'Checked: {url}/models → {model} (inventory only; no inference)', file=sys.stderr)


def render(client, provider, model, url, profile, key_file=None, key_env=None, v1=False):
    inputs = ['text', 'image'] if profile['vision'] else ['text']
    context, output = profile['context'], profile['output']
    reasoning = profile['reasoning']
    efforts = profile.get('reasoning_efforts', [])
    key_command = 'cat -- ' + shlex.quote(key_file) if key_file else None
    if client == 'info':
        return dict(recipe=profile['recipe'], provider=provider, model=model, base_url=url,
                    **{k: profile[k] for k in ('context', 'output', 'vision', 'tools', 'reasoning')},
                    key_file=key_file, key_env=key_env)
    if client == 'opencode':
        key = '{file:' + key_file + '}' if key_file else ('{env:' + key_env + '}' if key_env else 'EMPTY')
        entry = {'modelID': model, 'name': profile['recipe'],
                 'capabilities': {'tools': profile['tools'], 'reasoning': {'supported': reasoning},
                                  'input': inputs, 'output': ['text']},
                 'compatibility': {'reasoningField': 'reasoning_content', 'maxTokensField': 'max_tokens'},
                 'limit': {'context': context, 'output': output}}
        if efforts:
            entry['variants'] = [{'id': e, 'body': {'reasoning_effort': e}} for e in efforts]
        if v1:
            entry = {'name': profile['recipe'], 'attachment': profile['vision'], 'tool_call': profile['tools'],
                     'reasoning': reasoning, 'modalities': {'input': inputs, 'output': ['text']},
                     'limit': {'context': context, 'output': output}}
            return {'provider': {provider: {'name': profile['recipe'], 'npm': '@ai-sdk/openai-compatible',
                                           'options': {'baseURL': url, 'apiKey': key}, 'models': {model: entry}}}}
        return {'providers': {provider: {'name': profile['recipe'],
                   'package': '@opencode/ai/providers/openai-compatible',
                   'settings': {'baseURL': url, 'apiKey': key},
                   'discovery': {'format': 'openai'}, 'models': {model: entry}}}}
    if client == 'hermes':
        caps = {'context_length': context, 'supports_vision': profile['vision'], 'supports_reasoning': reasoning}
        if efforts:
            caps['reasoning_efforts'] = efforts
        entry = {'name': profile['recipe'], 'api': url, 'transport': 'chat_completions',
                 'default_model': model, 'context_length': context, 'discover_models': True,
                 'models': {model: caps}}
        entry.update({'key_cmd': key_command} if key_file else (
            {'key_env': key_env} if key_env else {'api_key': 'EMPTY'}))
        return {'providers': {provider: entry}}
    compat = {'maxTokensField': 'max_tokens', 'supportsReasoningEffort': bool(efforts)}
    entry = {'id': model, 'name': profile['recipe'], 'input': inputs, 'reasoning': reasoning,
             'contextWindow': context, 'maxTokens': output, 'compat': compat}
    if efforts:
        entry['thinkingLevelMap'] = {e: (e if e in efforts else None)
                                    for e in ('minimal', 'low', 'medium', 'high', 'xhigh', 'max')}
    key = '!' + key_command if key_file else ('${' + key_env + '}' if key_env else 'EMPTY')
    return {'providers': {provider: {'name': profile['recipe'], 'baseUrl': url,
             'api': 'openai-completions', 'apiKey': key, 'authHeader': True, 'models': [entry]}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('client', choices=['info', 'opencode', 'hermes', 'pi'])
    parser.add_argument('--recipe', required=True, help=argparse.SUPPRESS)
    parser.add_argument('--profile', type=Path, required=True, help=argparse.SUPPRESS)
    parser.add_argument('--base-url', required=True, help=argparse.SUPPRESS)
    parser.add_argument('--served-model', required=True, help=argparse.SUPPRESS)
    parser.add_argument('--url', help='Client-reachable API base URL, including /v1')
    parser.add_argument('--model', help='Override served model ID')
    parser.add_argument('--context', type=int, help='Client context budget; does not change the server')
    parser.add_argument('--output', type=int, help='Client output budget (OpenCode/Pi)')
    parser.add_argument('--vision', action=argparse.BooleanOptionalAction, default=None,
                        help='Override image attachment capability after verifying the server')
    auth = parser.add_mutually_exclusive_group()
    auth.add_argument('--key-file', help='Reference a key file; never embed its contents')
    auth.add_argument('--key-env', help='Reference an environment variable; never embed its value')
    parser.add_argument('--config', type=Path, help='Target client config path')
    parser.add_argument('--opencode-v1', action='store_true', help='Generate legacy OpenCode provider format')
    parser.add_argument('--write', action='store_true', help='Merge into native config; preserve defaults and other providers')
    parser.add_argument('--check', action='store_true', help='Verify /models without inference before any write')
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text())
    profile['recipe'] = args.recipe
    for field in ('context', 'output'):
        if getattr(args, field) is not None:
            profile[field] = getattr(args, field)
        if type(profile.get(field)) is not int or profile[field] < 1:
            raise ValueError(f'Invalid/missing client {field} in {args.profile}')
    if profile['output'] >= profile['context']:
        raise ValueError('Client output must be smaller than context')
    if args.vision is not None:
        profile['vision'] = args.vision
    for field in ('vision', 'tools', 'reasoning'):
        if type(profile.get(field)) is not bool:
            raise ValueError(f'Invalid/missing client {field} in {args.profile}')
    provider = 'llm-sandbox-' + args.recipe.replace('.', '-')
    url = (args.url or args.base_url).rstrip('/')
    origin(url)
    key_file = args.key_file or (profile.get('key_file') if not args.key_env else None)
    key_file = expand_path(key_file) if key_file else None
    if args.key_env and not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', args.key_env):
        raise ValueError('Invalid key environment variable name')
    if (key_file and args.url and origin(url) != origin(args.base_url)
            and not (args.key_file or args.key_env)):
        raise ValueError('URL origin changed; explicitly scope credentials with --key-file or --key-env')
    model = args.model or args.served_model
    if args.check:
        check_endpoint(url, model, key_file, args.key_env, profile['context'])
    config_home = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config'))
    opencode_dir = config_home / 'opencode'
    paths = {'opencode': opencode_dir / ('opencode.jsonc' if (opencode_dir / 'opencode.jsonc').exists() else 'opencode.json'),
             'hermes': Path(os.environ.get('HERMES_HOME', Path.home() / '.hermes')) / 'config.yaml',
             'pi': Path(os.environ.get('PI_CODING_AGENT_DIR', Path.home() / '.pi/agent')) / 'models.json'}
    target = args.config or paths.get(args.client)
    target = target.expanduser() if target else None
    v1 = args.opencode_v1
    existing = {}
    if args.client == 'opencode' and target.exists():
        _, existing = read_json_config(target)
        v1 = v1 or ('provider' in existing and 'providers' not in existing)
    patch = render(args.client, provider, model, url, profile, key_file, args.key_env, v1)
    if args.client == 'opencode' and isinstance(existing.get('enabled_providers'), list):
        if provider not in existing['enabled_providers']:
            patch['enabled_providers'] = existing['enabled_providers'] + [provider]
    if args.write:
        if args.client == 'info':
            raise ValueError('info only prints connection metadata; choose a client for --write')
        if args.client == 'hermes':
            write_hermes(target, provider, patch['providers'][provider])
        else:
            write_json(target, patch)
    else:
        print(json.dumps(patch, ensure_ascii=False, indent=2))
    if args.client == 'opencode':
        print(f'OpenCode: open /models and select {provider}/{model}', file=sys.stderr)
    elif args.client == 'hermes':
        print('Hermes: ' + shlex.join(['hermes', '--provider', 'custom:' + provider, '--model', model]), file=sys.stderr)
    elif args.client == 'pi':
        print('Pi: ' + shlex.join(['pi', '--provider', provider, '--model', model]), file=sys.stderr)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f'lab connect: {error}')
