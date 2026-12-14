---
type: Research Note
title: RTX Basalt Runtime Pins
description: Single Ampere/Ada GPU recipes imported alongside the DGX Spark runtime.
tags: [research, rtx, basalt, runtime, compatibility]
timestamp: 2026-12-14
---

# RTX Basalt Runtime Pins

## Scope

확인일: 2026-12-14. ARM64 DGX Spark recipe는 그대로 유지하며 amd64 RTX recipe를 추가했다. Engine 설정을 shared schema로 변환하지 않고 각 recipe 디렉터리에 보관한다. 동일한 helper 내용도 recipe별로 두어 전체 behavior-affecting 파일이 기존 recipe content hash에 포함되게 했다.

| Target | Engine release | Archive SHA-256 | Admin port implementation |
|---|---|---|---|
| RTX 3090, `sm_86` | Basalt-Ampere `v0.7.2-ampere.1` | `c989145adca815ef335e10d0fd4f8f4d51c1ccdbe79199ac00032d23e052a88d` | Engine single port behind an inference-only Nginx gateway |
| RTX 4090, `sm_89` | Basalt-Ada `v0.7.3-ada.3` | `aff04e48abcf153a72fa21fbc38eb70c546a8363a3b47214ecdfe92850b2ce52` | Native inference/admin split, plus the same gateway boundary |

- Ada binary는 3090 단독 실행용이 아니다. Ampere fork는 standalone `sm_86`와 NVFP4 FP16-MMA 경로를 명시하며, hardware FP8가 필요한 pack/path와 구분한다.
- CUDA runtime `13.0.2-runtime-ubuntu24.04`, uv `0.13.10`, Nginx `1.30.9-alpine` image는 Dockerfile/Compose에서 digest로 고정했다. CUDA 13 host driver 기준은 580 이상이다.
- Linux release ELF는 glibc 2.38, GLIBCXX 3.4.32 이하를 요구한다. Ubuntu 24.04 runtime과 맞는다.
- Ampere release는 `requirements.txt`, Ada release는 `pyproject.toml`/`uv.lock`을 제공한다. 각 release의 원래 dependency 설치 방식을 사용한다.
- 모델은 `jesdga/Qwen4-35B-A3B-Basalt@fde27ca96fb02865c677d689a453ae23e826ddfb`, `Qwen4-35B-A3B-NVFP4.basalt`, 34,384,266,513 bytes, SHA-256 `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0`다.
- NVFP4는 4-bit 모델 포맷이며 GGUF의 Q3/Q4_K 이름과는 다르다. 같은 pack을 사용해도 GPU 세대의 execution path와 실측 속도는 다를 수 있다.
- OpenCode `2.5.1` linux-x64 archive SHA-256은 `44fb9fb3de611c98ea42a1f5b5fc016952044f69afafd392b86f867b64291def`다. 전용 `OPENCODE_CONFIG`와 standalone 실행으로 기존 background service 설정과 분리한다.

## Benchmark Adapter Compatibility

Repository가 고정한 `tool-eval-bench@573a3ec70ef68fbe9a01e25fa68859931914a579`의 `application/service.py`는 backend label을 `vllm`, `litellm`, `llamacpp` aliases, `sglang`, `gemini`로 제한한다. `basalt`와 `openai`는 거절한다. 이 버전의 `adapters/factory.py`는 non-Gemini URL에 같은 OpenAI-compatible adapter를 선택하므로 `BENCH_BACKEND=litellm`을 호환 label로 지정했다. 실제 runtime은 LiteLLM이 아니며 `ENGINE=basalt-ampere`/`basalt-ada`와 catalog engine 정보는 유지한다. Native tool-eval report의 backend label과 actual engine을 구분한다. 공통 도구 업그레이드는 이번 변경에 포함하지 않았다.

## Operational Findings

- Non-root 서버가 설정·totals를 쓰려면 `/data/cache`뿐 아니라 `/data`에도 UID/GID 소유권이 필요하다. 새 image와 기존 named volume 모두 초기화한다.
- Docker published port는 서버가 listen하기 전에 connection reset을 돌려줄 수 있다. TCP 연결 성공을 ready로 해석하지 않으며 gateway는 backend health dependency를 사용한다.
- Runtime config를 recipe 안에서 바꾸면 `down` → `up`으로 bind mount를 새로 만든다. 변경 후 recipe content hash가 달라진다.
- Private engine network와 shared client network를 분리한다. 여러 recipe를 동시에 띄워도 서로 다른 engine의 `basalt` DNS alias가 shared network에서 충돌하지 않는다.
- `down`은 컨테이너·프로세스의 GPU 자원을 해제하고 모델·상태 volume을 보존한다. `pause`는 VRAM 반환 수단이 아니다. Idle unload 중에도 다음 요청은 자동 로드를 유발한다.

## Validation Boundary

Lightweight tests는 두 recipe의 metadata source, explicit lifecycle dispatch, one-GPU selection, wrong-architecture rejection, generated client credentials, loopback binding, network isolation을 검증한다. 같은 고정 release를 별도로 검사하여 Ampere binary/config flags, mock server + actual Nginx의 401/404 및 SSE, OpenCode 2.5.1의 전용 config loading을 확인했다.

이 저장소의 Docker image build·GPU boot·3090 실기 추론·benchmark는 수행하지 않았다. 외부 4090 native baseline의 load/unload 속도는 이 Docker recipe의 benchmark result가 아니며 results catalog에 복사하지 않는다.

## Revalidation Triggers

Engine release, pack revision, CUDA/image digest, host driver major, GPU architecture, context/KV setting, proxy routes, OpenCode version을 바꾸면 해당 parser·runtime·benchmark를 다시 검증한다. 3090와 4090의 지연·throughput은 각각 실기에서 측정한다.

## Sources

- [Basalt-Ampere release](https://github.com/dunkman/Basalt-Ampere/releases/tag/v0.7.2-ampere.1)
- [Ampere GPU and precision support](https://github.com/dunkman/Basalt-Ampere/tree/ampere-sm86)
- [Basalt-Ada release](https://github.com/KurrynDev13/Basalt-Ada/releases/tag/v0.7.3-ada.3)
- [Pinned model pack](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/fde27ca96fb02865c677d689a453ae23e826ddfb)
- [CUDA compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html)
- [Compose GPU reservations](https://docs.docker.com/compose/how-tos/gpu-support/)
- [Pinned benchmark service](https://github.com/SeraphimSerapis/tool-eval-bench/blob/573a3ec70ef68fbe9a01e25fa68859931914a579/src/tool_eval_bench/application/service.py)
- [Pinned OpenAI adapter selection](https://github.com/SeraphimSerapis/tool-eval-bench/blob/573a3ec70ef68fbe9a01e25fa68859931914a579/src/tool_eval_bench/adapters/factory.py)
- [OpenCode 2.5.1](https://github.com/anomalyco/opencode/releases/tag/v2.5.1)
- [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve)
