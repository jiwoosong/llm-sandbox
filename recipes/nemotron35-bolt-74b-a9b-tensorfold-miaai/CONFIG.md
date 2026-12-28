# Nemotron 3.5 Bolt / MiaAI TensorFold

- 확인: 2026-11-12. 출처 종류: 작성자 recipe·측정, NVIDIA model card, registry manifest.
- [MiaAI recipe](https://github.com/MiaAI-Lab/Nemotron-3.5-Bolt-TensorFold-DGX-Spark/tree/6b064a31dd47e4f959e9041d6129eb2bad830481): 2026-11-01 commit. TensorFold `eea9dc9c9c8b459c0a03de7f6fe0c6f4835d69ab` (1.1.6) + MiaAI libbolt.
- [Target](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB/tree/a326822af111290f2af5ac59ef4b5040347dabc4): 74B/A9B, IQ2_XXS experts + NVFP4 Mamba + Q8_0 attention, 약 23 GiB. [LiLiCorr](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-LiLiCorr/tree/4c6a5613b6d887194a3a5493e3a18a5b3930bb86) 약 1.3 GB.
- C16, 262144 context/stream, BF16 KV, FP32 Mamba state, 8 GiB prefix cache, lazy state, Q8 draft는 upstream 기본값. Startup 가용 메모리 55 GiB 확인; 16개 stream이 모두 262K를 채웠다는 뜻은 아님.
- `BOLT_NV4_FP4=1`도 upstream 기본값. 작성자는 prompt projection의 NVFP4 activation으로 perplexity 약 0.8% 증가를 측정. 원본 계산과 완전히 같은 최적화로 소개하지 않음.
- 작성자 10/27 측정: sampled C1 prose 71.8 / code 136.1 tok/s, 256 output, thinking OFF, 3회 중앙값. 서로 다른 prompt C16 aggregate 264.4 tok/s. 본 recipe는 thinking ON이 기본이므로 이 수치를 응답 완료 시간으로 보장하지 않음.
- 속도·메모리 보조 후보. Qwen Flash-Next 대비 한국어·tool·reasoning 품질의 직접 A/B는 없음.

## 로컬 적용

`build`는 upstream inline Dockerfile을 바탕으로 source compile만 수행한다. Upstream source archive SHA256, TensorFold commit, Zig checksum, ARM64 base digest를 고정했다. 현재 GHCR에 이 source revision의 대응 tag가 없어 이전 image를 최신 build로 표기하지 않는다. Build에는 큰 PyTorch base와 compiler dependency 다운로드가 필요하며 package resolver까지 완전 고정한 재현 빌드는 아니다.

`up`은 지정 target/draft를 받은 후 upstream checkpoint contract로 검증하고 offline exact snapshot path로 실행한다. HF `snapshots`와 `blobs`를 함께 mount한다. Upstream의 build/start 자동 결합·host network·자동 재시작 대신 이 저장소의 분리 lifecycle, loopback 8011, `llm-sandbox` network를 사용한다. 기존 serving container를 중지하지 않는다. HTTP image URL fetch는 upstream 기본대로 비활성이다.

```bash
NAME=nemotron35-bolt-74b-a9b-tensorfold-miaai
./lab show "$NAME"
./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"
# 사용 후 별도로 실행
./lab down "$NAME"
```

CLI 인자는 pinned `start.sh`/`scripts/config.sh`와 upstream build guide로 확인. 설치된 `tool-eval-bench bench --help`에서 backend가 보고서 label이며 wire format은 endpoint로 결정됨을 확인해 `ENGINE=tensorfold`를 유지한다. 일반 chat/quality 평가와 engine별 speculative metric 지원은 별개다.

검증 범위: source·manifest 검토와 lightweight checks. Image compile, weight download, GPU boot, API/tool/vision/long-context quality·speed는 미수행. Source/runtime/model pin 또는 driver 변경 시 build부터 순차 재검증한다.
