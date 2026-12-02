# Build context = repo root:  docker build -f apps/api/Dockerfile .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Core packages (algovect + alpaca_options_agent) and their deps
COPY pyproject.toml requirements.txt README.md ./
COPY algovect ./algovect
COPY alpaca_options_agent ./alpaca_options_agent
RUN pip install -r requirements.txt && pip install .

# API service
COPY apps/api/requirements.txt ./apps/api/requirements.txt
RUN pip install -r apps/api/requirements.txt
COPY apps/api ./apps/api

RUN useradd --create-home --uid 10001 app && mkdir -p /app/apps/api/logs && chown -R app /app/apps/api/logs
USER app
WORKDIR /app/apps/api
EXPOSE 8000
# DigitalOcean App Platform injects $PORT; default 8000 elsewhere.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
