FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PROSPECT_LLM=none

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY scripts ./scripts
COPY static ./static
COPY eval ./eval
COPY db ./db
COPY data ./data
RUN pip install --upgrade pip \
    && pip install -e ".[retrieval]" pymupdf

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "prospect.api:app", "--host", "0.0.0.0", "--port", "8000", "--ws", "none"]
