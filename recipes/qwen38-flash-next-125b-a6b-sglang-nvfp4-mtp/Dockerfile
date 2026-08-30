ARG BASE_IMAGE=lmsysorg/sglang@sha256:14ed582518584c5c830206b5318a2c2769e68229c3422e48a28b952b3a888bd4
FROM ${BASE_IMAGE}

COPY patches/ /tmp/llm-sandbox-patches/

RUN set -eu; \
    model_file="$(python3 -c 'import sglang.srt.models.qwen4_exp as m; print(m.__file__)')"; \
    qsa_file="$(python3 -c 'import sglang.srt.layers.attention.qwen_sparse_attn_backend as m; print(m.__file__)')"; \
    python3 /tmp/llm-sandbox-patches/ple_mmap.py "$model_file"; \
    python3 /tmp/llm-sandbox-patches/qsa_sm121_triton.py "$qsa_file"; \
    cp /tmp/llm-sandbox-patches/qsa_sm121_varlen.py "$(dirname "$qsa_file")/qsa/sm121_varlen.py"; \
    python3 -c 'import ast, pathlib; [ast.parse(p.read_text()) for p in map(pathlib.Path, ["'"$model_file"'", "'"$qsa_file"'", "'"$(dirname "$qsa_file")/qsa/sm121_varlen.py"'"])]'; \
    rm -rf /tmp/llm-sandbox-patches

LABEL io.llm-sandbox.recipe="qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp" \
      io.llm-sandbox.upstream="https://github.com/hashd1ve/qwen38-flash-next-one-dgx-spark/tree/bd16dce2017a498d65ca9370ee27ea929f3781e6"
