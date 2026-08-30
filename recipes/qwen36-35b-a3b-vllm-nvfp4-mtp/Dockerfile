ARG BASE_IMAGE=vllm/vllm-openai@sha256:2f726db9babd627fb59addaed2038577fc767108680901271b069d91759d1286
FROM ${BASE_IMAGE}

USER root

# vLLM 0.25.0 already contains the SM121 CUDA, PyTorch, and FlashInfer stack.
# PyAV is the only extra runtime dependency needed for video inputs.
RUN /usr/bin/python3 -m pip install --no-cache-dir av==18.0.0 \
    && /usr/bin/python3 -c "import av, vllm; assert av.__version__ == '18.0.0'; assert vllm.__version__ == '0.25.0'"

LABEL io.llm-sandbox.recipe="qwen36-35b-a3b-vllm-nvfp4-mtp" \
      io.llm-sandbox.upstream="https://github.com/NNNtrance/Qwen3.6-35B-A3B-NVFP4-Fast-DGX-Spark/tree/b96570ab1a14898b0d5c902e45ae42c3d1470eeb"
