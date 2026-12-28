# MiaAI's required overlays on its pinned single-Spark image.
FROM ghcr.io/0xsero/deepseek-v4-flash-0731-spark-sparkinfer@sha256:2e077489a83a0360952828051fe7f7a32c1801e5ce8436d85f7267583d614ff4

ADD --checksum=sha256:018341671bc6f9bdf5302cde3795e1d7b4845fa74f6c760421e4872f62596d88 \
    https://codeload.github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/tar.gz/fdcd538fbf95fb15b2d6850db9613d22b2c889b8 /tmp/mia-overlay.tar.gz
RUN set -eu; \
    mkdir /tmp/mia-overlay; \
    tar -xzf /tmp/mia-overlay.tar.gz --strip-components=1 -C /tmp/mia-overlay; \
    patch_dir=/tmp/mia-overlay/image-patch; \
    cp "$patch_dir/coalesce_rank_sliced_exl3.py" /opt/recipe/scripts/; \
    cp "$patch_dir/entrypoint-256k.sh" /opt/recipe/scripts/entrypoint.sh; \
    cp "$patch_dir/serve-ds4-flash.sh" /opt/vllm/serve-ds4-flash.sh; \
    cp "$patch_dir/vllm/models/deepseek_v4/nvidia/dspark.py" /opt/vllm/vllm/models/deepseek_v4/nvidia/dspark.py; \
    cp "$patch_dir/sparkinfer/moe/fused_moe/_impl.py" /opt/sparkinfer/sparkinfer/moe/fused_moe/_impl.py; \
    cp "$patch_dir/sparkinfer/moe/_shared/kernels/tiny_decode.py" /opt/sparkinfer/sparkinfer/moe/_shared/kernels/tiny_decode.py; \
    cp "$patch_dir/sparkinfer/attention/_shared/mla/prefill.py" /opt/sparkinfer/sparkinfer/attention/_shared/mla/prefill.py; \
    cp "$patch_dir/sparkinfer/attention/_shared/mla/prefill_mg.py" /opt/sparkinfer/sparkinfer/attention/_shared/mla/prefill_mg.py; \
    chmod +x /opt/recipe/scripts/entrypoint.sh /opt/vllm/serve-ds4-flash.sh; \
    bash -n /opt/recipe/scripts/entrypoint.sh; \
    bash -n /opt/vllm/serve-ds4-flash.sh; \
    mkdir -p /usr/local/share/licenses/mia-overlay; \
    cp /tmp/mia-overlay/LICENSE /usr/local/share/licenses/mia-overlay/; \
    rm -rf /tmp/mia-overlay /tmp/mia-overlay.tar.gz

# Upstream boot-time tool fix, installed once at build with exact versions.
# Import TileLang too: fail at build on the TVM-FFI mismatch reported in upstream issue #15.
RUN /opt/runtime-venv/bin/pip install --no-cache-dir 'xgrammar==0.2.4' 'transformers==5.13.1' && \
    /opt/runtime-venv/bin/python -c 'import tilelang, xgrammar, transformers; assert hasattr(xgrammar, "normalize_tool_choice"); assert transformers.__version__ == "5.13.1"'

ENTRYPOINT ["/bin/bash", "/opt/recipe/scripts/entrypoint.sh"]
CMD []
LABEL io.llm-sandbox.recipe="deepseek-v4-flash-0731-284b-a13b-vllm-miaai-reap216" \
      io.llm-sandbox.upstream="https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/tree/fdcd538fbf95fb15b2d6850db9613d22b2c889b8"
