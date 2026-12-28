#!/usr/bin/env bash
set -euo pipefail
# Adapted from gitcommit90 General23 scripts/serve-one-spark.sh (MIT).
python3 /opt/glm53/patch_glm_video_placeholders.py
SPEC='{"method":"dflash","model":"'"$DRAFT_PATH"'","num_speculative_tokens":5,"kv_cache_dtype":"auto","draft_sample_method":"probabilistic","rejection_sample_method":"standard","draft_tensor_parallel_size":1}'
exec vllm serve "$MODEL_PATH" \
    --served-model-name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 \
    --tensor-parallel-size 1 \
    --tool-call-parser glm47 --enable-auto-tool-choice --reasoning-parser glm45 \
    --enable-prefix-caching --no-enable-flashinfer-autotune --quantization exl3 \
    --max-model-len 262144 --gpu-memory-utilization 0.90 \
    --max-num-seqs 4 --max-num-batched-tokens 7168 --kv-cache-dtype fp8 \
    --speculative-config "$SPEC" \
    --chat-template /opt/glm53/chat_template.jinja \
    --limit-mm-per-prompt '{"image":2,"video":0}' --skip-mm-profiling \
    --cudagraph-capture-sizes 1 2 4 8 16 24 32
