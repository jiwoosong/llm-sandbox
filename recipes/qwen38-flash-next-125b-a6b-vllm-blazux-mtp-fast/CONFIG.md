# Blazux MTP-fast, NVIDIA hybrid

- 확인: 2026-11-12. [Blazux 원본](https://github.com/blazux/qwen3.8-Flash-DGX/tree/d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b), 2026-11-04의 `mtp-fast` profile. Community recipe이며 NVIDIA는 weight 배포자다.
- vLLM 0.33.0의 upstream-pinned Docker digest와 Blazux patches를 source build한다. `build`는 image만 준비한다.
- `nvidia/Qwen3.8-Flash-Next-NVFP4@fc694b54fb0174e0913e6adf86691ef85a4ead47`: Salient와 원본 HF cache를 공유할 수 있다. 기존 RadixArk hybrid와 다른 checkpoint다.
- MTP3, full draft vocabulary, NVFP4 proposal head, Model Runner V2; target verifier head는 MTP proposal quantization의 대상이 아니다.
- FP8 KV 13 GiB, BF16 SSM, batch 16,384, C16, context 500,000 + YaRN factor4. C16은 500K context 16개가 동시에 들어간다는 뜻이 아니다.
- PLE NVMe mmap, thread pool32, deterministic QSA top-k, prefix cache, upstream Cortex-X5 affinity `5-9,15-19`. 다른 CPU 배치는 `LAB_CPUSET=`, 또는 적절한 CPU 목록으로 override한다.
- Upstream의 reasoning-effort alias(`high/max` → `xhigh`, `minimal` → `low`)를 고정 원본 template의 image-local 사본에 적용한다. HF cache의 template은 수정하지 않는다.
- Host `127.0.0.1:8007/v1`, Docker `<recipe>:8000/v1`, shared `llm-sandbox` network. `up`은 기존 container를 자동 교체하지 않는다.

## 공개 측정과 제한

[작성자의 동일 GB10 A/B](https://github.com/blazux/qwen3.8-Flash-DGX/blob/d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b/docs/VLLM-033.md): vLLM 0.32 MTP3 → 0.33 MTP-fast에서 sampled C1 35.1 → 42.6 t/s, C8 aggregate 111.6 → 128.3 t/s, cold 32K prefill 3,182 → 3,459 t/s. 동일 NVIDIA hybrid·500K·KV budget 조건이며 RadixArk BF16 recipe 또는 Salient의 다른 prompt 평균과 직접 순위 비교하지 않는다.

작성자는 tool·Responses·vision smoke와 263K/499K retrieval 통과를 보고했다. Retrieval 통과는 YaRN 확장 전체의 task 품질 보증이 아니다. 원래 262K를 넘는 장문과 16K batch의 peak memory는 별도 검증이 필요하다. 이 저장소에서는 image build·GPU boot·한국어·tool 품질·속도를 아직 검증하지 않았다.

## 실행과 보존

```bash
NAME=qwen38-flash-next-125b-a6b-vllm-blazux-mtp-fast
./lab build "$NAME"
# 다른 대형 서버를 명시적으로 종료한 뒤
./lab up "$NAME"
./lab status "$NAME"
./lab down "$NAME"
```

첫 `up`은 원본 약135GB와 추가 hybrid 변환 디스크 공간을 사용한다. CPU-only preparation에서 pinned snapshot을 내려받고 별도 volume으로 변환한다. 원본 index·weight는 변경하지 않는다. `down`은 원본 cache와 이 variant의 `$NAME-weights` volume을 보존한다. 기존 `qwen38-flash-next-125b-a6b-vllm-blazux` 및 과거 RadixArk volume은 그대로 유지된다.

재검증 조건: upstream/image/model revision 변경, converter checksum 변경, driver 변경, 장문·동시 요청·한국어에서 회귀.
