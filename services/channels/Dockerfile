FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/channels/requirements.txt services/channels/requirements.txt
RUN pip install --no-cache-dir -r services/channels/requirements.txt
COPY libs libs
COPY infra infra
COPY services/channels services/channels
ENV PYTHONPATH=/work
WORKDIR /work/services/channels
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 80"]
