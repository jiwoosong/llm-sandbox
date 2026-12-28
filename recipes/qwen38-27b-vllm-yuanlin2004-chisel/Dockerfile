# Image measured by upstream; ARM64 manifest verified 2026-11-12.
# vLLM 0.31.1rc1.dev380+g6202d0fb1.d20261013; image built 2026-10-12.
FROM ghcr.io/spark-arena/dgx-vllm-eugr-nightly@sha256:b77010699ec42ab88b3409f4dd101f2288dfd8895e2778e5bb737e03a20953f0

LABEL io.llm-sandbox.recipe="qwen38-27b-vllm-yuanlin2004-chisel" \
      io.llm-sandbox.recipe-source="yuanlin2004/chisel-spark-recipes@0439649e09a325ffb5fdfaf6fbe06c8ce386f6fd"

COPY chisel-passes /opt/chisel-passes
COPY LICENSE.upstream /opt/chisel-passes/LICENSE.upstream
RUN python3 -m pip install --no-deps --no-build-isolation /opt/chisel-passes

ENTRYPOINT ["vllm", "serve"]
