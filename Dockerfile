FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY demo_servers ./demo_servers
COPY servers.yaml permissions.yaml ./

RUN useradd --create-home gateway
USER gateway

EXPOSE 8000
CMD ["uvicorn", "gateway.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
