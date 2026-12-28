ARG BASE_IMAGE=lab/blazux-flash-next:a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156
FROM ${BASE_IMAGE}

# Build the pinned upstream v0.31 Dockerfile; keep its patches upstream-owned.
# Converter bytes are unchanged: existing hybrid volumes remain reusable.
ADD --checksum=sha256:52c80c0d6303384dd644fcb60663c28750d9c700343cf2b8258fcf8d1f890629 https://raw.githubusercontent.com/blazux/qwen3.8-Flash-DGX/a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156/tools/fp8_convert.py /opt/lab/fp8_convert.py
COPY prepare.py /opt/lab/prepare.py
ADD --checksum=sha256:4245ba4f6cce24ce10840b4db586ef4fbd361248250a15e1e5c22feb2ac4fc18 https://raw.githubusercontent.com/blazux/qwen3.8-Flash-DGX/a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156/LICENSE /opt/lab/LICENSE.blazux
LABEL io.llm-sandbox.recipe="qwen38-flash-next-125b-a6b-vllm-blazux" \
      io.llm-sandbox.upstream="blazux/qwen3.8-Flash-DGX@a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156"
