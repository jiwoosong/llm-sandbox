---
type: Research Note
title: GPT-OSS llama.cpp Baselines
description: GPT-OSS 20B/120B MXFP4 smoke-test recipe의 model, runtime, Harmony 조건.
tags: [research, gpt-oss, llama.cpp, gguf, mxfp4]
timestamp: 2026-08-24
---

# GPT-OSS llama.cpp Baselines

## Scope

- 확인일: `2026-08-24`
- 목적: GPT-OSS 20B/120B를 llama.cpp로 가볍게 기동·응답·benchmark하는 baseline
- 상태: image build 검증 완료; weight download, GPU boot, tool-eval 미실행
- Production tuning, speculative decoding, multi-user serving은 별도 recipe 대상
- 운영 목록 변경(2026-10-18): 20B는 `gpt-oss-20b-llamacpp-lab-mxfp4`로 변경, 120B recipe는 제거. 아래는 8/24의 두 baseline 비교 기록이며 기존 weight volume·benchmark는 보존

## Recipe Matrix

| Recipe | GGUF | Download | Endpoint | Persistent volume |
|---|---|---:|---|---|
| `gpt-oss-20b-llamacpp-mxfp4` | Original MXFP4 | 12.1 GB | `127.0.0.1:8081` | `llm-sandbox-gpt-oss-20b` |
| `gpt-oss-120b-llamacpp-mxfp4` | Original MXFP4 | 63.4 GB | `127.0.0.1:8082` | `llm-sandbox-gpt-oss-120b` |

- OpenAI model: 20B는 21B total / 3.6B active, 120B는 117B total / 5.1B active
- 두 model의 native context: 131,072
- Smoke-test setting: context 32,768, parallel slot 1, batch/ubatch 2,048
- Full GPU offload, Flash Attention, embedded Jinja template 사용
- llama.cpp 권장 default sampling: temperature 1.0, top-p 1.0, repetition penalty 없음

## Pinned Artifacts

| Item | Revision |
|---|---|
| llama.cpp image | build `b10524`, commit `9ee9fc04…`, versioned tag `server-cuda13-b10524`, index digest `c0d2e9b7…`, arm64 manifest `1a9e22a3…` |
| 20B GGUF repo | `ef9b12f2ff56c69cf32153a02784e7a3c88bf524` |
| 20B OpenAI source | `6cee5e81ee83917806bbde320786a8fb61efebee` |
| 120B GGUF repo | `238abdd290bb874b90a5da1b4549881b7d05c091` |
| 120B OpenAI source | `b5c939de8f754692c1647ca79fbf85e8c1e70f8a` |

- GGUF repository의 original MXFP4 file만 사용. 함께 있는 Eagle3 draft file은 baseline에서 제외
- Exact revision URL과 persistent local path를 함께 전달
- 현재 pinned server는 `--model-url`만 사용하면 router mode가 될 수 있어 `--model` path도 함께 지정
- 기존 GPT-OSS pin `48e86a64ad40…`은 2026-08-24 GHCR에서 manifest로 resolve되지 않았음. 같은 build 계열의 Qwen pin `48e86a64ad71…`은 정상이라 기존 값의 오기 또는 잘못된 digest 종류로 판단
- Image pin은 human-readable build와 immutable content를 함께 확인할 수 있도록 versioned tag와 index digest를 같이 사용

## Harmony and Validation

- GPT-OSS chat/tool format: model에 포함된 Harmony Jinja template 사용
- `--jinja`, `--reasoning-format auto`를 명시
- Built-in filesystem/shell agent tools를 켜는 llama.cpp `--tools` option은 사용하지 않음
- Basic text response 성공과 agent/tool correctness는 별도 조건. `./lab bench` 전 간단 generation과 tool-call smoke test 권장
- Runtime/image update 시 Harmony parsing, multi-turn tool history, structured output을 다시 확인

## Sources

1. [OpenAI GPT-OSS 20B](https://developers.openai.com/api/docs/models/gpt-oss-20b)
2. [OpenAI GPT-OSS 120B](https://developers.openai.com/api/docs/models/gpt-oss-120b)
3. [llama.cpp GPT-OSS guide](https://github.com/ggml-org/llama.cpp/discussions/15396)
4. [llama.cpp server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
5. [20B GGUF repository](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF)
6. [120B GGUF repository](https://huggingface.co/ggml-org/gpt-oss-120b-GGUF)
7. [Bundled recipes](../../recipes/)
