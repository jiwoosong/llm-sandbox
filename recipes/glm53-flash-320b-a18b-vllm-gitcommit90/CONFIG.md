# GLM-5.3 Flash — gitcommit90 General23

- 확인일: 2026-11-12. Source 종류: community recipe·작성자 측정, 공식 model card.
- [원본 recipe](https://github.com/gitcommit90/glm-5.3-one-spark/tree/ddc28b11e10c0f40112506944b99fd1a79448379)와 [고정 SparkRun 설정](https://github.com/gitcommit90/glm-5.3-one-spark/blob/ddc28b11e10c0f40112506944b99fd1a79448379/sparkrun/glm-5.3-flash-exl3-2.05bpw-dflash2-vllm-gitcommit90.yaml)을 Docker lifecycle로 적용.
- [원본 모델](https://huggingface.co/zai-org/GLM-5.3-Flash): 320B total / 18B active. Weight publisher는 turboderp, recipe 작성자는 gitcommit90.
- Runtime: General23 ARM64 image `sha256:ba6db054…`; target EXL3 2.05 bpw `51058cd5…`; DFlash2 K5. 정확한 pin은 `recipe.sh`와 `Dockerfile`에 보존.
- FP8 KV, TP1, 262,144 context, 최대 4 sequences, 7,168 batched tokens, memory fraction 0.90, image 2/video 0. 원본의 kernel 환경·chat template·시작 시 video placeholder patch 유지.

## 선정 근거와 한계

작성자 K sweep에서 thinking off·temperature 0·400 output tokens·3회 기준 K5가 prose 29.9 / code 40.1 tok/s. 포럼 제목의 약 64 tok/s는 이전 K7의 반복적인 counting 출력이며 일반 대화 속도가 아니다. K7 C4의 181.9 tok/s는 개별 active-stream rate 합계이고, 제출부터 완료까지 전체 wall throughput은 91.5 tok/s였다. 서로 다른 측정 구간을 섞지 않는다.

Target는 85.23 GB(79.38 GiB). 작성자 startup 관측은 약 106.7 GiB process와 23.55 GiB KV pool이며, 4개 요청 각각에 262K가 동시에 보장되지 않는다. EXL3 2.05는 공격적 양자화다. [별도 fidelity 측정](https://github.com/malaiwah/quant-fidelity-suite/blob/794d80fa79db4d30cd0fa8140a07c665dd363251/registry/receipts/malaiwah/stream-turbo-2.05bpw-kld.json)은 teacher-forced top-1 agreement 88.92%, mean KLD 0.121638을 보고한다. 이 수치는 작업 성공률이나 원본 품질 보존의 보증이 아니다.

## 로컬 적용 차이

- `build`는 pinned image에 작은 launcher만 추가한다. `up`은 CPU 준비 컨테이너에서 두 모델을 정확한 revision으로 cache에 준비한 뒤 GPU 서버를 실행한다. 자동 build·bench·다른 모델 종료 없음.
- Host `127.0.0.1:8010`, Docker `llm-sandbox` bridge. HF 전체 hub를 mount해 snapshot의 blob symlink를 유지하고, 서버는 read-only/offline으로 사용한다.
- Draft는 upstream `bf582e4…` 대신 [publisher revision `6cc6c481…`](https://huggingface.co/incoai/GLM-5.3-Flash-DFlash2/tree/6cc6c481eee930a5139619ed919f78726371adbc). HF API 대조 결과 README 외 모든 blob ID가 같으며, `model.safetensors` SHA256은 양쪽 모두 `b038e1d9d1e7833fa3880c2c0135ba9b673013f03da1b29fb831931584759dac`. 새 model card는 Apache-2.0으로 표시한다. 과거 recipe의 CC BY-NC-ND 안내는 이전 card 기준이다.
- `down`은 이 recipe의 준비·서빙 컨테이너만 종료한다. HF 및 compiler cache volume은 유지한다.

```bash
NAME=glm53-flash-320b-a18b-vllm-gitcommit90
./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"
# 준비 완료 후 별도 실행: ./lab bench "$NAME" --profile tool-agent
./lab down "$NAME"
```

로컬 image build·모델 다운로드·GPU 추론·품질 비교는 미실행. Installed Docker help와 pinned upstream guide로 command를 대조했다. Image/target/draft/template 변경 시 boot, vision, tool streaming, JSON, prefix isolation, 장문 메모리와 한국어·코드 품질을 다시 검증한다.
