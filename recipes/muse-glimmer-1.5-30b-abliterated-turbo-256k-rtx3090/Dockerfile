# syntax=docker/dockerfile:1
FROM nvidia/cuda:13.0.2-devel-ubuntu24.04@sha256:5dc1bca23d05bd37b011be68ec470c03b403a5da07ec3a86e41af9470e9d0cc6 AS builder
ARG BUILD_JOBS=4
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake ninja-build git curl ca-certificates libssl-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git init -q && git fetch --depth 1 https://github.com/ggml-org/llama.cpp.git e922afc6eaafefa3aafe1ef5a806643171b46841 \
    && git -c advice.detachedHead=false checkout --detach FETCH_HEAD
RUN curl --fail --location --retry 5 https://raw.githubusercontent.com/NevermindNilas/glimmer-turbo/109555b1c7768ebc97f8bb292c87b97141e7e820/patches/glimmer-turbo.patch -o /tmp/glimmer-turbo.patch \
    && echo '44e515ba5d12dcc0ed7a096b39c8ca808718eb39109d488a5ef75f062e02424e  /tmp/glimmer-turbo.patch' | sha256sum -c - \
    && git apply --whitespace=nowarn /tmp/glimmer-turbo.patch \
    && curl --fail --location --retry 5 https://raw.githubusercontent.com/NevermindNilas/glimmer-turbo/109555b1c7768ebc97f8bb292c87b97141e7e820/patches/glimmer-w8-attn.patch -o /tmp/glimmer-w8-attn.patch \
    && echo '94a7385f20fa910a542d202cd8a66faa1a749a60e6b6011c59d8a91bc173bbaf  /tmp/glimmer-w8-attn.patch' | sha256sum -c - \
    && git apply --whitespace=nowarn /tmp/glimmer-w8-attn.patch \
    && curl --fail --location --retry 5 https://raw.githubusercontent.com/NevermindNilas/glimmer-turbo/109555b1c7768ebc97f8bb292c87b97141e7e820/patches/glimmer-mask-free-attn.patch -o /tmp/glimmer-mask-free-attn.patch \
    && echo '77a196d353d9cec69b3dc214eacd040d7d56b65f83437f13d86e4478efd92ec6  /tmp/glimmer-mask-free-attn.patch' | sha256sum -c - \
    && git apply --whitespace=nowarn /tmp/glimmer-mask-free-attn.patch \
    && curl --fail --location --retry 5 https://raw.githubusercontent.com/NevermindNilas/glimmer-turbo/109555b1c7768ebc97f8bb292c87b97141e7e820/patches/glimmer-chat-cache.patch -o /tmp/glimmer-chat-cache.patch \
    && echo '735297ae304a0b0631d0cf60c003f2931f839f0e45bfddc4484338fa3a125e65  /tmp/glimmer-chat-cache.patch' | sha256sum -c - \
    && git apply --whitespace=nowarn /tmp/glimmer-chat-cache.patch \
    && curl --fail --location --retry 5 https://raw.githubusercontent.com/NevermindNilas/glimmer-turbo/109555b1c7768ebc97f8bb292c87b97141e7e820/patches/glimmer-multi-slot.patch -o /tmp/glimmer-multi-slot.patch \
    && echo '2dad9da83fa36c02594cdf5b5a0cef1556626bb95cc67117dea1a5ddc5da0ded  /tmp/glimmer-multi-slot.patch' | sha256sum -c - \
    && git apply --whitespace=nowarn /tmp/glimmer-multi-slot.patch \
    && curl --fail --location --retry 5 https://raw.githubusercontent.com/NevermindNilas/glimmer-turbo/109555b1c7768ebc97f8bb292c87b97141e7e820/patches/glimmer-prompt-bits.patch -o /tmp/glimmer-prompt-bits.patch \
    && echo '99b6973fea98b7cf94e6f96f79037e8bca1a94b5dabc3f5cdca2476beca34c7a  /tmp/glimmer-prompt-bits.patch' | sha256sum -c - \
    && git apply --whitespace=nowarn /tmp/glimmer-prompt-bits.patch \
    && curl --fail --location --retry 5 https://raw.githubusercontent.com/NevermindNilas/glimmer-turbo/109555b1c7768ebc97f8bb292c87b97141e7e820/LICENSE -o /tmp/LICENSE.glimmer-turbo
# Compile native SASS for this recipe's single GPU; no GPU is needed during image build.
RUN cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON \
      -DCMAKE_CUDA_ARCHITECTURES=86-real -DGGML_NATIVE=OFF -DBUILD_SHARED_LIBS=OFF \
      -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_APP=OFF \
      -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF \
    && cmake --build build -j "$BUILD_JOBS" --target llama-server
FROM nvidia/cuda:13.0.2-runtime-ubuntu24.04@sha256:6a0e31b59e70890446f2c17356d6efc0d54260090a8c63d6ca7c2ad049db95d2
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl libgomp1 libssl3t64 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /src/build/bin/llama-server /usr/local/bin/llama-server
COPY --from=builder /src/LICENSE /usr/share/licenses/llama.cpp/LICENSE
COPY --from=builder /tmp/LICENSE.glimmer-turbo /usr/share/licenses/glimmer-turbo/LICENSE
LABEL io.llm-sandbox.llama.commit="e922afc6eaafefa3aafe1ef5a806643171b46841" \
      io.llm-sandbox.glimmer.commit="109555b1c7768ebc97f8bb292c87b97141e7e820" \
      io.llm-sandbox.glimmer.mask-free-sha256="77a196d353d9cec69b3dc214eacd040d7d56b65f83437f13d86e4478efd92ec6" \
      io.llm-sandbox.cuda.arch="86"
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/llama-server"]
