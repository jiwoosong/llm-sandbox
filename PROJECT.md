# PROJECT

Last reviewed: 2026-12-28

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

- CLI: `list`, `show`, `connect`, `build`, `up`, `status`, `bench`, `down`, `report`
- Recipe contract: `NAME`, `MODEL`, `ENGINE`, `BASE_URL`, `build()`, `up()`, `down()`
- Recipe 방식: Docker, SparkRun, shell/source build, custom patch/command
- Benchmark owner: `tool-eval-bench`
- Recipe identity: Git commit이 아닌 recipe directory content hash
- Result catalog: `results/index.jsonl`; native result owner는 `tool-eval-bench`
- Comparison output: `results/comparison.csv`, `results/report.html`

---

## Current Alignment

Connection update reviewed: 2026-12-30

### Current Target

운영 방식이 다른 local LLM recipe를 안전하게 실행하고 benchmark 결과를 재현·비교할 수 있는 compact sandbox.

### Decisions

- [accepted] Recipe가 engine semantics와 lifecycle 구현을 소유
- [accepted] `lab`은 discovery, dispatch, readiness, hashing, benchmark와 명시적 client 연결을 담당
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
- [accepted] Host endpoint와 same-daemon container endpoint를 구분하고 serving container의 Docker launch·network 참가를 recipe가 소유
- [accepted] Docker client 연결은 `lab connect <container>`로 명시적으로 수행; `up`은 UI 자동 탐색이나 외부 container 변경을 하지 않음
- [accepted] Recipe ID는 `모델·규모-엔진-레시피출처[-변형]`; MoE total/active 규모를 포함하고 recipe 작성자·runtime image·weight 배포자를 구분
- [accepted] `SOURCE`와 `SOURCE_URL`로 원본을 표시; 공식 weight/image만 사용하는 로컬 설정은 official recipe로 표기하지 않음
- [accepted] Recipe 이름 변경 후에도 weight/runtime cache를 재사용하고 과거 hash·raw artifact는 보존
- [open] Fast serving 후보는 `docs/dgx-spark/index.md`가 가리키는 current snapshot을 기준으로 검증
- [open] 각 recipe의 runtime benchmark coverage와 best-known configuration 갱신

### Current State

- 전체 31개 레시피가 `lab connect <recipe> <info|opencode|hermes|pi>`로 접속 메타데이터와 일반 설치용 설정을 제공한다. 쓰기는 명시적 `--write`이며 기존 provider·기본 모델·symlink·native wrapper/Sync workflow를 보존한다. 연결 검사는 추론 없이 인증된 모델 목록만 조회한다. 서버 lifecycle·GPU 설정은 변경하지 않는다.

- `lab list`와 `status`는 각 레시피를 한 번씩 읽고, NVIDIA Sync는 각 단계가 완료되면 즉시 진행한다. DGX의 Mistral 5 Nano 일반판·Unbound와 Qwen4 Basalt는 캐시된 pack의 SHA-256을 검사한다. Flash Next Salient는 인덱스와 메타데이터의 SHA-256, 가중치 데이터 총 크기를 검증한다. 캐시가 완전하면 네 레시피 모두 다운로드 컨테이너를 생략한다.

- [한국어 복합 추론·법률 벤치](bench/ko-law/README.md)는 일반 추론 8문항과 법률·세법 8문항을 사용한다. 법률은 자료 미제공·필수 자료 제공·도구 검색을 비교하며 최초 응답과 한도 완화·추론 강화 재검증을 분리한다. 단일 Spark에서 Mistral Unbound·DeepSeek 1214·Flash Next의 공통 12문항 72회 및 추가 검증 18회를 실행했다.
- [한국어 연구·검색 벤치](bench/research/README.md)는 고정 자료 6문항, 실시간 논문·백과 검색 4문항, 추가 논문 탐색 4문항에서 근거 검색·열람·인용과 정답을 구분한다. [Mistral 5 Nano Unbound](recipes/mistral5-nano-95b-a7b-basalt-lab-unbound/CONFIG.md)를 원본과 독립된 레시피로 관리한다.
- [DeepSeek V4.1 Flash 1214 JANGHT1.4](recipes/deepseek-v41-flash-1214-552b-a16b-janght-lab/CONFIG.md)를 단일 Spark에서 네이티브로 실행했다. 비전과 65,536토큰 KV 풀을 활성화하고, Mistral 5 Nano Basalt·Qwen3.8 Flash Next Salient와 한국어·도구·추론·이미지 판독을 비교했다. 현재 DGX의 기본 모델은 Mistral 5 Nano Unbound다.
- [단일 DGX Spark 조사](docs/dgx-spark/single-spark-2026-12-27.md)와 공개 설정 187개 정리. Qwen4, Mistral 5 Nano, Muse Glimmer 1.5, Hy4.1 Flash용 ARM64 레시피 8개 추가. Bash·BuildKit·오프라인 테스트를 완료했다. Mistral Basalt와 Muse vLLM은 단일 Spark에서 실측했다.
- `lab show`에서 출처 URL과 리비전을 확인하고, `lab connect`로 사용자가 지정한 Docker 클라이언트를 명시적으로 연결.

- DGX 레시피 23종과 별도 RTX 레시피 8종을 보관한다. NVIDIA Sync 모델 메뉴에는 DGX 레시피만 표시한다.

- [OpenCode 2.6.7](docs/access.md)을 DGX 사용자 계정 전역에 설치했다. NVIDIA Sync와 터미널이 같은 모델 설정을 사용하며, V2 PDF 변환과 Exa 검색을 Mistral Unbound에서 검증했다.
- OpenCode PDF: 생성 설정과 durable extra 설정 분리, PDF 첨부를 DGX에 저장해 text/page image로 변환, MCP 통신·추출 오류 수정; 합성 PDF의 텍스트·색상 인식까지 실제 검증

- NVIDIA Sync 앱 선택기: 모델 서버·OpenCode·bundled Ollama·Open WebUI를 선택해 시작/종료. 모델 메뉴는 준비·실행 / 상태·로그 / 종료로 유지. OpenCode는 model별 reasoning·sampling·token budget·workspace를 저장하고 API model에 자동 연결; 기존 번들 1.18.31의 요청은 모의 API로 검증했고 현재 2.6.7은 실제 DGX에서 검증했다.

- Lifecycle CLI, recipe contract, templates, 역할별 benchmark와 hash별 static 비교 report 보유
- 11/12 당시 Docker recipe 13종: 기존 9종에 Blazux MTP-fast·Qwen 27B Chisel·GLM 320B EXL3·Nemotron Bolt TensorFold 추가
- 11/12 공개 포럼·GitHub·registry 조사 반영: Salient 10/22 검증 빌드, eugr 11/02 B12X/allocator cap으로 갱신; weight·기존 cache 보존
- 11/12 당시 범용 주력 후보는 Salient, 최신 대형 비교는 Blazux MTP-fast/eugr/GLM, 속도 보조 후보는 Bolt·Chisel; local build·GPU·한국어/tool 품질·속도 검증 대기
- 기존 Blazux RadixArk와 DeepSeek 0731을 보존; DeepSeek 1017 다중 장비·극저비트 실험을 단일 장비 주력으로 승격하지 않음
- 사용하지 않는 이전 recipe는 로컬 백업 후 목록에서 제거; weight·runtime cache·과거 benchmark provenance 보존
- Fresh-clone setup, cache 정리, Docker client/Open WebUI 연결과 local·remote report 접근 안내 보유
- Docs에 serving concept, upstream compatibility, 날짜별 DGX forum 비교 근거 보존

### Next Checkpoint

단일 Spark에서 Qwen4 Basalt와 NVIDIA vLLM의 동일 한국어 도구 과제, Muse의 문서 추출, Mistral의 단일·동시 요청을 차례로 검증.


Salient를 명시적으로 build·up한 뒤 기존/최신 Blazux·eugr와 같은 한국어·코드·장문 tool workload로 순차 비교. GLM·Bolt·Chisel은 각 recipe의 메모리·quantization·draft 조건을 확인한 후 별도 평가. C1 생성·TTFT·C4 합산 처리량·반복 성공률을 함께 확인. Benchmark runtime identity 대조와 profile 묶음 전체 시간 제한은 후속 보강 대상.
