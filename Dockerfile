FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/browsers HOME=/tmp

WORKDIR /src
COPY . .
# The slim image lacks libatomic, which Playwright needs to run.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir . \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /src/* /var/lib/apt/lists/*

# Settings and results live here; docker-compose.yml mounts this project on it.
WORKDIR /data
RUN chown 1000 /data
USER 1000

EXPOSE 8700
ENTRYPOINT ["gmaps-no-website"]
CMD ["dashboard", "--host", "0.0.0.0", "--no-open"]
