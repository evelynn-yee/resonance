FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FORGE_DATA=/data
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY forge/__init__.py forge/protocol.py forge/controller.py ./forge/
COPY forge/static/ ./forge/static/
COPY LICENSE LICENSE-CC-BY-SA-4.0 LICENSING.md /usr/share/doc/resonance/
USER 65534:65534
EXPOSE 8767
CMD ["python","-m","uvicorn","forge.controller:factory","--factory","--host","0.0.0.0","--port","8767","--no-access-log","--no-proxy-headers"]
