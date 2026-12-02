FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/status/requirements.txt services/status/requirements.txt
RUN pip install --no-cache-dir -r services/status/requirements.txt
COPY libs libs
COPY infra infra
COPY services/status services/status
ENV PYTHONPATH=/work
WORKDIR /work/services/status
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 80"]
