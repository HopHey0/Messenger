FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/calls/requirements.txt services/calls/requirements.txt
RUN pip install --no-cache-dir -r services/calls/requirements.txt
COPY libs libs
COPY infra infra
COPY services/calls services/calls
ENV PYTHONPATH=/work
WORKDIR /work/services/calls
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-80}"]
