# Muse Glimmer 1.5 30B · NVIDIA Hyperflare

[단일 DGX Spark용 Spark Arena 코어](https://huggingface.co/sparkarena/Muse-Glimmer-1.5-30B-NVFP4-DFlash2-Vision-1M-FLARE/blob/34b62058302b424364882e4d2fb05ac7ad94646e/README.md)의 `gb10-tp1`을 사용한다. 이 배포는 NVFP4, DFlash2 15토큰, 이미지 입력, 최대 4개 동시 요청, 요청당 최대 1,048,576 토큰으로 구성됐다. 전체 길이에서의 품질은 미검증이다. 원본 Muse와 이미지 크기 조정 방식이 달라 OCR 작업은 실제 문서로 확인한다.

```bash
NAME=muse-glimmer15-30b-hyperflare-sparkarena
./lab build "$NAME"
./lab up "$NAME"
docker logs -f "$NAME"
./lab status "$NAME"
./lab down "$NAME"
```

## 게시자 확인

이 코어에는 GPU에서 실행할 코드가 포함된다. `build`는 [NVIDIA의 Linux ARM64 프로그램](https://github.com/NVIDIA/hyperflare-inference/releases/tag/v0.7.11)과 공개키 파일의 SHA-256을 확인한다. 모델은 `up`에서 사용자가 승인한 뒤 내려받는다.

- 실행 전에 [공개키](https://huggingface.co/sparkarena/Muse-Glimmer-1.5-30B-NVFP4-DFlash2-Vision-1M-FLARE/blob/34b62058302b424364882e4d2fb05ac7ad94646e/publisher.json), [라이선스](https://huggingface.co/sparkarena/Muse-Glimmer-1.5-30B-NVFP4-DFlash2-Vision-1M-FLARE/blob/34b62058302b424364882e4d2fb05ac7ad94646e/LICENSE), [사용 정책](https://huggingface.co/sparkarena/Muse-Glimmer-1.5-30B-NVFP4-DFlash2-Vision-1M-FLARE/blob/34b62058302b424364882e4d2fb05ac7ad94646e/USAGE_POLICY.md)을 확인한다.
- 서명 공개키의 SHA-256은 `4fbe91b9cfd72842226cacc65bf577f5dd8d5381361cccb8a296cdbbb1715ce2`다. 이 키를 신뢰하고 약관에 동의할 때만 터미널에서 `sparkarena`를 입력한다. 다른 입력은 취소한다.
- 자동화에서는 검토한 지문 전체를 `LAB_FLARE_TRUST_KEY`로 명시해야 한다. 키가 일치할 때만 [Flare의 서명 승인](https://github.com/NVIDIA/hyperflare-inference/blob/v0.7.11/docs/signing.md) 절차에 이 지문과 게시자 이름을 전달한다. 승인 기록은 컨테이너 내부에만 저장되어 `down` 후에는 다시 승인이 필요하다.

## 운영 범위

- 첫 실행에 약 21.4 GB를 내려받는다. 캐시는 `${XDG_CACHE_HOME:-$HOME/.cache}/llm-sandbox/muse-glimmer15-30b-hyperflare-sparkarena`에 남는다. 실행 전 64 GiB의 여유 메모리를 확인하며 Flare의 메모리 상한은 96G다.
- 호스트는 `127.0.0.1:8018`, NVIDIA Sync는 `LAB_PORT=8006`을 사용한다. `llm-sandbox` 네트워크의 컨테이너에서 별도 인증 없이 접근할 수 있다.
- Spark Arena의 시험은 Flare 0.7.8에서 진행됐다. 이 레시피는 0.7.11을 사용하고 Docker 기본 보안 설정을 유지하기 위해 디스크 prefix cache를 끈다. 드라이버 580.196.07에서 GPU 구동과 성능은 아직 검증하지 않았다.
