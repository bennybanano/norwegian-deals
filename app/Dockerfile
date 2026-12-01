FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data TZ=Europe/Oslo
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY dealfinder ./dealfinder
COPY scripts ./scripts
RUN useradd -u 99 -g 100 -M -d /app dealfinder 2>/dev/null || true
USER 99:100
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8080/healthz')"
CMD ["python", "-m", "uvicorn", "dealfinder.web:app", "--host", "0.0.0.0", "--port", "8080"]
