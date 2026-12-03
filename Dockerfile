FROM caddy:2-alpine AS proxy
FROM python:3.12-slim

WORKDIR /app
COPY --from=proxy /usr/bin/caddy /usr/local/bin/caddy
COPY requirements-cloud.txt .
COPY intent.py .
RUN pip install --no-cache-dir -r requirements-cloud.txt \
    && python -c "from faster_whisper.utils import download_model; download_model('tiny.en', output_dir='/opt/whisper/tiny.en')" \
    && python -c "import intent; intent.fetch('/opt/intent')"

COPY launch.py cloud_voice.py ./
COPY web ./web
COPY vendor ./vendor
COPY deploy/Caddyfile deploy/start.bash ./deploy/

RUN useradd --create-home jarvis && chown -R jarvis:jarvis /app
USER jarvis
ENV PORT=10000 PYTHONUNBUFFERED=1
EXPOSE 10000
CMD ["bash", "deploy/start.bash"]
