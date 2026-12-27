# PROJECT

Last reviewed: 2026-12-27

## Human Brief

### Intent

- Local LLM serving configuration을 recipe로 보관
- 서로 다른 engine·build·runtime 구성을 같은 lifecycle로 운영
- Token 속도와 tool/quality 성능을 동일한 benchmark로 비교
- 개인정보를 local에서 분류하고 외부 tool·model 반출 여부를 판단하는 역할 검증
- 문서·논문·코드·기술지원·정보구조화 작업에 맞는 모델을 역할별로 선택
- 검증된 configuration을 재사용 가능한 형태로 유지
- Upstream interface, runtime compatibility, 운영 중 확인한 시행착오를 재사용 가능한 지식으로 축적
- 사람과 coding agent 모두 빠르게 이해할 수 있는 작은 repository 지향

### Constraints

- Recipe 내부 구현은 자유롭게 유지하고 lifecycle interface만 통일
- 기존 Docker, SparkRun, serving engine, `tool-eval-bench` 기능 우선 사용
- 새로운 serving/runtime framework와 engine argument translation 금지
- Shell과 작은 Python utility 중심의 shallow implementation
- 문서와 agent scaffolding은 실제 반복 작업과 durable knowledge만 포함
- Research 문서는 확인 날짜·버전·출처·재검증 조건을 포함하고 raw 작업 로그는 저장하지 않음
- Heavy build, model download, benchmark lifecycle은 명시적으로 분리

### Specifics

- Lifecycle: `list`, `show`, `build`, `up`, `status`, `bench`, `down`, `report`
- Recipe contract: `NAME`, `MODEL`, `ENGINE`, `BASE_URL`, `build()`, `up()`, `down()`
- Recipe 방식: Docker, SparkRun, shell/source build, custom patch/command
- Benchmark owner: `tool-eval-bench`
- Recipe identity: Git commit이 아닌 recipe directory content hash
- Result catalog: `results/index.jsonl`; native result owner는 `tool-eval-bench`
- Comparison output: `results/comparison.csv`, `results/report.html`

---

## Current Alignment

### Current Target

운영 방식이 다른 local LLM recipe를 안전하게 실행하고 benchmark 결과를 재현·비교할 수 있는 compact sandbox.

### Decisions

- [accepted] DGX Spark ARM64와 RTX 3090/4090 amd64를 hardware-specific recipe로 구분하고 동일한 `lab` lifecycle로 운영
- [accepted] Recipe가 engine semantics와 lifecycle 구현을 소유
- [accepted] `lab`은 discovery, dispatch, readiness, hashing, benchmark 연결만 담당
- [accepted] Lifecycle command는 자동으로 결합하지 않음
- [accepted] Benchmark provenance는 recipe content hash와 native run을 연결
- [accepted] 기본 benchmark는 synthetic privacy-routing pack; `--hard`는 전체 tool-agent profile의 alias
- [accepted] Benchmark workload는 `bench/profiles/*.args`의 one-suite profile로 선택하고 upstream argument를 그대로 보존
- [accepted] Privacy·tool·instruction·reasoning·speed·spec 결과는 종합 점수로 섞지 않고 모델 matrix에서 별도 축으로 비교
- [accepted] 실제 개인정보 sample과 local profile은 ignored path에만 보관
- [accepted] 속도는 C1 generation/TTFT와 max aggregate throughput을 구분하고 반복 run 중앙값을 대표값으로 사용
- [accepted] Engine 공통 speed profile은 `tool-eval-bench --perf-only`와 `llama-benchy`를 사용
- [accepted] 각 benchmark는 6시간 hard limit을 적용하고, GSM8K·MMLU·IFEval은 느린 local model용 고정 축소 표본을 사용
- [accepted] Python CLI는 `uv tool install`, 일회성 개발 도구는 `uvx` 사용
- [accepted] Durable knowledge는 `docs/`의 최소 OKF bundle로 관리
- [accepted] Serving 이론과 용어는 `docs/concepts/`, 시점·version에 민감한 사실은 `docs/research/`와 `docs/dgx-spark/`로 분리
- [accepted] 구현에 필요한 upstream/runtime 조사는 `docs/research/`에 version-scoped note로 관리
- [accepted] DGX Spark ecosystem과 forum 관찰은 `docs/dgx-spark/`의 dated snapshot으로 관리
- [accepted] Host endpoint와 same-daemon container endpoint를 구분하고 Docker network 동작은 recipe가 소유
- [accepted] Recipe ID에 model family/version과 parameter 규모를 포함하며 MoE는 가능한 경우 total/active 규모를 함께 표기
- [open] Fast serving 후보는 `docs/dgx-spark/index.md`가 가리키는 current snapshot을 기준으로 검증
- [open] 각 recipe의 runtime benchmark coverage와 best-known configuration 갱신

### Current State

- [단일 DGX Spark 조사](docs/dgx-spark/single-spark-2026-12-27.md)와 공개 설정 187개 정리. Qwen4, Mistral 5 Nano, Muse Glimmer 1.5, Hy4.1 Flash용 ARM64 레시피 8개 추가. Bash·BuildKit·오프라인 테스트 완료, GPU 기동과 성능 검증 대기.
- `lab show`에서 출처 URL과 리비전을 확인하고, `lab connect`로 사용자가 지정한 Docker 클라이언트를 명시적으로 연결.

- Muse Glimmer 1.5 30B glimmer-turbo INT4+DFlash2 RTX 3090/4090 native CUDA recipe 추가; source/CPU-tree checks 완료, CUDA image·GPU benchmark 대기
- Muse Glimmer abliterated LoRA RTX 3090/4090 변형 추가; adapter hash/format·offline lifecycle 확인, CUDA 추론·품질·속도 검증 대기
- Muse 원본·abliterated 4개 recipe에 300초 자동 절전/요청 시 재로딩 설정; GPU VRAM 반환·재로딩 시간 실측 대기
- Muse 4개 recipe에 GPU vision + 512K + OpenCode 이미지 입력 후보 추가; memory-saving source/CPU checks 및 이미지 전송 확인, 실제 GPU 메모리 목표·비전 검증 대기

- RTX 3090 Basalt-Ampere / RTX 4090 Basalt-Ada Qwen4-35B-A3B NVFP4 recipe 추가; Docker GPU boot·runtime benchmark 대기
- Lifecycle CLI, recipe contract, templates, 역할별 benchmark profile 구현 완료
- Recipe content hash별 모델 matrix와 Capabilities·Speed·Runs static report 구현 완료
- 이전 benchmark artifacts를 비우고 새 profile contract로 결과 catalog 초기화
- Docker 기반 serving recipe와 lightweight orchestration tests 보유
- Qwen3.5 122B-A10B INT4+FP8+DFlash single-Spark recipe 추가; local runtime benchmark 대기
- Qwen3.8 Flash Next 125B-A6B SGLang NVFP4+MTP single-Spark recipe 추가; local build·runtime benchmark 대기
- llama.cpp MXFP4 smoke-test recipe 2종 image build 검증 완료; model boot·benchmark 검증 대기
- Fresh-clone setup, storage/cache cleanup, agent workflow 문서화 완료
- Docker recipe의 안정적인 container-client URL과 Open WebUI 연결 가이드 보유
- Project decision, benchmark contract, 구현 조사, DGX Spark dated snapshot을 compact knowledge bundle로 정리
- Precision/quantization, speculative decoding/MTP, serving memory를 학습용 concept note로 정리

### Next Checkpoint

단일 Spark에서 Qwen4 Basalt와 NVIDIA vLLM의 동일 한국어 도구 과제, Muse의 문서 추출, Mistral의 단일·동시 요청을 차례로 검증.

P0 recipe를 privacy/tool/instruction/reasoning/interactive/document profile로 측정하고 matrix coverage를 채움.
