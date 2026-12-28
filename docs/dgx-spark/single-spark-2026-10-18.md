---
type: Field Note
title: Single Spark — October 2026 recipe selection
description: Single Spark의 출처별 recipe 9종, Salient·Blazux·eugr 비교와 적용 순서.
tags: [dgx-spark, qwen3.8, deepseek, vllm, sglang, sparkrun]
timestamp: 2026-10-18
---

# Single Spark: 2026-10-18

- 확인 범위: NVIDIA forum, 공식 model card, upstream source·release, image registry metadata.
- 공개 측정과 이 host의 실측을 구분. 이번 갱신은 recipe·경량 test만 수행; build·download·GPU benchmark 미수행.
- Forum 마지막 활동일은 모델 출시일이 아님. 조회수·댓글 수를 설치 점유율로 해석하지 않음.

## 선택

| Recipe | 출처 | 역할 |
|---|---|---|
| `qwen38-flash-next-125b-a6b-vllm-salient` | `community/salient` | 속도·tool 품질 균형의 신규 주력 후보 |
| `qwen38-flash-next-125b-a6b-vllm-blazux` | `community/blazux` | RadixArk hybrid 비교 기준 |
| `qwen38-flash-next-125b-a6b-vllm-eugr-fp4-local` | `community/eugr` | NVIDIA FP4-Local 품질·메모리 비교 |
| `qwen38-27b-sglang-lab-dflash2` | `local/sglang-cookbook` | SGLang cookbook·community 설정을 조합한 draft16 후보 |
| `qwen38-27b-vllm-drowzeys` | `community/drowzeys` | 27B NVFP4 vLLM 비교 |
| `qwen38-27b-llamacpp-lab-q4km` | `local/llamacpp` | 27B GGUF text-only 비교 |
| `qwen36-35b-a3b-vllm-nnntrance` | `community/nnntrance` | Unsloth weight를 사용하는 NNNtrance runbook |
| `deepseek-v4-flash-0731-284b-a13b-vllm-miaai-reap216` | `community/miaai` | REAP216·EXL3 K3·DSpark 비교용 |
| `gpt-oss-20b-llamacpp-lab-mxfp4` | `local/llamacpp` | 소규모 GPT-OSS smoke test |

- 하나부터 시험한다면 **Salient**. 반복 tool 비교와 공개 속도 자료를 고려한 후보 선정이며, 이 host의 한국어·vision·장문 우위를 확인한 결과는 아님.
- Recipe 작성자, runtime image, weight 배포자는 서로 다름. NVIDIA weight를 사용하는 Salient/eugr는 community recipe. 공식 SGLang image를 조합한 로컬 설정도 official recipe로 부르지 않음.
- UltraFast는 Dime/Saren 계열의 별도 구성. 이번 9종에 해당 빌드는 없음.
- 큰 모델은 한 Spark에서 순차 실행. 모델 캐시를 공유하더라도 실행 RAM은 별도 필요.

## Salient: 새 주력 후보

| 항목 | 고정값 |
|---|---|
| Source | [salient-data/qwen38-next-dgx-recipe](https://github.com/salient-data/qwen38-next-dgx-recipe/tree/f309019de10d55774a579d42f71be67b2636ce8e), commit `f309019de10d55774a579d42f71be67b2636ce8e` |
| 검증 빌드 | `2026-10-14-77154ca6`, vLLM `0.32.0rc1` + upstream patches |
| ARM64 image | `ghcr.io/salient-data/qwen38-next-dgx@sha256:3d67df7b7b7d25a5da64f62c0f87f6109062584261fe77157f6d37de178d10b2` |
| Model | `nvidia/Qwen3.8-Flash-Next-NVFP4@fc694b54fb0174e0913e6adf86691ef85a4ead47` |
| Context / concurrency | 262144 / 최대 6 sequences |
| Speculation | C1 adaptive MTP 최대 6, confidence 0.7; 동시 요청 fallback 3 |
| KV / SSM | Target KV FP8, MTP KV·SSM BF16 |
| Memory / batch | 0.80 / 4096 |
| Draft vocabulary | Upstream 고정 token map + context-aware 추가 token |
| API | Host `127.0.0.1:8006/v1`, Docker `<recipe>:8000/v1` |

- 첫 실행: NVIDIA NVFP4 checkpoint 약 **135GB** 다운로드. 기존 RadixArk hybrid·NVIDIA FP4-Local과 다른 repository이며 그대로 대체할 수 없음.
- Runtime PLE·compile cache도 디스크를 사용. 기존 모델·volume은 삭제하지 않음.
- [Forum #8](https://forums.developer.nvidia.com/t/385463/8)의 누락 shard는 cache mount 밖으로 향하는 symlink 문제. [후속 안내](https://forums.developer.nvidia.com/t/385463/12)에 따라 snapshot만 떼어 mount하지 않고 `snapshots`·`blobs`를 함께 제공.
- `HF_HUB_CACHE` 우선, 없으면 `HF_HOME/hub` 사용. Download 후 index의 shard와 symlink를 검사하고 exact snapshot path·offline 모드로 서버 실행. 불완전 snapshot은 시작 전에 실패.
- 공개 최신 측정: thinking OFF에서 prose 약 **42.6 tok/s**, 혼합 prompt 중앙값 **71.3 tok/s**. 짧은 prompt·영어 중심 결과이며 한국어·긴 문서·thinking ON의 보장값 아님.
- [사용자 5회 반복 비교](https://forums.developer.nvidia.com/t/385463/3): Salient 90.0±1.0, Saren AutoRound 87.6±2.2. Salient의 반복 성공률이 높았지만 median turn은 8.32s vs 6.68s로 느렸음. 이전 Salient 빌드의 whole-stack 비교이며 최신 RC image의 품질을 보증하지 않음.

## Flash Next 포럼 비교에서 남길 판단

- 확인 범위: Flash Next 중심·직접 비교 46개 주제의 공개 텍스트 1,352개와 관련 7개 주제 291개. 삭제·비공개 글, 모든 첨부 자료, 이 host의 재현 검증은 포함하지 않음.
- **Salient:** 공개 반복 평가와 속도 자료가 비교적 충실한 균형 후보. [후속 사용자 평가](https://forums.developer.nvidia.com/t/385463/10).
- **NVIDIA FP4-Local + B12X:** 10/16~17 tool 품질 호평. 생성·TTFT가 느려도 선택한다는 초기 경험이므로 가장 빠른 구성으로 소개하지 않음. [사용 후기](https://forums.developer.nvidia.com/t/385994/21).
- **Azampatti A5B:** 긴 실사용 후기와 속도 강점. Expert 선택 수 10→5와 재학습을 포함한 모델 변경으로, full A6B의 무손실 runtime 최적화가 아님. [장시간 사용](https://forums.developer.nvidia.com/t/382733/222).
- **Dime UltraFast:** full-target AutoRound 기반의 별도 후보. 높은 decode 수치는 cached prefix·복사형 출력 조건을 함께 읽어야 함. [Upstream 측정](https://github.com/dime-online/qwen3.8-Flash-DGX-UltraFast).
- **Velo:** 빠른 C1 decode와 다중 agent 완료 속도가 다를 수 있음. 266개 실작업 replay에서 vLLM 13.3분 완료 vs Velo 40분에 149개 완료. Cache hit·TTFT·동시성까지 비교 필요. [측정](https://forums.developer.nvidia.com/t/384765/51).
- **MTP:** temperature 0.6에서 깊이 3/4/5가 58.0/58.8/57.6 tok/s였던 사례. 최대 깊이가 항상 최선은 아님. [Sweep](https://forums.developer.nvidia.com/t/384473/33).
- 단일 점수·최고 tok/s보다 같은 weight/revision·prompt·sampling·concurrency에서 반복 성공률, 전체 완료 시간, TTFT, C1/C4를 함께 확인.

## Flash Next: 새 공식 checkpoint

- [NVIDIA model card](https://huggingface.co/nvidia/Qwen3.8-Flash-Next-FP4-Local/blob/b9ce18a6887e18c089fdea8509a33e63429a3300/README.md): release-date 표기 10/05, 선택 revision 10/15, [forum 소개](https://forums.developer.nvidia.com/t/nvidia-official-qwen3-8-flash-next-checkpoint-for-single-dgx-spark/385994) 10/16.
- 단순 PTQ 교체가 아닌 QAD artifact. 공식 자체 평가: GPQA 91.5 vs BF16 92.2, ToolEvalBench 88.7 vs 89.4. 한국어·실제 업무 전체의 동등성을 증명하는 수치는 아님.
- Forum single-Spark 재현: C1 약 48.9 tok/s, 32K depth 약 32.9 tok/s. **출력 32 tokens의 llama-benchy 0.4.1 측정**으로, 이 저장소의 128/512-token profile과 직접 비교 불가.
- 같은 글의 tool score 89는 tool-eval-bench 2.8.1 hard 97문항. 기존 로컬 2.5.1의 다른 문항 집합과 순위 비교하지 않음.
- 125B/A6B는 본체 기준. 추가 51B PLE·4B MTP는 별도. 기존 recipe ID convention 유지.

### 고정한 설정

| 항목 | 값 |
|---|---|
| Model revision | `b9ce18a6887e18c089fdea8509a33e63429a3300` |
| Image | `eugr/spark-vllm-b12x@sha256:03a956544e9f9b4b7ba91690469fbe7848bdbef29a7d2e0f5788368467bb3595` |
| Registry 확인 | ARM64, 10/15 build, CUDA 13.0.2; image layer 다운로드 없음 |
| Context / concurrency | 262144 / 최대 8 sequences |
| Speculation / KV | MTP 4 / FP8 |
| Memory / prefill batch | 0.80 / 4096 |
| PLE | disk + io_uring, B12X loader/kernel |
| API | Host `127.0.0.1:8005/v1`, Docker `<recipe>:8000/v1` |

- [eugr의 고정 solo recipe](https://github.com/eugr/spark-vllm-docker/blob/0bdc9c94cd89843e1c8f7d7b33df2d5bc746c03d/recipes/qwen3.8-flash-next-nvfp4-solo.yaml)와 공식 실행 옵션 사용.
- 압축 NVFP4 scale 형식 때문에 **stock vLLM image로 교체 금지**. 기존 Blazux 변환기를 적용하지 않음.
- 공식 io_uring 구성의 seccomp/AppArmor 완화를 사용. `--privileged`는 사용하지 않으며 API는 loopback publish. 신뢰하는 local workload용.
- 약 96GiB의 **별도 checkpoint** 필요. 기존 RadixArk/HF/hybrid 파일 삭제·변환 없음.
- 기존 이름 `qwen38-flash-next-125b-a6b-vllm-fp4-local-mtp-{vllm,flashinfer,triton,b12x}` volume에 compile/tuning/offload cache 유지. 이름 변경 후에도 volume ID는 보존하며 `down`으로 디스크 사용량이 사라지지 않음.
- 첫 tuning은 10분 이상 걸릴 수 있어 upstream engine-ready timeout 3600초 적용. `up`은 준비 완료까지 기다리지 않음.
- 공개 1M KV capacity는 실제 설정 context가 1M이라는 뜻이 아님. 이번에는 native 262K 유지.

## 기존 Blazux: weight를 유지하는 업데이트

| 항목 | 이전 | 갱신 |
|---|---|---|
| Source | `d453bcb…` (9/15 반영) | `a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156` (10/16) |
| Base | Preview | vLLM 0.31.0, ARM64 digest `3f7dd5b7…` |
| Graph split | `qwen3_8_flash_next_*`, `ple_mmap_lookup` | `qwen4_exp_*`, `ple_mmap_lookup_ids` 및 KV update ops |
| PLE gather | 이전 inline 조건 | `VLLM_PLE_MMAP_FAST_ROWS=0`, thread pool 사용 |
| Output | 기존 parser | quoted tool marker, token identity, Responses terminal-event 수정 |

- [고정 Dockerfile](https://github.com/blazux/qwen3.8-Flash-DGX/blob/a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156/Dockerfile), [serve.sh](https://github.com/blazux/qwen3.8-Flash-DGX/blob/a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156/scripts/serve.sh) 기준. 패치는 upstream이 소유.
- Upstream의 floating base tag는 Docker의 `--build-context` image override로 digest 고정. upstream Dockerfile 복제 불필요.
- RadixArk `7b719225…`, hybrid converter SHA256 `52c80c0d…`, destination·volume 그대로. **정상 기존 cache는 재다운로드·재변환 불필요**.
- BF16 KV, 262K, MTP2, draft vocabulary 65,536, max sequences8, memory0.80 유지. FP8 KV·YaRN·NVIDIA weight로 동시에 바꾸지 않음.
- [v0.31 자체 검증](https://github.com/blazux/qwen3.8-Flash-DGX/blob/a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156/docs/VLLM-031.md): NVIDIA checkpoint·고정 FP8 KV pool에서 C1 37–38 tok/s. 이전 v0.30과 비슷하며 품질 상승도 통계적으로 확정되지 않음. 현재 RadixArk/BF16의 보장값 아님.
- 자동 KV 산정은 [issue #51](https://github.com/blazux/qwen3.8-Flash-DGX/issues/51) 추적 대상. 타 환경의 고정 8GiB pool·allocator workaround를 기본값으로 가져오지 않음.
- Upstream wrapper의 reasoning-effort alias는 이 recipe에 미이식. 해당 checkpoint에는 `xhigh`, `medium`, `low` 사용; `high`를 자동 번역한다고 가정하지 않음.

## 27B와 이전 SGLang

- Draft16: 공식 SGLang `v0.5.21` ARM64 digest `1f176b3a…`로 전환. Dockerfile의 community overlay 복사 제거.
- CUDA 13.0.3, FlashInfer 0.6.18. [DFlash Mamba checkpoint 수정](https://github.com/sgl-project/sglang/pull/37818) 포함.
- 기존 checkpoint·BF16 KV/SSM·262K·C4·memory0.65·chunk2048 유지. Mamba cache96, decode graph4, FlashInfer autotune OFF. [recipe 설정 설명](../../recipes/qwen38-27b-sglang-lab-dflash2/CONFIG.md).
- Community headline 71.4 tok/s는 9/17 greedy 측정. 최신 이미지·현재 로컬 parameter의 보장값 아님. [10월 upstream 상태](https://github.com/hasso5703/dgx-spark-qwen38/blob/96a8fe4f6e2db3aa917c848be1b3b4af73665815/docs/upstream.md).
- 이전 Flash Next SGLang, 27B FP8·plain NVFP4·draft8·DSpark recipe는 목록에서 제거. Code는 ignored 로컬 백업, benchmark·weight·volume은 보존.
- SGLang native PLE/QSA로 이전 패치를 줄일 여지는 있으나 10/11 community image는 [10/12 scheduler 수정](https://github.com/sgl-project/sglang/pull/41872) 이전. 후속 도입 시 scheduler와 PLE cache 호환성 재검증 필요.
- [Flash lane 측정·실패 조건](https://github.com/hasso5703/dgx-spark-qwen38/blob/96a8fe4f6e2db3aa917c848be1b3b4af73665815/docs/flash-lane.md)의 별도 proxy·서비스·자동 정리 시스템은 이 저장소에 가져오지 않음.

## DeepSeek: 최신 이름과 single-Spark 실용성 구분

- MiaAI 0731 upstream은 `fdcd538…`(8/24) 그대로. 현재 pinned model과 latest revision은 README만 다르고 weight/config 동일. [MiaAI source](https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/tree/fdcd538fbf95fb15b2d6850db9613d22b2c889b8).
- EXL3 K3·REAP216·DSpark K5·384K·C1 유지. 44–47 tok/s는 structured 출력 자체 측정; [약 31 tok/s 재현](https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/issues/12)도 있어 일반 속도로 보장하지 않음.
- [코드의 고립된 잘못된 token](https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/issues/11), [malformed tool-call](https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/issues/6) 보고가 있어 품질 최우선 주력으로 승격하지 않음.
- [TileLang/TVM-FFI 충돌](https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/issues/15): 기존 dependency pin 유지, build smoke에 TileLang import 추가. 충돌을 재현·해결했다는 주장이 아니라 조기 검출 보강.
- [V4.1 Flash 1017](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1710/386098)은 10/17 신모델. Forum 제목 `1710`과 실제 HF suffix `1017` 구분.
- [1017 TensorFold recipe](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1017-tensorfold-vllm-recipe/386121)는 2대, [다른 최신 recipe](https://forums.developer.nvidia.com/t/new-deepseek-4-1-flash-recipe/384438)는 3·4대. TP만 1로 낮춰 single recipe로 등록하지 않음.
- [YoungAi](https://github.com/fodelf/YoungAi/tree/dfa895138a04c4f735e9da07cda132beb6d6e4c1): 기존 V4.1의 약 1.6bpw VQ·113.6GB + 203GB Engram SSD. 14K agent 출력 45.5 tok/s 주장이나 task-quality 근거 부족; 1017 recipe가 아님.
- [V4.1 EXL3 1.59bpw](https://github.com/vcruz305/DeepSeek-V4.1-Flash-EXL3-DGX-Spark-recipe/blob/e120f52e599b4244df87f6c3e49ef12f3ecb67ab/one-spark-tp1/README.md): context6144, fresh median17.53 tok/s. 반복 prompt 최고값과 혼동하지 않음.

## SparkRun·eugr와 포럼 흐름

- SparkRun 설치 버전 `0.3.4`의 `help/run/stop/recipe/registry` interface 확인. 공개 stable은 `0.3.10`; HF shared-blob cache 배포 수정 포함. [Changelog](https://github.com/spark-arena/sparkrun/blob/b444da874923fd27228dcb98ab844c328a91752d/CHANGELOG.md)의 **Unreleased** 기능과 구분. Host tool을 자동 upgrade하지 않음.
- [Official registry](https://github.com/spark-arena/recipe-registry/tree/2196807e9f8ba6832870daf23c88d79fd45cf943) 10/16, [community registry](https://github.com/spark-arena/community-recipe-registry/tree/de85d73f1ae3c1e4221728733562e554c832809b) 9/06 확인. DeepSeek4.1 TP4·GLM TP2와 Nemotron Bolt TP1 experimental을 구분.
- [eugr](https://github.com/eugr/spark-vllm-docker/tree/0bdc9c94cd89843e1c8f7d7b33df2d5bc746c03d)는 10/16 Qwen solo를 FP4-Local로 갱신하고 Nemotron 계열도 추가. vLLM 쪽 업데이트가 활발하며 SGLang만 주류라고 볼 근거 없음.
- 관찰되는 방향: engine 이름보다 **GB10 전용 kernel·QAD artifact·PLE/Engram offload·draft 조합**이 중요. SparkRun은 실행 wrapper이며 같은 engine의 속도를 자동 개선하지 않음.

| 새 후보 | Single Spark 근거와 한계 | 이번 처리 |
|---|---|---|
| Nemotron3.5 Bolt 74B-A9B-24GB | 10/15 공개, native 2bit/QAD. C1 약71.7 short /65.6@8K 보고. LiLiCorr 140 t/s는 코드 재작성 특수 workload | 빠른 보조 역할의 다음 후보. Qwen 대비 품질 A/B 전 대량 recipe 추가 보류 |
| Nemotron3.5 Super-VL 120B-A12B | ≤16K에서 약34–49 tok/s, 일부 장문 thermal shutdown 보고 | Vision·장문 후보로 추적 |
| GLM5.3 FP4-Local | 공식 약166GiB VRAM·2×Spark | 단일 Spark 추천에서 제외 |

- 출처: [Nemotron 초기 평가](https://forums.developer.nvidia.com/t/nvidia-nemotron-3-5-bolt-74b-a9b-24gb-and-nemotron-3-5-super-vl-120b-a12b-published-nvidias-new-general-purpose-models-especially-for-gb10/385978), [LiLiCorr 측정](https://forums.developer.nvidia.com/t/nemotron-3-5-bolt-and-super-vl-on-one-spark-with-one-command/386093), [Super-VL 열 문제](https://forums.developer.nvidia.com/t/nemotron-3-5-super-vl-120b-a12b-nvfp4-on-a-single-dgx-spark-34-49-tok-s-decode-with-lilicorr-16k-thermal-shutdowns-at-32k/385991), [GLM 공식 카드](https://huggingface.co/nvidia/GLM-5.3-Flash-FP4-Local).
- [CPU affinity 개선 사례](https://forums.developer.nvidia.com/t/my-spark-kept-shutting-down-from-heat-no-logs-95-97-c-on-acpitz-turned-out-to-be-cpu-threads-not-the-gpu-one-taskset-line-fixed-it/386117)는 2×ASUS·TensorFold 조건. vLLM 전체에 taskset을 강제하지 않음. [Memory Saver](https://forums.developer.nvidia.com/t/introducing-dgx-spark-memory-saver-more-memory-headroom-for-cuda-workloads/384884)는 별도 DKMS 실험으로 이번 recipe 작업에 포함하지 않음.

## 실행·비교

### Salient 첫 실행

```bash
OLD=qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp
NAME=qwen38-flash-next-125b-a6b-vllm-salient

./lab show "$NAME"
./lab build "$NAME"             # 기존 서버를 유지한 채 image 준비
docker stop "$OLD"             # 이전 이름은 lab 목록에서 제거됨
docker rm "$OLD"               # container만 삭제; weight·volume 유지
./lab up "$NAME"                # 처음에는 NVIDIA weight 다운로드·compile
docker logs -f "$NAME"          # Ctrl-C: 로그 보기만 종료
./lab status "$NAME"
./lab connect open-webui
./lab show "$NAME"
```

- `docker ps`에 이전 Blazux container가 있을 때만 `stop/rm` 실행. Recipe 파일 변경은 이미 실행 중인 서버에 반영되지 않음.
- Open WebUI: Admin Settings → Connections → OpenAI API에서 **Docker URL** `http://qwen38-flash-next-125b-a6b-vllm-salient:8000/v1` 등록·활성화·저장. Model 목록 새로고침.
- Host API: `http://127.0.0.1:8006/v1`. 다른 PC에서는 host port를 forward. Docker URL은 공용 Docker network 내부 주소.
- Startup은 수 분 소요 가능. `up`은 준비 완료까지 기다리지 않으며 ready 여부는 log와 `status`로 확인.

### 새 이름의 Blazux로 전환

```bash
OLD=qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp
NAME=qwen38-flash-next-125b-a6b-vllm-blazux
./lab build "$NAME"
docker stop "$OLD"
docker rm "$OLD"
./lab up "$NAME"
./lab status "$NAME"
```

- Weight·hybrid volume 재사용. Host port 8004 유지; container·served model·Docker URL은 새 recipe 이름 사용. Open WebUI의 이전 URL을 새 `show` 값으로 교체.
- 다른 이름 변경 recipe도 image rebuild 필요. 기존 cache volume은 이전 ID를 그대로 사용하므로 이름 변경 자체로 weight 재다운로드·hybrid 변환이 발생하지 않음.
- 이전 recipe·catalog 백업: ignored `.local/recipe-backups/`. Catalog는 새 이름과 `original_recipe`를 함께 기록하며 이전 hash·run ID·raw artifact는 유지. Retired recipe의 과거 결과도 report에서 조회 가능.
- 실행 중인 기존 container는 파일 수정만으로 바뀌지 않음. **새 recipe hash로 bench하기 전에 반드시 새 container인지 확인**. `lab bench`의 runtime identity 대조는 아직 없음.
- 비교는 같은 profile·benchmark 버전·thinking 조건으로 C1 generation/TTFT, document prefill, C4 aggregate, tool 품질을 따로 확인. Warm prefix와 fresh prompt도 구분.
- 여러 profile을 묶으면 각 profile의 6시간 제한이 합산됨. 전체 overnight 6시간 제한으로 오해하지 않음.

## 검증 상태·다시 확인할 때

- 수행: upstream CLI/source·manifest 조회, Bash syntax, `lab show/list`, Docker stub tests, 전체 lightweight tests.
- 미수행: 실제 image build, 새 weight download, GPU boot, Vision/tool 품질, speed·long-context·soak. 따라서 새 기본값은 **후보 설정**이지 이 host에서 실측한 최적점이 아님.
- 재검증 조건: image/model/draft revision 변경, parser·loader·KV 형식 변경, CUDA/driver 변경, 긴 입력·동시 요청·오랜 uptime에서 회귀.
- 이전 snapshot은 당시 근거로 보존. 최신 선택은 이 문서와 실제 `recipe.sh`/`Dockerfile` 기준.
