---
type: Index
title: DGX Spark Notes
description: DGX Spark platform 지식과 최신 ecosystem snapshot의 진입점.
tags: [dgx-spark, index]
timestamp: 2026-12-27
---

# DGX Spark Notes

## Current

- [단일 Spark용 레시피 8개와 선정 근거](single-spark-2026-12-27.md) · 2026-12-27
- [레시피 187개 원본과 단일 노드 조건](recipe-catalog-2026-12-27.csv) · 2026-12-27
- [Platform and Operations](platform.md) - 비교적 오래 유지되는 GB10 특성과 운영 기준

## Previous Snapshots

- [Single Spark — 2026-11-12](single-spark-2026-11-12.md) - 210개 topic 목록·147개 registry recipe 조사, 4종 추가·2종 갱신, Qwen·GLM·Bolt·DeepSeek 선택 근거
- [Single Spark — 2026-10-18](single-spark-2026-10-18.md) - 출처별 9종, Salient·Blazux·eugr 비교와 이름 전환
- [Flash Next Blazux — 2026-09-15](flash-next-blazux-2026-09-15.md) - RadixArk 유지, reduced draft vocabulary·커널 갱신, 적용 절차
- [Qwen3.8 Speculation — 2026-09-07](qwen38-speculation-2026-09-07.md) - 단일 Spark 27B draft16 후보와 Flash Next MTP/QSA 갱신
- [Forum Watch — 2026-08](forum-watch-2026-08.md) - 최근 포럼 흐름, 기술 상태, 사용자 평가
- [Model Candidates — 2026-08](model-candidates-2026-08.md) - 다음 recipe로 검증할 모델 후보
- [Qwen3.8 Flash Next — 2026-08-30](qwen38-flash-next-2026-08-30.md) - 단일 Spark NVMe-backed PLE recipe와 SM121 수정판
- [DeepSeek MiaAI — 2026-09-07](deepseek-miaai-2026-09-07.md) - 현재 3-bpw REAP216·384K recipe와 이전 K2의 차이

## Update Rule

- Latest update: `2026-12-27`; 이전 snapshot의 수치·추천은 당시 확인일 기준
- 모델, image, runtime, forum 평가는 확인 날짜와 source 종류를 함께 기록
- NVIDIA 공식 안내, maintainer 설명, community 재현, 개인 경험을 구분
- Forum category의 날짜는 원글 작성일이 아니라 마지막 활동일일 수 있으므로 원글 날짜를 별도 확인
- 의미 있는 변화가 있을 때만 새 snapshot 추가. 매달 형식적으로 생성하지 않음
- 과거 snapshot을 최신 판단으로 덮어쓰지 않고 이 index의 `Current` link만 갱신
- Recipe 구현에 직접 필요한 CLI·format·compatibility 결론은 [Implementation Research](../index.md#implementation-research)에 보관

## Why This Index Exists

- DGX Spark 문서는 날짜가 있는 snapshot이 계속 추가될 수 있음
- 사용자가 최신 문서를 파일명에서 추측하지 않도록 current pointer 제공
- `docs/index.md`와 이 파일 외에 directory별 index는 두지 않음
