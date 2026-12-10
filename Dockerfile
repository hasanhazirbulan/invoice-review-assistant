FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o 10001 -g 10001 /data \
    && touch /data/.keep
WORKDIR /app
COPY invoice_review/ ./invoice_review/
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8765
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8765/health', timeout=2).close()"
ENTRYPOINT ["python", "-m", "invoice_review", "--db", "/data/reviews.sqlite3"]
CMD ["web", "--reviewer", "local", "--bind", "0.0.0.0"]
