"""Lightweight RTX recipe contract checks: no downloads, daemon or GPU workload."""
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ['qwen4-35b-a3b-basalt-ampere-nvfp4-rtx3090', 'qwen4-35b-a3b-basalt-ada-nvfp4-rtx4090']

@pytest.mark.parametrize('name', RECIPES)
def test_rtx_prepare_compose_and_explicit_lifecycle(tmp_path, name):
    recipe = ROOT / 'recipes' / name
    cache = tmp_path / 'cache with spaces'
    tools = tmp_path / 'bin'; tools.mkdir()
    # The simulated RTX machine is amd64 even on a DGX Spark test host.
    (tools / 'uname').write_text('#!/bin/sh\necho x86_64\n')
    (tools / 'uname').chmod(0o755)
    calls = tmp_path / 'docker.jsonl'
    docker = tools / 'docker'
    docker.write_text('''#!/usr/bin/env python3
import json,os,sys
if sys.argv[1:] == ['context', 'show']:
 print('default')
 sys.exit(0)
with open(os.environ['CALLS'],'a') as out:
 out.write(json.dumps({'args':sys.argv[1:],'models':os.environ.get('BASALT_MODEL_DIR'),'key':os.environ.get('BASALT_KEY_FILE')})+'\\n')
''')
    docker.chmod(0o755)
    sudo = tools / 'sudo'
    sudo.write_text("""#!/bin/bash
[[ $1 == --preserve-env=* && $2 == docker ]] || exit 1
echo sudo >> "$CALLS.sudo"
shift
exec "$@"
""")
    sudo.chmod(0o755)
    smi = tools / 'nvidia-smi'
    smi.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$TEST_CAP"\n'); smi.chmod(0o755)
    env = os.environ.copy(); env.update(PATH=str(tools)+os.pathsep+env['PATH'], CALLS=str(calls), BASALT_DATA_DIR=str(cache),
        BASALT_GPU='2', TEST_CAP='8.6' if name.endswith('3090') else '8.9')
    env.pop('TOOL_EVAL_API_KEY', None); env.pop('BASALT_DOCKER_SUDO', None)
    env.pop('DOCKER_CONTEXT', None); env.pop('DOCKER_HOST', None)
    def lab(action):
        return subprocess.run([str(ROOT/'lab'),action,name],env=env,text=True,capture_output=True)
    shown=lab('show'); assert shown.returncode==0, shown.stderr
    assert name in shown.stdout and not calls.exists()
    subprocess.run(['python3',str(recipe/'prepare.py'),'--clients-only'],env=env,check=True,capture_output=True,text=True)
    key=(cache/'api-key').read_bytes(); assert key and (cache/'api-key').stat().st_mode & 0o777 == 0o600
    model_filename = json.loads((recipe/'model.json').read_text())['filename']
    assert not (cache/'models'/model_filename).exists()
    subprocess.run(['python3',str(recipe/'prepare.py'),'--clients-only'],env=env,check=True,capture_output=True,text=True)
    assert (cache/'api-key').read_bytes()==key
    client=json.loads((cache/'clients'/name/'opencode.json').read_text())
    assert client['providers']['basalt']['models']['qwen4']['modelID']==name
    compose_env=env.copy();compose_env.update(BASALT_MODEL_DIR=str(cache/'models'),BASALT_KEY_FILE=str(cache/'api-key'),LOCAL_UID=str(os.getuid()),LOCAL_GID=str(os.getgid()))
    # Use the real Compose CLI's offline parser, not the lifecycle stub.
    compose_env['PATH']=os.environ['PATH']
    parsed=subprocess.run(['docker','compose','--project-directory',str(recipe),'config','--format','json'],env=compose_env,check=True,capture_output=True,text=True)
    config=json.loads(parsed.stdout); services=config['services']
    assert services['basalt']['platform']=='linux/amd64'
    assert services['basalt']['deploy']['resources']['reservations']['devices'][0]['device_ids']==['2']
    assert all(p['host_ip']=='127.0.0.1' for s in services.values() for p in s['ports'])
    assert 'clients' not in services['basalt']['networks']
    assert 'clients' in services['api']['networks']
    # build does not prepare or launch. up does not build/download. down retains volumes.
    built=lab('build'); assert built.returncode==0,built.stderr
    recorded=[json.loads(line) for line in calls.read_text().splitlines()]
    assert len(recorded)==1 and recorded[0]['args'][-2:]==['build','basalt']
    assert recorded[0]['models']==str(cache/'models')
    (cache/'models').mkdir();(cache/'models'/model_filename).write_text('prepared-model-stub')
    calls.unlink(); started=lab('up'); assert started.returncode==0,started.stderr
    recorded=[json.loads(line)['args'] for line in calls.read_text().splitlines()]
    assert any(a[-3:]==['up','-d','--no-build'] for a in recorded)
    assert any('/bin/chown' in a and a[-1]=='/data' for a in recorded)
    assert not any('build' in a for a in recorded)
    calls.unlink(); stopped=lab('down'); assert stopped.returncode==0,stopped.stderr
    recorded=[json.loads(line)['args'] for line in calls.read_text().splitlines()]
    assert len(recorded)==1 and recorded[0][-3:]==['down','--timeout','20'] and '--volumes' not in recorded[0]
    calls.unlink();env['TEST_CAP']='9.0';wrong_gpu=lab('up')
    assert wrong_gpu.returncode!=0 and 'Expected compute capability' in wrong_gpu.stderr
    assert not calls.exists()

    if name.endswith('3090'):
        sudo_calls = tmp_path / 'docker.jsonl.sudo'
        sock = Path('/var/run/docker.sock')
        assert sudo_calls.exists() == (sock.is_socket() and not os.access(sock, os.W_OK))
        for override, expected in [({'BASALT_DOCKER_SUDO':'1'}, True),
                                   ({'BASALT_DOCKER_SUDO':'0'}, False),
                                   ({'DOCKER_CONTEXT':'remote'}, False),
                                   ({'DOCKER_HOST':'unix:///tmp/custom.sock'}, False)]:
            sudo_calls.unlink(missing_ok=True)
            result = subprocess.run([str(ROOT/'lab'),'build',name],env=env | override,capture_output=True)
            assert result.returncode == 0, result.stderr
            assert sudo_calls.exists() == expected

        env['TEST_CAP'] = '8.6'
        for action, flag in [('up', '--logs'), ('up', '--follow'), ('logs', ''), ('logs', '--follow')]:
            calls.unlink(missing_ok=True)
            args = [str(ROOT/'lab'), action, name]
            result = subprocess.run(args + ([flag] if flag else []), env=env, capture_output=True)
            assert result.returncode == 0, result.stderr
            commands = [json.loads(line)['args'] for line in calls.read_text().splitlines()]
            assert commands[-2][-2:] == ['ps', '--all']
            expected = ['logs', '--tail', '100'] + (['--follow'] if flag == '--follow' else [])
            assert commands[-1][-len(expected):] == expected
            if action == 'logs':
                assert len(commands) == 2
            else:
                assert commands[-3][-3:] == ['up', '-d', '--no-build']


def test_3090_guide_checks_files_without_exposing_key(tmp_path):
    env = dict(os.environ, BASALT_DATA_DIR=str(tmp_path), PATH='/usr/bin:/bin')
    def guide():
        return subprocess.run([str(ROOT/'lab'), 'guide'], env=env, text=True,
                              capture_output=True, check=True).stdout

    initial = guide()
    assert '1번' in initial and 'prepare.py' in initial
    assert not list(tmp_path.iterdir())
    (tmp_path/'api-key').write_text('private-test-value')
    (tmp_path/'models').mkdir()
    model = json.loads((ROOT/'recipes'/RECIPES[0]/'model.json').read_text())
    (tmp_path/'models'/model['filename']).write_text('model')
    ready = guide()
    assert '2번부터' in ready and 'private-test-value' not in ready
    assert 'NAME=' + RECIPES[0] in ready
    assert './lab up "$NAME" --follow' in ready and './lab down "$NAME"' in ready
