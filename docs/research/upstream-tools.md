---
type: Research Note
title: Upstream Tool Interfaces
description: Version-scoped SparkRun and tool-eval-bench integration findings.
tags: [research, sparkrun, tool-eval-bench]
timestamp: 2026-08-23
---

# Upstream Tool Interfaces

## Verified Scope

| Tool | 확인 버전 | Python 요구사항 | 확인 방법 |
|---|---|---|---|
| SparkRun | `0.3.4` | `>=3.12` | Installed CLI help와 package source |
| `tool-eval-bench` | `2.5.1.dev29+g573a3ec70` | `>=3.11` | Installed CLI help, package source, native output |

- 확인일: 2026-08-23
- Project 공통 Python 기준: 3.12+
- Version 변경 시 아래 결론 재검증

## SparkRun Lifecycle

- `sparkrun run RECIPE_NAME`: registry name과 local YAML path 모두 입력 가능
- Local path가 직접 지정되면 registry lookup보다 우선
- 같은 unqualified name이 여러 registry에 있으면 ambiguity error 발생 가능
- `sparkrun recipe validate FILE`: local YAML preflight에 사용
- `--no-follow`: `run`이 log에 계속 attach되지 않게 함
- `--ensure`: 동일 workload가 이미 실행 중이면 성공으로 처리
- `sparkrun stop TARGET`: recipe 또는 cluster ID 사용
- 같은 recipe의 deployment가 여러 개면 cluster ID가 필요할 수 있음
- Port, served model, parallelism override가 workload identity에 관여하면 stop에도 같은 값 필요
- `sparkrun status`: 단일 recipe positional target을 받지 않음
- Sandbox의 recipe별 상태 확인: SparkRun output 해석 대신 `BASE_URL` probe 사용
- SparkRun YAML: upstream schema 그대로 보존; 별도 sandbox schema로 변환하지 않음

현재 template의 lifecycle 선택:

```bash
sparkrun run "$DIR/sparkrun.yaml" --ensure --no-follow
sparkrun stop "$DIR/sparkrun.yaml"
```

## tool-eval-bench Artifacts

- Native database 위치: process current working directory 기준 `./data/benchmarks.sqlite`
- Sandbox working directory: `results/raw/`
- Speed profiles: `--perf-only`를 통해 `llama-benchy 0.4.0` 사용
- `llama-benchy` prompt 구성 tokenizer: 단순 Hugging Face `MODEL`은 `lab`이 `--tokenizer`로 전달; 복합 model 표기는 `BENCH_TOKENIZER`로 명시
- SGLang 호환: `--benchy-args '--extra-body return_token_ids=false --no-results-on-fail'`
- 배경: 현재 legacy runner는 모든 streaming request에 `return_token_ids=true`를 보내며 SGLang chat endpoint가 이를 HTTP 400으로 거부
- Native report: output directory 아래 Markdown으로 생성
- Run ID: benchmark 실행 식별자; configuration identity는 recipe content hash가 담당
- JSON export: raw trace 또는 모든 run의 완전한 export가 아닌 leaderboard-style summary
- 현재 export 범위: 최근 최대 500개 row를 읽고 perf-only run 제외, model/config별 best score 선택 가능
- `tool-eval-export.json`: 새 run 하나의 전용 export가 아니라 export 시점의 database snapshot
- Exact run의 throughput·TTFT·concurrency: native Markdown report에서 확인
- 현재 `--perf-only` report 형식: `Mode: throughput-only`, `## Results` table. 이전 `perf-legacy`, `## Throughput Metrics` 형식도 report parser에서 함께 지원
- Report 결합: run 폴더의 export snapshot을 exact run ID로 결합하고 Markdown을 fallback으로 사용
- `lab report`: 저장된 artifact만 읽으며 export CLI나 native database를 다시 호출하지 않음
- SQLite 내부 schema: integration 또는 report input으로 사용하지 않음

## Integration Caveats

- `lab`과 `report.py`는 native Markdown의 run ID와 metric table 형식에 일부 의존
- Export 또는 Markdown 형식 변경 시 wrapper, report, fixture를 함께 검토
- `results/index.jsonl` append에는 lock이 없으므로 여러 `lab bench` writer를 동시에 실행하지 않음
- CLI option이나 file format은 기억에 의존하지 않고 설치 버전과 upstream 문서로 다시 확인

## Revalidation Triggers

- SparkRun version 또는 recipe schema 변경
- `tool-eval-bench` version, export schema, native Markdown table 변경
- `bench/profiles/*.args` 또는 scenario pack contract 변경
- `lab bench` working directory 또는 artifact 선택 방식 변경

# Sources

1. [SparkRun documentation](https://sparkrun.dev/)
2. [SparkRun recipe reference](https://github.com/spark-arena/sparkrun/blob/main/RECIPES.md)
3. [`tool-eval-bench` verified revision](https://github.com/SeraphimSerapis/tool-eval-bench/commit/573a3ec70ef68fbe9a01e25fa68859931914a579)
4. [Benchmark wrapper](../../lab)
5. [Benchmark profiles](../../bench/profiles/)
6. [Report implementation](../../scripts/report.py)
