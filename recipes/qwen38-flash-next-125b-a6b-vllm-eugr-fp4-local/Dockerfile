# eugr/spark-vllm-b12x:latest, resolved 2026-11-12; built 2026-11-02.
# Registry config: linux/arm64, CUDA 13.0.2, PyTorch 2.13.0.
# FP4-Local compressed scales require this B12X build, not stock vLLM.
FROM eugr/spark-vllm-b12x@sha256:19ab778dd57f019c44caf5df91a671cf688923d1ca9fa8ce92be0c9acb46d215

LABEL io.llm-sandbox.recipe="qwen38-flash-next-125b-a6b-vllm-eugr-fp4-local" \
      io.llm-sandbox.recipe-source="eugr/spark-vllm-docker@6430ce19343e5c406a3b9c65d2fc8a9f4bc672ba"

ENTRYPOINT ["vllm", "serve"]
