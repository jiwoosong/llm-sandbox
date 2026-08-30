---
name: add-recipe
description: Add or update a Docker, SparkRun, shell, or source-build serving recipe in this repository. Use when creating a recipe, changing its lifecycle or metadata, or importing an upstream serving configuration while preserving the repository contract.
---

# Add Recipe

## Workflow

1. Read `AGENTS.md`, the closest template, and one similar recipe.
2. Select the work mode:
   - New recipe: choose a name matching `^[A-Za-z0-9][A-Za-z0-9._-]*$` and copy the closest starter (`docker`, `sparkrun`, or `shell`). Include model family/version and parameter scale; for MoE, include total and active scale when known.
   - Existing recipe: read every file in the target directory and edit it in place. Do not copy a starter over existing files.
3. Inspect the current upstream CLI help or official build guide for every command being introduced. Preserve upstream flags and file formats.
4. For a new recipe, replace all starter model, port, image, and runtime values. For an update, preserve unrelated engine-specific settings and user changes.
5. Define the contract in `recipe.sh`:
   - Required metadata: `NAME`, `MODEL`, `ENGINE`, `BASE_URL`
   - Recommended metadata: `SERVED_MODEL`, `SOURCE`
   - Optional benchmark overrides: `BENCH_BACKEND`, `BENCH_TOKENIZER`
   - Required functions: `build()`, `up()`, `down()`
   - Optional function: `status()`
6. Keep sourcing declarative. Put builds, launches, downloads, patches, process control, and cleanup inside lifecycle functions.
7. Keep engine-specific flags in `recipe.sh`, `Dockerfile`, `sparkrun.yaml`, or the upstream script. Do not translate them into a shared schema.
8. Apply operational safeguards:
   - Bind starter endpoints to loopback by default.
   - Read tokens from environment variables.
   - Make `down()` tolerate an already-stopped workload when the upstream tool permits it.
   - Keep every behavior-affecting file inside the recipe directory.

## Validation

Run lightweight checks first:

```bash
bash -n recipes/<name>/recipe.sh
./lab show <name>
./lab list
uvx --from 'pytest==8.4.2' pytest -q
```

For SparkRun recipes, also run:

```bash
sparkrun recipe validate recipes/<name>/sparkrun.yaml
```

Run image builds, model downloads, or accelerator workloads only when runtime validation is part of the task. Keep lifecycle checks separate:

```bash
./lab build <name>
./lab up <name>
./lab status <name>
./lab down <name>
```

Report the files added, upstream source or version used, commands validated, and any runtime validation not performed.
