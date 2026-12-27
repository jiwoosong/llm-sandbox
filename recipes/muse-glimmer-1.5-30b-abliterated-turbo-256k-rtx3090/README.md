# Muse Glimmer 1.5 30B Abliterated · RTX 3090

[실행과 비교](../../docs/muse-3090-comparison.md) · [glimmer-turbo 소스](https://github.com/NevermindNilas/glimmer-turbo/tree/109555b1c7768ebc97f8bb292c87b97141e7e820)

공식 INT4 가중치와 rank-2 LoRA는 512K 레시피와 공유한다. Q8 K/V와 256K 문맥으로 fused attention을 사용할 수 있게 했다. GPU 비전과 DFlash2를 함께 쓰므로 배치는 512, 마이크로배치는 128로 시작한다. 선택적 8비트 프롬프트 연산은 비활성 상태다. 성능과 최대 VRAM은 실측 전이다.
