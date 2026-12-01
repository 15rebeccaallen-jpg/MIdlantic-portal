FROM python:3.11-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        steghide \
        libmcrypt4 \
        libjpeg62-turbo \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

EXPOSE 8080

ENTRYPOINT ["/bin/sh", "-c"]
CMD ["gunicorn app:app --bind 0.0.0.0:$PORT --workers 2"]
