# syntax=docker/dockerfile:1
# Keep the arm64 extensions from the exact vLLM nightly used by dedene.
ARG BASE_IMAGE=vllm/vllm-openai:nightly-5443de9e975463966b139b7d0432f074b3f0cfc2@sha256:c5386f49ce892849d0e8eaa1012017c65476279c924b1aa81bc1b2faf9e8a58a
FROM ${BASE_IMAGE}
WORKDIR /
ARG TUNE_REVISION=d85f0c07b127ec36c74899fc0e0f1169c59ff29e
ADD --checksum=sha256:0dec3ad4ea08560fcd8283fc4952249267978dc712033d2f99f2f1d0f07729ea \
    https://codeload.github.com/mistral/Mistral5-NemoChonk-Preview/tar.gz/16916ca8d880553d3fa46e40715654c1b6d2f2c3 /tmp/fork.tar.gz
ADD --checksum=sha256:fcdedc2e5ae2886a455f1b69de18781f5cec9fecf517eaf7fee825b86ad64642 \
    https://codeload.github.com/dedene/NemoChonk-Nano-95B-A7B-DGX-Spark/tar.gz/8245b36188618aa11c3f30ad8553a2bff9423b27 /tmp/port.tar.gz
ADD --checksum=sha256:4ee9e02ac8501d9ea408997288e4397f561e3b53cccaac7242f4aa95f97004f7 \
    https://codeload.github.com/Djordje-Stojanovic/dgx-spark-inferencetune/tar.gz/${TUNE_REVISION} /tmp/tune.tar.gz

# Apply the SM121 port before the parser and draft-head overlays. Preserve all licences.
RUN set -eu; \
    mkdir -p /tmp/fork /opt/port /opt/tune; \
    tar -xzf /tmp/fork.tar.gz -C /tmp/fork --strip-components=1 --exclude='*.so'; \
    tar -xzf /tmp/port.tar.gz -C /opt/port --strip-components=1; \
    tar -xzf /tmp/tune.tar.gz -C /opt/tune --strip-components=1; \
    pkg=$(python3 -P -c 'from pathlib import Path; import vllm; print(Path(vllm.__file__).parent)'); \
    cp -a /tmp/fork/vllm/. "$pkg/"; \
    cp /tmp/fork/LICENSE /opt/Mistral5-NemoChonk-Preview.LICENSE; \
    rm -rf /tmp/fork /tmp/fork.tar.gz /tmp/port.tar.gz /tmp/tune.tar.gz; \
    uv pip install --system --break-system-packages --no-cache 'mistral_common[image]==2.0.0rc1'; \
    python3 /opt/port/patches/sm121.py "$pkg"; \
    bash /opt/tune/nemochonk-95b/patches/apply.sh; \
    python3 -P -c 'import vllm.models.mistral.mistral_large5.nvidia.model, vllm.tokenizers.mistral, humming, mistral_common'

# Leave all tuning flags in the upstream launcher, changing only the API alias.
RUN set -eu; \
    command -v taskset; \
    script=/opt/tune/nemochonk-95b/engine.sh; \
    sed -i 's/--served-model-name nano /--served-model-name "$SERVED_MODEL" /' "$script"; \
    grep -F -- '--served-model-name "$SERVED_MODEL"' "$script"; \
    bash -n "$script"
LABEL io.llm-sandbox.upstream="Djordje-Stojanovic/dgx-spark-inferencetune@${TUNE_REVISION}"
