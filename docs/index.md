# Project Knowledge

## Core

- [Access Guide](access.md) - Local·remote model API, Open WebUI, report 열기
- [Architecture](architecture.md) - Recipe, `lab`, upstream tool의 책임과 데이터 흐름
- [Benchmark Data](benchmark-data.md) - Benchmark artifact, provenance, metric 해석 기준
- [Open WebUI Operations](open-webui.md) - Docker 연결, 일반 Linux 설치, NVIDIA Sync

## Concepts

- [Low-Precision Inference and Quantization](concepts/precision-and-quantization.md) - Quantization error, block scaling, GEMM path, NVFP4·MXFP4
- [Speculative Decoding, MTP, and Draft Models](concepts/speculative-decoding.md) - Exact sampling, expected yield, MTP·EAGLE·parallel drafter
- [Serving Memory and Throughput](concepts/serving-memory.md) - KV/state scaling, roofline, batching, MoE, multi-model interference

## RTX

- [RTX 3090 and 4090](rtx.md) - 단일 GPU recipe, host 준비, OpenCode, Tailscale

- [Muse Glimmer 1.5 RTX](muse-glimmer-rtx.md) - glimmer-turbo native builds, official INT4 + DFlash2, vision projector, optional abliterated LoRA

## DGX Spark

- [DGX Spark Notes](dgx-spark/index.md) - 현재 platform 요약과 날짜별 forum/model snapshot

## Implementation Research

- [Muse Glimmer RTX Build Pins](research/muse-glimmer-rtx.md) - source/patch/model pins와 GPU 검증 범위

- [RTX Basalt Runtime Pins](research/rtx-basalt.md) - Ampere/Ada version·pack·호환성과 검증 범위

- [Upstream Tool Interfaces](research/upstream-tools.md) - SparkRun과 `tool-eval-bench`의 확인된 interface
- [Qwen3.8 Runtime and Model Formats](research/qwen38-runtime-formats.md) - 현재 recipe의 checkpoint/runtime 호환성
- [GPT-OSS llama.cpp Baselines](research/gpt-oss-llamacpp.md) - 20B/120B MXFP4 smoke-test recipe의 고정값과 검증 범위
- [Benchmark Options](research/benchmark-options.md) - 추가 quality·serving benchmark 후보와 도입 조건
