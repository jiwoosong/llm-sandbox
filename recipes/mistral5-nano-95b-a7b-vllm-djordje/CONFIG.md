# Mistral 5 Nano Preview / Djordje vLLM

2026-12-27에 확인한 [단일 DGX Spark 레시피](https://github.com/Djordje-Stojanovic/dgx-spark-inferencetune/tree/d85f0c07b127ec36c74899fc0e0f1169c59ff29e/nemochonk-95b)의 `fast` 설정이다. 동시 요청과 긴 대화의 처리량을 측정하려는 128 GB GB10 한 대에 맞춘다.

- [공식 모델](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview/tree/8b1fcd46eae2d962c3ccdab0d1dc929990ac2a07)은 약 63.3 GB다. Mistral 5 Ecosystem Open-Weight License가 적용된다. 이미지·캐시를 합쳐 디스크 여유 110 GB 이상을 권장한다.
- 원본 MXFP4 전문가 가중치를 사용한다. 실행 중 120개 선형 계층을 MXFP8, 출력 헤드를 채널별 FP8, 초안용 헤드를 NVFP4로 변환한다. [원작자의 영어 문서 평가](https://github.com/Djordje-Stojanovic/dgx-spark-inferencetune/blob/d85f0c07b127ec36c74899fc0e0f1169c59ff29e/nemochonk-95b/results/book.json)에서 원래 정밀도와의 top-1 일치율은 93.29%였다.
- 요청당 문맥 상한 304,640 토큰, 출력 상한 65,536 토큰, 동시 요청 최대 10개, 공유 KV 캐시 16 GiB다. MTP 초안은 동시 요청 1–4개에서 2토큰, 5–10개에서 1토큰이다. 도구 호출과 Mistral 추론 파서를 활성화한다. `reasoning_effort`는 `low`, `high`(기본), `max`를 쓴다.
- [NVIDIA 포럼의 작성자 보고](https://forums.developer.nvidia.com/t/393119)에서 대화 이력이 없을 때 한 요청 49.39 tok/s, 동시 10개 합산 201.18 tok/s였다. 이력 100K에서 10개 합산 138.89 tok/s는 초기 이력 처리 시간을 제외한 생성 속도다. Basalt의 측정 방식과 다르다.

## 구동 조건

[dedene의 SM121 포트](https://github.com/dedene/NemoChonk-Nano-95B-A7B-DGX-Spark/tree/8245b36188618aa11c3f30ad8553a2bff9423b27) 및 [Mistral의 vLLM 포크](https://github.com/mistral/Mistral5-NemoChonk-Preview/tree/16916ca8d880553d3fa46e40715654c1b6d2f2c3)를 사용한다. 원본 이미지의 CUDA 13.2.1 ARM64 매니페스트에서 R580 조건을 확인했다. 이 장비의 드라이버는 580.196.07이며 성능 코어 번호도 원본의 `5-9,15-19`와 일치한다. 모니터링 중인 다른 모델은 자동 종료하지 않는다. 시작 전 가용 메모리 96 GiB를 확인한다.

```bash
NAME=mistral5-nano-95b-a7b-vllm-djordje
./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"
# 사용 후
./lab down "$NAME"
```

`build`에서 고정된 세 소스 아카이브를 SHA-256으로 검증하고 SM121, 파서, 초안 헤드 패치를 순서대로 적용한다. 이미지에 각 라이선스를 보존한다. 실행 스크립트의 모델 별칭만 레시피 이름으로 변경한다. `up`은 Hugging Face 캐시에서 지정한 7개 파일을 준비하고 원작자의 체크섬을 확인한 후 해당 저장소만 읽기 전용으로 마운트한다. 커널 캐시와 가중치는 `down` 후에도 유지한다.

호스트 기본 주소는 `http://127.0.0.1:8020/v1`이고 NVIDIA Sync에서는 8006을 사용한다. API 키를 요구하지 않으므로 신뢰하는 Docker 클라이언트만 `llm-sandbox`에 연결한다. `llama-benchy`가 Tekken 토크나이저를 읽지 못할 경우 `LAB_BENCH_TOKENIZER`로 호환되는 로컬 `tokenizer.json` 경로를 지정한다.

검증 범위는 공개 소스·이미지 매니페스트·파일 메타데이터, 스크립트 문법, 오프라인 실행 테스트다. 이미지 빌드, 가중치 다운로드, GPU 구동 및 성능은 검증하지 않았다. 모델·포크·드라이버 교체 시 다시 확인한다.
