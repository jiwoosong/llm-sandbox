FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c

# Driver-only NVIDIA ARM64 release. Building does not run Flare or fetch a core.
ADD --checksum=sha256:5aa3fb7c3846cd5a2a4089272b6e801f4279c750ed7ed1952f58391542b0943e https://github.com/NVIDIA/hyperflare-inference/releases/download/v0.7.11/flare-linux-arm64.tgz /opt/flare.tgz
ADD --checksum=sha256:9f3b279898a51d852bb2385f83f10532be7750190c362626f263a2c38be19e3f https://huggingface.co/sparkarena/Muse-Glimmer-1.5-30B-NVFP4-DFlash2-Vision-1M-FLARE/resolve/34b62058302b424364882e4d2fb05ac7ad94646e/publisher.json /opt/publisher.json
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libgcc-s1 \
    && rm -rf /var/lib/apt/lists/* \
    && tar -xzf /opt/flare.tgz -C /opt && test -x /opt/flare/flare \
    && chmod 0444 /opt/publisher.json

LABEL io.llm-sandbox.recipe="muse-glimmer15-30b-hyperflare-sparkarena" \
      io.llm-sandbox.hyperflare="v0.7.11"
ENTRYPOINT ["/opt/flare/flare", "run"]
