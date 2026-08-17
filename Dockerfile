# My Trading Bot — Google Cloud Run image
FROM python:3.11-slim

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud Run routes traffic to $PORT (defaults to 8080).
# gunicorn serves the Flask app; 1 worker, 8 threads is plenty for this
# dashboard and keeps memory tiny.
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 60 app:app
