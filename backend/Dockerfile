FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /srv

# Dependencies first so layer caching survives source edits.
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# The curriculum and candidate roster live at the repository root.
COPY curriculum.json candidates.json ./
COPY backend/app ./backend/app

WORKDIR /srv/backend

EXPOSE 8000

# Bind 0.0.0.0 (never localhost) and honour the platform's $PORT.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
