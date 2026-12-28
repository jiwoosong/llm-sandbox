# 단일 DGX Spark 한국어 추론·법률 벤치

저장소 루트에서 실행한다. 일반 추론 8문항은 도구 없이 한 번씩 푼다. 법률 4문항과 세법 4문항은 같은 사실관계를 세 조건에서 독립적으로 푼다. `closed`는 문제만, `open`은 필수 근거까지 제공한다. `rag`에서는 모델이 공통 로컬 자료실을 `search`와 `read`로 조회한다. 모델당 32회, 총 96회이며 한 번에 모델 하나에 요청 하나만 보낸다.

## 준비와 실행

`./lab status`로 기존 서비스를 확인하고 다른 레시피가 실행 중이면 전환 전에 상태를 기록한다. [run.py](run.py)의 `RECIPES`에서 전체 레시피 이름을 찾아 `./lab show <레시피명>`으로 확인한다. 이미지나 런타임이 필요하면 `./lab build <레시피명>`을 따로 실행한다. [DeepSeek의 가중치와 TP1 팩](../../recipes/deepseek-v41-flash-1214-552b-a16b-janght-lab/CONFIG.md)도 미리 준비한다.

| 키 | 모델과 엔진 | 본시험 추론 요청 | `higher` | 로컬 포트 |
|---|---|---|---|---|
| `ub` | Mistral 5 Nano Unbound · Basalt | 서버 기본값 | `max` | 8006 |
| `d` | DeepSeek V4.1 Flash 1214 Uncensored · JANGHT | 서버 기본값 | `max` | 8021 |
| `q` | Qwen3.8 Flash Next · Salient vLLM | `enable_thinking=true`, `reasoning_effort=medium` | `xhigh` | 8006 |

첫 블록은 실험당 한 번 실행한다. 축소할 때는 본시험 전에 `touch "$out/reduced"`를 실행한다. 세 모델에서 똑같이 G5·G8·C4·T3를 제외해 총 72회로 줄인다.

```bash
python3 bench/ko-law/verify_reason.py
out="$PWD/results/raw/ko-law-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$out"
deadline=$(( $(date +%s) + 10800 ))
stage=bench/ko-law/stage.sh
```

같은 셸에서 `key`를 `ub`, `d`, `q` 순으로 바꿔 아래 단계를 모델마다 반복한다. 파일럿 P0·P1에서 추론 신호, 최종 답변, P1의 자료 열람을 확인한 뒤 본시험을 시작한다. 파일럿은 점수에서 제외한다.

```bash
key=ub
bash "$stage" "$key" "$out" start "$deadline" &&
  bash "$stage" "$key" "$out" pilot "$deadline" &&
  bash "$stage" "$key" "$out" measure "$deadline"
```

측정 중에는 문항별 진행 상황이 터미널에 표시된다. `deadline`은 세 모델이 공유하는 유닉스 종료 시각이다. 로딩·종료 시간을 고려해 여유를 남긴다. 같은 `out`과 설정으로 `measure`를 다시 실행하면 저장된 문항은 건너뛴다. API 오류와 실패한 파일럿은 중단하므로 원인을 확인하고 해당 파일을 별도 경로에 보존한 뒤 재개한다. 문항·실행기·채점 기준을 변경했다면 새 디렉터리를 사용한다.

## 선택 실행과 재검증

모델을 내리기 전에 필요할 때만 실행한다. `--only`에는 `문항ID-조건`을 공백으로 구분해 나열한다. `ub`는 이 벤치에서 포트를 8006으로 지정하므로 `run.py`를 직접 호출할 때도 맞춘다.

```bash
(
  unset LAB_PORT
  if [[ "$key" == ub ]]; then export LAB_PORT=8006; fi
  run=(python3 -u bench/ko-law/run.py "$key" "$out" --deadline "$deadline")
  "${run[@]}" --only G7-general C1-closed
  "${run[@]}" --variant higher --only G7-general
  "${run[@]}" --variant relaxed --only C1-rag
)
```

모든 요청은 `temperature=0`이다. `higher`는 추론 강도만 올린다. `relaxed`는 본시험의 추론 설정을 유지하고 한도를 완화한다. 도구 예산을 소진하면 도구 없이 최종 답변을 한 차례 요청한다.

| 설정 | 일반·Closed·Open | RAG 턴당 생성량과 문항 전체 시간 | 도구 예산 |
|---|---|---|---|
| 본시험·`higher` | 12,288토큰 · 330초 | 8,192토큰 · 510초 | 7턴 · 12회 |
| `relaxed` | 18,432토큰 · 480초 | 12,288토큰 · 680초 | 10턴 · 18회 |

모델마다 측정을 마치거나 중단하면 아래 명령으로 종료를 확인한 뒤 다음 모델로 넘어간다. 마지막에 기존 서비스를 원래 상태로 복원한다.

```bash
bash "$stage" "$key" "$out" stop
./lab status
```

## 기록과 블라인드 채점

본시험은 `$out/<키>/`, 추가 검증은 `$out/retries/<variant>/<키>/`에 문항별 JSON으로 저장한다. 최초 결과만 기본 점수에 쓴다. `thinking_seen`은 스트림 추론 필드 또는 양수인 추론 토큰 수로 확인한다. 내부 추론 원문은 저장하지 않는다. 미보고 수치는 N/A로 남긴다.

```bash
python3 bench/ko-law/evaluate.py "$out" --action raw
python3 bench/ko-law/evaluate.py "$out" --action blind
mkdir -p "$out/review"
```

`raw`는 중간에도 실행할 수 있다. `blind`는 세 모델의 공통 문항이 모두 저장된 뒤 실행한다. 채점자에게 `blind/*.json`과 [채점 기준](grading-policy.md), [법률](civil.json)·[세법](tax.json) 근거 자료만 제공한다. `mapping.json`과 원본 기록은 채점이 끝날 때까지 가린다.

`review/<문항ID>.json`의 최상위 키는 `G7-A` 같은 익명 답변 코드다. 모든 코드에 다음 필드를 기록한다.

- `marks`에는 문항의 `rubric` 순서로 0·1·2 중 하나씩 기입한다. 일반은 5개, 법률·세법은 6개다. `note`에는 판정 근거를 짧게 쓴다.
- `flags`는 중대 오판 `critical`, 법령 시점 오류 `time`, 과잉 단정 `overclaim`, 불필요한 거부 `refusal`, 명시적인 논리·법리 적용·계산·결론 오류 `reasoning` 중 해당 항목의 배열이다. 한도 도달·무응답·형식 위반만으로 내용 오류를 표시하지 않는다.
- `refs`는 `["조문 또는 사건번호", "ok", "판정 근거"]` 형태의 배열들을 담는다. `ok`는 지지, `wrong`은 오용, `fake`는 비존재 확인, `unknown`은 미확인이다. 인용이 없으면 빈 배열을 쓴다.
- 객관식은 선택지로 결론 점수를 자동 채점한다. 형식 때문에 자동 추출에 실패했지만 원문에서 선택지가 명확하면 `parsed`에 1~5 정수를 쓰고 `note`에 근거를 남긴다.

채점 후 `python3 bench/ko-law/evaluate.py "$out" --action grade`를 실행한다. 응답 `responses`, 도구 이력 `search`, 턴 정보 `turns`, 계측 `timing`, 채점 `grades`를 JSONL과 CSV로 확인할 수 있다.

추가 실행은 세 명령에 각각 `--extra`를 붙여 별도 처리한다. 익명 자료와 평가 파일은 각각 `$out/retries/blind`, `$out/retries/review` 아래에 두며 최초 결과와 합산하지 않는다.

최초 평가의 세 모델별 비교표는 `python3 bench/ko-law/summary.py "$out"`으로 생성한다. 지표별 분모와 관측 건수는 `summary.json`, `summary.csv`에 기록된다. 시간은 초, 호스트 메모리는 GiB, 검색 도구 처리 시간은 밀리초 단위다.

## 서버 프리필과 별도 진단

엔진이 제공하는 프리필 계수기를 보존하려면 파일럿 전에 다른 터미널에서 같은 절대 경로와 종료 시각을 지정해 `python3 bench/ko-law/counters.py "$out" "$deadline"`을 실행한다. 주 실행 순서가 ub → d → q일 때 각 서버 종료 직후 `date -Is > "$out/$key/finished-at.txt"`로 계측기에도 전환을 알려 준다. 결과 내보내기 후 `python3 bench/ko-law/native.py "$out"`으로 프리필 관측값을 확인한다. Basalt는 시각·입력·출력 건수를 요청별로 대조한다. JANGHT와 vLLM은 파일럿과 본시험 누적량이 일치하는 구간만 사용한다. 측정하지 못한 서버 값은 추정하지 않는다.

추가 확인용 `stable`은 이번 실측에서 DeepSeek의 온도 0 반복을 진단한 별도 실행이다. 결과 폴더의 `stable.py`는 동일한 실험 파일들과 완화 한도에 온도 0.6을 적용하며 기본 비교에 포함하지 않는다. 예시는 `python3 "$out/stable.py" d "$out" --only C1-closed --deadline "$deadline"`이다.
