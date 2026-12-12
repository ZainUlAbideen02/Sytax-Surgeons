FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-urd \
    tesseract-ocr-pus \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN mkdir -p /app/models/piper && \
    python -m piper_tts.download_voices --data-dir /app/models/piper \
      ur_PK-fasih-medium ur_PK-aegis_female-medium en_US-lessac-medium
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONPATH=/app
ENV PIPER_ENABLED=true \
    PIPER_VOICE_DIR=/app/models/piper \
    PIPER_URDU_VOICE=ur_PK-fasih-medium \
    PIPER_URDU_ALTERNATE_VOICE=ur_PK-aegis_female-medium \
    PIPER_ENGLISH_VOICE=en_US-lessac-medium \
    PIPER_DEFAULT_LANGUAGE=ur
COPY . .

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
