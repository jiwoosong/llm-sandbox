# Mistral 5 Nano Unbound 95B-A7B · Basalt · 단일 DGX Spark

[Nokeep의 Unbound 팩](https://huggingface.co/nokeepai/Mistral-5-Nano-95B-A7B-Unbound-Basalt/tree/205b87026f4dbcc709562457e70bdfcd238da25b)은 [Mistral 5 Nano Preview](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview)의 거부 응답을 줄이도록 가중치를 수정한 커뮤니티 파생 모델이다. 모든 요청에 응답하거나 원본과 같은 정확도를 유지한다는 보장은 없다. 라이선스와 배포 조건은 팩 저장소의 LICENSE.md와 NOTICE를 확인한다.

[기존 Mistral 레시피](../mistral5-nano-95b-a7b-basalt-lab/CONFIG.md)와 같은 [Basalt v0.11.0 ARM64](https://github.com/jesdga95/basalt/blob/v0.11.0/docs/models/mistral5.md)를 사용한다. 가중치 캐시와 컨테이너, 모델 ID는 각각 별개다. MXFP4 전문가, MXFP8 투영층, 이미지 인코더와 MTP를 포함한 단일 팩이 59.21 GB(55.15 GiB)다. 시작 시 가용 메모리 80 GiB 이상을 확인한다. 한 번에 요청 하나, 최대 131,072토큰, INT8 KV, 동적 이미지 입력, MTP 창 4를 사용한다.

## 실행

다른 대형 모델을 먼저 종료한다. 저장소 루트에서 다음 명령을 실행한다.

```bash
NAME=mistral5-nano-95b-a7b-basalt-lab-unbound
./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"
# 사용 후
./lab down "$NAME"
```

`up`은 호스트 Hugging Face 캐시에 고정한 리비전의 팩이 없을 때만 다운로드 컨테이너를 실행한다. 실행할 때마다 SHA-256을 확인하고 검증한 팩 하나만 GPU 컨테이너에 읽기 전용으로 연결한다. 모델 상태가 `loaded`가 되면 준비 완료다. 종료해도 캐시가 남는다.

호스트 API는 `http://127.0.0.1:8022/v1`이다. NVIDIA Sync의 모델 서버 메뉴에서 이 레시피를 선택하면 `http://127.0.0.1:8006/v1`을 쓴다. 같은 Docker 데몬의 클라이언트는 `./lab show "$NAME"`의 Docker URL을 쓴다. 별도 API 인증이 없으므로 신뢰하는 클라이언트만 공유 네트워크에 연결한다. 연구 도구를 연동할 때는 검색 자료를 외부 입력으로 취급하고 명령 실행과 쓰기 권한을 분리한다.
