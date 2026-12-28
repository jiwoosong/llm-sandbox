# DeepSeek V4.1 Flash 1214 UNCENSORED JANGHT1.4 · 단일 DGX Spark

[원본 모델](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash)의 백본은 552B이며 입력 처리 시 8B, 생성 시 16B가 활성화된다. 이름의 A16B는 생성 기준이다. Engram 196B는 별도다. [DealignAI 양자화판](https://huggingface.co/dealignai/DeepSeek-V4.1-Flash-1214-UNCENSORED-JANGHT1.4/tree/4fc08f7720407f103a6b0bcafb99a0cc97e3b307)과 [janght-cuda의 ARM64 실행 파일](https://github.com/jjang-ai/janght-cuda/tree/eb3bbf0d921013ac935c928657fd3cb862fa8748/bin/dgx-spark)을 사용한다. 모델 라이선스는 배포본의 `LICENSE`와 `LICENSE.upstream`에서 확인한다.

## 처음 준비할 때

- Linux ARM64, GB10, CUDA 13 런타임과 NVIDIA 드라이버, libibverbs, Git, Python 3.12+, uv가 필요하다. 호스트에서 직접 실행한다.
- 배포본은 약 304.64 GB다. 이 중 약 203.07 GB인 Engram 테이블 두 개는 실행 중에도 NVMe에서 읽는다. 변환 팩이 약 102 GB를 더 차지하므로 임시 공간까지 고려해 420 GB 이상을 권장한다.
- `build`는 고정된 런타임을 준비하고 라이브러리를 확인한다. 이미 있는 체크아웃은 변경하지 않는다. 리비전이 다르거나 실행 파일이 수정되어 있다면 별도로 보관한 뒤 다시 준비한다.
- 같은 리비전의 모델과 팩이 있으면 다운로드와 변환은 건너뛴다. 새로 준비할 때는 다음 명령을 저장소 루트에서 순서대로 실행한다. 기존 팩을 덮어쓰지 않는다.

```bash
NAME=deepseek-v41-flash-1214-552b-a16b-janght-lab
./lab build "$NAME"
```

```bash
(
  set -eu
  source "recipes/$NAME/recipe.sh"
  uvx --from 'huggingface_hub==1.8.0' hf download "$MODEL" \
    --revision "$MODEL_REVISION" --local-dir "$MODEL_DIR" --max-workers 4
  if [[ ! -e "$PACK" ]]; then
    "$RUNTIME/janght-spark" pack --model "$MODEL_DIR" --out "${PACK%/*}" --tp 1
  fi
)
```

팩 생성 로그에서 `Including Engram hash metadata`, `dspark=1 vision=1`, 마지막 `Wrote`를 확인한다. `up`은 팩 헤더와 파일 크기, 토크나이저 SHA-256과 Engram 파일 크기를 확인한다. 이 검사는 원본 파일의 해시 검증을 대신하지 않는다. 변환 중단으로 불완전한 팩이 남았다면 서버 종료 후 해당 팩을 별도로 옮기고 다시 변환한다.

## 실행과 종료

다른 대형 모델을 먼저 종료한다. CLI와 NVIDIA Sync가 동시에 시작·종료를 요청하면 먼저 실행된 작업만 진행한다. Linux의 `flock`이 필요하다. 배포자 기준 상주 가중치는 약 94.58 GiB이며 실행 버퍼와 운영체제용 여유가 더 필요하다. 시작 전 운영 기준으로 `MemAvailable` 100 GiB 이상을 확인한다. 단일 요청, KV 풀 65,536 토큰, RAM 접두사 캐시 0 GiB, 비전과 DSpark 사용으로 설정했다. 메모리 여유를 위해 추가 프리필 복사본은 `DS41J_PF_DENSE_NVFP4=0`으로 끈다.

```bash
NAME=deepseek-v41-flash-1214-552b-a16b-janght-lab
# NVIDIA Sync에서 8006을 전달한다면 아래 줄을 활성화한다.
# export LAB_PORT=8006
./lab up "$NAME"
tail -f "$HOME/.cache/llm-sandbox/$NAME/janght-serve.log"
# 준비 후 Ctrl+C로 로그 보기만 종료한다.
./lab status "$NAME"
curl -fsS "http://127.0.0.1:${LAB_PORT:-8021}/health_generate"
./lab bench "$NAME" --profile smoke
./lab down "$NAME"
```

기본 API는 `http://127.0.0.1:8021/v1`이다. `up`은 로딩 완료를 기다리지 않는다. 로그에서 `Engram mode=1`, `io_uring=1`, `vision=1`을 확인한다. `/v1/chat/completions`에서 이미지는 `image_url.url`에 PNG, JPEG 또는 WebP의 base64 데이터 URL을 쓴다. 추론을 끄고 비교할 때는 `reasoning_effort`를 `"none"`으로 지정한다. 생략하면 추론이 활성화된다.

`down`은 전용 상태 디렉터리의 PID 기록을 [런처의 프로세스 검사](https://github.com/jjang-ai/janght-cuda/blob/eb3bbf0d921013ac935c928657fd3cb862fa8748/engines/ds41j/scripts/spark_pid.py)로 확인한 후 종료한다. 가중치와 팩, 시스템 설정은 유지한다.
