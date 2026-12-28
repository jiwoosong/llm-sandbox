#!/usr/bin/env bash
# NVIDIA Sync Custom app: port 8006, Launch in Terminal enabled.
# Lifecycle and recipe validation belong to ./lab. Closing Sync retains servers.
set -euo pipefail
(( $# <= 1 )) || { echo "Usage: $0 [recipe]" >&2; exit 2; }
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
if [[ $# == 0 && ${LAB_MODEL_MENU:-0} != 1 ]]; then
    exec python3 "$ROOT/scripts/sessions.py"
fi
export LAB_PORT=8006
cd -- "$ROOT"

log() { printf '[%(%H:%M:%S)T] %s\n' -1 "$*"; }
stop_monitor() {
    if [[ -n "${monitor_pid:-}" ]]; then
        kill "$monitor_pid" 2>/dev/null || true
        wait "$monitor_pid" 2>/dev/null || true
        monitor_pid=
    fi
}
cleanup() {
    stop_monitor
    if [[ -n "${launch_pid:-}" ]]; then
        kill "$launch_pid" 2>/dev/null || true
        wait "$launch_pid" 2>/dev/null || true
    fi
    log 'Tunnel/menu closed. Model servers are retained.'
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

exec 9>"${XDG_RUNTIME_DIR:-/tmp}/llm-sandbox-sync-$(id -u).lock"
flock -n 9 || { log 'Another Sync menu is already active.'; exit 1; }

run_lab() {
    local started=$SECONDS rc
    log "./lab $*"
    # A detached native server must not inherit the menu lock.
    ./lab "$@" 9>&- &
    launch_pid=$!
    while true; do
        log "$1 in progress: $((SECONDS - started))s elapsed; live output above."
        # Only the launcher and the progress timer are active here. Wake on either.
        sleep 15 9>&- &
        monitor_pid=$!
        if kill -0 "$launch_pid" 2>/dev/null; then wait -n || true; fi
        stop_monitor
        kill -0 "$launch_pid" 2>/dev/null || break
    done
    if wait "$launch_pid"; then rc=0; else rc=$?; fi
    launch_pid=
    if (( rc != 0 )); then
        log "./lab $1 failed (exit $rc). See the recipe's error above; returning to menu."
    fi
    return "$rc"
}

choose_recipe() {
    local listing choice index default_recipe= default_number=
    local preference="${XDG_CONFIG_HOME:-$HOME/.config}/llm-sandbox/default-recipe"
    if [[ -f "$preference" && -r "$preference" ]]; then default_recipe=$(<"$preference"); fi
    local -a recipes rows
    listing=$(./lab list) || return 1
    # Both DGX and RTX hosts use lab. Keep non-Spark recipes out of this menu.
    mapfile -t rows < <(awk 'NR>1 && $1 ~ /^(running|stopped)$/ {print $3, $2, $1; next}
        NR>1 && $NF ~ /^(running|stopped)$/ {print}' <<<"$listing")
    recipes=()
    printf '\nRecipes — status from ./lab list (API readiness on port 8006):\n'
    for index in "${!rows[@]}"; do
        case "${rows[index]%% *}" in *-rtx3090|*-rtx4090) continue ;; esac
        recipes+=("${rows[index]%% *}")
        if [[ "${rows[index]%% *}" == "$default_recipe" ]]; then default_number=${#recipes[@]}; fi
        printf ' %2d) %s\n' "${#recipes[@]}" "${rows[index]}"
    done
    (( ${#recipes[@]} )) || { log 'No recipes found.'; return 1; }
    printf '  0) Exit\n'
    if [[ -n "$default_number" ]]; then
        printf '  Enter) Default: %s (%s)\n' "$default_number" "$default_recipe"
    fi
    while read -r -p 'Choose recipe number: ' choice; do
        choice=${choice:-$default_number}
        [[ "$choice" != 0 ]] || return 1
        if [[ "$choice" =~ ^[1-9][0-9]{0,3}$ ]] && (( choice <= ${#recipes[@]} )); then
            NAME=${recipes[choice-1]}
            return 0
        fi
        printf 'Enter one of the listed numbers.\n'
    done
    return 1
}

engine_running() {
    if [[ "$engine" == janght-cuda ]]; then
        # The API is unavailable while the pack loads. Use the launcher's PID guard.
        local runtime="$HOME/.local/share/dgx-eval-1214/janght-cuda"
        [[ -s "$state_dir/janght-serve.pid" ]] &&
            python3 "$runtime/engines/ds41j/scripts/spark_pid.py" status \
                "$state_dir/janght-serve.pid" 0 "$runtime/bin/dgx-spark/janght-serve" >/dev/null
    else
        [[ $(docker container inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null) == true ]]
    fi
}

watch_logs() {
    local base_url docker_url served_model container_port binding ready=false started=$SECONDS rc reply
    base_url=$(sed -n 's/^Base URL: *//p' <<<"$metadata")
    served_model=$(sed -n 's/^Served model: *//p' <<<"$metadata")
    docker_url=$(sed -n 's/^Docker URL: *//p' <<<"$metadata")
    [[ "$base_url" == http://127.0.0.1:8006/v1 ]] || {
        log 'This recipe does not expose the Sync port.'; return 1;
    }
    if [[ "$engine" == janght-cuda ]]; then
        if ! engine_running; then
            [[ ! -f "$state_dir/janght-serve.log" ]] || tail -n 80 "$state_dir/janght-serve.log"
            log 'JANGHT is stopped.'
            return 1
        fi
        [[ -r "$state_dir/.last_port" && $(<"$state_dir/.last_port") == "$LAB_PORT" ]] || {
            log 'JANGHT is on a different port. Use explicit down/up to switch to Sync.'; return 1;
        }
        tail -n 80 -f "$state_dir/janght-serve.log" &
    else
        [[ -n "$docker_url" ]] || { log 'Missing Docker endpoint.'; return 1; }
        container_port=${docker_url%/v1}
        container_port=${container_port##*:}
        binding=$(docker port "$NAME" "$container_port/tcp") || return
        [[ "$binding" == '127.0.0.1:8006' ]] || {
            log "Port mapping is $binding, expected 127.0.0.1:8006. Use explicit down/up to change it."; return 1;
        }
        docker logs --follow --tail 80 --timestamps "$NAME" &
    fi
    monitor_pid=$!
    log 'Live engine logs + API readiness. Press Enter to return to menu. The model keeps running.'
    while engine_running; do
        if ./lab status "$NAME" >/dev/null 2>&1; then
            if [[ "$ready" == false ]]; then
                log 'READY: expected model API responded.'
                log "Sync PC API: $base_url"
                [[ -z "$docker_url" ]] || log "Open WebUI Docker API: $docker_url"
                if python3 "$ROOT/scripts/opencode-local.py" --configure-only --model "$served_model"; then
                    log 'OpenCode config updated. Open/reopen OpenCode in NVIDIA Sync to use this model.'
                else
                    log 'Model is ready, but OpenCode configuration failed. See error above; OpenCode retries on launch.'
                fi
            fi
            ready=true
        else
            ready=false
            log "API not ready; monitoring for $((SECONDS - started))s. See engine logs above."
        fi
        if read -r -t 15 reply; then break; else rc=$?; fi
        # EOF also returns to the menu; timeout continues monitoring.
        (( rc != 1 )) || break
    done
    stop_monitor
}

NAME=${1:-}
while true; do
    if [[ -z "$NAME" ]]; then choose_recipe || break; fi
    metadata=$(./lab show "$NAME") || { NAME=; continue; }
    engine=$(sed -n 's/^Engine: *//p' <<<"$metadata")
    state_dir="$HOME/.cache/llm-sandbox/$NAME"
    if [[ "$engine" != janght-cuda ]]; then docker info >/dev/null; fi
    while true; do
        printf '\nSelected: %s\n' "$NAME"
        printf '%s\n' \
            ' 1) Prepare + start model (build → up → OpenCode config)' \
            ' 2) Status + live logs' \
            ' 3) Stop selected model' \
            ' 0) Choose another model' \
            ' q) Close menu (keep model running)'
        read -r -p 'Choose action: ' action || exit 0
        case "$action" in
            1)
                if engine_running; then
                    log 'Already running; showing status and logs. Stop first to replace its configuration.'
                    ./lab status "$NAME" || true
                    watch_logs || true
                elif run_lab build "$NAME"; then
                    if run_lab up "$NAME"; then watch_logs || true; fi
                fi
                ;;
            2)
                ./lab status "$NAME" || true
                watch_logs || true
                ;;
            3) run_lab down "$NAME" || true ;;
            0) NAME=; break ;;
            q|Q) exit 0 ;;
            *) printf 'Choose a listed action.\n' ;;
        esac
    done
done
