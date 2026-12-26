# The dashboard needs Python and nothing else. AI_CLI adds npm packages, separated by spaces, for the AIs used through
# their own program (Claude Code, Codex…): see docs/providers.fr.md.
FROM python:3.14-slim

ARG AI_CLI=""
RUN if [ -n "$AI_CLI" ]; then \
      apt-get update \
      && apt-get install -y --no-install-recommends nodejs npm git \
      && npm install -g $AI_CLI \
      && npm cache clean --force \
      && rm -rf /var/lib/apt/lists/*; \
    fi

# /data is the only place written: the settings, the secrets, and the sign-in of the AI program (its home folder).
RUN useradd --uid 1000 --home-dir /data/home dashboard \
    && install -d -m 700 -o dashboard -g dashboard /data /data/home
ENV HOME=/data/home \
    KIT_DATA=/data/kit \
    KIT_HOST=0.0.0.0 \
    KIT_PORT=8787 \
    KIT_INSTALL=docker \
    PYTHONDONTWRITEBYTECODE=1 \
    DISABLE_AUTOUPDATER=1

WORKDIR /app
COPY start.py configure.py LICENSE ./
COPY kit ./kit
COPY engine ./engine
COPY providers ./providers
COPY chores ./chores
COPY web ./web

USER dashboard
VOLUME /data
EXPOSE 8787
HEALTHCHECK --interval=60s --timeout=5s --start-period=10s \
  CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/api/session', timeout=4)"]
CMD ["python3", "start.py"]
