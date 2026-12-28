---
type: Field Note
title: Single Spark — November 2026 community recipe survey
description: 최신 포럼·GitHub·registry 조사와 단일 GB10용 recipe 선정, 고정 버전 및 검증 한계.
tags: [dgx-spark, qwen3.8, deepseek, glm, nemotron, vllm, tensorfold, sparkrun]
timestamp: 2026-11-12
---

# Single Spark: 2026-11-12

## 결론과 선정

**범용 주력은 Qwen3.8 Flash-Next Salient를 먼저 검증한다.** 기존 RadixArk Blazux를 즉시 버릴 근거는 없다. 최신 Blazux는 별도 NVIDIA MTP-fast 구성으로 추가하고, FP4-Local/eugr와 같은 workload로 비교한다. 속도 보조 모델은 Nemotron Bolt, 27B 신규 후보는 Chisel, 다른 대형 모델 비교는 GLM EXL3다. 최신 DeepSeek 이름만으로 단일 Spark의 속도·품질 우위를 확정할 수 없다.

이 선택은 공개 source와 작성자·사용자의 측정을 바탕으로 한 **후보 선정**이다. 이 host에서 새 구성의 build·GPU 기동·품질·속도를 측정하지 않았다. 서로 다른 테스트의 최고 tok/s를 합쳐 순위를 만들지 않는다.

| 처리 | Recipe | 용도와 핵심 조건 | Host port |
|---|---|---|---:|
| 갱신 | [`qwen38-flash-next-125b-a6b-vllm-salient`](../../recipes/qwen38-flash-next-125b-a6b-vllm-salient/) | 범용·tool 주력 후보; 10/22 검증 빌드, sparse draft·prefix cache 수정 | 8006 |
| 갱신 | [`qwen38-flash-next-125b-a6b-vllm-eugr-fp4-local`](../../recipes/qwen38-flash-next-125b-a6b-vllm-eugr-fp4-local/) | NVIDIA QAD checkpoint 품질·메모리 비교; 11/02 B12X + allocator cap | 8005 |
| 추가 | [`qwen38-flash-next-125b-a6b-vllm-blazux-mtp-fast`](../../recipes/qwen38-flash-next-125b-a6b-vllm-blazux-mtp-fast/) | vLLM 0.33, NVIDIA hybrid, MTP3, FP8 KV 13 GiB, C16, YaRN 500K | 8007 |
| 추가 | [`glm53-flash-320b-a18b-vllm-gitcommit90`](../../recipes/glm53-flash-320b-a18b-vllm-gitcommit90/) | EXL3 2.05bpw, DFlash2 K5, 262K, FP8 KV, C4 | 8010 |
| 추가 | [`nemotron35-bolt-74b-a9b-tensorfold-miaai`](../../recipes/nemotron35-bolt-74b-a9b-tensorfold-miaai/) | 24GB pack + LiLiCorr, TensorFold 1.1.6/libbolt, 262K, C16 | 8011 |
| 추가 | [`qwen38-27b-vllm-yuanlin2004-chisel`](../../recipes/qwen38-27b-vllm-yuanlin2004-chisel/) | Chisel NVFP4 + DFlash2 replay; 영어 draft vocabulary, 한국어 acceptance 미측정 | 8012 |

기존 RadixArk Blazux, SGLang DFlash2, drowzeys 27B, llama.cpp 27B/GPT-OSS 20B, NNNtrance 35B, MiaAI DeepSeek 0731은 비교 기준으로 보존한다. 변경하지 않은 pin을 최신 runtime이라고 소개하지 않는다. 기존 cache volume·실행 container·과거 benchmark hash와 raw 결과는 그대로 유지한다.

## 조사 범위와 근거의 강도

- [NVIDIA DGX Spark category](https://forums.developer.nvidia.com/c/accelerated-computing/dgx-spark-gb10/719)의 최신 7페이지, **중복 없는 210개 topic 목록**을 확인했다. 마지막 활동일 범위는 UTC 10/18~11/11. 이는 210개 전체 댓글을 정독했다는 뜻이 아니다. 모델·serving 관련 주제의 원문과 연결 GitHub를 추적했다.
- SparkRun official/community/Atlas registry와 eugr의 **모델이 명시된 YAML 147개 정의**를 재귀 열거했다(중복 변형 포함: eugr44, official45, community18, Atlas40). 아래 모델별 repository의 README·실제 launch 설정·commit·issue·공개 결과도 조사했다. 검색어는 DGX Spark/GB10, single/one/TP1, Qwen/DeepSeek/GLM/Nemotron, recipe/serving이다.
- [147개 정의 전체 CSV](recipe-catalog-2026-11-12.csv)에 repository·commit·원본 경로·model·runtime/image·선언된 TP/node/solo 조건·고정 source URL을 남겼다. 빈 칸은 원본 미선언이며 모든 행의 single-node 기동을 검증했다는 뜻이 아니다.
- 공개 GitHub 전체를 완전하게 열거할 수는 없다. 이 문서의 inventory가 확인한 범위이며 비공개·검색 미노출·삭제된 repository와 모든 fork는 포함하지 않는다.
- **공식 문서:** 지원 형식·checkpoint·CLI 계약의 근거. **작성자 측정:** 해당 조합·workload의 결과. **포럼 후기:** 재현 단서. 다운로드 수·별·조회수·댓글 수로 실제 설치 점유율을 추정하지 않는다.
- 최신 활동이 눈에 띄는 축은 Qwen Flash-Next의 draft/kernel/cache 개선, DeepSeek 1017의 다중 장비 serving과 극저비트 실험, Rust/Zig native engine이다. vLLM·SGLang·TensorFold·Velo·Hyperflare가 공존하며 한 engine이 모두 대체했다는 근거는 없다.

## Qwen Flash-Next: 기존 주력에서 무엇이 달라졌나

### Salient와 Blazux

[Salient `7432036e`](https://github.com/salient-data/qwen38-next-dgx-recipe/tree/7432036e7d549ed266d16832c43ea960f2cb7d55), 10/25의 검증 image는 **10/22-8e2beaa3**, ARM64 digest `d55a2740…`. 기존 NVIDIA NVFP4 `fc694b54…`와 cache를 유지한다. Per-batch sparse draft head와 prefix-cache 수정이 포함된다. 10/14 빌드에서 얻은 품질 점수를 새 빌드의 실측으로 옮기지 않는다. 상세 변경은 recipe의 `CONFIG.md`에 고정한다.

이 빌드의 작성자 C1 40개 mixed prompt 중앙값은69.3tok/s, prose41.0, C6 aggregate91.9다. [11/07 외부 사용자](https://forums.developer.nvidia.com/t/387384/8)는 Spanish/thinking ON/T0.2에서1K63~74,60K76~81tok/s와 C2/60분297요청 무오류를 보고했다. 60K의 출력2500-token 한도는 thinking만으로 소진되기도 했다. 짧은 smoke나 높은 decode만으로 유효한 답변 완료를 판단하지 않는다.

[Blazux `d5e0cbd1`](https://github.com/blazux/qwen3.8-Flash-DGX/tree/d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b), 11/04의 `mtp-fast`는 기존 RadixArk/BF16 KV/MTP2와 다르다. NVIDIA NVFP4 target을 hybrid로 준비하고 NVFP4 proposal head, MTP3, BF16 SSM, FP8 KV 고정 13 GiB, batch 16384, C16, YaRN 500K를 사용한다. Native 262K 이상의 문맥은 확장 설정이며 장문 품질 보증이 아니다. 새 hybrid volume을 사용하고 기존 converter·volume을 덮어쓰지 않는다.

작성자의 동일 조건 sampled 비교는 C1 35.1→42.6 tok/s, C8 aggregate 111.6→128.3, cold 32K prefill 3182→3459 tok/s다. 이는 upstream 비교 조합의 개선이며 기존 로컬 RadixArk recipe에 그대로 적용되는 증가율은 아니다.

### FP4-Local/eugr와 동일 장비 비교

[eugr `6430ce19`](https://github.com/eugr/spark-vllm-docker/tree/6430ce19343e5c406a3b9c65d2fc8a9f4bc672ba), 11/06의 solo recipe에 `PYTORCH_ALLOC_CONF=per_process_memory_fraction:0.8`가 추가되었다. 대응 B12X ARM64 image는 11/02 build, digest `19ab778d…`, CUDA 13.0.2/PyTorch 2.13.0이다. 구형 image에 환경 변수만 붙이지 않고 image와 함께 갱신했다. NVIDIA FP4-Local `b9ce18a6…`, MTP4, FP8 KV, 262K/C8, 기존 cache 이름은 유지한다.

[Fortunato `6aab1a55`](https://github.com/devopsfortunato/Qwen3.8-Flash-Next-FP4-Local-DGX-Spark/tree/6aab1a5589dfd0cd93cb0ffc8d50392cfaffa9b6)의 동일 Spark 비교는 선정에 유용하다. 그의 FP4-Local MTP3 구성, 패치 vLLM 0.32, Flare+MXFP8 head를 thinking OFF/T0로 비교했다. Prose C1 중앙값은 41.9/40.8/46.7 tok/s지만 C8 aggregate는 119.4/128.4/97.4다. Tool-eval 2.8.1 두 회는 89·90/88·87/88·89였다. 초기 Flare는 빠른 시작에 강점이 있으나 재전송 문서의 prefix reuse와 동시성에서 불리했다. 이 결과를 최신 Hyperflare HEAD나 이 저장소 eugr MTP4의 측정으로 사용하지 않는다.

### Qwen 관련 추가 inventory

| Source / 확인 commit | 단일 Spark 관찰·판단 |
|---|---|
| [Velo `438176b6`](https://github.com/sf-stav/veloGB10/tree/438176b68436295a0a9bbda11355e10dbf92be01), 10/28 | [포럼 v0.7.0](https://forums.developer.nvidia.com/t/384765) headline single 137 code vs TP2 186을 구분. C1 최고값과 agent 전체 완료 시간은 다른 지표. 추가 관찰 대상 |
| [Dime UltraFast `0c391a3e`](https://github.com/dime-online/qwen3.8-Flash-DGX-UltraFast/tree/0c391a3e74b6a775cfe248691ca7fd855b1876a5), 9/28 | AutoRound 별도 build. 기존 Blazux를 UltraFast로 이름만 바꾸지 않음. 반복/복사형 출력·prefix 조건을 보존해야 함 |
| [ursuciprian `b384f4a0`](https://github.com/ursuciprian/qwen3.8-flash-next-dgx-spark-tp-2/tree/b384f4a0e3ff0d563980befe52eb3e6964a5b6b1), 10/17 | TP1은 [별도 repository](https://github.com/ursuciprian/qwen3.8-flash-next-1x-dgx-spark)로 안내. GDN-MSE checkpoint/D3 draft의 다른 조합. TP2 수치를 single에 전용하지 않음 |
| [Chisel `0439649e`](https://github.com/yuanlin2004/chisel-spark-recipes/tree/0439649e09a325ffb5fdfaf6fbe06c8ce386f6fd), 11/04 | 27B 신규 추가. 속도와 네 가지 BF16 품질 비교의 thinking 조건이 다름; 아래 참고 |
| [hasso5703/alzeo `ebabb7c3`](https://github.com/hasso5703/alzeo/tree/ebabb7c3bae6cf566a226175ca78d37da5733bfe), 11/11 | 이전 dgx-spark-qwen38의 현재 목적지는 installer/control plane. 설정 근거만 참고하고 서비스 관리 시스템은 이 저장소에 수입하지 않음 |
| [DSpine forum](https://forums.developer.nvidia.com/t/feedback-on-tencent-s-dspine-with-qwen3-8-27b-on-dgx-spark/388396/3), 11/09 | sampled 출력 퇴행과 낮은 속도 보고. Cookbook DFlash2보다 일반적으로 우월하다고 채택할 근거 부족 |
| [drowzeys `047aa237`](https://github.com/drowzeys/keys-vLLm.0.27-Qwen3.8-NVFP4-MTP3-Single-DGX-Spark/tree/047aa237efa334fde70427629e59b6f9606ec21d), 8/17 | 기존 pinned MTP3 비교 기준 유지; 새로운 11월 recipe로 분류하지 않음 |

[Flash-Next+DFlash2 57tok/s 글](https://forums.developer.nvidia.com/t/387384)은 Blazux에서 파생한 roozich fork다. 같은 DFlash2 지원이 현재 Blazux에도 통합되어 있어 서로 독립된 검증 두 건으로 세지 않는다. 이번 기본 추가는 upstream MTP-fast이며 DFlash/1M 구성은 후속 후보로 남긴다.

[400-task thinking 연구](https://forums.developer.nvidia.com/t/388057)는 TensorFold0.6의 비공개 task 집합·단일 반복 결과다. 낮은 thinking/budget의 시간 대비 정답 이득은 평가 설계에 참고하지만 vLLM recipe 우승이나 모델 전체 순위를 입증하지 않는다. [11/08 Qwen template commit](https://huggingface.co/Qwen/Qwen3.8-Flash-Next/commit/812d96e10a0dd82b69d749e68693698cf6c36daa)은 response parsing과 assistant generation-mask metadata 변경이다. Weight 갱신이 아니므로 NVIDIA/RadixArk tokenizer를 통째로 교체하지 않았다. 도입하려면 pinned runtime에서 tool·thinking·vision history의 rendering/token/parser 일치를 먼저 검사한다.

## 새 모델·런타임의 실행 조건

| 후보 | 공개 결과와 조건 | 품질·운영 한계 |
|---|---|---|
| GLM-5.3 Flash / gitcommit90 | General23, EXL3 2.05bpw, K5: prose 29.9/code 40.1 tok/s. 유명한 64.1은 반복적인 structured 출력 | 320B/A18B 원형과 저비트 artifact를 구분. memory0.90는 upstream 값이며 다른 대형 서버와 함께 띄우지 않음 |
| Nemotron Bolt / MiaAI TensorFold | 10/27, sampled T1/top-p.95, thinking OFF, 출력256, 3회 중앙값: C1 prose71.8/code136.1. 서로 다른 prompt C16 aggregate264.4 | Native24GB mixed pack, LiLiCorr. 약51GB 초기 resident 보고. 한국어/tool 품질 우위는 미확정; 기본 server thinking ON의 완료 시간과 다름 |
| Qwen27B / Chisel replay | 최신 README interactive median65.1 tok/s. 이전42 headline과 구분 | 네 과제 BF16 대비99.3~101.2%는 thinking OFF 평가. 속도는 thinking ON medium. 영어 전용100,032-token draft vocabulary라 한국어 acceptance는 별도 검증 |

GLM은 [gitcommit90 `ddc28b11`](https://github.com/gitcommit90/glm-5.3-one-spark/tree/ddc28b11e10c0f40112506944b99fd1a79448379)의 현재 K5를 가져왔다. 제목의 K7을 복사하지 않는다. Target `51058cd5…`, image `ba6db054…`를 고정했다. Draft의 새 `6cc6c481…`는 이전 pin과 README 외 모든 blob이 동일하고 publisher license metadata가 갱신된 revision이다. [tpurtell `d5aff7a7`](https://github.com/tpurtell/single-spark-glm-5.3-flash/tree/d5aff7a79fe8613061bf7004d2ef8a4094ad42ea), [bemlerlabs `9564fc7f`](https://github.com/bemlerlabs/glm-5.3-flash-dgx-spark-dflash2/tree/9564fc7fd345d197706affc636000f0513682473), [0xSero](https://github.com/0xSero/GLM-5.3-Flash-DGX-Spark)도 조사했으나 비슷한 변형을 모두 중복 수입하지 않았다. NVIDIA GLM FP4-Local의 2대 요구를 **모든 GLM quant의 단일 장비 실행 불가**로 일반화하면 안 된다.

Bolt는 [MiaAI `6b064a31`](https://github.com/MiaAI-Lab/Nemotron-3.5-Bolt-TensorFold-DGX-Spark/tree/6b064a31dd47e4f959e9041d6129eb2bad830481), 11/01 source-build를 채택했다. TensorFold1.1.6와 libbolt가 필요하며 현재 공개 GHCR의 과거 tag를 최신 build로 혼용하지 않는다. Upstream source archive checksum·TF commit·Zig checksum·ARM64 base digest를 고정했다. `BOLT_NV4_FP4=1`은 prefill activation을 바꾸며 작성자가 perplexity 약0.8% 증가를 측정했으므로 무손실 최적화라고 부르지 않는다. 약23GiB target+1.3GB draft 외에 큰 PyTorch build image 공간도 필요하다.

## DeepSeek: 최신 모델과 실행 가능한 주력은 별개

- 기존 [MiaAI0731 `fdcd538f`](https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/tree/fdcd538fbf95fb15b2d6850db9613d22b2c889b8), 8/24가 여전히 upstream 최신이다. REAP216/EXL3 K3/DSpark K5/384K/C1을 보존한다. [이전 snapshot](single-spark-2026-10-18.md)의 코드 token·tool-call 오류 보고도 없어진 것으로 간주하지 않는다.
- [New Deepseek4.1 recipe](https://forums.developer.nvidia.com/t/new-deepseek-4-1-flash-recipe/384438)는 `christopherowen/spark-ds41f`의 TP3/4다. [1017 TensorFold 57text/92code](https://forums.developer.nvidia.com/t/386125)는 TP2다. [8대 결과](https://forums.developer.nvidia.com/t/387537)도 단일 추천에서 제외한다.
- [turboderp1017 EXL3 1.68bpw](https://huggingface.co/turboderp/DeepSeek-V4.1-Flash-1017-exl3/tree/1.68bpw)는 실제 single-memory 후보다. Download 약327GB에 Engram203GB가 포함되고 ExLlamaV3≥1.6.6가 필요하다. [사용자 후기](https://forums.developer.nvidia.com/t/388039/3)의20~40 decode/400 prefill/262K/MTP/vision은 정확한 pinned TP1 launcher·동일 workload 재현이 없는 상태여서 이번에는 실행 recipe로 승격하지 않았다.
- [Flash1017-Engine `c65fe967`](https://github.com/terox27/Flash1017-Engine/tree/c65fe9673e4e7a31b50c3124b2f2774d08523bb2), 11/06: 106GB/40~55tok/s는 설계 제안이다. 실제 full-expert NVFP4는 약2.32~2.57tok/s이고 144/384 expert pruning의14~17은 다른 품질 조건이다.
- [YoungAi](https://github.com/fodelf/YoungAi), [1017 restoration](https://huggingface.co/wenzhouwu/YoungAi-DeepSeek-V4.1-Flash-1017)은113.6GB 극저비트 복원 연구다. 약85.8% top1 agreement는 실제 업무 성공률85.8%가 아니다.
- [Strata](https://github.com/Niko1221/Strata/blob/main/docs/DGX_SPARK_LINUX.md)0.2.7.1은 ARM64 Spark 안내가 있다. DeepSeek2.00bpw257GB, 짧은 대화 기준13~18tok/s의 기본 설정은5/6 experts다. Full6 조건의17~23tok/s와 비교 조건이 다르며 장문·한국어 주력의 근거로 확대하지 않는다.
- [raspy135 `7eed4834`](https://github.com/raspy135/deepseek-v41-flash-dgx-spark-dual-adaptive/tree/7eed4834ff9371938c8b69ec2a4bf4902c89896a)는 현재TP2다. 이전 one-Spark 계산 오류가 있던 WIP 결과를 재사용하지 않는다.

## SparkRun·새 ecosystem·보존한 기준점

SparkRun 설치본은 **0.3.4**, 공개 stable은 [0.4.2](https://github.com/spark-arena/sparkrun/releases/tag/v0.4.2), release commit `593e3920…`, 10/26이다. Installed `--help`, `run`, `stop`, `recipe validate` 계약을 확인했다. Host tool은 자동 upgrade하지 않았다. Registry 모델 목록 전체와 실제 single-node 자격은 구분한다. 이 저장소는 Docker recipe로 필요한 명령만 수입하므로 새 SparkRun을 설치해야 이번 추가 레시피를 쓸 수 있는 것은 아니다.

0.4 계열은 shared-blob cache transfer, trailing command continuation, monitor/log/proxy, stop/relaunch inventory·SSH setup 검증 등을 개선했다. Serving kernel 자체가 빨라진다는 의미는 아니다. eugr README changelog는10/16에서 끝나지만 source는11/06까지21 commit이 더 있으므로 README 날짜만으로 갱신 여부를 판단하지 않았다.

| 확인 source | 이번 판단 |
|---|---|
| [SparkRun official registry `a2933625`](https://github.com/spark-arena/recipe-registry/tree/a2933625a65ba4a69774ca4e8fa89979dd4fd9b5), 10/17 | 45개 정의. single/cluster 구분, eugr·기타 author 출처 추적. Registry entry가 품질 보증은 아님 |
| [Community registry `de85d73f`](https://github.com/spark-arena/community-recipe-registry/tree/de85d73f1ae3c1e4221728733562e554c832809b), 9/06 | 18개 정의. GLM entry의 K7/구 draft metadata가 author 최신 K5보다 오래되어 직접 원본을 채택 |
| [Atlas registry `75e725d8`](https://github.com/Atlas-Inf/sparkrun-recipes/tree/75e725d8e0d8cc4855ebf3382b5598f969a6a734), 11/11 | 40 model recipes 중35 single-capable,5 multi-node metadata. 27B는 수치 검증을 명시하지만 Flash-Next는 작성자 비교에서 vLLM보다 느림. 설치0.3.4 validator와 metadata 비호환이 있어 YAML 무검사 수입 제외 |
| [Hyperflare `5fb495da`](https://github.com/NVIDIA/hyperflare-inference/tree/5fb495da8cae11ca49ffb766397fda1fc9211360), 11/11 | 이전 NVIDIA/flare-local-inference가 redirect. 공식 README도 research prototype으로 명시. Ignition에서 model core를 export한 뒤 Rust runtime으로 serving; 과거 Flare A/B를 최신 HEAD 보장값으로 전용하지 않음 |
| [NVIDIA playbooks `30883150`](https://github.com/NVIDIA/dgx-spark-playbooks/tree/30883150541743d580c9c347700c6ac99fc396d2), 10/23 | 64GB Spark Bolt 지원까지 추가. 이 조사는128GB single GB10 기준 |
| [NemoClaw `abe6cecc`](https://github.com/NVIDIA/NemoClaw/tree/abe6cecc39c878523808da87345d4cfc3f80a2c1), 11/11 | Super-VL single128GB는 experimental explicit profile,114688/C2/.70/MTP5. Agent platform 전체는 recipe 저장소에 추가하지 않음 |
| [SGLang0.5.23](https://github.com/sgl-project/sglang/releases/tag/v0.5.23), 11/02 | DFLASH·Mamba·Qwen PLE 수정 존재. GB300/H200 개선 수치를 GB10에 옮기지 않으며 기존0.5.21 comparison pin은 유지 |
| [llama.cpp `956591f4`](https://github.com/ggml-org/llama.cpp/tree/956591f4570aa6636895d90439892fef7c075b17), 11/11 | 현재 upstream 존재 확인. 기존 GPT-OSS20B/27B baseline은 이 목적의 새 성능 근거 없이 image만 교체하지 않음 |
| NNNtrance35B 원본 URL | 11/12 GitHub API·web에서404. 삭제/이동/비공개 원인은 확인 불가. 기존 local pin과 cache를 보존하고 최신 원본을 검증했다고 표시하지 않음 |

eugr의 다른 solo 후보는 Bolt/Super-VL LiLiCorr, Lightning DSpark, Qwen27B DFlash2, Gemma4 26B-A4B, GPT-OSS120B, QwenCoderNext, GLM4.7Flash 등이다. 최신 Qwen보다 우수한 품질·완료 시간의 동일 조건 근거가 없어 이번에는 inventory에 남겼다. Full DeepSeek4.1, GLM5.3 FP4-Local, Qwen397B, Step3.7Flash 등 cluster recipe는 active parameter 수가 작아도 TP만1로 바꿔 추가하지 않는다. [eugr mirror](https://github.com/spark-arena/eugr-recipes/tree/db0974bfe8996a5c2fb08624f8421158e68fcf68), 11/01보다 직접 원본11/06이 최신이다.

## 실행·비교와 재검증 조건

```bash
NAME=qwen38-flash-next-125b-a6b-vllm-salient
./lab show "$NAME"
./lab build "$NAME"
# 실행 중인 같은 recipe가 있을 때만 별도로 종료
./lab down "$NAME"
./lab up "$NAME"
./lab status "$NAME"
```

- 다른 큰 모델이 실행 중이면 해당 recipe를 명시적으로 종료한 뒤 순차 기동한다. 이 갱신 작업은 실행 중인 server를 교체하지 않았다.
- 갱신한 Salient/eugr도 **`./lab build <recipe>`를 먼저 다시 실행**해야 한다. 특히 eugr의 새 allocator key는 새 PyTorch image를 전제로 하므로 이전 local image로 `up`만 실행하지 않는다. 위 예시의 `NAME`을 eugr recipe 이름으로 바꾸면 같은 순서로 적용할 수 있다.
- Docker client는 기존처럼 `./lab connect <client-container>` 후 `show`의 Docker URL을 사용한다.
- 동일 benchmark 버전·문항·thinking·sampling으로 한국어, code, 반복 tool-call, 긴 문서를 비교한다. C1 generation/TTFT, C4 aggregate, cold prefill과 warm-prefix, 장시간 반복 성공률을 분리한다.
- 공개 결과의 tool-eval2.8.1/sixcat/자체 harness와 현재 로컬 tool-eval2.5.1 결과는 같은 점수표로 합치지 않는다. 이번 작업은 기존 결과 catalog/report를 재생성하거나 수정하지 않았다.
- Static validation과 Docker stub은 launch 계약을 검사한다. CUDA compile·memory fit·API 정확도·영상·500K 품질을 검증하지 않는다. 실제 runtime 검증은 `build`, `up`, `status`, `bench`, `down`을 따로 실행한다.
- 이번 검증: 13개 recipe의 Bash·`lab show/list`, 새 Python 파일 syntax, local 문서 링크, 전체 lightweight suite **105 passed**. 무거운 image build·weight download·GPU 실행은 미수행.
- 재검증 조건: model/draft/template revision, image digest, engine/kernel, driver/CUDA, KV/state dtype, context/concurrency, draft vocabulary 변경. 이 문서의 날짜를 넘긴 추천은 해당 source를 다시 확인한다.
