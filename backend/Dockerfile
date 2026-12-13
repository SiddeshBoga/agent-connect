FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG INSTALL_LOCAL_MODELS=false
COPY requirements-ai.txt .
RUN if [ "$INSTALL_LOCAL_MODELS" = "true" ]; then pip install --no-cache-dir -r requirements-ai.txt; fi
COPY . .
EXPOSE 8001
CMD ["sh","-c","alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8001"]
