# Muse Glimmer 1.5 30B CHiPS · Strata v0.2.44 · RTX 3090

[실행과 비교](../../docs/muse-3090-comparison.md) · [공식 이미지 사용법](https://github.com/Niko1221/Strata/blob/v0.2.44/docs/DOCKER.md) · [모델 목록과 해시](https://github.com/Niko1221/Strata/blob/v0.2.44/terminal/strata_control/glimmer_family.py)

CHiPS UD-Q4_K_XL에는 거절 완화가 이미 반영되어 있다. 별도 LoRA를 추가하지 않는다. 공식 이미지의 Glimmer 플래너가 GPU에 맞춰 DFlash2 사용 여부를 정한다. 시작 로그에서 실제 선택을 확인한다. 모델과 비전 파일은 Strata가 첫 실행 시 관리한다.
