FROM vllm/vllm-openai@sha256:fe4b7680937b391c393e30c72324cb7cf16e1c2e8955d1989d52c5aee1aaa92f

# Install only Diffbot's GB10 code and notices. All weights belong to lab up.
ARG DIFFBOT_REVISION=2be9041faac66e0b8eb0768fc2af0ea63382e639
RUN python3 -c 'import os; from huggingface_hub import snapshot_download; snapshot_download("diffbot/Muse-Glimmer-1.5-30B", revision=os.environ["DIFFBOT_REVISION"], local_dir="/opt/diffbot", allow_patterns=["recipe/dgx-spark/stack/*", "LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"])' \
    && mv /opt/diffbot/recipe/dgx-spark/stack /opt/n13 \
    && ln -s /opt/n13/g15plugin /g15plugin \
    && test -s /opt/n13/start.sh && test -s /g15plugin/g15_dual/__init__.py

LABEL io.llm-sandbox.recipe="muse-glimmer15-30b-vllm-diffbot" \
      io.llm-sandbox.upstream="diffbot/Muse-Glimmer-1.5-30B@${DIFFBOT_REVISION}"
ENTRYPOINT ["bash", "/opt/n13/start.sh", "serve"]
