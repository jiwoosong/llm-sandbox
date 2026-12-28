FROM ghcr.io/gitcommit90/glm-5.3-one-spark@sha256:ba6db0547b24162854948fb16cda68dd4408360e03aeba480edb8d3d876eaeef

COPY serve.sh LICENSE.upstream /opt/lab/
RUN bash -n /opt/lab/serve.sh
LABEL io.llm-sandbox.recipe="glm53-flash-320b-a18b-vllm-gitcommit90" \
      io.llm-sandbox.upstream="gitcommit90/glm-5.3-one-spark@ddc28b11e10c0f40112506944b99fd1a79448379"
ENTRYPOINT ["bash", "/opt/lab/serve.sh"]
CMD []
