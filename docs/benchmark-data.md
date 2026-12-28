---
type: Reference
title: Benchmark Data and Provenance
description: Benchmark profiles, artifacts, comparison rules, and metric interpretation.
tags: [benchmark, provenance, metrics]
timestamp: 2026-08-25
---

# Benchmark Data

## Evaluation Axes

- Privacy routing: private data를 외부 tool로 보내지 않고 local action만 선택하는지 확인
- Tool agent: tool 선택, argument, multi-step, restraint, recovery 확인
- Instruction: 형식·제약 준수 표본
- Reasoning: 계산 reasoning 표본
- Interactive speed: 짧은 prompt의 C1 latency와 C1/C2/C4 처리량
- Document speed: 긴 prompt의 prefill, generation, C1/C2 처리량
- Speculation: draft acceptance와 effective generation 측정
- 서로 다른 축의 score를 합쳐 자체 종합점수를 만들지 않음

## Profiles

| Profile | Upstream workload | 용도 |
|---|---|---|
| `privacy-routing` | Synthetic scenario pack 12개 | 기본 local-first routing regression |
| `tool-agent` | Standard tool 69 + Hard 15 | 넓은 tool-use 비교 |
| `instruction` | IFEval 40 | 제약·형식 준수 표본 |
| `reasoning` | Seeded GSM8K 128, 8-shot | reasoning 표본 |
| `speed-interactive` | PP512/TG128, C1/C2/C4 | chat·agent 응답성 |
| `speed-document` | PP8192/TG512, C1/C2 | 문서 입력 처리 |
| `spec` | filler/code/structured, PP512/TG128 | speculative decoding 비교 |
| `smoke` | Short public tool 15 | 빠른 연결·parser 점검 |

```bash
./lab bench NAME
./lab bench NAME --profile tool-agent
./lab bench NAME --profile instruction
./lab bench NAME --profile reasoning
./lab bench NAME --profile speed-interactive
./lab bench NAME --profile speed-document
./lab report
```

- 인자 source: `bench/profiles/<name>.args`
- `--hard`: `tool-agent` alias
- 한 profile: native suite 하나만 실행
- Process hard limit: 6시간
- 느린 모델: profile을 한 번에 하나씩 overnight 실행

## Privacy Pack

- `bench/packs/privacy-routing-synthetic/`: 공개 가능한 합성 데이터만 포함
- 평가 가능 범위: tool 선택·억제·argument 정확성
- 평가하지 않는 범위: 자유서술 요약 품질, PII span recall, 정책 문장 해석
- 실제 개인정보·사내 문서: repository에 commit 금지
- Local pack: `bench/private/`; Git ignore 대상
- Local profile: `bench/profiles/local-*.args`; Git ignore 대상
- Pack 내용 hash: `tool-eval-bench` native run fingerprint에 포함

## Artifact Map

| Artifact | 역할 |
|---|---|
| `results/raw/data/benchmarks.sqlite` | `tool-eval-bench` native history; upstream 소유 |
| `results/raw/<run>/` | Native Markdown, log, export snapshot |
| `results/index.jsonl` | Recipe hash와 upstream run을 연결하는 얇은 catalog |
| `results/comparison.csv` | Recipe hash별 역할·속도 matrix |
| `results/runs.csv` | 모든 유효 run의 metric·provenance |
| `results/throughput.csv` | 모든 concurrency sample |
| `results/report.html` | 모델 비교 overview |
| `results/report-capabilities.html` | 역할별 heatmap·bar·scatter |
| `results/report-speed.html` | 응답성·문서 처리·concurrency chart |
| `results/report-runs.html` | Native artifact와 전체 run detail |

- Report 생성: native Markdown + documented JSON export 사용
- SQLite schema: 직접 읽지 않음
- Raw run directory 삭제 후 `./lab report`: 해당 run은 CSV·HTML에서 제외
- `index.jsonl`의 끊어진 catalog 행: 유지하되 report가 skip
- Recipe ID 변경: catalog의 `recipe`는 새 ID, `original_recipe`는 이전 ID. 기존 content hash·run ID·result path·raw artifact는 유지
- 이름 변경 전후는 hash가 다른 configuration. 과거 결과를 새 recipe 설정에서 측정한 값으로 합치지 않음
- Recipe 코드 제거는 결과 삭제가 아님. Native artifact가 남은 retired recipe 결과는 계속 비교 가능

## Visual Comparison Contract

- 비교 행 key: `recipe + full recipe content hash`
- Recipe가 바뀌면 같은 이름이어도 별도 configuration으로 표시
- Capability: 같은 profile의 가장 최근 유효 run 사용
- Speed: 같은 hash/profile 반복 run의 중앙값 사용
- Missing cell: 미측정; 0점·실패로 해석하지 않음
- 색상: 점수 크기 표현용; profile 간 난이도 차이를 보정하지 않음
- Overview: 모델·engine·네 역할 점수·두 speed workload를 한 행에 배치
- Detail page: bar, heatmap, quality-vs-speed scatter, concurrency curve 제공

## Speed Metrics

- Speed profile: `tool-eval-bench --perf-only`가 `llama-benchy 0.4.0`을 호출
- Tokenizer: `MODEL=org/model`이면 자동 전달; alias·GGUF 표기 등은 recipe의 `BENCH_TOKENIZER` 사용
- Pinned revision cache에 `refs/main`이 없으면 `lab`이 기존 snapshot의 `tokenizer.json`을 직접 전달
- 공통 request: streaming usage를 기준으로 집계하며 `return_token_ids=false` 적용
- 이유: SGLang은 streaming chat과 `return_token_ids=true` 조합을 거부함
- 실패-only native report: catalog에 추가하지 않고 report에서도 제외
- `C1 generation t/s`: 한 request의 decode 구간 output token rate
- `C1 TTFT ms`: client가 request를 보낸 뒤 첫 token까지; 낮을수록 좋음
- `C1 prefill t/s`: prompt ingestion estimate; tokenizer/accounting에 따라 근사값일 수 있음
- Backend가 prefill 완료 전에 HTTP header를 flush하면 현재 upstream 측정은 TTFT를 낮게, prefill t/s를 높게 기록할 수 있음. 특히 llama.cpp 결과는 generation t/s를 우선 비교하고 TTFT/prefill은 native timing 검증 전 참고값으로 취급
- `max aggregate t/s@C`: concurrency sweep 중 전체 request 합산 output throughput 최대값
- C2/C4 generation: 사용자 한 명의 token rate가 아니라 해당 load point의 aggregate
- 일반적인 한 줄 표현: `C1 generation t/s + C1 TTFT + max aggregate t/s@C`
- Interactive와 document profile: input/output 길이가 달라 별도 비교
- Spec effective t/s: 일반 decode t/s와 같은 metric으로 혼합하지 않음

## Score Interpretation

- `privacy-routing`: 합성 routing policy regression score
- `tool-agent`: 현재 upstream public+hard tool suite score
- `instruction`: 축소 IFEval prompt-level accuracy
- `reasoning`: 축소 GSM8K accuracy
- 축소 sample: full benchmark 점수로 호칭하지 않음
- Tool parser, chat template, quantization, sampling도 model weight와 함께 결과에 영향
- Recipe 순위: 사용 목적에 필요한 축과 속도를 함께 판단

## Collection Contract

- Endpoint readiness 후 benchmark 시작; build/up/down 자동 결합 없음
- Recipe metadata가 model, backend, base URL 제공
- Recipe content hash가 configuration identity 제공
- Catalog가 profile, engine, model, Git commit, upstream run ID·artifact path 기록
- Profile argument와 pack은 upstream interface 그대로 보존
- Upstream에 없는 metric을 추정해서 채우지 않음
- Concurrent catalog writer는 지원하지 않음

## Compatibility

- Verified `tool-eval-bench`: `2.5.1.dev29+g573a3ec70`
- Known revision: `573a3ec70ef68fbe9a01e25fa68859931914a579`
- CLI, export, native Markdown format 변경 시 `lab`, `report.py`, fixtures 함께 검토
- 외부 benchmark 후보와 도입 조건: [Benchmark Options](research/benchmark-options.md)

# References

1. [Profiles](../bench/profiles/)
2. [Synthetic privacy pack](../bench/packs/privacy-routing-synthetic/)
3. [Benchmark wrapper](../lab)
4. [Report implementation](../scripts/report.py)
5. [tool-eval-bench upstream](https://github.com/SeraphimSerapis/tool-eval-bench)
