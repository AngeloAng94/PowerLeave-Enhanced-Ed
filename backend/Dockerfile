FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

# Copy application code
COPY . .

# Expose port
EXPOSE 8001

# Gunicorn per produzione. Configurabile da ambiente:
#   WEB_CONCURRENCY = numero di worker (default 4; su istanze da 512 MB usare 1-2)
#   PORT            = porta di ascolto (Render la imposta da solo; default 8001)
ENV WEB_CONCURRENCY=4
CMD ["sh", "-c", "exec gunicorn server:app -w ${WEB_CONCURRENCY} -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:${PORT:-8001} --access-logfile - --error-logfile -"]
