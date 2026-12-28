#!/usr/bin/env bash
# Run only one lifecycle operation. Existing weights and stopped vLLM containers are kept.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$root"
key=${1:?ub|d|q}
out=${2:?experiment-directory}
action=${3:?start|pilot|measure|stop}
deadline=${4:-0}
mkdir -p "$out/$key"
out=$(realpath "$out")
model=$(python3 -c 'import sys;sys.path.insert(0,"bench/ko-law");import run;print(run.RECIPES[sys.argv[1]])' "$key")
unset LAB_PORT
# Compare the exact stopped Salient container without recreating it.
if [[ "$key" == ub ]]; then export LAB_PORT=8006; fi
case "$action" in
start)
    [[ "$deadline" == 0 || $(date +%s) -lt "$deadline" ]]
    env -u LAB_PORT ./lab status | grep -F '(no running recipes)'
    ./lab show "$model" > "$out/$key/recipe.txt"
    date -Is
    if [[ "$key" == q ]] && docker inspect "$model" >/dev/null 2>&1; then
        [[ $(docker inspect -f '{{.State.Status}} {{.Config.Image}}' "$model") == "exited lab/$model" ]]
        python3 - "$model" <<'PY'
from pathlib import Path
import subprocess,json,sys
name=sys.argv[1]
obj=json.loads(subprocess.check_output(['docker','inspect',name]))[0]
args=obj['Config']['Cmd']
expected=[s for s in (Path('recipes')/name/'serve.args').read_text().splitlines() if s.strip() and not s.lstrip().startswith('#')]
assert args[-len(expected):]==expected
assert args[args.index('--served-model-name')+1]==name
assert obj['HostConfig']['PortBindings']['8000/tcp']==[dict(HostIp='127.0.0.1',HostPort='8006')]
assert obj['Image']==subprocess.check_output(['docker','image','inspect','-f','{{.Id}}','lab/'+name],text=True).strip()
PY
        id=$(docker inspect --format '{{.Id}}' "$model")
        docker start "$model"
        echo "$id" > "$out/$key/resumed-container"
    else
        ./lab up "$model"
        touch "$out/$key/started"
    fi
    for i in $(seq 1 180); do
        if ./lab status "$model" 2>/dev/null |grep -F ': running'; then
            if [[ "$key" == ub ]]; then
                XDG_CONFIG_HOME="$out/sync-check" python3 scripts/opencode-local.py --configure-only --model "$model"
            fi
            date -Is
            exit 0
        fi
        [[ "$deadline" == 0 || $(date +%s) -lt "$deadline" ]] || exit 124
        if [[ "$key" != d ]]; then [[ $(docker inspect -f '{{.State.Running}}' "$model") == true ]] || exit 1; fi
        sleep 4
    done
    exit 1
    ;;
pilot|measure)
    opts=()
    if [[ "$action" == pilot ]]; then opts+=(--pilot); fi
    if [[ -f "$out/reduced" ]]; then opts+=(--reduced); fi
    python3 -u bench/ko-law/run.py "$key" "$out" --deadline "$deadline" "${opts[@]}"
    ;;
stop)
    if [[ "$key" == q && -s "$out/$key/resumed-container" ]]; then
        id=$(<"$out/$key/resumed-container")
        [[ $(docker inspect --format '{{.Id}}' "$model") == "$id" ]]
        docker stop --timeout 30 "$id"
    elif [[ -f "$out/$key/started" ]]; then
        ./lab down "$model"
    else
        echo "This run did not start $model." >&2
        exit 1
    fi
    date -Is
    ;;
*) exit 2 ;;
esac
