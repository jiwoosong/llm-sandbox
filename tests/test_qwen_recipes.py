"""GPU-free checks for the pinned DFlash2 recipe launch."""
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
RECIPE = ROOT / 'recipes/qwen38-27b-sglang-lab-dflash2'


@pytest.mark.parametrize('name,source', [
    ('qwen38-flash-next-125b-a6b-vllm-blazux', 'community/blazux'),
    ('qwen38-flash-next-125b-a6b-vllm-eugr-fp4-local', 'community/eugr'),
    ('qwen38-27b-sglang-lab-dflash2', 'local/sglang-cookbook'),
    ('qwen38-27b-vllm-drowzeys', 'community/drowzeys'),
    ('qwen38-27b-llamacpp-lab-q4km', 'local/llamacpp'),
    ('qwen36-35b-a3b-vllm-nnntrance', 'community/nnntrance'),
    ('deepseek-v4-flash-0731-284b-a13b-vllm-miaai-reap216', 'community/miaai'),
    ('gpt-oss-20b-llamacpp-lab-mxfp4', 'local/llamacpp'),
])
def test_recipe_source_identity_matches_directory_and_image_label(name, source):
    recipe = ROOT / 'recipes' / name
    result = subprocess.run([
        'bash', '-euo', 'pipefail', '-c',
        'DIR=$1; source "$DIR/recipe.sh"; '
        'printf "%s\\n" "$NAME" "$SERVED_MODEL" "$SOURCE" "$SOURCE_URL" "$UPSTREAM_IMAGE"',
        'test', str(recipe),
    ], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    identity, served, actual_source, url, image = result.stdout.splitlines()
    assert identity == served == name
    assert actual_source == source
    assert url.startswith('https://')
    assert image
    assert f'io.llm-sandbox.recipe="{name}"' in (recipe / 'Dockerfile').read_text()


@pytest.mark.parametrize('download_fails', [False, True])
def test_draft16_download_before_offline_launch(tmp_path, download_fails):
    log = tmp_path / 'docker.log'
    docker = tmp_path / 'docker'
    docker.write_text('''#!/usr/bin/env bash
printf '%s\\t' "$@" >> "$DOCKER_LOG"
printf '\\n' >> "$DOCKER_LOG"
case "$1:$2" in
  container:inspect) exit 1 ;;
  run:--rm) exit "${DOWNLOAD_RC:-0}" ;;
esac
''')
    docker.chmod(0o755)
    env = dict(os.environ, PATH=f'{tmp_path}:{os.environ["PATH"]}',
               DOCKER_LOG=str(log), HF_HOME=str(tmp_path / 'hf'),
               DOWNLOAD_RC='1' if download_fails else '0')
    run = subprocess.run(['bash', '-euo', 'pipefail', '-c',
                          'DIR=$1; source "$DIR/recipe.sh"; up', 'test', str(RECIPE)],
                         env=env, capture_output=True, text=True)
    lines = log.read_text().splitlines()
    download = next(line for line in lines if line.startswith('run\t--rm\t'))
    assert '554ebba9b5f1b79dc11246341960360e6ef05ef4' in download
    assert 'bd7a934213c47a9e7ef69eef36bb3325f47fd1f1' in download
    launches = [line for line in lines if line.startswith('run\t-d\t')]
    if download_fails:
        assert run.returncode != 0
        assert not launches
        return
    assert run.returncode == 0, run.stderr
    assert len(launches) == 1
    launch = launches[0]
    assert '--speculative-algorithm\tDFLASH\t' in launch
    assert '--speculative-num-draft-tokens\t16\t' in launch
    assert '--speculative-draft-model-quantization\tmodelopt_fp4\t' in launch
    assert '--max-mamba-cache-size\t96\t' in launch
    assert '--mamba-full-memory-ratio' not in launch
    assert '--max-running-requests\t4\t' in launch
    assert '--cuda-graph-max-bs-decode\t4\t' in launch
    assert '--disable-flashinfer-autotune\t' in launch
    assert '--context-length\t262144\t' in launch
    assert '--mem-fraction-static\t0.65\t' in launch
    assert '--chunked-prefill-size\t2048\t' in launch
    assert 'HF_HUB_OFFLINE=1' in launch
    assert '/snapshots/bd7a934213c47a9e7ef69eef36bb3325f47fd1f1' in launch
    assert '127.0.0.1:30005:30000' in launch
    assert '--network\tllm-sandbox\t' in launch
    assert ('qwen38-27b-sglang-nvfp4-dflash2-draft16-tactics:'
            '/root/.cache/sglang') in launch
    assert '--served-model-name\tqwen38-27b-sglang-lab-dflash2\t' in launch


def test_draft16_uses_pinned_official_release_without_overlay():
    dockerfile = (RECIPE / 'Dockerfile').read_text()
    assert ('FROM lmsysorg/sglang:v0.5.21@sha256:'
            '1f176b3a1dd1205d2a462ab80ea9fc17769a32e53cb6f3c690efa2dc2c384977') in dockerfile
    assert not any(line.startswith(('ADD ', 'COPY ', 'RUN '))
                   for line in dockerfile.splitlines())
