FROM python:3.12-slim

# ocrmypdf bringt Tesseract und Ghostscript mit, tesseract-ocr-deu ist das deutsche Sprachmodell.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ocrmypdf tesseract-ocr-deu \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

WORKDIR /app

# Erst nur die Abhängigkeiten: Diese Schicht bleibt im Cache, solange sich uv.lock nicht ändert.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY README.md ./
COPY fiae_tutor ./fiae_tutor
RUN uv sync --frozen --no-dev

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /data /storage \
    && chown app:app /storage
USER app

ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["fiae", "serve", "--host", "0.0.0.0"]
