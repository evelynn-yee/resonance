ARG PYTHON_BASE=python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
FROM ${PYTHON_BASE}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt && python -m pip check
COPY observatory/ ./observatory/
RUN mkdir -p /config /data && chown 1000:1000 /config /data
COPY LICENSE LICENSE-CC-BY-SA-4.0 LICENSING.md /usr/share/doc/resonance/
ARG PILOT_REVISION=development
RUN printf '%s\n' "$PILOT_REVISION" > /app/REVISION
USER 1000:1000
EXPOSE 8080
HEALTHCHECK --interval=20s --timeout=6s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health/ready', timeout=4).close()"]
CMD ["python", "-m", "uvicorn", "observatory.main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
