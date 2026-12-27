# Muse Glimmer 1.5 30B · Diffbot vLLM

단일 DGX Spark에서 이미지 입력과 긴 대화의 도구 호출을 함께 쓰는 구성이다. [Diffbot GB10 원본](https://huggingface.co/diffbot/Muse-Glimmer-1.5-30B/blob/2be9041faac66e0b8eb0768fc2af0ea63382e639/recipe/dgx-spark/serve.sh)의 vLLM 이미지, 패치, BF16 KV, FP8 로딩, NVFP4 연산, DFlash 23/15 설정을 고정했다.

```bash
NAME=muse-glimmer15-30b-vllm-diffbot
./lab build "$NAME"
./lab up "$NAME"
docker logs -f "$NAME"  # Ctrl-C로 로그 보기 종료
./lab status "$NAME"
./lab down "$NAME"
```

- `build`는 linux/arm64 이미지와 공개 GB10 패치만 받는다. `up`은 시작 전에 가용 메모리 90 GiB 이상을 확인한다. GPU 메모리 예산은 70%로 설정했다.
- 첫 실행에는 [Meta BF16](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) 59.6 GB, [Meta NVFP4](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-NVFP4) 17.4 GB, [Diffbot drafter](https://huggingface.co/diffbot/Muse-Glimmer-1.5-30B/tree/2be9041faac66e0b8eb0768fc2af0ea63382e639/drafter) 1.87 GB가 필요하다. 이미지와 커널 캐시는 별도다. 세 저장소의 고정 버전을 Hugging Face 캐시에 보관한다.
- 서버는 각 저장소를 읽기 전용으로 마운트한다. `down` 후에도 모델과 `$NAME-runtime` 볼륨은 유지된다. 첫 기동 시 커널 컴파일에 수 분이 걸릴 수 있다.
- API 키 없이 호스트 `127.0.0.1:8016` 및 `llm-sandbox` 네트워크에서 접근할 수 있다. Sync에서는 `LAB_PORT=8006`을 사용한다. 원격 접속에는 포트 터널을 사용한다.
- 컨텍스트 설정은 1,048,576 토큰이다. [2026-12-26 단일 Spark 비교](https://forums.developer.nvidia.com/t/extensive-testing-of-four-engines-for-glimmer-1-5-on-a-single-dgx-spark-system-with-512k-context-size/393738)에서는 최대 524,288 토큰과 단일 이미지 3건까지 확인했다. 이 저장소에서 GPU 성능과 실제 PDF 워크플로는 별도 검증이 필요하다.
