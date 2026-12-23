FROM docker.io/library/debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-waitress ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV STATE_DIRECTORY=/var/lib/record-room PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY src/server.py src/sync.py ./
COPY src/site/index.html src/site/app.js src/site/style.css ./site/
USER 65534:65534
CMD ["/usr/bin/python3", "/app/server.py", "--pi"]
