FROM ghcr.io/salient-data/qwen38-next-dgx@sha256:d55a2740651064f6c8aba20bc9ada104ae9df0a793cc87d0c170d312aa052b4d

# The measured ARM64 build already contains Salient's 14 vLLM patches.
ADD --checksum=sha256:d22ff5232d12f6935add32541a2a447976349217e5b125669fab0e92e3e2a20b https://raw.githubusercontent.com/salient-data/qwen38-next-dgx-recipe/7432036e7d549ed266d16832c43ea960f2cb7d55/recipe/draft-token-maps/d22ff5232d12f6935add32541a2a447976349217e5b125669fab0e92e3e2a20b.json /opt/lab/draft-token-map.json

LABEL io.llm-sandbox.recipe="qwen38-flash-next-125b-a6b-vllm-salient" \
      io.llm-sandbox.upstream="salient-data/qwen38-next-dgx-recipe@7432036e7d549ed266d16832c43ea960f2cb7d55"

ENTRYPOINT ["vllm", "serve"]
