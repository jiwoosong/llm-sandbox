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
ABLITERATED = [name.replace('-30b-', '-30b-abliterated-') for name in NAMES]


TURBO = 'muse-glimmer-1.5-30b-abliterated-turbo-256k-rtx3090'
STRATA = 'muse-glimmer-1.5-30b-chips-strata-rtx3090'


@pytest.mark.parametrize('name', NAMES + ABLITERATED + [TURBO, STRATA])
def test_glimmer_lifecycle_single_gpu_and_client_config(tmp_path, name):
    recipe = ROOT / 'recipes' / name
    cache = tmp_path / 'shared cache'; tools = tmp_path / 'bin'; tools.mkdir()
    # The simulated RTX machine is amd64 even on a DGX Spark test host.
    (tools / 'uname').write_text('#!/bin/sh\necho x86_64\n')
    (tools / 'uname').chmod(0o755)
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
    if name == STRATA:
        assert 'glimmer-chips-ud-q4_k_xl' in shown.stdout
        assert lab('up').returncode != 0
        assert not any(c[0] == 'run' for c in commands())
        prepare = ['python3', str(recipe/'prepare.py')]
        subprocess.run(prepare, env=env, capture_output=True, check=True)
        key = (cache/'api-key').read_text().strip()
        assert key and (cache/'api-key').stat().st_mode & 0o777 == 0o600
        subprocess.run(prepare, env=env, capture_output=True, check=True)
        assert (cache/'api-key').read_text().strip() == key
        assert lab('build').returncode == 0
        image = next(c[-1] for c in commands() if c[0] == 'pull')
        assert '0.2.44-cuda13@sha256:' in image
        assert lab('up', '--follow').returncode == 0
        run = next(c for c in commands() if c[0] == 'run')
        assert run[-1] == image and '127.0.0.1:18103:8080' in run
        assert 'device=2' in run and key not in log.read_text()
        assert 'API_KEY_FILE=/secrets/glimmer-api-key' in run
        settings = Path(run[run.index('--env-file') + 1]).read_text().splitlines()
        assert {'MODEL=CHiPS-UD-Q4_K_XL', 'FAMILY=glimmer', 'CONTEXT=262144', 'KV=q8_0'} <= set(settings)
        env.update(EXISTS='1', OWNER='unrelated')
        assert lab('down').returncode != 0
        assert not any(c[0] in ('stop','rm') for c in commands())
        env.pop('OWNER')
        assert lab('down').returncode == 0 and ['rm',name] in commands()
        return
    context, kv, batch = (262144, 'q8_0', '512') if name == TURBO else (524288, 'q4_0', '256')
    prepared=subprocess.run(['python3',str(recipe/'prepare.py'),'--clients-only','--tailscale-dns','demo.tail0000.ts.net'],
                            env=env,capture_output=True,text=True,check=True)
    key=(cache/'api-key').read_bytes(); assert key and key.decode().strip() not in prepared.stdout
    assert (cache/'api-key').stat().st_mode & 0o777 == 0o600
    subprocess.run(['python3',str(recipe/'prepare.py'),'--clients-only'],env=env,capture_output=True,check=True)
    assert (cache/'api-key').read_bytes()==key
    client=json.loads((cache/'clients'/name/'opencode.json').read_text())
    model=client['providers']['glimmer']['models']['muse']
    assert model['modelID']==name and model['limit']['context']==context
    assert {v['id'] for v in model['variants']}=={'low','medium','high','xhigh'}
    assert model['body']['top_k']==64
    assert model['capabilities']['input']==['text','image'] and model['capabilities']['output']==['text']
    assert ('Abliterated' in model['name']) == (name in ABLITERATED + [TURBO])
    remote=json.loads((cache/'clients'/name/'opencode-remote.json').read_text())
    assert remote['providers']['glimmer']['settings']['apiKey']=='{env:LOCAL_GLIMMER_API_KEY}'
    assert remote['providers']['glimmer']['models']['muse']['capabilities']['input']==['text','image']
    built=lab('build'); assert built.returncode==0,built.stderr
    assert any(c[0]=='build' and 'linux/amd64' in c for c in commands())
    assert not any(c[0]=='run' for c in commands())
    (cache/'models').mkdir()
    lock=json.loads((recipe/'model.json').read_text())
    for f in lock['files']: (cache/'models'/f['filename']).write_text('model-stub')
    projector=cache/'models/mmproj-Muse-Glimmer-1.5-30B-INT4.gguf'
    projector.unlink();log.unlink()
    missing=lab('up');assert missing.returncode!=0 and 'Prepare first' in missing.stderr
    assert not any(c[0]=='run' for c in commands())
    projector.write_text('model-stub')
    if name in ABLITERATED + [TURBO]:
        adapter=cache/'models/abliteration-lora.gguf'
        adapter.unlink();log.unlink()
        missing=lab('up');assert missing.returncode!=0 and 'Prepare first' in missing.stderr
        assert not any(c[0]=='run' for c in commands())
        adapter.write_text('model-stub')
    log.unlink(); started=lab('up','--follow'); assert started.returncode==0,started.stderr
    run=next(c for c in commands() if c[0]=='run')
    assert run[run.index('--gpus')+1]=='device=2'
    assert run[run.index('--user')+1]==f'{os.getuid()}:{os.getgid()}'
    assert '--pull' in run and run[run.index('--pull')+1]=='never'
    assert 'SPEC_TREE_N=32' in run and 'GLIMMER_ATTN_W8=0' in run and 'GGML_CUDA_U4_BITS=12' in run
    assert run[run.index('--cache-type-k')+1]==kv and run[run.index('--cache-type-v')+1]==kv and run[run.index('--parallel')+1]=='1'
    assert run[run.index('--spec-type')+1]=='draft-dflash'
    assert run[run.index('--cache-type-k-draft')+1]=='q8_0' and run[run.index('--cache-type-v-draft')+1]=='q8_0'
    assert 'SPEC_TREE_GROW=0.01,0.5,0.8,0.1' in run
    assert run[run.index('--ctx-size')+1]==str(context) and run[run.index('--batch-size')+1]==batch
    assert run[run.index('--ubatch-size')+1]=='128' and 'GLIMMER_MASK_FREE=1' in run
    assert run[run.index('--mmproj')+1]=='/models/mmproj-Muse-Glimmer-1.5-30B-INT4.gguf'
    assert '--mmproj-offload' in run and '--no-mmproj-offload' not in run
    assert run.count('--sleep-idle-seconds')==1 and run[run.index('--sleep-idle-seconds')+1]=='300'
    if name in ABLITERATED + [TURBO]:
        assert run[run.index('--lora')+1]=='/models/abliteration-lora.gguf'
        assert '--lora-init-without-apply' not in run and run.count('--lora')==1
    else:
        assert '--lora' not in run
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


@pytest.mark.parametrize('name', NAMES + ABLITERATED)
def test_glimmer_reuses_old_target_draft_and_fetches_missing_sidecars(tmp_path, name):
    local=tmp_path/'recipe';local.mkdir()
    for filename in ('prepare.py','model.json','client.json','serve.args'):
        shutil.copy2(ROOT/'recipes'/name/filename, local/filename)
    original=tmp_path/'official';original.mkdir()
    lock=json.loads((local/'model.json').read_text())
    payloads={}
    for i,file in enumerate(lock['files']):
        data=('fixture-'+str(i)).encode()
        file.update(size=len(data),sha256=hashlib.sha256(data).hexdigest())
        payloads[file['filename']]=data.decode()
        if i<2:
            (original/file['filename']).write_bytes(data)
    (local/'model.json').write_text(json.dumps(lock))
    tools=tmp_path/'bin';tools.mkdir();calls=tmp_path/'curl.jsonl'
    curl=tools/'curl'
    curl.write_text("""#!/usr/bin/env python3
import json,os,pathlib,sys
args=sys.argv[1:]
with open(os.environ['CURL_CALLS'],'a') as f: f.write(json.dumps(args)+'\\n')
payloads=json.loads(os.environ['MODEL_PAYLOADS'])
pathlib.Path(args[args.index('--output')+1]).write_text(payloads[args[-1].rsplit('/',1)[-1]])
""")
    curl.chmod(0o755)
    cache=tmp_path/'shared cache'
    env=dict(os.environ,PATH=str(tools)+os.pathsep+os.environ['PATH'],
             GLIMMER_DATA_DIR=str(cache),CURL_CALLS=str(calls),MODEL_PAYLOADS=json.dumps(payloads))
    env.pop('TOOL_EVAL_API_KEY',None)
    command=['python3',str(local/'prepare.py'),'--model-dir',str(original)]
    subprocess.run(command,env=env,capture_output=True,check=True)
    for file in lock['files'][:2]:
        assert (cache/'models'/file['filename']).stat().st_ino==(original/file['filename']).stat().st_ino
    downloads=[json.loads(line) for line in calls.read_text().splitlines()]
    assert len(downloads)==len(lock['files'])-2
    for file,args in zip(lock['files'][2:],downloads):
        assert (cache/'models'/file['filename']).read_text()==payloads[file['filename']]
        repo=file.get('repo',lock['repo']);revision=file.get('revision',lock['revision'])
        assert args[-1]==f"https://huggingface.co/{repo}/resolve/{revision}/{file['filename']}"
    calls.unlink()
    subprocess.run(command,env=env,capture_output=True,check=True)
    assert not calls.exists()  # Verified shared files do not download again.
    projector=lock['files'][2]
    assert projector['filename'].startswith('mmproj-')
    (cache/'models'/projector['filename']).write_bytes(b'fixture-X')
    bad=subprocess.run(command,env=env,capture_output=True,text=True)
    assert bad.returncode!=0 and 'SHA-256 mismatch' in bad.stderr


@pytest.mark.parametrize('peak,passes,ready', [(20480, True, True), (20481, False, True), (19000, False, False)])
def test_gpu_vision_runner_records_budget_and_cleans_up(tmp_path, monkeypatch, peak, passes, ready):
    functions=runpy.run_path(str(ROOT/'scripts/verify-muse-vision.py'))
    scope=functions['main'].__globals__
    cache=tmp_path/'cache';(cache/'models').mkdir(parents=True)
    (cache/'api-key').write_text('test-only-key')
    monkeypatch.setenv('GLIMMER_DATA_DIR',str(cache))
    for name in (NAMES[1],ABLITERATED[1]):
        directory=tmp_path/'recipes'/name;directory.mkdir(parents=True)
        lock=json.loads((ROOT/'recipes'/name/'model.json').read_text())
        for item in lock['files']:
            item['size']=1;(cache/'models'/item['filename']).write_text('x')
        (directory/'model.json').write_text(json.dumps(lock))
        shutil.copy2(ROOT/'recipes'/name/'client.json',directory/'client.json')
        shutil.copy2(ROOT/'recipes'/name/'serve.args',directory/'serve.args')
    calls=[]
    def command(argv,env,capture=False):
        calls.append(argv)
        if 'compute_cap' in ' '.join(argv):return '8.9\n'
        if 'top' in argv:return 'PID\n123\n'
        if 'image' in argv and 'inspect' in argv:return functions['MASK_FREE_SHA256']+'\n'
        if 'inspect' in argv:return 'true\n' if ready else 'false\n'
        return ''
    def request(url,key,body=None,timeout=300):
        assert key=='test-only-key'
        if url.endswith('/props'):
            return {'default_generation_settings':{'n_ctx':524288},'modalities':{'vision':True}}
        if url.endswith('/models'):
            if not ready:raise OSError('server exited during startup')
            return {'data':[]}
        if isinstance(body['messages'][0]['content'],list):
            image=body['messages'][0]['content'][1]['image_url']['url']
            assert image.startswith('data:image/png;base64,')
            return {'choices':[{'message':{'content':'red, green, blue, yellow'}}]}
        return {'usage':{'prompt_tokens':20000}}
    monkeypatch.setitem(scope,'ROOT',tmp_path)
    monkeypatch.setitem(scope,'run',command)
    monkeypatch.setitem(scope,'api',request)
    monkeypatch.setitem(scope,'sample_memory',lambda gpu,pids,env:(23000,peak if 123 in pids else 0))
    monkeypatch.setitem(scope,'save_diagnostics',lambda docker,name,env,path:path.write_text('saved before cleanup'))
    import sys
    report=tmp_path/'report.json'
    report.write_text('{"previous":true}')
    monkeypatch.setattr(sys,'argv',['verify-muse-vision.py','--skip-build','--output',str(report)])
    if passes: functions['main']()
    else:
        with pytest.raises(SystemExit,match='did not meet'):
            functions['main']()
    result=json.loads(report.read_text())
    assert len(result['runs'])==2
    for row in result['runs']:
        assert row['settings']['ctx-size']=='524288' and row['settings']['cache-type-k']=='q4_0'
        assert row['settings']['cache-type-k-draft']=='q8_0'
        if ready:
            assert row['context']==524288 and row['vision'] and row['colors_present']
            assert row['model_peak_mib']==peak and row['gpu_total_peak_mib']==23000
            assert row['stage']=='complete'
        else:
            assert row['stage']=='startup' and 'Server did not become ready' in row['error']
        assert row['gpu_baseline_mib']==23000
        assert Path(row['diagnostic_log']).read_text()=='saved before cleanup'
        assert bool(row['budget_pass']) is passes
    archive=list(tmp_path.glob('report-*.json'))
    assert len(archive)==1 and json.loads(archive[0].read_text())=={'previous':True}
    assert calls[-2:]==[[str(tmp_path/'lab'),'down',name] for name in (NAMES[1],ABLITERATED[1])]


def test_gpu_vision_diagnostics_save_state_and_logs_without_container_config(tmp_path, monkeypatch):
    functions=runpy.run_path(str(ROOT/'scripts/verify-muse-vision.py'))
    calls=[]
    from types import SimpleNamespace
    def command(argv,**kwargs):
        calls.append(argv)
        return SimpleNamespace(stdout='CUDA allocation failed' if 'logs' in argv else '{"ExitCode":1}',returncode=0)
    monkeypatch.setattr(subprocess,'run',command)
    path=tmp_path/'startup.log'
    functions['save_diagnostics'](['docker'],'test-model',{},path)
    assert 'CUDA allocation failed' in path.read_text() and 'ExitCode' in path.read_text()
    assert calls[0]==['docker','inspect','--format','{{json .State}}','test-model']
    assert calls[1]==['docker','logs','--timestamps','--tail','300','test-model']


@pytest.mark.parametrize('name', NAMES+ABLITERATED)
def test_glimmer_build_applies_all_three_required_upstream_patches(name):
    text=(ROOT/'recipes'/name/'Dockerfile').read_text()
    offsets=[]
    for filename in ('glimmer-turbo.patch','glimmer-w8-attn.patch','glimmer-mask-free-attn.patch'):
        assert '/patches/'+filename in text
        assert 'git apply --check /tmp/'+filename in text
        offsets.append(text.index('git apply /tmp/'+filename))
    assert offsets==sorted(offsets)
    assert '77a196d353d9cec69b3dc214eacd040d7d56b65f83437f13d86e4478efd92ec6' in text
    assert 'io.llm-sandbox.glimmer.mask-free-sha256' in text
