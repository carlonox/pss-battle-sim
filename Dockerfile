FROM python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY scenarios ./scenarios
COPY data/cache ./data/cache
COPY scripts/docker-entrypoint.sh /usr/local/bin/pss-entrypoint

RUN chmod +x /usr/local/bin/pss-entrypoint \
    && groupadd --system app \
    && useradd --system --gid app --create-home app \
    && chown -R app:app /app

# The entrypoint chowns the bind-mounted output and re-execs as app.
USER root

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8080') + '/visualizer.html', timeout=2)"

ENTRYPOINT ["pss-entrypoint"]
