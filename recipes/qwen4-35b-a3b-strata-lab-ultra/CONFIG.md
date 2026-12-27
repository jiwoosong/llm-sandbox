# Qwen4 35B-A3B Ultra · Strata 0.2.44 · 단일 GB10

2026-12-27에 [ARM64 릴리스](https://github.com/Niko1221/Strata/releases/tag/v0.2.44), [DGX Spark 안내](https://github.com/Niko1221/Strata/blob/464a7bde8c67caf98a65a971fa8bc9856720941c/docs/DGX_SPARK_LINUX.md), [모델별 설정과 체크섬](https://github.com/Niko1221/Strata/blob/464a7bde8c67caf98a65a971fa8bc9856720941c/terminal/strata_control/qwen4_family.py)을 확인했다.

- 공개 `ghcr.io/niko1221/strata:0.2.44-cuda13`은 amd64 이미지다. 이 레시피는 Ubuntu 24.04 ARM64에서 Strata의 Linux aarch64 배포 목록에 있는 Control 0.1.96과 SM121용 기본 엔진 및 Q4 Lite 0.1.94를 사용한다. 드라이버 하한은 580.65다. 패키지와 컨테이너 진입 스크립트의 SHA-256을 고정했다.
- [Ultra 팩](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/tree/7075570aadec5c33168c9295521d032bc2b83c48)과 MTP, GPU 비전, INT8 KV, 131,072 토큰, 동시 요청 1개로 시작한다. Loop는 꺼 둔다. PLE 표는 Strata가 메모리에 따라 고른다. 파일 크기는 Q4 표일 때 약 41 GB, Q8일 때 약 51 GB다. 변환과 이미지 공간이 추가로 필요하다. 배포처의 다운로드 보조 경로에서도 Control이 파일 크기와 해시를 확인한다.
- 엔진의 실제 모델 ID는 `qwen4-35b-a3b-ultra`다. 공유 폴더 `/data`에는 변환한 모델, 프리셋과 자동으로 만든 API 키가 남는다. `down`은 이 폴더를 유지한다.

```bash
NAME=qwen4-35b-a3b-strata-lab-ultra
./lab build "$NAME"
./lab up "$NAME"
docker logs -f "$NAME"    # Ctrl+C로 로그 조회만 종료
./lab status "$NAME"
```

API가 준비되면 같은 호스트의 클라이언트는 `http://127.0.0.1:8015/v1`에 연결한다. Docker 클라이언트는 `./lab show "$NAME"`의 Docker URL을 사용한다. 두 경우 모두 인증이 필요하다. 벤치마크 키는 해당 명령에만 전달한다.

```bash
KEY_FILE="${XDG_DATA_HOME:-$HOME/.local/share}/llm-sandbox/$NAME/state/api-key"
TOOL_EVAL_API_KEY="$(cat "$KEY_FILE")" ./lab bench "$NAME" --profile smoke
# 사용 후
./lab down "$NAME"
```

실제 ARM64 CLI의 `launch --plan`에서 요청한 모델과 MTP·문맥·비전 설정을 확인했다. 계획 검사에는 GPU 엔진이나 가중치를 설치하지 않았다. 이전 Qwen3.8의 공개 처리량은 이 모델의 실측값으로 사용하지 않는다. 엔진을 바꿀 때는 Control과 두 엔진 버전, 디렉터리 구조, 모델 ID, 인증 및 이미지 입력을 함께 재검증한다.
