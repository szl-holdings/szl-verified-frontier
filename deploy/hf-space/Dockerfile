# Public read-only deployment of the quartet product plane (issue #69).
# Pin SVF_REF to an exact protected-main commit when deploying; the server reports
# that commit and only the committed, signature-verified evidence for it.
FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir cryptography==50.0.2
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user
ARG SVF_REF=main
RUN git clone --filter=blob:none https://github.com/szl-holdings/szl-verified-frontier.git app \
 && git -C app checkout --detach "$SVF_REF" \
 && git -C app status --porcelain | (! grep .)
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 7860
CMD ["python", "app/product/server.py", "--repo", "app", "--host", "0.0.0.0", "--port", "7860"]
