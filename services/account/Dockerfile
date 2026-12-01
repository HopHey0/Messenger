FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/account/requirements.txt services/account/requirements.txt
RUN pip install --no-cache-dir -r services/account/requirements.txt
COPY libs libs
COPY infra infra
COPY services/account services/account
ENV PYTHONPATH=/work
WORKDIR /work/services/account
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 80"]
