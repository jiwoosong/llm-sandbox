#!/usr/bin/env bash
# Ubuntu x86_64; run as the normal user. GPU driver changes require a separate reboot.
set -euo pipefail
cd "$(dirname "$0")"
if (( EUID == 0 )); then echo 'Run as your normal user, without sudo before bash.' >&2; exit 1; fi
source /etc/os-release
if [[ "$ID" != ubuntu || "$(uname -m)" != x86_64 ]]; then
    echo 'This host setup supports Ubuntu x86_64. Configure Docker + NVIDIA Toolkit manually on other distributions.' >&2; exit 1
fi
if ! command -v nvidia-smi >/dev/null || ! nvidia-smi >/dev/null; then
    echo 'Install the NVIDIA driver first: sudo ubuntu-drivers install; then reboot and rerun.' >&2; exit 1
fi
driver_major="$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1 | cut -d. -f1)"
if (( driver_major < 580 )); then echo 'CUDA 13 requires NVIDIA driver 580 or newer. Upgrade the driver and reboot first.' >&2; exit 1; fi
sudo -v
sudo apt-get update
sudo apt-get install -y --no-install-recommends ca-certificates curl gnupg
setup_tmp="$(mktemp -d -t llm-sandbox-rtx.XXXXXX)"
trap 'rm -rf "$setup_tmp"' EXIT
if ! command -v docker >/dev/null; then
    sudo install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o "$setup_tmp/docker.asc"
    sudo install -m 0644 "$setup_tmp/docker.asc" /etc/apt/keyrings/docker.asc
    echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" > "$setup_tmp/docker.list"
    sudo install -m 0644 "$setup_tmp/docker.list" /etc/apt/sources.list.d/docker.list
    sudo apt-get update
    sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
docker compose version >/dev/null
sudo docker info >/dev/null
if ! command -v nvidia-ctk >/dev/null; then
    curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey -o "$setup_tmp/key.asc"
    gpg --batch --dearmor --output "$setup_tmp/keyring.gpg" "$setup_tmp/key.asc"
    sudo install -m 0644 "$setup_tmp/keyring.gpg" /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
    curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
        | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' > "$setup_tmp/nvidia.list"
    sudo install -m 0644 "$setup_tmp/nvidia.list" /etc/apt/sources.list.d/nvidia-container-toolkit.list
    sudo apt-get update
    sudo apt-get install -y nvidia-container-toolkit=1.20.2-1 nvidia-container-toolkit-base=1.20.2-1 \
        libnvidia-container-tools=1.20.2-1 libnvidia-container1=1.20.2-1
fi
if ! sudo docker info --format '{{json .Runtimes}}' | grep -q '"nvidia"'; then
    if sudo test -f /etc/docker/daemon.json; then
        sudo cp -a /etc/docker/daemon.json "/etc/docker/daemon.json.llm-sandbox-rtx-$(date +%Y%m%d-%H%M%S).bak"
    fi
    sudo nvidia-ctk runtime configure --runtime=docker
    running_containers="$(sudo docker ps --format '{{.Names}}')"
    if [[ -n "$running_containers" ]]; then
        echo "$running_containers"
        echo 'Other containers are running. When their interruption is acceptable, run sudo systemctl restart docker, then rerun this setup script.' >&2
        exit 2
    fi
    sudo systemctl restart docker
fi
echo 'Docker and NVIDIA Container Toolkit are ready.'
