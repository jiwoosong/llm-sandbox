from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest


SOURCE_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    """Create an isolated, lightweight copy of the repository entry points."""
    root = tmp_path / "sandbox"
    (root / "recipes").mkdir(parents=True)
    (root / "bench").mkdir()
    (root / "results" / "raw").mkdir(parents=True)
    (root / "scripts").mkdir()
    shutil.copy2(SOURCE_ROOT / "lab", root / "lab")
    shutil.copy2(SOURCE_ROOT / "scripts" / "report.py", root / "scripts" / "report.py")
    (root / "lab").chmod(0o755)
    shutil.copytree(SOURCE_ROOT / "bench", root / "bench", dirs_exist_ok=True)
    (root / "results" / "index.jsonl").write_text("", encoding="utf-8")
    return root


def write_recipe(
    root: Path,
    name: str,
    *,
    status_body: str | None = "return 1",
    actions_log: bool = False,
    include_optional_metadata: bool = True,
) -> Path:
    recipe_dir = root / "recipes" / name
    recipe_dir.mkdir(parents=True)
    optional = (
        f'SERVED_MODEL="served-{name}"\nSOURCE="test-suite"\n'
        f'BENCH_BACKEND="openai"\nCONTAINER_BASE_URL="http://{name}:8080/v1"\n'
        if include_optional_metadata
        else ""
    )
    if actions_log:
        functions = """
        build() { printf 'build:%s\\n' "$NAME" >> "$ACTION_LOG"; }
        up() { printf 'up:%s\\n' "$NAME" >> "$ACTION_LOG"; }
        down() { printf 'down:%s\\n' "$NAME" >> "$ACTION_LOG"; }
        """
    else:
        functions = """
        build() { :; }
        up() { :; }
        down() { :; }
        """
    status = f"status() {{ {status_body}; }}" if status_body is not None else ""
    content = f"""
        NAME="{name}"
        MODEL="org/{name}"
        ENGINE="mock-engine"
        BASE_URL="http://127.0.0.1:9876/v1"
        {optional}
        {functions}
        {status}
    """
    (recipe_dir / "recipe.sh").write_text(textwrap.dedent(content), encoding="utf-8")
    return recipe_dir


def run_lab(
    root: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    process_env = os.environ.copy()
    process_env.update(env or {})
    return subprocess.run(
        [str(root / "lab"), *args],
        cwd=root,
        env=process_env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=15,
        check=False,
    )


def recipe_hash(output: str) -> str:
    match = re.search(r"^Recipe hash:\s+([0-9a-f]{64})$", output, re.MULTILINE)
    assert match, output
    return match.group(1)


def install_docker_stub(root: Path) -> tuple[Path, dict[str, str]]:
    bin_dir = root / "docker-bin"
    bin_dir.mkdir()
    command_log = root / "docker-commands.log"
    executable = bin_dir / "docker"
    executable.write_text(
        textwrap.dedent(
            r"""#!/usr/bin/env bash
            set -euo pipefail
            {
                printf '%s' "$1"
                printf '\t%s' "${@:2}"
                printf '\n'
            } >> "$DOCKER_LOG"

            case "${1:-}:${2:-}" in
                info:)
                    [[ ${STUB_DOCKER_DAEMON_AVAILABLE:-1} == 1 ]]
                    ;;
                container:inspect)
                    if [[ ${3:-} == --format ]]; then
                        printf '%s\n' "${STUB_DOCKER_CONNECTED:-false}"
                    else
                        [[ ${STUB_DOCKER_CONTAINER_EXISTS:-1} == 1 ]]
                    fi
                    ;;
                network:inspect)
                    [[ ${STUB_DOCKER_NETWORK_EXISTS:-0} == 1 ]]
                    ;;
                network:create|network:connect)
                    ;;
                *)
                    printf 'unexpected docker command\n' >&2
                    exit 64
                    ;;
            esac
            """
        ),
        encoding="utf-8",
    )
    executable.chmod(0o755)
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "DOCKER_LOG": str(command_log),
    }
    return command_log, env


def install_tool_eval_stub(root: Path) -> tuple[Path, dict[str, str]]:
    bin_dir = root / "test-bin"
    bin_dir.mkdir()
    command_log = root / "tool-eval-commands.log"
    executable = bin_dir / "tool-eval-bench"
    executable.write_text(
        textwrap.dedent(
            r"""#!/usr/bin/env bash
            set -euo pipefail
            command=${1:-}
            shift || true
            if [[ -n ${STUB_LOG:-} ]]; then
                {
                    printf '%s' "$command"
                    printf '\t%s' "$@"
                    printf '\n'
                } >> "$STUB_LOG"
            fi

            case "$command" in
                probe)
                    exit "${STUB_PROBE_RC:-0}"
                    ;;
                bench)
                    output_dir=
                    while (( $# )); do
                        case "$1" in
                            --output-dir) output_dir=$2; shift 2 ;;
                            *) shift ;;
                        esac
                    done
                    [[ -n "$output_dir" ]]
                    mkdir -p -- "$output_dir"
                    report="$output_dir/native-report.md"
                    run_id=${STUB_RUN_ID:-stub-run-001}
                    if [[ ${STUB_EMPTY_THROUGHPUT:-0} == 1 ]]; then
                        printf '%s\n' \
                            "- **Run ID**: \`$run_id\`" \
                            "- **Mode**: throughput-only" \
                            "" \
                            "## Results" \
                            "" \
                            "No successful measurements recorded." > "$report"
                        exit 0
                    fi
                    printf '%s\n' \
                        "- **Run ID**: \`$run_id\`" \
                        "- **Final Score**: **88.5**" \
                        "" \
                        "## Throughput Metrics" \
                        "| Test | PP (t/s) | TG (t/s) | TTFT (ms) | Concurrency |" \
                        "|---|---:|---:|---:|---:|" \
                        "| c1 | 120 | 30 | 10 | 1 |" \
                        "| c4 | 300 | 75 | 20 | 4 |" > "$report"
                    printf 'stub benchmark complete\n'
                    ;;
                export)
                    output=
                    while (( $# )); do
                        case "$1" in
                            -o) output=$2; shift 2 ;;
                            *) shift ;;
                        esac
                    done
                    [[ -n "$output" ]]
                    mkdir -p -- "$(dirname -- "$output")"
                    printf '[{"run_id":"%s","final_score":91.5}]\n' \
                        "${STUB_RUN_ID:-stub-run-001}" > "$output"
                    ;;
                *)
                    printf 'unexpected stub command: %s\n' "$command" >&2
                    exit 64
                    ;;
            esac
            """
        ),
        encoding="utf-8",
    )
    executable.chmod(0o755)
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "STUB_LOG": str(command_log),
    }
    return command_log, env


def test_list_discovers_recipes_and_reports_custom_status(sandbox: Path) -> None:
    write_recipe(sandbox, "zeta", status_body="return 1")
    write_recipe(sandbox, "alpha", status_body="return 0")

    completed = run_lab(sandbox, "list")

    assert completed.returncode == 0, completed.stderr
    assert "RECIPE" in completed.stdout
    assert "alpha" in completed.stdout and "running" in completed.stdout
    assert "zeta" in completed.stdout and "stopped" in completed.stdout
    assert completed.stdout.index("alpha") < completed.stdout.index("zeta")


@pytest.mark.parametrize(
    "args", [("list",), ("list", "--source"), ("status",), ("status", "--all"), ("status", "once")]
)
def test_status_loads_and_probes_each_recipe_once(sandbox: Path, args: tuple[str, ...]) -> None:
    trace = sandbox / "trace"
    recipe = write_recipe(sandbox, "once", status_body='echo probe >> "$TRACE"; exit 0')
    with (recipe / "recipe.sh").open("a", encoding="utf-8") as script:
        script.write('echo load >> "$TRACE"\n')

    result = run_lab(sandbox, *args, env={"TRACE": str(trace)})

    assert result.returncode == 0, result.stderr
    assert "once" in result.stdout and "running" in result.stdout
    assert trace.read_text().splitlines() == ["load", "probe"]


def test_status_summary_hides_stopped_recipes_and_keeps_details_in_show(sandbox: Path) -> None:
    active = "muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx4090"
    recipe = write_recipe(sandbox, active, status_body="return 0")
    write_recipe(sandbox, "unused-dgx-recipe")
    source = "upstream/source@" + "a" * 40 + "; adapter/source@" + "b" * 40
    path = recipe / "recipe.sh"
    path.write_text(path.read_text().replace('SOURCE="test-suite"', f'SOURCE="{source}"'))

    summary = run_lab(sandbox, "status")
    assert summary.returncode == 0, summary.stderr
    assert summary.stdout.splitlines()[0].split() == ["STATUS", "ENGINE", "RECIPE"]
    assert active in summary.stdout and "unused-dgx-recipe" not in summary.stdout
    assert "1 running; 1 stopped or not ready." in summary.stdout
    assert "./lab status --all" in summary.stdout
    assert source not in summary.stdout and f"org/{active}" not in summary.stdout
    for args in (("status", "--all"), ("list",)):
        full = run_lab(sandbox, *args)
        assert full.returncode == 0, full.stderr
        assert full.stdout.splitlines()[0].split() == ["STATUS", "ENGINE", "RECIPE"]
        assert active in full.stdout and "unused-dgx-recipe" in full.stdout
        assert source not in full.stdout
    details = run_lab(sandbox, "show", active)
    assert details.returncode == 0, details.stderr
    assert source in details.stdout and f"org/{active}" in details.stdout


@pytest.mark.parametrize("empty", [True, False])
def test_status_summary_handles_no_running_recipes(sandbox: Path, empty: bool) -> None:
    if not empty:
        write_recipe(sandbox, "unused")
    result = run_lab(sandbox, "status")
    assert result.returncode == 0, result.stderr
    if empty:
        assert "no recipes found" in result.stdout
    else:
        assert "no running recipes" in result.stdout
        assert "0 running; 1 stopped or not ready." in result.stdout
        assert "unused" not in result.stdout


@pytest.mark.parametrize("name", ["../outside", "nested/recipe", "bad name"])
def test_rejects_invalid_or_traversal_recipe_names(sandbox: Path, name: str) -> None:
    completed = run_lab(sandbox, "show", name)

    assert completed.returncode != 0
    assert "invalid recipe name" in completed.stderr


@pytest.mark.parametrize("command", ["show", "status"])
def test_unknown_recipe_has_actionable_error(sandbox: Path, command: str) -> None:
    completed = run_lab(sandbox, command, "not-here")

    assert completed.returncode != 0
    assert "unknown recipe 'not-here'" in completed.stderr
    assert "./lab list" in completed.stderr


@pytest.mark.parametrize("missing", ["NAME", "MODEL", "ENGINE", "BASE_URL"])
def test_rejects_missing_required_metadata(sandbox: Path, missing: str) -> None:
    recipe_dir = write_recipe(sandbox, "broken")
    path = recipe_dir / "recipe.sh"
    lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith(f'{missing}=')
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    completed = run_lab(sandbox, "show", "broken")

    assert completed.returncode != 0
    assert f"missing metadata: {missing}" in completed.stderr


def test_rejects_invalid_container_base_url(sandbox: Path) -> None:
    recipe_dir = write_recipe(sandbox, "broken-url")
    path = recipe_dir / "recipe.sh"
    content = path.read_text(encoding="utf-8").replace(
        'CONTAINER_BASE_URL="http://broken-url:8080/v1"',
        'CONTAINER_BASE_URL="file:///tmp/socket"',
    )
    path.write_text(content, encoding="utf-8")

    completed = run_lab(sandbox, "show", "broken-url")

    assert completed.returncode != 0
    assert "CONTAINER_BASE_URL must start with http:// or https://" in completed.stderr


@pytest.mark.parametrize("missing", ["build", "up", "down"])
def test_rejects_missing_required_functions(sandbox: Path, missing: str) -> None:
    recipe_dir = write_recipe(sandbox, "broken")
    path = recipe_dir / "recipe.sh"
    content = path.read_text(encoding="utf-8")
    content = re.sub(
        rf"^\s*{missing}\(\) \{{ :; \}}\n", "", content, flags=re.MULTILINE
    )
    path.write_text(content, encoding="utf-8")

    completed = run_lab(sandbox, "show", "broken")

    assert completed.returncode != 0
    assert f"missing function: {missing}()" in completed.stderr


def test_lifecycle_actions_dispatch_to_recipe_functions(sandbox: Path) -> None:
    write_recipe(sandbox, "actions", actions_log=True)
    action_log = sandbox / "actions.log"

    for action in ("build", "up", "down"):
        completed = run_lab(
            sandbox, action, "actions", env={"ACTION_LOG": str(action_log)}
        )
        assert completed.returncode == 0, completed.stderr
        assert f"==> {action} actions" in completed.stdout
        if action == "up":
            assert "Host API:      http://127.0.0.1:9876/v1" in completed.stdout
            assert "Docker API:    http://actions:8080/v1" in completed.stdout
            assert "Docker setup:  ./lab connect <client-container>" in completed.stdout
            assert "Readiness:     ./lab status actions" in completed.stdout

    assert action_log.read_text(encoding="utf-8").splitlines() == [
        "build:actions",
        "up:actions",
        "down:actions",
    ]


def test_connect_creates_network_and_attaches_client_container(sandbox: Path) -> None:
    command_log, env = install_docker_stub(sandbox)

    completed = run_lab(sandbox, "connect", "open-webui", env=env)

    assert completed.returncode == 0, completed.stderr
    assert "connected open-webui to llm-sandbox" in completed.stdout
    assert "Network ready" in completed.stdout
    assert "./lab show <recipe>" in completed.stdout
    commands = command_log.read_text(encoding="utf-8").splitlines()
    assert any(line.startswith("network\tcreate\t--driver\tbridge\tllm-sandbox") for line in commands)
    assert "network\tconnect\tllm-sandbox\topen-webui" in commands


def test_connect_is_idempotent_for_existing_network_membership(sandbox: Path) -> None:
    command_log, env = install_docker_stub(sandbox)
    env.update({"STUB_DOCKER_NETWORK_EXISTS": "1", "STUB_DOCKER_CONNECTED": "true"})

    completed = run_lab(sandbox, "connect", "open-webui", env=env)

    assert completed.returncode == 0, completed.stderr
    assert "already connected to llm-sandbox" in completed.stdout
    commands = command_log.read_text(encoding="utf-8").splitlines()
    assert not any(line.startswith("network\tcreate") for line in commands)
    assert not any(line.startswith("network\tconnect") for line in commands)


def test_connect_rejects_invalid_or_missing_container(sandbox: Path) -> None:
    invalid = run_lab(sandbox, "connect", "../open-webui")
    assert invalid.returncode != 0
    assert "invalid container name" in invalid.stderr

    _command_log, env = install_docker_stub(sandbox)
    env["STUB_DOCKER_CONTAINER_EXISTS"] = "0"
    missing = run_lab(sandbox, "connect", "open-webui", env=env)
    assert missing.returncode != 0
    assert "Docker container 'open-webui' not found" in missing.stderr
    assert "start it first" in missing.stderr


def test_connect_reports_unreachable_docker_daemon(sandbox: Path) -> None:
    _command_log, env = install_docker_stub(sandbox)
    env["STUB_DOCKER_DAEMON_AVAILABLE"] = "0"

    completed = run_lab(sandbox, "connect", "open-webui", env=env)

    assert completed.returncode != 0
    assert "Docker daemon is not reachable" in completed.stderr
    assert "Docker container 'open-webui' not found" not in completed.stderr


def test_show_parses_metadata_and_hashes_recipe_contents(sandbox: Path) -> None:
    recipe_dir = write_recipe(sandbox, "hashable")
    dockerfile = recipe_dir / "Dockerfile"
    dockerfile.write_text("FROM scratch\n", encoding="utf-8")

    first = run_lab(sandbox, "show", "hashable")
    second = run_lab(sandbox, "show", "hashable")
    assert first.returncode == second.returncode == 0
    first_hash = recipe_hash(first.stdout)
    assert recipe_hash(second.stdout) == first_hash
    assert f"Identity:     hashable@{first_hash[:12]}" in first.stdout
    assert "Engine:       mock-engine" in first.stdout
    assert "Recipe source: test-suite" in first.stdout
    assert "Model:        org/hashable" in first.stdout
    assert "Served model: served-hashable" in first.stdout
    assert "Docker URL:   http://hashable:8080/v1" in first.stdout
    assert "Dockerfile" in first.stdout

    os.utime(dockerfile, None)
    assert recipe_hash(run_lab(sandbox, "show", "hashable").stdout) == first_hash
    dockerfile.write_text("FROM busybox\n", encoding="utf-8")
    assert recipe_hash(run_lab(sandbox, "show", "hashable").stdout) != first_hash


def test_show_distinguishes_recipe_source_image_and_model_revision(sandbox: Path) -> None:
    recipe_dir = write_recipe(sandbox, "provenance")
    recipe = recipe_dir / "recipe.sh"
    recipe.write_text(
        recipe.read_text(encoding="utf-8")
        + '\nSOURCE_URL="https://example.com/author/recipe"\n'
        + 'UPSTREAM_IMAGE="example/runtime@sha256:abc"\n'
        + 'MODEL_REVISION="pinned-model-revision"\n',
        encoding="utf-8",
    )

    completed = run_lab(sandbox, "show", "provenance")

    assert completed.returncode == 0, completed.stderr
    assert "Recipe source: test-suite" in completed.stdout
    assert "Source URL:    https://example.com/author/recipe" in completed.stdout
    assert "Runtime image: example/runtime@sha256:abc" in completed.stdout
    assert "Model revision: pinned-model-revision" in completed.stdout


def test_optional_provenance_does_not_leak_into_a_minimal_recipe(sandbox: Path) -> None:
    write_recipe(sandbox, "minimal", include_optional_metadata=False)
    env = {
        "SOURCE_URL": "https://example.com/unrelated",
        "UPSTREAM_IMAGE": "unrelated/upstream:latest",
        "BASE_IMAGE": "unrelated/base:latest",
        "MODEL_REVISION": "unrelated-revision",
    }

    completed = run_lab(sandbox, "show", "minimal", env=env)

    assert completed.returncode == 0, completed.stderr
    assert "Recipe source: custom" in completed.stdout
    assert "Source URL:" not in completed.stdout
    assert "Runtime image:" not in completed.stdout
    assert "Model revision:" not in completed.stdout


@pytest.mark.parametrize("source_url", ["file:///tmp/recipe", "https://example.com/\nbroken"])
def test_show_rejects_invalid_source_url(sandbox: Path, source_url: str) -> None:
    recipe_dir = write_recipe(sandbox, "invalid-source")
    recipe = recipe_dir / "recipe.sh"
    recipe.write_text(
        recipe.read_text(encoding="utf-8") + f'\nSOURCE_URL="{source_url}"\n',
        encoding="utf-8",
    )

    completed = run_lab(sandbox, "show", "invalid-source")

    assert completed.returncode != 0
    assert "SOURCE_URL" in completed.stderr


def test_status_uses_recipe_status_function(sandbox: Path) -> None:
    status_log = sandbox / "status.log"
    status_body = 'printf "called\\n" >> "$STATUS_LOG"; return "${STATUS_RC:-0}"'
    write_recipe(sandbox, "custom-status", status_body=status_body)
    env = {"STATUS_LOG": str(status_log), "STATUS_RC": "0"}

    ready = run_lab(sandbox, "status", "custom-status", env=env)

    assert ready.returncode == 0, ready.stderr
    assert "custom-status: running" in ready.stdout
    assert status_log.read_text(encoding="utf-8") == "called\n"

    env["STATUS_RC"] = "1"
    stopped = run_lab(sandbox, "status", "custom-status", env=env)
    assert stopped.returncode == 1
    assert "stopped or endpoint not ready" in stopped.stderr


def test_default_status_requires_served_model_in_models_response(sandbox: Path) -> None:
    write_recipe(sandbox, "default-probe", status_body=None)
    bin_dir = sandbox / "curl-bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text(
        "#!/usr/bin/env bash\nset -euo pipefail\nprintf '%s\\n' \"$STUB_MODELS_JSON\"\n",
        encoding="utf-8",
    )
    curl.chmod(0o755)
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "STUB_MODELS_JSON": '{"object":"list","data":[]}',
    }

    empty = run_lab(sandbox, "status", "default-probe", env=env)
    assert empty.returncode == 1
    assert "stopped or endpoint not ready" in empty.stderr

    env["STUB_MODELS_JSON"] = (
        '{"object":"list","data":[{"id":"served-default-probe"}]}'
    )
    ready = run_lab(sandbox, "status", "default-probe", env=env)
    assert ready.returncode == 0, ready.stderr
    assert "default-probe: running" in ready.stdout


def test_bench_fails_clearly_when_probe_is_not_ready(sandbox: Path) -> None:
    write_recipe(sandbox, "offline")
    command_log, env = install_tool_eval_stub(sandbox)
    env["STUB_PROBE_RC"] = "7"

    completed = run_lab(sandbox, "bench", "offline", env=env)

    assert completed.returncode != 0
    assert "endpoint is not ready" in completed.stderr
    assert "./lab up offline" in completed.stderr
    assert [line.split("\t", 1)[0] for line in command_log.read_text().splitlines()] == [
        "probe"
    ]
    assert (sandbox / "results" / "index.jsonl").read_text(encoding="utf-8") == ""


def test_bench_timeout_keeps_log_without_index_record(sandbox: Path) -> None:
    write_recipe(sandbox, "slow")
    _command_log, env = install_tool_eval_stub(sandbox)
    timeout = sandbox / "test-bin" / "timeout"
    timeout.write_text("#!/usr/bin/env bash\nexit 124\n", encoding="utf-8")
    timeout.chmod(0o755)

    completed = run_lab(sandbox, "bench", "slow", env=env)

    assert completed.returncode != 0
    assert "exceeded the 6h limit" in completed.stderr
    assert (sandbox / "results" / "index.jsonl").read_text(encoding="utf-8") == ""
    assert list((sandbox / "results" / "raw").glob("slow-*/bench.log"))


def test_bench_rejects_empty_throughput_report_without_index_record(sandbox: Path) -> None:
    write_recipe(sandbox, "empty-speed")
    _command_log, env = install_tool_eval_stub(sandbox)
    env["STUB_EMPTY_THROUGHPUT"] = "1"

    completed = run_lab(
        sandbox,
        "bench",
        "empty-speed",
        "--profile",
        "speed-interactive",
        env=env,
    )

    assert completed.returncode != 0
    assert "without a successful measurement" in completed.stderr
    assert "native report kept at" in completed.stderr
    assert (sandbox / "results" / "index.jsonl").read_text(encoding="utf-8") == ""
    assert list((sandbox / "results" / "raw").glob("empty-speed-*/*.md"))


def test_successful_bench_records_native_result_and_appends_index(sandbox: Path) -> None:
    write_recipe(sandbox, "benchable")
    index = sandbox / "results" / "index.jsonl"
    index.write_text('{"sentinel":true}\n', encoding="utf-8")
    command_log, env = install_tool_eval_stub(sandbox)
    expected_hash = recipe_hash(run_lab(sandbox, "show", "benchable").stdout)

    completed = run_lab(sandbox, "bench", "benchable", env=env)

    assert completed.returncode == 0, completed.stderr
    assert f"==> bench benchable@{expected_hash[:12]}" in completed.stdout
    assert "==> recorded stub-run-001" in completed.stdout
    lines = index.read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0]) == {"sentinel": True}
    assert len(lines) == 2
    record = json.loads(lines[1])
    assert record == {
        "timestamp": record["timestamp"],
        "recipe": "benchable",
        "recipe_hash": expected_hash,
        "git_commit": None,
        "engine": "mock-engine",
        "model": "org/benchable",
        "source": "test-suite",
        "benchmark_profile": "privacy-routing",
        "benchmark_tool": "tool-eval-bench",
        "tool_eval_run_id": "stub-run-001",
        "result_path": record["result_path"],
    }
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", record["timestamp"])
    native_report = sandbox / record["result_path"]
    assert native_report.is_file()
    assert "**Run ID**: `stub-run-001`" in native_report.read_text(encoding="utf-8")
    assert (native_report.parent / "tool-eval-export.json").is_file()

    invocations = command_log.read_text(encoding="utf-8").splitlines()
    assert [line.split("\t", 1)[0] for line in invocations] == [
        "probe",
        "bench",
        "export",
    ]
    bench_call = invocations[1].split("\t")
    assert ["--model", "served-benchable"] == bench_call[1:3]
    assert "--tokenizer\torg/benchable" in invocations[1]
    assert "--backend\topenai" in invocations[1]
    assert "--base-url\thttp://127.0.0.1:9876/v1" in invocations[1]
    assert "--scenario-pack" in invocations[1]
    assert "--pack-only" in invocations[1].split("\t")
    assert "--hardmode" not in invocations[1]


def test_bench_uses_pinned_tokenizer_snapshot_without_hf_ref(sandbox: Path) -> None:
    recipe_dir = write_recipe(sandbox, "pinned")
    revision = "a" * 40
    recipe = recipe_dir / "recipe.sh"
    recipe.write_text(
        recipe.read_text(encoding="utf-8") + f'MODEL_REVISION="{revision}"\n',
        encoding="utf-8",
    )
    hf_home = sandbox / "hf-cache"
    tokenizer = (
        hf_home
        / "hub"
        / "models--org--pinned"
        / "snapshots"
        / revision
        / "tokenizer.json"
    )
    tokenizer.parent.mkdir(parents=True)
    tokenizer.write_text("{}\n", encoding="utf-8")
    command_log, env = install_tool_eval_stub(sandbox)
    env["HF_HOME"] = "hf-cache"

    completed = run_lab(sandbox, "bench", "pinned", env=env)

    assert completed.returncode == 0, completed.stderr
    invocation = command_log.read_text(encoding="utf-8").splitlines()[1]
    assert f"--tokenizer\t{tokenizer}" in invocation


def test_hard_bench_adds_hardmode_and_records_profile(sandbox: Path) -> None:
    write_recipe(sandbox, "hard-benchable")
    command_log, env = install_tool_eval_stub(sandbox)

    completed = run_lab(sandbox, "bench", "hard-benchable", "--hard", env=env)

    assert completed.returncode == 0, completed.stderr
    assert "profile: tool-agent" in completed.stdout
    invocations = command_log.read_text(encoding="utf-8").splitlines()
    assert "--hardmode" in invocations[1].split("\t")
    records = [
        json.loads(line)
        for line in (sandbox / "results" / "index.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert records[-1]["benchmark_profile"] == "tool-agent"


def test_named_bench_profile_is_loaded_and_recorded(sandbox: Path) -> None:
    write_recipe(sandbox, "profiled")
    (sandbox / "bench" / "profiles" / "custom.args").write_text(
        "--ifeval-only\n--ifeval-limit\n0\n", encoding="utf-8"
    )
    command_log, env = install_tool_eval_stub(sandbox)

    completed = run_lab(sandbox, "bench", "profiled", "--profile", "custom", env=env)

    assert completed.returncode == 0, completed.stderr
    assert "profile: custom" in completed.stdout
    invocation = command_log.read_text(encoding="utf-8").splitlines()[1]
    assert "--ifeval-only" in invocation and "--ifeval-limit\t0" in invocation
    record = json.loads((sandbox / "results" / "index.jsonl").read_text().splitlines()[-1])
    assert record["benchmark_profile"] == "custom"


def test_bench_rejects_unknown_profile(sandbox: Path) -> None:
    write_recipe(sandbox, "benchable")
    _command_log, env = install_tool_eval_stub(sandbox)

    completed = run_lab(sandbox, "bench", "benchable", "--profile", "missing", env=env)

    assert completed.returncode != 0
    assert "unknown benchmark profile 'missing'" in completed.stderr


def test_bench_rejects_unknown_option(sandbox: Path) -> None:
    write_recipe(sandbox, "benchable")

    completed = run_lab(sandbox, "bench", "benchable", "--unknown")

    assert completed.returncode == 2


def test_report_cli_uses_export_fixture_and_writes_static_summary(sandbox: Path) -> None:
    native_dir = sandbox / "results" / "raw" / "fixture-run"
    native_dir.mkdir()
    native = native_dir / "report.md"
    native.write_text(
        textwrap.dedent(
            """
            - **Run ID**: `run-42`
            - **Final Score**: **50**
            """
        ).lstrip(),
        encoding="utf-8",
    )
    speed_native = native_dir / "speed.md"
    speed_native.write_text(
        textwrap.dedent(
            """
            - **Run ID**: `speed-42`
            - **Mode**: throughput-only

            ## Results
            | Test | pp t/s | tg t/s | TTFT (ms) | Total (ms) | Tokens |
            |---|---:|---:|---:|---:|---:|
            | pp512 tg128 @ d0 | 120 | 30 | 10 | 1000 | 512+128 |
            | pp512 tg512 @ d0 c4 | 300 | 75 | 20 | 2000 | 512+512 |
            """
        ).lstrip(),
        encoding="utf-8",
    )
    failed_speed_native = native_dir / "failed-speed.md"
    failed_speed_native.write_text(
        textwrap.dedent(
            """
            - **Run ID**: `speed-failed`
            - **Mode**: throughput-only

            ## Results

            No successful measurements recorded.
            """
        ).lstrip(),
        encoding="utf-8",
    )
    index = sandbox / "results" / "index.jsonl"
    index.write_text(
        json.dumps(
            {
                "timestamp": "2026-08-18T00:00:00Z",
                "recipe": "fixture-recipe",
                "benchmark_profile": "tool-agent",
                "recipe_hash": "abc123",
                "engine": "vllm",
                "model": "org/model",
                "tool_eval_run_id": "run-42",
                "result_path": "results/raw/fixture-run/report.md",
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-08-18T01:00:00Z",
                "recipe": "fixture-recipe",
                "benchmark_profile": "speed-interactive",
                "recipe_hash": "abc123",
                "engine": "vllm",
                "model": "org/model",
                "tool_eval_run_id": "speed-42",
                "result_path": "results/raw/fixture-run/speed.md",
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-08-18T02:00:00Z",
                "recipe": "fixture-recipe",
                "benchmark_profile": "speed-document",
                "recipe_hash": "abc123",
                "engine": "sglang",
                "model": "org/model",
                "tool_eval_run_id": "speed-failed",
                "result_path": "results/raw/fixture-run/failed-speed.md",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    export = native_dir / "tool-eval-export.json"
    export.write_text(
        json.dumps(
            [
                {
                    "run_id": "run-42",
                    "final_score": 92.25,
                    "rating": "Excellent",
                    "deployability": 88,
                    "passes": 24,
                    "partials": 3,
                    "fails": 3,
                    "scenario_count": 30,
                    "total_tokens": 12345,
                    "token_efficiency": 0.75,
                    "median_turn_ms": 640,
                    "categories": {
                        "A": 100,
                        "B": 90,
                        "C": 80,
                        "D": 70,
                        "E": 60,
                        "P": 50,
                    },
                }
            ]
        ),
        encoding="utf-8",
    )
    runs_path = sandbox / "results" / "runs.csv"
    comparison_path = sandbox / "results" / "comparison.csv"
    throughput_path = sandbox / "results" / "throughput.csv"
    html_path = sandbox / "results" / "report.html"

    completed = subprocess.run(
        [
            sys.executable,
            str(sandbox / "scripts" / "report.py"),
            "--index",
            str(index),
            "--raw-dir",
            str(sandbox / "results" / "raw"),
            "--runs-csv",
            str(runs_path),
            "--comparison-csv",
            str(comparison_path),
            "--throughput-csv",
            str(throughput_path),
            "--html",
            str(html_path),
        ],
        cwd=sandbox,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=15,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert "Skipped 1 indexed run(s) without a usable native result" in completed.stdout
    with runs_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["benchmark_profile"] == "tool-agent"
    assert rows[0]["benchmark_suite"] == "tool"
    assert len(rows) == 2
    assert rows[0]["recipe"] == "fixture-recipe"
    assert rows[0]["tool_score"] == "92.25"
    assert rows[0]["deployability"] == "88"
    assert rows[0]["passes"] == "24"
    assert rows[0]["total_tokens"] == "12345"
    assert rows[0]["token_efficiency"] == "0.75"
    assert rows[0]["median_turn_ms"] == "640"
    assert rows[0]["category_a"] == "100"
    assert rows[0]["category_p"] == "50"
    speed_row = rows[1]
    assert speed_row["best_prefill_tps"] == "300"
    assert speed_row["best_generation_tps"] == "75"
    assert speed_row["ttft_ms"] == "10"
    assert speed_row["concurrency"] == "4"
    assert speed_row["interactive_generation_tps"] == "30"
    assert speed_row["interactive_ttft_ms"] == "10"
    assert speed_row["max_aggregate_generation_tps"] == "75"
    with throughput_path.open(encoding="utf-8", newline="") as handle:
        samples = list(csv.DictReader(handle))
    assert len(samples) == 2
    assert samples[0]["prompt_tokens"] == "512"
    assert samples[0]["generated_tokens"] == "128"
    assert samples[1]["concurrency"] == "4"
    report = html_path.read_text(encoding="utf-8")
    assert "fixture-recipe@abc123" in report
    assert "Model comparison" in report
    assert "report-capabilities.html" in report
    capabilities_report = (html_path.parent / "report-capabilities.html").read_text(encoding="utf-8")
    speed_report = (html_path.parent / "report-speed.html").read_text(encoding="utf-8")
    runs_report = (html_path.parent / "report-runs.html").read_text(encoding="utf-8")
    assert "Tool category detail" in capabilities_report
    assert "Tool agent" in capabilities_report
    assert "Generation throughput vs concurrency" in speed_report
    assert "Speed matrix" in speed_report
    assert "Prompt + generated tokens" in runs_report
    assert "<svg" in capabilities_report
    assert "<script" not in report + capabilities_report + speed_report + runs_report
    with comparison_path.open(encoding="utf-8", newline="") as handle:
        comparisons = list(csv.DictReader(handle))
    assert comparisons[0]["tool_agent_score"] == "92.25"
    assert comparisons[0]["interactive_c1_generation_tps"] == "30"

    shutil.rmtree(native_dir)
    refreshed = subprocess.run(
        completed.args,
        cwd=sandbox,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=15,
        check=False,
    )

    assert refreshed.returncode == 0, refreshed.stderr
    assert "Skipped 3 indexed run(s) without a usable native result" in refreshed.stdout
    with runs_path.open(encoding="utf-8", newline="") as handle:
        assert list(csv.DictReader(handle)) == []
    with comparison_path.open(encoding="utf-8", newline="") as handle:
        assert list(csv.DictReader(handle)) == []
    with throughput_path.open(encoding="utf-8", newline="") as handle:
        assert list(csv.DictReader(handle)) == []
    refreshed_report = html_path.read_text(encoding="utf-8")
    assert "No benchmark records yet." in refreshed_report
    assert "fixture-recipe@abc123" not in refreshed_report


def test_report_parses_ifeval_plugin_result(sandbox: Path) -> None:
    run_dir = sandbox / "results" / "raw" / "ifeval-run"
    run_dir.mkdir()
    report_path = run_dir / "ifeval.md"
    report_path.write_text(
        textwrap.dedent(
            """
            # IFEval Benchmark — served-model

            - **Run ID**: `ifeval-1`
            - **Mode**: ifeval

            ## IFEval — Instruction Following Evaluation

            **Prompt-level Accuracy:** 81.5% (441/541)
            **Instruction-level Accuracy:** 88.2% (902/1023)
            **Tokens:** 12,345
            """
        ).lstrip(),
        encoding="utf-8",
    )
    index = sandbox / "results" / "index.jsonl"
    index.write_text(
        json.dumps({
            "timestamp": "2026-08-25T00:00:00Z", "recipe": "ifeval-recipe",
            "benchmark_profile": "instruction", "recipe_hash": "def456",
            "engine": "sglang", "model": "org/model", "tool_eval_run_id": "ifeval-1",
            "result_path": "results/raw/ifeval-run/ifeval.md",
        }) + "\n",
        encoding="utf-8",
    )
    csv_path = sandbox / "results" / "runs.csv"
    html_path = sandbox / "results" / "report.html"

    completed = subprocess.run(
        [sys.executable, str(sandbox / "scripts" / "report.py"),
         "--index", str(index), "--raw-dir", str(sandbox / "results" / "raw"),
         "--runs-csv", str(csv_path), "--html", str(html_path)],
        cwd=sandbox, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=15, check=False,
    )

    assert completed.returncode == 0, completed.stderr
    with csv_path.open(encoding="utf-8", newline="") as handle:
        row = list(csv.DictReader(handle))[0]
    assert row["benchmark_suite"] == "ifeval"
    assert row["primary_score"] == "81.5"
    assert row["ifeval_instruction_accuracy"] == "88.2"
    assert row["evaluated_items"] == "541"
    capabilities = (html_path.parent / "report-capabilities.html").read_text(encoding="utf-8")
    assert "ifeval-recipe@def456" in capabilities
    assert "81.5" in capabilities


def test_unsupported_logs_do_not_start_recipe(sandbox: Path) -> None:
    write_recipe(sandbox, "actions", actions_log=True)
    action_log = sandbox / "actions.log"
    for flag in ("--logs", "--follow", "--unknown"):
        result = run_lab(sandbox, "up", "actions", flag, env={"ACTION_LOG": str(action_log)})
        assert result.returncode != 0
        assert not action_log.exists()


def test_guide_dispatches_explicit_recipe_without_running_lifecycle(sandbox: Path) -> None:
    recipe = write_recipe(sandbox, "guided", actions_log=True)
    with (recipe / "recipe.sh").open("a") as stream:
        stream.write('\nrecipe_guide() { printf "guide:%s\\n" "$NAME"; }\n')
    log = sandbox / "actions.log"
    result = run_lab(sandbox, "guide", "guided", env={"ACTION_LOG": str(log)})
    assert result.returncode == 0, result.stderr
    assert result.stdout == "guide:guided\n"
    assert not log.exists()
    write_recipe(sandbox, "no-guide")
    result = run_lab(sandbox, "guide", "no-guide")
    assert result.returncode != 0 and "has no guide" in result.stderr


def test_report_preserves_renamed_history_without_merging_configuration_hashes(sandbox: Path) -> None:
    old_name, name = "model-vllm-nvfp4-mtp", "model-vllm-author"
    rows = []
    for index, (hash_value, score) in enumerate((("old-hash", 80), ("new-hash", 90))):
        run_id = f"run-{index}"
        report = sandbox / "results" / "raw" / f"{run_id}.md"
        report.write_text(
            f'- **Run ID**: `{run_id}`\n- **Final Score**: **{score}**\n',
            encoding="utf-8",
        )
        rows.append({
            "recipe": name, "original_recipe": old_name if index == 0 else "",
            "recipe_hash": hash_value, "tool_eval_run_id": run_id,
            "engine": "vllm", "model": "org/model", "benchmark_profile": "tool-agent",
            "source": "historical-source", "result_path": str(report.relative_to(sandbox)),
        })
    catalog = sandbox / "results" / "index.jsonl"
    catalog.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    assert not (sandbox / "recipes" / name).exists()

    completed = run_lab(sandbox, "report")

    assert completed.returncode == 0, completed.stderr
    with (sandbox / "results" / "runs.csv").open(encoding="utf-8", newline="") as handle:
        runs = list(csv.DictReader(handle))
    assert [(row["recipe_hash"], row["original_recipe"], row["tool_score"]) for row in runs] == [
        ("old-hash", old_name, "80"), ("new-hash", "", "90"),
    ]
    assert [row["result_path"] for row in runs] == [row["result_path"] for row in rows]
    assert all(row["source"] == "historical-source" for row in runs)
    with (sandbox / "results" / "comparison.csv").open(encoding="utf-8", newline="") as handle:
        comparisons = list(csv.DictReader(handle))
    assert len(comparisons) == 2
    assert {row["recipe_hash"] for row in comparisons} == {"old-hash", "new-hash"}
    assert old_name in (sandbox / "results" / "report-runs.html").read_text(encoding="utf-8")


def test_list_aligns_long_names_and_keeps_only_source_and_status(sandbox: Path) -> None:
    long_name = "qwen38-flash-next-125b-a6b-vllm-community-example"
    write_recipe(sandbox, long_name, status_body="return 0")
    write_recipe(sandbox, "short")

    completed = run_lab(sandbox, "list", "--source")

    assert completed.returncode == 0, completed.stderr
    lines = completed.stdout.splitlines()
    assert lines[0].split() == ["RECIPE", "SOURCE", "STATUS"]
    assert all(line.index("test-suite") == lines[0].index("SOURCE") for line in lines[1:])
    assert all(line.split()[0] in {long_name, "short"} for line in lines[1:])
    assert "org/" not in completed.stdout
