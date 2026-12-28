# MiaAI 단일 DGX Spark

- Source: [MiaAI](https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/tree/fdcd538fbf95fb15b2d6850db9613d22b2c889b8), 확인 2026-09-07.
- Target: 0xSero 3.0-bpw EXL3, REAP로 MoE scope당 256→216 experts. 이름의 284B-A13B는 pruning 전 원본 규모.
- Profile: 384,000 context, C1, DSpark K5/K64 draft, native 432-byte NVFP4 KV, memory 0.94.
- `MAX_NUM_BATCHED_TOKENS=8224`: upstream workspace 조건. Memory 절감을 위해 임의로 낮추지 않음.
- 기본 thinking=true, effort=max. 공개 44–47 t/s 측정과 요청 조건이 다르면 속도도 달라짐.
- Recipe source archive checksum, image digest, model revision 고정. 필요한 8개 overlay만 image에 설치.
- Upstream tool-call boot fix는 build 시 xgrammar 0.2.4 + transformers 5.13.1로 고정. Host Python 설치 불필요.
- Network: shared bridge + loopback port 8003. SSHFS, host 설정 변경, ablation, 자동 재시작은 적용하지 않음.
- 최초 `up`: source download → TP1 coalescing → checksum 검증 → K64 draft 생성 → upstream selftest → serving.
- Runtime data는 revision별 directory에 저장. 이후 revision 변경 때 이전 TP1/draft 재사용 방지.
- HF source와 변환본이 따로 존재하므로 전체 free disk 250–300GB 권장. 107GB는 다운로드 weight만의 크기.
- Memory 예산이 매우 큼. 다른 대형 모델을 내리고 `free -h` 확인 후 실행. EarlyOOM 등 host 보호 서비스는 recipe가 변경하지 않음.
- 기존 K2 cache/image/result는 유지. 3-bit 품질 우위는 동일 workload 실측 전 미확정.

## Cache

- HF source: host `HF_HOME` → `/hf-cache`.
- TP1/draft: `$MODEL_VOLUME` → `/models`.
- JIT/runtime: `$RUNTIME_CACHE_VOLUME` → `/cache`.
- `down`은 container만 삭제. 변환 weight 삭제 시 다음 `up`에서 재변환.

## 적용 범위

- 전체 runtime overlay 목록은 Dockerfile의 `cp` 대상이 source of truth.
- Native NVFP4 KV에는 MiaAI의 prefill/DSpark writer 패치가 필수. Stock image에 환경 변수만 넣는 방식은 불가.
- Build·boot·tool call·긴 문맥·speed 실측은 아직 수행하지 않음.
