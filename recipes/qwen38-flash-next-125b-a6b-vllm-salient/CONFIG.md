# Salient NVFP4

- 확인: 2026-11-12. Community recipe; 모델 배포자는 NVIDIA, runtime 배포자는 Salient.
- [원본](https://github.com/salient-data/qwen38-next-dgx-recipe/tree/7432036e7d549ed266d16832c43ea960f2cb7d55): 검증 빌드 `2026-10-22-8e2beaa3`, vLLM `0.32.1rc1.dev197+g8e2beaa3b` + 14 patches.
- 공개 ARM64 image digest 고정. `build`는 이 image와 작은 보조 파일을 준비하며 vLLM을 소스 빌드하지 않음.
- Model: `nvidia/Qwen3.8-Flash-Next-NVFP4@fc694b54fb0174e0913e6adf86691ef85a4ead47`.
- Context 262K, C1–C6, target FP8 KV / MTP BF16 KV, BF16 SSM, memory 0.80, batch 4096.
- MTP: 최대 6, confidence 0.7, concurrent fallback 3. C1에서는 고정 32,766 + context 기반 16,384 token rows의 sparse draft head, C2–C6에서는 65,536-row NVFP4 head 사용. 10/22 빌드는 동시 요청별 draft head 선택과 prompt-tail prefix-cache 수정을 포함한다.
- Draft map은 upstream 파일의 SHA256 `d22ff523…`를 build에서 검증. Cache volume에 가려지지 않도록 `/opt/lab/`에 저장.
- Thinking 기본값 OFF. 요청의 `chat_template_kwargs.enable_thinking=true`로 변경 가능.
- Loopback `8006`, shared `llm-sandbox` network, served model alias만 sandbox convention으로 조정. Engine 설정은 `serve.args`·`serve.env`의 upstream 값 유지.

## 실행과 cache

```bash
NAME=qwen38-flash-next-125b-a6b-vllm-salient
./lab build "$NAME"
# 기존 대형 모델을 먼저 종료한 뒤 실행
./lab up "$NAME"
docker logs -f "$NAME"
./lab status "$NAME"
```

- 최초 `up`: NVIDIA weight 약 135GB 다운로드. RadixArk/FP4-Local과 별도 checkpoint.
- HF 경로: `HF_HUB_CACHE` → `$HF_HOME/hub` → `~/.cache/huggingface/hub` 순서. 기존 파일과 중단된 다운로드 재사용.
- 재시작 시 호스트에서 인덱스·메타데이터의 SHA-256과 11개 shard의 텐서 데이터 총 바이트 수를 검증한다. 파일이 누락된 경우에만 CPU 컨테이너에서 다운로드를 재개하고 다시 검증한다. 같은 크기의 가중치 손상까지 검출하는 전체 해시 검사는 수행하지 않는다. `snapshots`와 `blobs`를 포함하는 model 폴더 전체를 mount.
- Model 폴더 전체가 다른 디스크에 있는 경우 경로를 resolve해서 사용. 내부 symlink가 model 폴더 밖을 가리키면 원인과 함께 실패. [Forum cache 문제와 수정](https://forums.developer.nvidia.com/t/385463/12).
- 시작 전 약 98GiB available memory 필요. 다른 서버를 자동으로 종료하지 않음. 기본 기동 약 5–6분은 upstream 측정이며 host별 차이 있음.
- `down` 후 weight와 `qwen38-flash-next-125b-a6b-vllm-salient-runtime` volume 유지.
- [10/22 공개 측정](https://github.com/salient-data/qwen38-next-dgx-recipe/tree/7432036e7d549ed266d16832c43ea960f2cb7d55/results/2026-10-22-8e2beaa3): C1 혼합 40 prompts 중앙값 69.3 t/s, prose 41.0 t/s, C6 합산 91.9 t/s. 첫 C6 실행은 82.6 t/s로 낮았으며 workload·warmup 조건을 함께 비교해야 한다.
- 기존 model revision·metadata checksum·draft map·runtime volume·NVIDIA Sync launcher는 유지한다. Image 갱신은 별도 `build`, `down`, `up` 후 적용된다.

## NVIDIA Sync Custom app

기존 `8006` 터널 항목의 Launch Script를 아래로 교체하고 **Launch in Terminal**을 켠다.
Name은 `Qwen38-Next-Flash`, Port는 `8006`, Auto open in browser는 끈다.
Sync는 SSH 터널을 열며 host API는 기존 loopback binding을 유지한다.

```bash
exec bash "$HOME/Desktop/Projects/llm-sandbox/recipes/qwen38-flash-next-125b-a6b-vllm-salient/nvidia-sync.sh"
```

Image가 없거나 outdated인 경우 Sync 작업 메뉴의 **1번 준비·실행**을 선택한다. 별도 terminal에서도 아래처럼 실행할 수 있다. 기존 NVIDIA Sync의 27B 모델은
Sync에서 먼저 중지한다. 스크립트는 다른 모델을 자동 종료하지 않으며 memory guard를 유지한다.

```bash
cd "$HOME/Desktop/Projects/llm-sandbox"
./lab build qwen38-flash-next-125b-a6b-vllm-salient
# 같은 DGX의 Open WebUI를 사용한다면 한 번 실행
./lab connect open-webui
```

- 메뉴는 1번 준비·실행, 2번 상태·로그, 3번 종료로 구성한다. 준비·실행은 lab build → up을 호출하고 READY 때 OpenCode 설정도 자동 갱신한다. 실패하면 원래 오류를 보여 주고 메뉴로 돌아온다. 설정 교체는 3번 종료 후 1번 준비·실행한다.
- Terminal: build/up 출력·경과 시간, vLLM loading/compilation 로그, 15초 간격 API 준비 검사. 로그 중 Enter는 모델을 유지하고 메뉴로 돌아간다. `READY`는 예상 model ID 응답 확인 후 출력. 임의 진행률은 표시하지 않는다.
- Sync를 실행한 PC의 API: `http://127.0.0.1:8006/v1`.
- 같은 DGX의 Open WebUI API: `http://qwen38-flash-next-125b-a6b-vllm-salient:8000/v1`.
- Open WebUI 관리자 Connections의 OpenAI API URL에 Docker 주소 등록; API key는 비우거나 `EMPTY`.
- `http://<DGX-IP>:8006/v1`은 loopback binding이라 직접 접속 불가. Sync tunnel과 Docker 주소를 각 client 위치에 맞게 사용한다.
- Sync Close/terminal 종료는 log viewer·터널만 닫고 Docker를 유지한다. 준비 중 중단한 경우 `-prepare` container가 남을 수 있으므로 같은 down 명령으로 정리 후 재시도한다.
- 모델 종료: `./lab down qwen38-flash-next-125b-a6b-vllm-salient`.

테스트는 모의 Docker로 기동 경로를 검증한다. 실제 GPU 준비 여부는 lab status로 확인한다.
