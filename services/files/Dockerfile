FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/files/requirements.txt services/files/requirements.txt
RUN pip install --no-cache-dir -r services/files/requirements.txt
COPY libs libs
COPY infra infra
COPY services/files services/files
ENV PYTHONPATH=/work
WORKDIR /work/services/files
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-80}"]
