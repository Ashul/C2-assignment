FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    OLLAMA_BASE_URL=http://host.docker.internal:11434

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# includes app/static/dashboard
COPY app ./app
COPY eval ./eval
COPY scripts ./scripts
COPY data/docs ./data/docs
RUN chmod +x scripts/entrypoint.sh \
    && useradd --create-home --uid 1000 ska \
    && mkdir -p /app/data/index /app/logs \
    && chown -R ska:ska /app
USER ska

EXPOSE 8000 8001
ENTRYPOINT ["scripts/entrypoint.sh"]
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
