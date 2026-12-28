---
type: Field Note
title: Flash Next Blazux — reduced draft vocabulary
description: RadixArk 가중치를 유지한 Blazux runtime 갱신과 재시작 절차.
tags: [dgx-spark, qwen3.8, vllm, mtp]
timestamp: 2026-09-15
---

# Flash Next: Blazux 업데이트

- Recipe: `qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp`
- 확인일: 2026-09-15. Upstream 코드·maintainer 자체 측정 기준; 신규 설정의 local 속도·품질은 미검증.
- [초기 선택·Vision 점검·저장 공간](flash-next-blazux-2026-09-07.md): 9월 7일 snapshot. 현재 pin과 적용 절차는 이 문서 기준.

## 반영한 구성

| 항목 | 설정 |
|---|---|
| Blazux commit | `d453bcb864bff0244f082112c983667431fc88cf` |
| Base | 기존 digest-pinned vLLM preview 유지; v0.29 전환 아님 |
| Model revision | `RadixArk/Qwen3.8-Flash-Next-NVFP4@7b719225242aacd3dbd3f9407468c2ee9a9d2594` 유지 |
| MTP | 2 tokens, draft vocabulary 65,536개 |
| PLE | 원본 mmap, 범위 검사 수정, `MADV_RANDOM` |
| QSA | 갱신된 deterministic top-k kernel |
| 나머지 | FP8 hybrid, BF16 KV, 262144 context, memory 0.80, max sequences 8, prefix cache ON |

- Upstream Dockerfile을 고정 commit에서 build. 패치와 draft vocabulary 파일은 해당 image에 포함.
- Draft vocabulary: `VLLM_MTP_DRAFT_VOCAB=/opt/llm/draft_vocab_65536.npy`. Target vocabulary는 축소하지 않음.
- 한국어·코드 비중에 따라 draft acceptance와 속도 이득이 달라질 수 있음. Upstream 수치를 local 결과로 간주하지 않음.
- Converter SHA256 동일(`52c80c0d…`): 기존 HF snapshot과 hybrid volume 재사용. 정상 cache가 있으면 전체 weight 재다운로드·재변환 불필요.
- 이름의 `hybrid-mtp`: FP8 hybrid + MTP 사용을 뜻함. Upstream `MODE=hybrid-mtp`의 NVFP4 draft-expert graft는 미적용.

## 적용

```bash
NAME=qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp

./lab build "$NAME"       # 새 image 생성; 실행 중인 container는 그대로 유지
./lab down "$NAME"        # build 성공 후 기존 container 종료
./lab up "$NAME"          # 기존 weights 재사용, 새 image로 시작
docker logs -f "$NAME"    # Ctrl-C는 log 보기만 종료
./lab status "$NAME"
```

- `up`만으로 업데이트되지 않음. 구버전 image/container이면 build 또는 down/up 안내 후 실패.
- Build 실패 시 기존 container는 유지. Weight/cache 삭제 불필요.
- Host API `http://127.0.0.1:8004/v1`, Docker URL·served model 이름 유지. Open WebUI 연결 변경 불필요.
- Benchmark는 반드시 새 container 준비 후 실행. `lab bench`는 현재 파일의 hash를 기록하므로, 구버전 서버를 둔 채 실행하면 provenance가 어긋남.
- 신규 image build·GPU 실행·Vision·MTP acceptance·품질 검증은 사용자 실행 단계. 경량 검증은 pin 일치, launch 옵션, 구버전 거부, 변환 원본 보존·재사용을 확인.

## 함께 바꾸지 않은 항목

- NVIDIA checkpoint: upstream의 9/14 기본값. 자체 비교에서 품질 동등 이상·KV 여유 증가, 단일 decode는 RadixArk보다 약 7–8% 느림. 별도 weight·loader 조건이므로 이번 변경에서 제외.
- YaRN 500K, MTP3, FP8 KV, vLLM v0.29: 별도 비교 항목. 이번에는 runtime 최적화 효과를 확인하도록 기존 운용 조건 유지.

## 출처·재검증

- [Upstream diff](https://github.com/blazux/qwen3.8-Flash-DGX/compare/b76890d5a033dd00166c792393d39cf908f56034...d453bcb864bff0244f082112c983667431fc88cf): 코드 변경 근거.
- [고정 Dockerfile](https://github.com/blazux/qwen3.8-Flash-DGX/blob/d453bcb864bff0244f082112c983667431fc88cf/Dockerfile), [serve.sh](https://github.com/blazux/qwen3.8-Flash-DGX/blob/d453bcb864bff0244f082112c983667431fc88cf/scripts/serve.sh): patch·환경변수·기본값 확인.
- [고정 README](https://github.com/blazux/qwen3.8-Flash-DGX/blob/d453bcb864bff0244f082112c983667431fc88cf/README.md): maintainer 자체 benchmark와 한계. 독립 검증 아님.
- 재검증 조건: image/source/model/converter/draft vocabulary 변경 또는 한국어·긴 입력·동시 요청에서 속도/품질 회귀 발생 시.
