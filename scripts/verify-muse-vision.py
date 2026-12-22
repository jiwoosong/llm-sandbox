#!/usr/bin/env python3
"""Build and test both Muse variants on one RTX GPU; leave Muse stopped after testing."""
import argparse
import base64
import json
import os
import shutil
from pathlib import Path
import struct
import subprocess
import threading
import time
import urllib.request
import urllib.error
import zlib

ROOT = Path(__file__).resolve().parents[1]
MASK_FREE_SHA256 = '77a196d353d9cec69b3dc214eacd040d7d56b65f83437f13d86e4478efd92ec6'


def image_fixture():
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
    rows = []
    for y in range(1024):
        a, b = colors[(y // 512) * 2:(y // 512) * 2 + 2]
        rows.append(b'\0' + bytes(a) * 512 + bytes(b) * 512)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1024, 1024, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b''.join(rows))) + chunk(b'IEND', b''))


def run(argv, env, capture=False):
    return subprocess.run(argv, env=env, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def api(url, key, body=None, timeout=300):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={
        'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with http.open(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read(4096).decode(errors='replace')
        raise RuntimeError(f'HTTP {error.code} at {url}: {detail}') from error


def sample_memory(gpu, pids, env):
    total = int(run(['nvidia-smi', '-i', gpu, '--query-gpu=memory.used',
                     '--format=csv,noheader,nounits'], env, True).strip())
    rows = run(['nvidia-smi', '-i', gpu, '--query-compute-apps=pid,used_gpu_memory',
                '--format=csv,noheader,nounits'], env, True)
    used = 0
    for row in rows.splitlines():
        pid, memory = [part.strip() for part in row.split(',', 1)]
        if pid.isdigit() and int(pid) in pids and memory.isdigit():
            used += int(memory)
    return total, used


def save_diagnostics(docker, name, env, path):
    parts = []
    for args in (['inspect', '--format', '{{json .State}}', name],
                 ['logs', '--timestamps', '--tail', '300', name]):
        completed = subprocess.run(docker + args, env=env, text=True, check=False,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        parts.append(' '.join(args) + '\n' + completed.stdout)
    path.write_text('\n'.join(parts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpu', default='0', help='One host GPU index or UUID')
    parser.add_argument('--sudo', action='store_true', help='Use sudo for Docker only')
    parser.add_argument('--skip-build', action='store_true', help='Use images already built from this recipe revision')
    parser.add_argument('--budget-gib', type=float, default=20, help='Model-process sampled peak budget, GiB (default 20)')
    parser.add_argument('--prompt-tokens', type=int, default=20000, help='Approximate synthetic prefill size; not full-window quality testing')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/muse-vision-gpu.json')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Run as your normal user; use --sudo for Docker only')
    if args.prompt_tokens < 1 or args.prompt_tokens > 500000 or args.budget_gib <= 0:
        parser.error('Use 1..500000 prompt tokens and a positive budget')
    env = dict(os.environ, GLIMMER_GPU=args.gpu, GLIMMER_DOCKER_SUDO='1' if args.sudo else '0')
    docker = ['sudo', '--preserve-env=DOCKER_HOST,DOCKER_CONTEXT', 'docker'] if args.sudo else ['docker']
    run(docker + ['info'], env, True)
    capability = run(['nvidia-smi', '-i', args.gpu, '--query-gpu=compute_cap',
                      '--format=csv,noheader'], env, True).strip()
    suffix = {'8.6': 'rtx3090', '8.9': 'rtx4090'}.get(capability)
    if suffix is None:
        parser.error('This test supports one sm_86 or sm_89 GPU')
    names = [f'muse-glimmer-1.5-30b-{kind}glimmer-turbo-int4-dflash2-{suffix}'
             for kind in ('', 'abliterated-')]
    cache = Path(env.get('GLIMMER_DATA_DIR', str(Path.home() / '.cache/llm-sandbox/glimmer')))
    key = (cache / 'api-key').read_text().strip()
    for name in names:
        lock = json.loads((ROOT / 'recipes' / name / 'model.json').read_text())
        for item in lock['files']:
            path = cache / 'models' / item['filename']
            if not path.is_file() or path.stat().st_size != item['size']:
                raise RuntimeError(f'Prepare first: python3 recipes/{name}/prepare.py')
        if not args.skip_build:
            run([str(ROOT / 'lab'), 'build', name], env)
        stamp = run(docker + ['image', 'inspect', '--format',
                    '{{index .Config.Labels "io.llm-sandbox.glimmer.mask-free-sha256"}}', 'lab/' + name], env, True).strip()
        if stamp != MASK_FREE_SHA256:
            raise RuntimeError('Image lacks the required mask-free patch; rerun without --skip-build')
    report = {'run_id': time.time_ns(), 'gpu': args.gpu, 'capability': capability, 'context': 524288,
              'budget_gib': args.budget_gib, 'sampling_seconds': 0.2,
              'scope': 'configured 512K window, synthetic prefill and one 1024px image; not full-window quality',
              'runs': []}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        archive = args.output.with_name(args.output.stem + '-' + str(time.time_ns()) + '.json')
        shutil.copy2(args.output, archive)
        print('Previous report preserved:', archive, flush=True)
    try:
        for name in names:
            run([str(ROOT / 'lab'), 'down', name], env)
        for name in names:
            row = {'recipe': name, 'stage': 'startup', 'model_peak_mib': 0, 'gpu_total_peak_mib': 0}
            report['runs'].append(row)
            words = [line.strip() for line in (ROOT/'recipes'/name/'serve.args').read_text().splitlines()
                     if line.strip() and not line.lstrip().startswith('#')]
            settings = ('--ctx-size', '--cache-type-k', '--cache-type-v', '--cache-type-k-draft',
                        '--cache-type-v-draft', '--batch-size', '--ubatch-size', '--mtmd-batch-max-tokens', '--spec-type')
            row['settings'] = {flag.removeprefix('--'): words[words.index(flag)+1] for flag in settings if flag in words}
            pids = set()
            stop = threading.Event()
            errors = []
            def monitor():
                while not stop.is_set():
                    try:
                        total, used = sample_memory(args.gpu, pids, env)
                        row['gpu_total_peak_mib'] = max(row['gpu_total_peak_mib'], total)
                        row['model_peak_mib'] = max(row['model_peak_mib'], used)
                    except Exception as error:
                        errors.append(str(error))
                    stop.wait(0.2)
            thread = threading.Thread(target=monitor, daemon=True)
            thread.start()
            try:
                row['gpu_baseline_mib'] = sample_memory(args.gpu, set(), env)[0]
                run([str(ROOT / 'lab'), 'up', name], env)
                listing = run(docker + ['top', name, '-eo', 'pid'], env, True)
                pids.update(int(line.strip()) for line in listing.splitlines() if line.strip().isdigit())
                base = json.loads((ROOT / 'recipes' / name / 'client.json').read_text())['base_url'].removesuffix('/v1')
                deadline = time.monotonic() + 600
                while True:
                    try:
                        api(base + '/v1/models', key, timeout=3)
                        break
                    except Exception as error:
                        row['last_readiness_error'] = str(error)
                        alive = run(docker + ['inspect', '--format', '{{.State.Running}}', name], env, True).strip()
                        if alive != 'true' or time.monotonic() > deadline:
                            raise RuntimeError('Server did not become ready; inspect the saved diagnostic_log')
                        time.sleep(1)
                props = api(base + '/props', key)
                row['context'] = props['default_generation_settings']['n_ctx']
                row['vision'] = props['modalities']['vision']
                assert row['context'] == 524288 and row['vision'], 'Wrong window or missing vision'
                common = {'model': name, 'reasoning_effort': 'low', 'stream': False}
                row['stage'] = 'prefill'
                response = api(base + '/v1/chat/completions', key, dict(common, max_tokens=1, messages=[{
                    'role': 'user', 'content': 'hello ' * args.prompt_tokens + '\nReply OK.'}]))
                row['prefill_usage'] = response.get('usage', {})
                row['stage'] = 'image'
                start = time.monotonic()
                response = api(base + '/v1/chat/completions', key, dict(common, max_tokens=512, messages=[{
                    'role': 'user', 'content': [
                        {'type': 'text', 'text': 'Name the four quadrant colors in order: top-left, top-right, bottom-left, bottom-right. Reply in English.'},
                        {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + base64.b64encode(image_fixture()).decode()}}]}]))
                row['image_seconds'] = time.monotonic() - start
                row['image_response'] = response['choices'][0]['message'].get('content', '')
                row['colors_present'] = all(color in row['image_response'].lower() for color in ('red', 'green', 'blue', 'yellow'))
                time.sleep(1)
                row['stage'] = 'complete'
            except Exception as error:
                row['error'] = str(error)
            finally:
                stop.set(); thread.join(timeout=15)
                row['sampling_errors'] = errors[:3]
                row['model_peak_gib'] = row['model_peak_mib'] / 1024
                row['model_peak_decimal_gb'] = row['model_peak_mib'] * 1024**2 / 1e9
                row['under_20_decimal_gb'] = 0 < row['model_peak_decimal_gb'] <= 20
                row['budget_pass'] = (not row.get('error') and not errors and row.get('colors_present', False)
                                      and 0 < row['model_peak_mib'] <= args.budget_gib * 1024)
                log = args.output.with_name(args.output.stem + '-' + str(report['run_id']) + '.' + name + '.log')
                try:
                    save_diagnostics(docker, name, env, log)
                    row['diagnostic_log'] = str(log)
                except Exception as error:
                    row['diagnostic_error'] = str(error)
                run([str(ROOT / 'lab'), 'down', name], env)
                args.output.write_text(json.dumps(report, indent=2) + '\n')
                print(json.dumps(row), flush=True)
    finally:
        for name in names:
            run([str(ROOT / 'lab'), 'down', name], env)
        args.output.write_text(json.dumps(report, indent=2) + '\n')
    print('Saved:', args.output)
    if len(report['runs']) != 2 or not all(row.get('budget_pass') for row in report['runs']):
        raise SystemExit('GPU validation did not meet the configured budget/vision checks; inspect the report before merging')


if __name__ == '__main__':
    main()
