"""No model downloads or GPU workloads: exercise the real lab/recipe boundary with Docker stubs."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAMES = ['muse-glimmer-1.5-30b-glimmer-turbo-int4-dflash2-rtx3090',
         'muse-glimmer-1.5-30b-glimmer-turbo-int4-dflash2-rtx4090']


@pytest.mark.parametrize('name', NAMES)
def test_glimmer_lifecycle_single_gpu_and_client_config(tmp_path, name):
    recipe = ROOT / 'recipes' / name
    cache = tmp_path / 'shared cache'; tools = tmp_path / 'bin'; tools.mkdir()
    log = tmp_path / 'docker.jsonl'
    (tools / 'docker').write_text('''#!/usr/bin/env python3
import json,os,sys
args=sys.argv[1:]
with open(os.environ['CALLS'],'a') as f: f.write(json.dumps(args)+'\\n')
if args==['context','show']: print('default')
elif args[:2]==['container','inspect']: sys.exit(0 if os.environ.get('EXISTS')=='1' else 1)
elif args[:2]==['inspect','--format']:
 if 'Labels' in args[2]: print(os.environ.get('OWNER',args[-1]))
 elif 'Running' in args[2]: print(os.environ.get('RUNNING','false'))
''')
    (tools / 'docker').chmod(0o755)
    (tools / 'nvidia-smi').write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$TEST_CAP"\n')
    (tools / 'nvidia-smi').chmod(0o755)
    (tools / 'sudo').write_text('''#!/usr/bin/env bash
[[ $1 == --preserve-env=DOCKER_HOST,DOCKER_CONTEXT && $2 == docker ]] || exit 1
printf 'sudo\\n' >> "$CALLS.sudo"
shift
exec "$@"
'''); (tools / 'sudo').chmod(0o755)
    env = dict(os.environ, PATH=str(tools)+os.pathsep+os.environ['PATH'], GLIMMER_DATA_DIR=str(cache),
               GLIMMER_GPU='2', GLIMMER_DOCKER_SUDO='0', CALLS=str(log),
               TEST_CAP='8.6' if name.endswith('3090') else '8.9', EXISTS='0')
    for key in ('TOOL_EVAL_API_KEY','DOCKER_CONTEXT','DOCKER_HOST','OWNER','RUNNING'):
        env.pop(key, None)
    def lab(action, *extra):
        return subprocess.run([str(ROOT/'lab'),action,name,*extra],env=env,capture_output=True,text=True)
    def commands():
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    shown=lab('show'); assert shown.returncode==0,shown.stderr
    assert name in shown.stdout and not log.exists() and not cache.exists()
    prepared=subprocess.run(['python3',str(recipe/'prepare.py'),'--clients-only','--tailscale-dns','demo.tail0000.ts.net'],
                            env=env,capture_output=True,text=True,check=True)
    key=(cache/'api-key').read_bytes(); assert key and key.decode().strip() not in prepared.stdout
    assert (cache/'api-key').stat().st_mode & 0o777 == 0o600
    subprocess.run(['python3',str(recipe/'prepare.py'),'--clients-only'],env=env,capture_output=True,check=True)
    assert (cache/'api-key').read_bytes()==key
    client=json.loads((cache/'clients'/name/'opencode.json').read_text())
    model=client['providers']['glimmer']['models']['muse']
    assert model['modelID']==name and model['limit']['context']==65536
    assert {v['id'] for v in model['variants']}=={'low','medium','high','xhigh'}
    assert model['body']['top_k']==64
    remote=json.loads((cache/'clients'/name/'opencode-remote.json').read_text())
    assert remote['providers']['glimmer']['settings']['apiKey']=='{env:LOCAL_GLIMMER_API_KEY}'
    built=lab('build'); assert built.returncode==0,built.stderr
    assert any(c[0]=='build' and 'linux/amd64' in c for c in commands())
    assert not any(c[0]=='run' for c in commands())
    (cache/'models').mkdir()
    lock=json.loads((recipe/'model.json').read_text())
    for f in lock['files']: (cache/'models'/f['filename']).write_text('model-stub')
    log.unlink(); started=lab('up','--follow'); assert started.returncode==0,started.stderr
    run=next(c for c in commands() if c[0]=='run')
    assert run[run.index('--gpus')+1]=='device=2'
    assert run[run.index('--user')+1]==f'{os.getuid()}:{os.getgid()}'
    assert '--pull' in run and run[run.index('--pull')+1]=='never'
    assert 'SPEC_TREE_N=32' in run and 'GLIMMER_ATTN_W8=0' in run and 'GGML_CUDA_U4_BITS=12' in run
    assert run[run.index('--cache-type-k')+1]=='q8_0' and run[run.index('--parallel')+1]=='1'
    assert run[run.index('--spec-type')+1]=='draft-dflash'
    assert '127.0.0.1:' in run[run.index('-p')+1]
    assert any(str(cache/'api-key') in a and 'readonly' in a for a in run)
    assert commands()[-1]==['logs','--tail','100','--follow',name]
    # Repeating up must preserve a running owned container; rebooted stopped containers can be recreated.
    env.update(EXISTS='1',RUNNING='true');log.unlink()
    again=lab('up'); assert again.returncode==0,again.stderr
    assert not any(c[0] in ('run','rm','stop') for c in commands())
    env['RUNNING']='false';log.unlink()
    again=lab('up');assert again.returncode==0,again.stderr
    assert ['rm',name] in commands() and any(c[0]=='run' for c in commands())
    env['OWNER']='unrelated';log.unlink()
    rejected=lab('down'); assert rejected.returncode!=0 and 'another workload' in rejected.stderr
    assert not any(c[0] in ('stop','rm') for c in commands())
    env.pop('OWNER');log.unlink();stopped=lab('down'); assert stopped.returncode==0,stopped.stderr
    assert ['stop','--time','20',name] in commands() and ['rm',name] in commands()
    assert not any('prune' in c for c in commands())
    env.update(EXISTS='0',TEST_CAP='9.0');log.unlink()
    rejected=lab('up'); assert rejected.returncode!=0 and 'compute capability' in rejected.stderr
    assert not any(c[0] in ('run','rm','stop') for c in commands())
    env['GLIMMER_DOCKER_SUDO']='1';log.unlink()
    assert lab('build').returncode==0
    assert Path(str(log)+'.sudo').is_file()


def test_glimmer_model_reuse_and_completed_partial_verification(tmp_path):
    recipe=ROOT/'recipes'/NAMES[0]
    local=tmp_path/'recipe';local.mkdir()
    for name in ('prepare.py','model.json','client.json','serve.args'):
        shutil.copy2(recipe/name,local/name)
    original=tmp_path/'original';original.mkdir()
    manifest=json.loads((local/'model.json').read_text())
    for i,file in enumerate(manifest['files']):
        data=('verified-model-'+str(i)).encode();(original/file['filename']).write_bytes(data)
        file.update(size=len(data),sha256=hashlib.sha256(data).hexdigest())
    (local/'model.json').write_text(json.dumps(manifest))
    cache=tmp_path/'cache';env=dict(os.environ,GLIMMER_DATA_DIR=str(cache));env.pop('TOOL_EVAL_API_KEY',None)
    subprocess.run(['python3',str(local/'prepare.py'),'--model-dir',str(original)],env=env,capture_output=True,check=True)
    for file in manifest['files']:
        assert (cache/'models'/file['filename']).stat().st_ino==(original/file['filename']).stat().st_ino
    functions=runpy.run_path(str(local/'prepare.py'))
    partial=tmp_path/'resumed.part';partial.write_bytes(b'finished')
    expected={'size':8,'sha256':hashlib.sha256(b'finished').hexdigest()}
    functions['fetch']('https://unused.invalid',tmp_path/'resumed',expected)
    assert (tmp_path/'resumed').read_bytes()==b'finished'
    bad=tmp_path/'bad';bad.write_bytes(b'wrong')
    with pytest.raises(ValueError,match='Unexpected size'):
        functions['verify'](bad,expected)
