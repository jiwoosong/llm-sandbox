ARG BASE_IMAGE=lab/blazux-flash-next:d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b
FROM ${BASE_IMAGE}

# Build the pinned upstream v0.33 Dockerfile; keep its patches upstream-owned.
# The converter is unchanged; this variant prepares a separate NVIDIA hybrid.
ADD --checksum=sha256:52c80c0d6303384dd644fcb60663c28750d9c700343cf2b8258fcf8d1f890629 https://raw.githubusercontent.com/blazux/qwen3.8-Flash-DGX/d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b/tools/fp8_convert.py /opt/lab/fp8_convert.py
COPY prepare.py /opt/lab/prepare.py
ADD --checksum=sha256:4245ba4f6cce24ce10840b4db586ef4fbd361248250a15e1e5c22feb2ac4fc18 https://raw.githubusercontent.com/blazux/qwen3.8-Flash-DGX/d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b/LICENSE /opt/lab/LICENSE.blazux
LABEL io.llm-sandbox.recipe="qwen38-flash-next-125b-a6b-vllm-blazux-mtp-fast" \
      io.llm-sandbox.upstream="blazux/qwen3.8-Flash-DGX@d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b"

# Upstream effort aliases on the pinned checkpoint template; HF cache stays intact.
ADD --checksum=sha256:c3cf9e34abf4f9e36c2d72165aa9c132d3e2a725b6c2586aaa3a8af9d7a81041 https://huggingface.co/nvidia/Qwen3.8-Flash-Next-NVFP4/resolve/fc694b54fb0174e0913e6adf86691ef85a4ead47/chat_template.jinja /opt/lab/chat_template.jinja
COPY template_alias.py /opt/lab/template_alias.py
RUN python3 /opt/lab/template_alias.py /opt/lab/chat_template.jinja
