# Qwen4-35B-A3B · NVIDIA 단일 Spark vLLM

2026-12-27에 확인한 [NVIDIA Local AI Inference Recipes의 Linux 128 GB 설정](https://github.com/NVIDIA/local-ai-inference-recipes/blob/9ba35fd7c76e1fcd09456fdd51e3ee9cd85f2e85/models/qwen/qwen4-35b-a3b/dgx-spark/linux/vllm/128gb/nvfp4/recipe.yaml)이다. NVIDIA는 이 구성을 **experimental**로 분류한다. OpenAI API와 Qwen4의 도구 호출·추론 parser를 비교할 때 사용할 기준점이다.

- [Qwen 원본](https://huggingface.co/Qwen/Qwen4-35B-A3B)의 표기 35B/A3B에는 20B n-gram embedding과 2B MTP가 별도다. [RadixArk snapshot](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4/tree/b5e5f103d0413640b83981af5b9cb932fd0e6d53)은 expert NVFP4, PLE FP8의 혼합 정밀도이며 약 46.9 GB다.
- `vllm/vllm-openai:qwen4`의 ARM64 digest를 고정했다. Registry에서 확인한 빌드는 `f247de72`, CUDA 13.2.1이며 압축 layer 합계는 약 11 GB다. `build`는 모델을 받지 않는다.
- [vLLM의 GB10 요구 사항](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B)에 따라 R595 이상에서만 비전 인코더를 사용한다. R580 등 이전 드라이버이거나 호스트의 `nvidia-smi`로 버전을 확인할 수 없으면 `--language-model-only`로 시작한다. 이때는 문서에서 추출한 텍스트만 보낸다.
- TP1, Marlin, FP8 KV·indexer, MTP3, NVFP4 draft head, 최대 8 sequences, batch 8,192, GPU 예산 0.80을 유지한다. 두 번째 draft 모델은 필요 없다. `--max-model-len auto`의 실제 한도는 기동 로그와 `/v1/models`에서 확인한다. 모델의 1,048,576 토큰 최대치를 요청 8개가 동시에 보장받는 설정은 아니다.
- NVIDIA가 명시한 대로 streaming reasoning 필드는 `delta.reasoning`이다. 클라이언트의 tool-call 인자와 실제 답변까지 확인한다. [토크나이저 안내](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4/blob/b5e5f103d0413640b83981af5b9cb932fd0e6d53/README-tokenizer.md)에 따라 vLLM에는 native Qwen4 encoder를, llama-benchy의 토큰 수 계산에는 같은 snapshot의 호환 `tokenizer.json`을 사용한다.

## 실행

```bash
NAME=qwen4-35b-a3b-vllm-nvidia
./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"
# 사용 종료 시 별도로 실행
./lab down "$NAME"
```

`up`은 Linux 사용 가능 메모리가 100 GiB 미만이면 중단한다. 이 로컬 보호 기준은 약 97 GiB의 서버 예산을 감안한 값이다. 준비 컨테이너만 선택적 `HF_TOKEN`을 받으며 모델 코드 실행 전에 고정 revision의 Python 파일 6개와 진입점 설정 5개의 SHA-256을 확인한다. `--trust-remote-code`는 모델 Python 코드를 실행하므로 revision 교체 시 코드를 다시 검토하고 `prepare.py`의 체크섬을 갱신한다.

서버는 해당 모델 캐시만 읽기 전용으로 마운트하고 Hugging Face offline 모드에서 실행한다. 원본의 host network·IPC 대신 `llm-sandbox` bridge, loopback `127.0.0.1:8019`, 개별 shared memory 16 GiB를 사용한다. Sync의 `LAB_PORT`가 있으면 그 포트를 따른다. API의 모델명은 recipe 이름이다. `down` 후에도 가중치와 커널 캐시는 유지된다.

원본 명령, registry와 HF metadata, Docker 호출 인자 및 실패 중단 절차를 확인했다. 이 장비에서 이미지 빌드·GPU 기동, 장문, vision, 한국어 및 도구 호출을 실측하지 않았다. 이미지·모델·driver 변경 시 위 항목을 다시 검증한다.
