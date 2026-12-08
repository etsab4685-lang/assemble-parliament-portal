FROM python:3.11-slim-bookworm AS builder

ENV PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        cmake \
        libopenblas-dev \
        liblapack-dev \
        libx11-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY requirements.txt .
RUN python -m pip install --prefix=/usr/local --root=/install -r requirements.txt

FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PARLIAMENT_DATA_DIR=/data

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libopenblas0 \
        liblapack3 \
        libx11-6 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install/usr/local /usr/local

WORKDIR /app
COPY db_config.py face_auth_service.py parliament_auth.py parliament_documents.py parliament_members.py start_server.py wsgi.py ./
COPY ./*.html ./*.css ./
COPY ./js ./js
COPY ./img ./img

RUN useradd --system --uid 10001 --create-home app \
    && mkdir -p /data \
    && chown -R app:app /app /data

USER app
EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--timeout", "120", "--access-logfile", "-", "--error-logfile", "-", "wsgi:app"]
