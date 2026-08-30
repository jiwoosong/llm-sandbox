---
type: Reference
title: DGX Spark Platform and Operations
description: Recipe 작성과 benchmark 해석에 필요한 DGX Spark GB10의 비교적 안정적인 특성.
tags: [dgx-spark, gb10, operations, serving]
timestamp: 2026-08-24
---

# DGX Spark Platform and Operations

## Scope

- 확인일: `2026-08-24`
- 대상: DGX Spark와 GB10 partner system에서 local LLM serving
- 목적: recipe와 benchmark에 영향을 주는 platform 조건만 기록
- 최신 model/runtime 평가는 [Forum Watch](forum-watch-2026-08.md)와 [Model Candidates](model-candidates-2026-08.md)에서 별도 관리

## Platform Facts

| 항목 | 의미 |
|---|---|
| CPU architecture | `aarch64`; x86_64 image와 wheel을 그대로 사용할 수 없음 |
| GPU architecture | Compute capability 12.1 계열(`sm_121`/`121a`); 다른 Blackwell용 kernel과 동일하다고 가정하지 않음 |
| Memory | 128GB unified memory. CPU, GPU weights, KV/state cache, CUDA graph, compiler workspace, page cache가 같은 pool 사용 |
| Memory monitoring | `nvidia-smi`의 framebuffer memory가 `N/A`인 것은 정상. `free`, `top`/`htop`, DGX Dashboard를 함께 사용 |
| Container GPU | 일반 recipe는 `--gpus all`. `systemctl daemon-reload` 뒤 device injection/NVML이 유실되는 알려진 문제에는 CDI가 fallback 후보 |
| Networking | GPUDirect RDMA는 미지원. ConnectX RoCE/NCCL multi-node 자체는 가능하지만 topology와 host-memory registration을 별도 검증 |

128GB에 weight가 들어간다는 사실만으로 빠르거나 안정적인 configuration은 아니다. Dense decode는 memory bandwidth 영향을 크게 받고, MoE active parameter 수, quantization kernel, KV/state cache, speculative acceptance가 실제 처리량을 바꾼다.

## Operating Rules

### Memory

- Host를 위한 UMA headroom 유지
- Weight 크기 외에 KV cache, CUDA graph, Mamba/GDN state, draft model, compile workspace 포함
- `gpu-memory-utilization`과 `mem-fraction-static`은 engine 의미 그대로 recipe에 보관
- 공통 memory abstraction이나 engine 간 자동 변환을 만들지 않음
- OOM은 process failure를 넘어 swap thrash 또는 host freeze로 이어질 수 있으므로 값 변경은 한 번에 하나씩 검증
- GPU UMA allocation은 cgroup/Docker memory accounting에 완전히 잡히지 않을 수 있으므로 container limit만 안전장치로 믿지 않음
- `down` 후 남는 weight/image/compiler cache는 [README의 storage 절](../../README.md#storage와-cache-정리)에서 확인 후 선택 삭제

### Reproducibility

- Image tag만이 아니라 가능한 경우 digest 기록
- Model과 draft model revision 고정
- Tool/reasoning parser, chat template, compatibility patch와 upstream commit 보존
- Recipe의 `SOURCE`와 검증 날짜를 운영 메모에 기록
- Floating nightly와 `latest`는 후보 검증용으로만 사용
- Bind cache의 owner가 root로 바뀌지 않는지 확인

### Readiness

- `./lab status`: process와 `/v1/models` 수준의 가벼운 확인
- `./lab bench`: 실제 generation probe 후 benchmark 실행
- `/health` 또는 model list의 200 응답만으로 scheduler와 tool path가 정상이라고 판단하지 않음
- Watchdog, 자동 restart, firmware recovery를 `lab`에 추가하지 않음
- Memory-heavy container에 Docker auto-restart를 기본 적용하지 않음. OOM 뒤 login 직후 freeze loop가 될 수 있음

### Host and Updates

- Benchmark 전 OS, kernel, NVIDIA driver, container image, OEM/SKU, firmware, power·clock·thermal 상태 확인
- Docker와 NVIDIA Container Toolkit 설치 후 작은 `--gpus all` smoke test 수행; Snap/Desktop 혼용 사례는 별도 점검
- Update 전 version snapshot과 복구 경로 확보
- Forum의 firmware rollback, clock cap, cache drop 명령을 일반 recipe로 승격하지 않음
- FE와 OEM 장비의 thermal 경험을 DGX Spark 전체 특성으로 일반화하지 않음

## Benchmark Conditions

- 동일 model의 base와 speculative recipe를 같은 `ISL/OSL`, sampling, context depth, concurrency로 비교
- Cold/warm cache와 prefix reuse 여부 구분
- Single-stream decode와 aggregate throughput 구분
- Streaming event 수를 token 수로 사용하지 않음
- Tool score와 throughput을 함께 확인
- Forum 수치는 방향 탐색용. 현재 image와 이 저장소 profile로 재측정 후 recipe 채택

세부 provenance와 metric 해석은 [Benchmark Data](../benchmark-data.md)를 따른다.

## Revalidation Triggers

- DGX OS, driver, firmware 또는 container toolkit 변경
- Runtime image, CUDA/FlashInfer/CUTLASS backend 변경
- Model·draft revision, quantization, parser/template 변경
- Context, concurrency, memory fraction, speculative setting 변경
- 60일 이상 지난 community workaround를 recipe에 반영할 때

## Sources

| Source | 종류 | 사용한 내용 |
|---|---|---|
| [DGX Spark GB10 FAQ](https://forums.developer.nvidia.com/t/dgx-spark-gb10-faq/347344) | NVIDIA 공식/staff | UMA monitoring, GPUDirect RDMA, topology |
| [DGX Spark Performance FAQ](https://forums.developer.nvidia.com/t/dgx-spark-performance-faq/359456) | NVIDIA 공식/staff | Benchmark와 platform 성능 해석 |
| [July 2026 Software Update](https://forums.developer.nvidia.com/t/dgx-spark-software-updates-july-2026-release/376736) | NVIDIA 공식, 2026-07-14 | UMA OOM 대응과 system update |
| [NVML loss and CDI fallback](https://forums.developer.nvidia.com/t/failed-to-initialize-nvml-unknown-error-running-nvidia-smi-in-a-docker-container-only-after-some-hours-days/352743) | NVIDIA engineering + community | Device injection troubleshooting |
| [UMA outside cgroup accounting](https://forums.developer.nvidia.com/t/dgx-spark-becomes-unresponsive-zombie-instead-of-throwing-cuda-oom/353752) | Community reproduction | Container memory limit의 한계 |
| [Docker auto-restart freeze loop](https://forums.developer.nvidia.com/t/dgx-spark-crashes-immediately-after-login-due-to-docker-container-auto-restart/359196) | Community report | OOM 뒤 auto-restart 위험 |
| [Docker package/runtime conflict](https://forums.developer.nvidia.com/t/a-software-update-removed-docker-now-i-am-unable-to-run-docker-with-gpu/358538) | NVIDIA staff + community | Docker CE와 GPU smoke test |
| [Thermal and firmware investigation](https://forums.developer.nvidia.com/t/dgx-spark-gb10-thermal-throttling-after-ec-uefi-updates-acpi-zones-96-97c-fans-not-ramping/377044) | NVIDIA 답변 + community, 2026-07 | OEM별 thermal 차이 |

- 모든 source 확인일: `2026-08-24`
- Community 수치와 처방은 공식 보증이 아니며 현재 환경에서 재검증 필요
