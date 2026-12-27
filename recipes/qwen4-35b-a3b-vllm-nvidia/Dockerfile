# Linux ARM64 child of vllm/vllm-openai:qwen4, CUDA 13.2.1.
FROM vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67

RUN python3 -c "import huggingface_hub, tiktoken"
LABEL io.llm-sandbox.recipe="qwen4-35b-a3b-vllm-nvidia" \
      io.llm-sandbox.upstream="NVIDIA/local-ai-inference-recipes@9ba35fd7c76e1fcd09456fdd51e3ee9cd85f2e85"
ENTRYPOINT ["vllm", "serve"]
