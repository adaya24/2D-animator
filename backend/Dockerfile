FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --index-url https://pypi.org/simple --no-cache-dir -r /app/requirements.txt

COPY backend/main.py backend/llm_service.py backend/render_service.py backend/storage.py backend/worker.py /app/

RUN useradd --create-home --uid 10001 appuser
USER 10001:10001

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
