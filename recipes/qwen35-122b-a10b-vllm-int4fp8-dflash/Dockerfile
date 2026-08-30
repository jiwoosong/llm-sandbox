ARG BASE_IMAGE=ghcr.io/aeon-7/aeon-vllm-ultimate@sha256:be9e05a11da6e72607ab6f3e960993b253b673af0727005122a3266129a518e3
FROM ${BASE_IMAGE}

USER root

# Runtime compatibility patches vendored from the pinned upstream runbook.
COPY runtime/ /opt/llm-sandbox/runtime/

LABEL io.llm-sandbox.recipe="qwen35-122b-a10b-vllm-int4fp8-dflash" \
      io.llm-sandbox.upstream="https://github.com/Entrpi/qwen3.5-122B-A10B-on-spark/tree/a77cbdab26956ef6ac9cdca544e5fb9ec1f3bb2a"
