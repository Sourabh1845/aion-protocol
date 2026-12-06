FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p storage
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app:/app/aion_pkg
ENV PORT=8000
EXPOSE 8000
CMD ["uvicorn", "aion_pkg.aion.api:app", "--host", "0.0.0.0", "--port", "8000"]