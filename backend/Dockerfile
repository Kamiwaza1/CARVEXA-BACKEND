# Python 3.14 matches the interpreter the model artifact was trained and pickled with.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencies first so code changes don't invalidate this layer.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# The model is not baked in: docker-compose mounts ./models and sets CARPRICE_MODEL_PATH.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
