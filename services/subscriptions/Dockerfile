FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/subscriptions/requirements.txt services/subscriptions/requirements.txt
RUN pip install --no-cache-dir -r services/subscriptions/requirements.txt
COPY libs libs
COPY infra infra
COPY services/subscriptions services/subscriptions
ENV PYTHONPATH=/work
WORKDIR /work/services/subscriptions
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 80"]
