# Groundline hosted demo (Hugging Face Spaces, Docker SDK). Public, anonymous demo by design:
# it serves generated synthetic diagrams only and holds no credentials. Port 7860 is reached only
# through the Spaces HTTPS proxy.
FROM python:3.11.11-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /uvx /usr/local/bin/

# Spaces runs containers as uid 1000.
RUN useradd --create-home --uid 1000 app
USER app
WORKDIR /home/app/groundline

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 PATH="/home/app/groundline/.venv/bin:$PATH"

# Dependencies first (cached layer), pinned by uv.lock.
COPY --chown=app pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --extra app --no-install-project

COPY --chown=app src ./src
COPY --chown=app configs ./configs
COPY --chown=app scripts ./scripts
COPY --chown=app app ./app
COPY --chown=app data ./data
COPY --chown=app .streamlit ./.streamlit
RUN uv sync --frozen --no-dev --extra app

# data/showcase (copied above) is the prebuilt benchmark: built offline on macOS arm64 with
# scripts/build_showcase.py, where renderer bytes are verified. It is shipped rather than rebuilt here
# because cached model responses are keyed by image bytes; a Linux re-render could silently orphan them.
RUN test -f data/showcase/summary.json

EXPOSE 7860
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/_stcore/health')"
# 0.0.0.0 is required inside the container so the Spaces proxy can reach the app; nothing else is
# published. Local runs use .streamlit/config.toml (127.0.0.1).
CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=7860"]
