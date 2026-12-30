# Project instructions

## Purpose

- Store local LLM serving configurations as readable recipes.
- Expose one lifecycle through `./lab`: `build`, `up`, `down`, `status`, `bench`, `report`; attach Docker clients explicitly with `connect`.
- Preserve upstream Docker, SparkRun, source-build, patch, and shell workflows inside each recipe.

## Ownership boundaries

- `recipes/<name>/`: model, engine, image, flags, ports, mounts, patches, and lifecycle implementation.
- `lab`: recipe discovery and validation, lifecycle dispatch, explicit Docker client attachment and native agent configuration, readiness checks, content hashing, benchmark invocation, and provenance catalog append.
- `bench/profiles/*.args`: one-suite `tool-eval-bench` profiles; no engine or benchmark abstraction.
- `bench/packs/`: upstream scenario packs; real private data belongs only in ignored local paths.
- `scripts/report.py`: model-centric CSV and static HTML generation from supported exports and native reports.
- `tool-eval-bench`: benchmark execution, native results, history, and database ownership.

Keep engine semantics in the recipe. Do not add a common schema that translates vLLM, SGLang, llama.cpp, or other engine arguments.

## Working rules

- Read `PROJECT.md`, `README.md`, `lab`, and the target `recipe.sh` before changing behavior.
- Use `docs/index.md` to load only the durable knowledge relevant to the task.
- Check the installed upstream CLI help and official documentation before changing integration flags or file formats.
- Treat `recipe.sh` as trusted repository code. Sourcing it must only define metadata, variables, and functions.
- Keep `build`, `up`, `bench`, and `down` independent. Do not add implicit lifecycle chaining.
- Use documented `tool-eval-bench` exports and native artifacts. Do not depend on its SQLite schema.
- Include all behavior-affecting files inside the recipe directory so the content hash captures them.
- Name recipes `<model-and-scale>-<engine>-<recipe-owner>[-<variant>]`; include total/active scale for MoE. Use the recipe author, not automatically the weight or image publisher.
- Set `SOURCE` to `community/<owner>`, `local/<reference>`, or `official/<upstream>`; use `official` only for an upstream-published recipe. Add optional `SOURCE_URL` for its source recipe or guide. Reserve build names such as UltraFast for the actual adopted build.
- Keep recipe provenance, runtime image, and model repository/revision distinct. Renaming a recipe must preserve existing weight/cache volume names; historical hashes and raw benchmark artifacts remain unchanged.
- Bind starter endpoints to loopback unless public exposure is an explicit recipe requirement.
- Keep `BASE_URL` host-readable. A Docker recipe that exposes `CONTAINER_BASE_URL` must join the shared `llm-sandbox` network; its Docker launch remains recipe-owned.
- Keep Docker client attachment explicit. Do not make `up` discover or mutate UI containers automatically.
- Agent connection metadata lives in recipe `client.json`; use per-request context and only enabled modalities. Keep native client writes explicit and preserve other providers/defaults. See `docs/agent-connections.md`.
- Pass secrets through environment variables. Never commit tokens or a populated `.env`.
- Preserve unrelated worktree changes.
- Avoid heavy image builds, model downloads, or GPU runs unless the task explicitly requires runtime validation.

## Project knowledge

- `PROJECT.md` Human Brief: user-owned intent; change only when the user changes the brief.
- `PROJECT.md` Current Alignment: update after material target, decision, state, or checkpoint changes.
- `docs/`: OKF knowledge bundle for durable facts and decisions, not task history.
- `docs/concepts/`: serving을 이해하는 데 필요한 비교적 안정적인 이론과 용어. 특정 image·recipe의 현재값은 넣지 않음.
- `docs/research/`: 구현에 직접 필요한 external interface, format, compatibility, failure/workaround만 version-scoped note로 보존.
- `docs/dgx-spark/`: 날짜에 따라 바뀌는 hardware ecosystem, model/runtime 상태, forum 관찰을 dated snapshot으로 보존.
- `docs/index.md`: 전체 knowledge 진입점. `docs/dgx-spark/index.md`: 최신 DGX snapshot pointer. `docs/concepts/`에는 별도 index를 두지 않음.
- Research와 field note에는 확인 날짜·버전·source 종류·재검증 조건을 기록. Forum 주장을 검증된 사실로 취급하지 않음.
- Raw command log, 작업 일지, 일회성 추측은 저장하지 않음.
- Keep responsibilities separate: README for usage, AGENTS for rules, Skills for procedures, docs for knowledge.
- Avoid duplicating the same guidance across these files.

## Commands

```bash
./lab list
./lab show <recipe>
./lab connect <client-container>
./lab connect <recipe> <info|opencode|hermes|pi> [--write] [--check]
./lab build <recipe>
./lab up <recipe>
./lab status [recipe]
./lab bench <recipe> [--hard | --profile <name>]
./lab down <recipe>
./lab report
```

- Add or update a recipe: use `$add-recipe`.
- Run, inspect, or report benchmarks: use `$benchmark-recipe`.

## Validation

Run the smallest relevant set, then the full lightweight suite before handoff.

```bash
bash -n ./lab
bash -n recipes/<name>/recipe.sh
./lab show <name>
uvx --from 'pytest==8.4.2' pytest -q
```

Additional checks:

- All recipes changed: run `bash -n` for each changed `recipe.sh` and `./lab list`.
- SparkRun YAML changed: run `sparkrun recipe validate <yaml>` with the installed CLI.
- Report code changed: run the report tests; do not read tool-eval SQLite directly.
- Runtime behavior changed: validate `build`, `up`, `status`, and `down` separately when the required hardware and downloads are in scope.

## Keep the project small

- Prefer a recipe convention, then a small shell change, then a small Python utility.
- Do not add an engine-argument abstraction, runtime framework, Docker orchestrator, plugin system, ORM, benchmark database, backend server, or web dashboard.
- Do not duplicate upstream SparkRun or `tool-eval-bench` functionality.
- Add dependencies only when the existing shell and Python standard library cannot keep the implementation clear.
