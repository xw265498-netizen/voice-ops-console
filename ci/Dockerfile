FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN pip install fastapi uvicorn httpx websockets
COPY backend.py /app/backend.py
EXPOSE 8070
CMD ["uvicorn", "backend:app", "--host", "0.0.0.0", "--port", "8070"]
