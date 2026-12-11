FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV RIBWAVE_DB=/data/ribwave.sqlite
ENV PYTHONPATH=/app/backend
EXPOSE 15211
CMD ["uvicorn", "ribwave.app:app", "--host", "0.0.0.0", "--port", "15211"]
