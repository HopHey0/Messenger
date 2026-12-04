FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/chats/requirements.txt services/chats/requirements.txt
RUN pip install --no-cache-dir -r services/chats/requirements.txt
COPY libs libs
COPY infra infra
COPY services/chats services/chats
ENV PYTHONPATH=/work
WORKDIR /work/services/chats
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 80"]
