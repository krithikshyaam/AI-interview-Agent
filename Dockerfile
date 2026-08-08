# Single-image build: compiles the React frontend, then serves it together
# with the FastAPI backend from ONE process on ONE URL.
#
#   docker build -t interview-agent .
#   docker run -p 8000:8000 -e OPENAI_API_KEY=sk-... interview-agent

# ---------- stage 1: build the frontend ----------
FROM node:20-slim AS frontend

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build


# ---------- stage 2: runtime ----------
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /srv

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Curriculum and candidate roster live at the repository root.
COPY curriculum.json candidates.json ./
COPY backend/app ./backend/app

# The compiled SPA, where app.main._mount_frontend() looks for it.
COPY --from=frontend /build/dist ./frontend/dist

WORKDIR /srv/backend

EXPOSE 8000

# Bind 0.0.0.0 (never localhost) and honour the platform's $PORT.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
