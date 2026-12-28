# Chisel Qwen3.8-27B replay

- 확인일: 2026-11-12. 출처 종류: 작성자 recipe·raw results, 공개 image manifest, Hugging Face revision metadata. 로컬 GPU 검증은 미수행.
- 원본: [yuanlin2004/chisel-spark-recipes@0439649](https://github.com/yuanlin2004/chisel-spark-recipes/tree/0439649e09a325ffb5fdfaf6fbe06c8ce386f6fd/recipes/qwen3.8-27b). `chisel-passes/`와 `LICENSE.upstream`은 원본 그대로 보관. 별도 공통 plugin 시스템은 없음.
- Runtime은 원본이 측정한 Spark Arena/eugr ARM64 digest. Plugin은 build에서 설치하며 up에서 package를 수정하지 않음.
- Target은 원본 측정 revision `f0b7c9e722f5565102fff8481c99e4d86ae099c7`, draft는 `57697fc07c2f7e6475017afbba088caa6cce4a6c`로 고정. Draft weight SHA256 `8d464c9f597c41a2e8917c585454239be14f254592f114675fd9d5d5dbc92f4c`는 원본 측정 기록과 동일.
- 원본 TP1·262K·C4·batch16384·memory0.6·DFlash10·BF16 SSM·replay8·medium thinking을 유지. Text 전용으로 image/video 입력은 0개. Host loopback, Docker network, cache volume, revision pin만 저장소 convention에 맞춤.
- Draft revision은 [vLLM SpeculativeConfig.revision](https://docs.vllm.ai/en/v0.31.0/api/vllm/config/speculative/)으로 고정.

작성자 측정은 2026-10-15, driver 580.178.04, GPU 2,000MHz cap 조건. 25개 prompt·256 output·C1·greedy·medium thinking에서 median 65.1 tok/s, TTFT 241ms. 문장 대화와 긴 이야기의 token latency는 26.4–28.8ms로, JSON·code보다 느렸다. 16K C1은 약30 tok/s, C2 합산은 약58 tok/s. 이 저장소는 host clock을 변경하지 않으며 headline 속도를 보장하지 않는다.

GSM8K·IFEval·HumanEval·NarrativeQA의 BF16 대비 99.3–101.2%는 **thinking OFF** 평가이며, 네 과제의 차이 신뢰구간 모두 0을 포함한다. 한국어·tool correctness·장시간 운영의 입증이 아니다. 출처: [recipe와 측정 방법](https://github.com/yuanlin2004/chisel-spark-recipes/blob/0439649e09a325ffb5fdfaf6fbe06c8ce386f6fd/recipes/qwen3.8-27b/chisel-nvfp4-dflash2-replay.md).

100,032-token reduced draft vocabulary는 영어용이다. Target verification은 전체 vocabulary를 쓰지만 한국어 등에서는 acceptance와 속도가 낮아질 수 있다. 한국어 주력 전환 전 동일 profile로 기존 SGLang DFlash2와 비교한다.

재검증 조건: image·plugin·target/draft revision·parser 변경, replay capacity/동시성 변경, 한국어·장문·tool workload 적용. 실제 build·up·status·down과 upstream `chisel_passes.gdn_replay`의 GPU exactness 검사는 별도 runtime validation 범위다.
