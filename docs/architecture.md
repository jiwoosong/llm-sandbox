---
type: Architecture Decision
title: Local LLM Recipe Sandbox Architecture
description: Recipe lifecycle, ownership boundaries, and configuration identity.
tags: [architecture, recipe, lifecycle]
timestamp: 2026-09-01
---

# Architecture

## Flow

1. Recipe directory가 upstream serving configuration과 lifecycle을 보관
2. `lab`이 recipe를 검증하고 요청한 lifecycle 함수만 호출
3. Serving 동작은 Docker, SparkRun, source command가 직접 수행
4. `lab bench`가 준비된 endpoint와 `tool-eval-bench`를 연결
5. `report.py`가 catalog와 native artifact로 비교 결과 생성

## Ownership

| 대상 | Owner |
|---|---|
| Model, image, engine flags, ports, mounts, patches | `recipes/<name>/` |
| Discovery, validation, readiness, lifecycle dispatch, explicit client network attachment and agent configuration | `lab` |
| Recipe content identity와 run 연결 | `lab`, `results/index.jsonl` |
| Benchmark execution, native history, database | `tool-eval-bench` |
| Summary/throughput CSV와 static HTML | `scripts/report.py` |

## Decisions

- Recipe directory를 configuration과 실행의 단일 단위로 사용
- Engine argument를 공통 schema로 변환하지 않고 upstream 형태로 보존
- `build`, `up`, `bench`, `down`을 독립 command로 유지
- Recipe 전체 파일 내용과 executable bit를 hash에 포함
- Git commit은 provenance로 기록하되 configuration identity로 사용하지 않음
- Generated report는 재생성 가능; native benchmark artifact와 catalog는 원본 기록으로 취급
- Report 생성은 run-local Markdown/JSON artifact만 사용하고 upstream database를 읽지 않음
- `BASE_URL`은 host-side lifecycle과 benchmark 주소
- Docker client 주소는 recipe의 optional `CONTAINER_BASE_URL`로 제공
- `lab connect <container>`는 기존 client container를 공용 `llm-sandbox` network에 idempotent하게 연결
- `lab connect <recipe> <client>`는 recipe의 `client.json`과 host URL/served ID로 native agent 설정을 생성·명시적으로 병합. 엔진 arguments를 변환하거나 inference proxy를 추가하지 않음
- `up`은 UI container를 자동 탐색하거나 변경하지 않으며 `lab`은 proxy·service registry를 제공하지 않음

## Change Rule

- 새 abstraction보다 recipe convention 우선
- 공통 동작이 여러 recipe에서 반복될 때만 `lab` 변경 검토
- Upstream CLI와 result format 변경 시 installed help, official docs, lightweight tests 동시 확인

# Related

- [Project direction](../PROJECT.md)
- [Agent instructions](../AGENTS.md)
- [Benchmark data](benchmark-data.md)
