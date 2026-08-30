---
name: benchmark-recipe
description: Benchmark a ready serving recipe through the repository CLI and verify its provenance and comparison outputs. Use when measuring recipes, inspecting an existing benchmark record, regenerating the comparison report, or diagnosing benchmark orchestration failures.
---

# Benchmark Recipe

## Select the workflow

- New measurement: run the benchmark workflow.
- Existing result check: inspect provenance without requiring a live endpoint.
- Report refresh: regenerate comparison files without starting a benchmark.

## Run a benchmark

1. Read `AGENTS.md`, the selected `bench/profiles/<profile>.args`, and the target `recipe.sh`.
2. Confirm recipe identity and readiness:

   ```bash
   ./lab show <recipe>
   ./lab status <recipe>
   ```

3. Stop if readiness fails. Report the required `./lab up <recipe>` action instead of starting or rebuilding implicitly.
4. Confirm required environment variables without printing secret values. Use one benchmark writer at a time because `results/index.jsonl` is append-only.
5. Run exactly one requested measurement:

   ```bash
   ./lab bench <recipe> [--hard | --profile <name>]
   ```

   - Default: synthetic `privacy-routing` regression pack.
   - `--hard`: alias for the complete public `tool-agent` profile.
   - `--profile`: select exactly one suite from `bench/profiles/*.args`.
   - Every benchmark has a 6-hour process limit; a timed-out run keeps its log but is not indexed.

6. Verify the appended provenance record using the checks below.
7. Run `./lab report` only when comparison output is requested.

## Inspect provenance

1. Use `./lab show <recipe>` to obtain the current content hash.
2. Locate the requested or newest matching entry in `results/index.jsonl`.
3. Verify:
   - Recipe name and `recipe_hash` match the intended configuration.
   - `tool_eval_run_id` is present.
   - `result_path` exists under `results/raw/`.
   - Engine, model, profile, and timestamp are populated.
4. Preserve native artifacts and failure logs. Report missing or inconsistent fields without rewriting them.

- Existing record inspection: no live endpoint required.

## Refresh the comparison report

```bash
./lab report
```

- Check `results/comparison.csv`, `results/runs.csv`, `results/throughput.csv`, and `results/report*.html`.
- Confirm that one recipe content hash is one comparison row and missing profiles remain empty cells.
- Report missing metrics as missing; do not fill values manually.
- Indexed runs whose native `result_path` no longer exists are excluded.
- Do not start a new benchmark for a report-only request.

## Boundaries

- Run `build`, `up`, or `down` only when the user explicitly includes those lifecycle steps.
- Do not edit benchmark scores or throughput values by hand.
- Do not query the tool-eval SQLite schema. Use `tool-eval-bench` exports and recorded native result paths.
- Treat differing recipe hashes as different configuration identities.

Report the recipe identity, run ID, native result path, report paths, and any missing metric or failed readiness check.
