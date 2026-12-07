FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
COPY services/stories/requirements.txt services/stories/requirements.txt
RUN pip install --no-cache-dir -r services/stories/requirements.txt
COPY libs libs
COPY infra infra
COPY services/stories services/stories
ENV PYTHONPATH=/work
WORKDIR /work/services/stories
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 80"]
