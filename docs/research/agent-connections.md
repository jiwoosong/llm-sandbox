# Agent 연결 인터페이스

확인일: 2026-12-30. 출처: 공식 문서·설치된 CLI help/source. 연결 config와 request shape 확인용이며 모델 성능 평가가 아니다. 클라이언트 major version·API transport·template 변경 시 재검증한다.

| 클라이언트 | 확인 기준 | 적용한 형식 |
|---|---|---|
| OpenCode | 설치 2.7.0, 공식 providers/config 문서 | `providers`, `@opencode/ai/providers/openai-compatible`, `settings.baseURL/apiKey`, `discovery.format=openai`, 명시적 `modelID`·capabilities·limit. 기존 V1 `provider/npm/options` 형식은 별도 렌더링 |
| Hermes | 설치 1.0.8, local source a6a705983d77, 공식 named providers 문서 | `providers.<name>.api`, `transport=chat_completions`, `default_model`, `models.<id>.context_length/supports_vision/supports_reasoning/reasoning_efforts`, `discover_models`, `key_env`/`key_cmd`. `config get/set`이 기존 YAML을 보존 |
| Pi | 공식 Pi models/model configuration 문서 (실행 파일 미설치) | `~/.pi/agent/models.json`, `providers.<name>.baseUrl/api/apiKey`, `api=openai-completions`, `authHeader=true`, 명시적 모델의 `id/input/reasoning/contextWindow/maxTokens/compat` |

- OpenAI `/models`만으로 문맥·도구·vision이 모두 확정되지 않는다. 알려진 served ID에 레시피 메타데이터를 적용한다. OpenCode 모델 키를 실제 served ID와 일치시켜 discovery의 중복 별칭을 피한다.
- OpenCode 키는 `{file:/absolute/path}` / `{env:NAME}`. Hermes `key_cmd`는 `cat -- <shell-quoted-path>`. Pi는 `!cat -- <shell-quoted-path>` / `${NAME}`. 실제 key 값은 내보내지 않는다.
- Hermes 1.0.8의 첫 실행 guard는 선택되지 않은 named provider만으로는 setup 완료로 보지 않는다. 설정이 없는 첫 등록에만 `model.provider=custom:<name>`과 `model.default`를 초기화하며 기존 선택은 보존한다.
- Hermes에는 출력 cap 설정이 없으므로 `output`을 가짜 설정 키로 쓰지 않는다. Context override와 native image flag는 named model에 scope한다.
- Pi `/model`은 models.json을 다시 읽는다. 임의 서버에 대한 범용 `/models` discovery라고 설명하지 않는다. Effort vocabulary를 알 때만 `supportsReasoningEffort`와 `thinkingLevelMap`을 설정한다.
- V1/V2 설정 형식을 한 provider 블록에서 혼용하지 않는다. 기존 recipe wrapper와 NVIDIA Sync의 모델 생성 경로를 보존한다.
- 기본 점검은 GET inventory만 사용한다. 연결 검사의 인증 요청은 HTTP redirect·환경 proxy를 따르지 않는다. `up`에서 client 설정을 자동 변경하지 않는다.

## Sources

- [OpenCode custom providers · gateway discovery](https://opencode.ai/docs/providers/#gateway-model-discovery)
- [OpenCode configuration](https://opencode.ai/docs/config/)
- [Hermes providers](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/integrations/providers.md)
- [Pi compatible endpoints](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/models.md)
- [Pi models configuration](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/models-configuration.md)
