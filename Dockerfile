# The app server: FastAPI + LangGraph + LlamaIndex + Whisper. The language models run in Ollama
# (a separate container in docker-compose.yml, or a GPU instance in the cloud), set with OLLAMA_HOST.
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

COPY requirements.txt .
RUN pip install -r requirements.txt

# download the speech-to-text model at build time so the first answer isn't slow
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('base.en', device='cpu', compute_type='int8')"

# the natural neural voice (about 120 MB); without it the browser's own voice is used
COPY scripts/get_voice.sh ./scripts/get_voice.sh
RUN bash scripts/get_voice.sh

COPY app ./app
COPY web ./web
COPY data/question_bank.json ./data/question_bank.json

RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/modes')" || exit 1
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
