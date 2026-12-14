# Image for evaluating challenge submissions (notes/challenge-sandbox-design.md):
# Python and rppgkit's locked dependencies, but no rppgkit code (mounted at run time).
# Build from the repository root:
#   docker build -f docker/Dockerfile -t rppgkit-runner:2026-12 .
# Started by scripts/evaluate_submission.sh, which runs docker/entrypoint.sh in it.

# Python 3.12 on Debian. CUDA comes with the torch wheels, the driver from the host.
FROM python:3.12-slim-bookworm

# git: entrypoint.sh clones /kit and diffs the overlay. Drop apt's package lists.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# uv, pinned to the version on the lab's machines; it must accept uv.lock as is
# (uv lock --check). Copies only the uv binary out of the official uv image
# (ghcr.io: GitHub's container registry); nothing else of that image is kept.
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /bin/uv

# The environment lives outside the code folders, so a mount cannot hide it.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /build
# Only the two files that decide the dependencies (see Dockerfile.dockerignore).
COPY pyproject.toml uv.lock ./
# Exactly the locked versions; default groups without dev, i.e. the cu126 torch;
# not rppgkit itself (its code is mounted); no download cache kept in the image.
RUN uv sync --locked --no-install-project --no-dev --no-cache

# `python` is the environment's.
ENV PATH=/opt/venv/bin:$PATH
# HOME in /tmp: with docker run --read-only, /tmp is writable besides the mounts.
ENV HOME=/tmp
# No .pyc files written next to the code; log lines are not held back in a buffer.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# Start in the run folder.
WORKDIR /out
