FROM python:3.12-slim
WORKDIR /work
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY stubs stubs
COPY infra infra
COPY libs libs
CMD ["uvicorn", "stubs.app:app", "--host", "0.0.0.0", "--port", "80"]
