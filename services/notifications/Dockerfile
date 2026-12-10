FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/notifications/requirements.txt services/notifications/requirements.txt
RUN pip install --no-cache-dir -r services/notifications/requirements.txt
COPY libs libs
COPY infra infra
COPY services/notifications services/notifications
ENV PYTHONPATH=/work
WORKDIR /work/services/notifications
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 80"]
