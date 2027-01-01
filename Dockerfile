FROM ubuntu:24.04

RUN apt-get update -y \
    && apt-get install -y --no-install-recommends \
        tzdata \
        python3 \
        python3-tk \
        ffmpeg fonts-dejavu jq \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# This is required to autolink the package to the repository in github
LABEL org.opencontainers.image.source=https://github.com/olafrv/pycatdetector
LABEL org.opencontainers.image.description="Python Cat Detector"
LABEL org.opencontainers.image.licenses=MIT

WORKDIR /opt/pycatdetector
COPY pyproject.toml uv.lock /opt/pycatdetector/

ENV PYTHONUNBUFFERED=1
# Torch model cache (mounted from ./models); outside /root so non-root can use it
ENV TORCH_HOME=/opt/pycatdetector/models
# Use Ubuntu's Python 3.12 (uv would download its own) and the exact package
# versions in uv.lock, the same ones as in the tests
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=from=ghcr.io/astral-sh/uv:0.13.8,source=/uv,target=/usr/local/bin/uv \
    uv sync --locked --no-dev --compile-bytecode
ENV PATH="/opt/venv/bin:$PATH"

# Copy the package files
COPY pycatdetector /opt/pycatdetector/pycatdetector
COPY main.py /opt/pycatdetector/

# Run as non-root: Ubuntu's built-in "ubuntu" user (uid/gid 1000), which owns
# the mounted config.yaml, logs/, videos/ and models/ on the host. App code and
# the venv stay root-owned, so the process can't modify them.
USER ubuntu

CMD [ "python3" , "main.py" ]
