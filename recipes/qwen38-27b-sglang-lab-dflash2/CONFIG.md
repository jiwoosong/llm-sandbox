# Qwen3.8 27B DFlash2 — local SGLang recipe

- 대상: 단일 GB10, 128GB unified memory, C1–C4. 로컬 추론 검증 전 후보.
- 확인: 2026-10-18. [공식 SGLang v0.5.21](https://github.com/sgl-project/sglang/releases/tag/v0.5.21), [community 검증 조건](https://github.com/hasso5703/dgx-spark-qwen38/blob/96a8fe4f6e2db3aa917c848be1b3b4af73665815/docs/upstream.md) 참조.
- Target와 NVFP4 drafter revision 유지. 공식 image의 ARM64 manifest `1f176b3a…` 고정.
- Build: 공식 image에 label만 추가. 기존 pangoleen Python overlay 복사 제거.
- Draft budget 16, BF16 KV/SSM, static memory 0.65, C4, 262K context.
- v0.5.21은 [DFlash Mamba checkpoint 수정](https://github.com/sgl-project/sglang/pull/37818) 포함. 이전 image의 generated-prefix 재사용 문제를 수정한 release.
- Mamba pool: 비율 `11.93` 대신 community가 사용한 고정 96 slots. C4의 이론적 최소값이 아닌 prefix-cache 여유를 포함한 상한.
- Decode CUDA graph: C4로 제한. FlashInfer autotune 비활성화: GB10의 일시적 메모리 급증 회피. Recipe 전용 cache volume은 유지.
- HF snapshot: `up`에서 다운로드 완료 후 exact local path 사용. 공유 `refs/main` 변경 없음.
- Community 대비 차이: 1M/C8·chunk 8192·compile 옵션은 이식하지 않고 262K/C4·chunk 2048 유지. 모델 revision도 기존 고정값 유지. 서버 교체와 workload 확장을 한 번에 섞지 않음.
- Loopback/network·cache 경로·model alias 유지. CPU affinity 미고정, thinking을 강제로 끄지 않음.
- 공개 `71.4 tok/s`는 2026-09-17 v0.5.19의 greedy workload 측정. v0.5.21은 10/09 correctness·장문·동시성 재검증된 후속 image이며, 이 recipe의 속도 보장값이 아님.
- Recipe ID: `qwen38-27b-sglang-lab-dflash2`. 공식 image와 cookbook·community 조건을 조합한 local recipe이며 별도 공식 배포 recipe는 아님.
- 이전 FP32 SSM·FP8 KV·draft8 recipe는 보관본으로 이동. 현재 구성은 BF16 SSM·BF16 KV·draft16.
- BF16 SSM과 target/drafter 조합은 tool·reasoning·긴 문맥 품질을 별도 비교. Draft16만의 단독 효과로 해석하지 않음.
- 적용: `./lab build qwen38-27b-sglang-lab-dflash2` → `./lab up qwen38-27b-sglang-lab-dflash2`. Weight cache와 기존 tactic volume 재사용.
- 재검증: model/image 변경, KV/SSM dtype, Mamba pool, draft depth 변경 시 boot·C1/C4·generated-prefix 재사용·장문 retrieval 확인.
- `down` 후 recipe cache도 지울 때: `docker volume rm qwen38-27b-sglang-nvfp4-dflash2-draft16-tactics`. 다음 실행에서 필요한 runtime cache 재생성.
