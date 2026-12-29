FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# uv — звичайний pip, без зовнішніх install-скриптів
RUN pip install --no-cache-dir uv

# Docker CLI для роботи з проброшеним /var/run/docker.sock (best-effort, без Microsoft/Docker apt-репо).
# Compose зручно запускати з хоста: у Debian bookworm пакет docker-compose — лише v1.
RUN (apt-get update && apt-get install -y --no-install-recommends docker.io && rm -rf /var/lib/apt/lists/*) \
    || echo "Docker CLI не встановлено — керуйте контейнерами з хоста"

# Історія bash записується після кожної команди, щоб не втрачатися при перезапуску контейнера
# (весь /home/vscode змонтований у named volume з docker-compose.yml)
RUN printf '\n# Persist bash history across container rebuilds\nexport HISTFILE=/home/vscode/.bash_history\nexport HISTSIZE=10000\nexport HISTFILESIZE=20000\nshopt -s histappend\nPROMPT_COMMAND="history -a${PROMPT_COMMAND:+;$PROMPT_COMMAND}"\n' >> /home/vscode/.bashrc \
    && chown vscode:vscode /home/vscode/.bashrc

ENV VITE_BACKEND_TARGET=http://game-server:8000
