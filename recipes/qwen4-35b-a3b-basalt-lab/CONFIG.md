# Qwen4-35B-A3B NVFP4 / Basalt

2026-12-27에 [엔진 문서](https://github.com/jesdga95/basalt/blob/v0.11.0/docs/models/qwen4-35b-a3b.md)와 [ARM64 릴리스](https://github.com/jesdga95/basalt/releases/tag/v0.11.0)를 확인해 구성한 단일 GB10용 로컬 레시피다. [원본 모델](https://huggingface.co/Qwen/Qwen4-35B-A3B)의 전문가 가중치를 NVFP4로 변환한 팩을 쓴다.

- [모델 팩](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/e986e975935d96b01f491dd9f9bf4ca9dce112d5)은 약 32 GiB다. 이미지와 캐시 공간은 별도로 필요하다.
- [커뮤니티 측정](https://github.com/jesdga95/basalt/blob/afb849f454f6999fea9907a857a838c5e2b718e5/docs/community/runs/qwen4-35b-a3b/6b0cfb6fafea.json)에서 HCube00은 2026-12-26 ASUS GX10 한 대로 대화 149.2, 산문 111.6 tok/s를 보고했다. Basalt 0.11.0 `community-1`, INT8 KV, 최대 66,661 토큰 조건이다.
- 여기서는 한 번에 요청 하나, 131,072 토큰, INT8 KV, 동적 이미지 입력과 DFlash 2 창 8, RAM 상주 n-gram 테이블을 사용한다. 시작 전 `MemAvailable` 54 GiB를 확인한다. 이는 보수적으로 잡은 운영 기준이다.
- [Linux ARM64 빌드](https://github.com/jesdga95/basalt/blob/v0.11.0/docs/platforms.md)는 CUDA 13.0.2와 드라이버 580.95.05 이상을 요구한다. 이 레시피는 CUDA 런타임과 uv의 ARM64 이미지 digest, Basalt 아카이브와 가중치의 SHA-256을 고정한다.

```bash
NAME=qwen4-35b-a3b-basalt-lab
./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"
# 사용 후
./lab down "$NAME"
```

`build`는 엔진과 의존성만 설치한다. `up`은 호스트 Hugging Face 캐시에 고정한 리비전의 팩이 없을 때만 다운로드 컨테이너를 실행한다. 시작할 때마다 SHA-256을 확인한다. GPU 컨테이너에는 확인한 파일 하나만 읽기 전용으로 전달한다. `down` 후에도 팩은 남고 `/tmp`의 로그와 런타임 캐시는 사라진다.

호스트 API는 `127.0.0.1:8013/v1`, NVIDIA Sync에서는 `127.0.0.1:8006/v1`이다. API 키가 없으므로 신뢰하는 클라이언트만 `llm-sandbox` 네트워크에 연결한다. [관리 화면과 제어 API](https://github.com/jesdga95/basalt/blob/v0.11.0/docs/running.md#the-page-on-its-own-port---web-port)는 컨테이너 내부 `127.0.0.1:8081`에 둔다. 모델 목록에 이름이 있어도 `status.value`가 `loaded`가 될 때까지 기다린다.

`llama-benchy`용 토크나이저는 팩과 별개다. [공식 호환 파일](https://huggingface.co/Qwen/Qwen4-35B-A3B/tree/c93e56b88723044caa5fb44d752795e41f7a0cc8/tokenizer-compat)은 저장소 하위의 `tokenizer-compat/tokenizer.json`에 있다. 속도 시험에서 기본 토크나이저를 읽지 못하면 `LAB_BENCH_TOKENIZER`에 호환되는 로컬 `tokenizer.json` 경로를 지정한다. 대체 토크나이저로 측정했다면 비교에서 구분한다.

검증 범위는 소스·배포 메타데이터 확인과 오프라인 테스트다. 이 설정의 이미지 빌드, 가중치 다운로드, GPU 추론 및 성능은 아직 확인하지 않았다. 드라이버·엔진·팩이 바뀌면 다시 검증한다.
