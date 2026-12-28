"""Sync uses lab lifecycle commands; no builds, downloads or GPU work."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = 'qwen38-flash-next-125b-a6b-vllm-salient'
JANGHT = 'deepseek-v41-flash-1214-552b-a16b-janght-lab'


@pytest.fixture
def menu(tmp_path):
    scripts = tmp_path / 'scripts'
    scripts.mkdir()
    shutil.copy(ROOT / 'scripts/nvidia-sync.sh', scripts)
    helper = scripts / 'opencode-local.py'
    helper.write_text("import os, sys\nwith open(os.environ['TRACE'], 'a') as f: f.write('configure ' + ' '.join(sys.argv[1:]) + '\\n')\n")
    lab = tmp_path / 'lab'
    lab.write_text('''#!/usr/bin/env python3
import os, sys
from pathlib import Path
args = sys.argv[1:]
trace = Path(os.environ['TRACE'])
with trace.open('a') as f: f.write(' '.join(args) + "\\n")
state = Path(os.environ['BUILD_STATE'])
name = os.environ['RECIPE_NAME']
if args[0] == 'list':
    if os.environ.get('UPSTREAM_LIST'):
        print('STATUS ENGINE RECIPE')
        print('stopped basalt-ada example-rtx4090')
        print('stopped vllm', name)
        print('stopped strata example-rtx3090')
        print('0 running; 3 stopped or not ready.')
    else:
        print('RECIPE SOURCE STATUS')
        print(name, 'community/salient', 'stopped')
elif args[0] == 'show':
    print('Served model: ' + name)
    print('Base URL: http://127.0.0.1:8006/v1')
    if os.environ.get('JANGHT_TEST'):
        print('Engine: janght-cuda')
    else:
        print('Docker URL: http://test:30000/v1')
elif args[0] == 'build':
    if os.environ.get('BUILD_FAIL'): sys.exit(7)
    state.touch()
elif args[0] == 'up':
    if not state.exists() or os.environ.get('UP_FAIL'):
        print('image is outdated; run ./lab build ' + name + ' first', file=sys.stderr)
        sys.exit(42)
    if os.environ.get('JANGHT_TEST'):
        assert not Path('/proc/self/fd/9').exists(), 'server inherited the Sync lock'
    Path(os.environ['RUNNING_STATE']).write_text('mock-pid')
elif args[0] == 'down':
    Path(os.environ['RUNNING_STATE']).unlink(missing_ok=True)
''')
    lab.chmod(0o755)
    docker = tmp_path / 'docker'
    docker.write_text('''#!/usr/bin/env python3
import os, sys, time
from pathlib import Path
args = sys.argv[1:]
if os.environ.get('JANGHT_TEST'):
    with open(os.environ['TRACE'], 'a') as f: f.write('docker ' + ' '.join(args) + "\\n")
    sys.exit(1)
if args[0] == 'port':
    assert args[-1] == '30000/tcp'
    print('127.0.0.1:8006')
elif args[:2] == ['container', 'inspect']: print('true' if Path(os.environ['RUNNING_STATE']).exists() else 'false')
elif args[0] == 'logs': time.sleep(30)
elif args[0] != 'info': raise AssertionError(args)
''')
    docker.chmod(0o755)
    trace = tmp_path / 'trace'
    env = dict(os.environ, PATH=f'{tmp_path}:{os.environ["PATH"]}',
               LAB_MODEL_MENU='1', TRACE=str(trace), BUILD_STATE=str(tmp_path / 'built'),
               RUNNING_STATE=str(tmp_path / 'running'),
               RECIPE_NAME=NAME, XDG_RUNTIME_DIR=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path))

    def run(keys, *, shortcut=False, build_fail=False, up_fail=False, running=False, upstream=False, janght_port=None):
        if janght_port:
            state = tmp_path / '.cache/llm-sandbox' / JANGHT
            state.mkdir(parents=True)
            (state / '.last_port').write_text(janght_port)
            (state / 'janght-serve.log').write_text('native engine log\n')
            guard = tmp_path / '.local/share/dgx-eval-1214/janght-cuda/engines/ds41j/scripts/spark_pid.py'
            guard.parent.mkdir(parents=True)
            guard.write_text("import sys, pathlib\nassert sys.argv[1] == 'status'\nsys.exit(not pathlib.Path(sys.argv[2]).is_file())\n")
            env.update(JANGHT_TEST='1', RECIPE_NAME=JANGHT, HOME=str(tmp_path),
                       RUNNING_STATE=str(state / 'janght-serve.pid'))
        if upstream: env['UPSTREAM_LIST'] = '1'
        if build_fail: env['BUILD_FAIL'] = '1'
        if up_fail: env['UP_FAIL'] = '1'
        if running: Path(env['RUNNING_STATE']).write_text('mock-pid')
        args = [env['RECIPE_NAME']] if shortcut else []
        # Keep the real 15s timer. Even the full lifecycle must beat one progress tick.
        result = subprocess.run(['bash', str(scripts / 'nvidia-sync.sh'), *args],
                                env=env, input=keys, capture_output=True,
                                text=True, timeout=10)
        calls = trace.read_text().splitlines()
        assert result.returncode == 0, result.stderr
        return result, calls
    return run


def test_spark_menu_excludes_rtx_and_preserves_numbering(menu):
    result, calls = menu('1\nq\n', upstream=True)
    assert f'Selected: {NAME}' in result.stdout
    assert 'rtx' not in result.stdout and 'stopped or not ready' not in result.stdout
    assert calls == ['list', 'show ' + NAME]


@pytest.mark.parametrize('preference', [NAME, 'example-rtx4090', 'removed-recipe'])
def test_enter_only_selects_a_listed_spark_default(menu, tmp_path, preference):
    config = tmp_path / 'llm-sandbox'
    config.mkdir()
    (config / 'default-recipe').write_text(preference + '\n')
    result, calls = menu('\nq\n0\n', upstream=True)
    if preference == NAME:
        assert f'Enter) Default: 1 ({NAME})' in result.stdout
        assert calls == ['list', 'show ' + NAME]
    else:
        assert 'Enter) Default' not in result.stdout
        assert calls == ['list']


def test_start_builds_before_up_and_configures_opencode(menu):
    result, calls = menu('1\n1\n\nq\n')
    lifecycle = [c.split()[0] for c in calls if c.split()[0] in ('up', 'build', 'down')]
    assert lifecycle == ['build', 'up']
    assert 'build in progress:' in result.stdout and 'up in progress:' in result.stdout
    assert 'READY:' in result.stdout
    assert f'configure --configure-only --model {NAME}' in calls
    assert 'Open WebUI Docker API: http://test:30000/v1' in result.stdout
    assert not any(c.startswith(('down ', 'connect ')) for c in calls)


def test_up_failure_returns_to_menu_without_configuring(menu):
    result, calls = menu('1\n1\nq\n', up_fail=True)
    assert 'image is outdated' in result.stderr
    assert 'up failed (exit 42)' in result.stdout and 'returning to menu' in result.stdout
    assert 'READY:' not in result.stdout
    assert not any(c.startswith('configure ') for c in calls)


def test_janght_start_status_and_stop_without_docker(menu):
    result, calls = menu('1\n1\n\n2\n\n3\nq\n', janght_port='8006')
    assert [c for c in calls if c.startswith(('build ', 'up ', 'down '))] == [
        f'build {JANGHT}', f'up {JANGHT}', f'down {JANGHT}']
    assert f'status {JANGHT}' in calls
    assert f'configure --configure-only --model {JANGHT}' in calls
    assert 'native engine log' in result.stdout and 'READY:' in result.stdout
    assert 'Open WebUI Docker API' not in result.stdout
    assert not any(c.startswith('docker ') for c in calls)


def test_janght_different_port_does_not_restart_or_configure(menu):
    result, calls = menu('1\nq\n', shortcut=True, running=True, janght_port='8021')
    assert 'different port' in result.stdout
    assert not any(c.startswith(('docker ', 'build ', 'up ', 'down ', 'configure ')) for c in calls)


def test_running_model_is_not_rebuilt_or_restarted(menu):
    result, calls = menu('1\n1\n\nq\n', running=True)
    assert 'Already running' in result.stdout
    assert f'configure --configure-only --model {NAME}' in calls
    assert not any(c.startswith(('build ', 'up ', 'down ')) for c in calls)


def test_build_failure_does_not_start_model(menu):
    result, calls = menu('1\n1\nq\n', build_fail=True)
    assert 'build failed (exit 7)' in result.stdout
    assert not any(c.startswith(('up ', 'configure ')) for c in calls)


@pytest.mark.parametrize('action,command', [('2', 'status'), ('3', 'down')])
def test_explicit_actions_dispatch_to_lab(menu, action, command):
    _, calls = menu(f'{action}\n\nq\n', shortcut=True)
    assert f'{command} {NAME}' in calls
    assert not any(c.startswith(('build ', 'up ')) for c in calls)


def test_invalid_selection_and_exit_do_not_mutate(menu):
    result, calls = menu('bad\n999\n0\n')
    assert 'Enter one of the listed numbers' in result.stdout
    assert calls == ['list']


def test_back_refreshes_lab_list(menu):
    _, calls = menu('1\n0\n0\n')
    assert calls == ['list', f'show {NAME}', 'list']


@pytest.mark.parametrize('name', [
    JANGHT,
    'qwen38-27b-vllm-drowzeys', 'gpt-oss-20b-llamacpp-lab-mxfp4',
    'qwen38-27b-llamacpp-lab-q4km', 'qwen36-35b-a3b-vllm-nnntrance',
])
def test_recipe_host_port_override(name):
    result = subprocess.run([str(ROOT / 'lab'), 'show', name],
                            env=dict(os.environ, LAB_PORT='8006'),
                            capture_output=True, text=True, check=True)
    assert 'Base URL:     http://127.0.0.1:8006/v1' in result.stdout
