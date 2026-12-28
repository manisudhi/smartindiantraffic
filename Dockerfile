FROM node:20-slim AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user (UID 1000 required by Hugging Face Spaces Docker SDK)
RUN useradd -m -u 1000 user

COPY requirements.txt /tmp/requirements.txt
# Install CPU-only PyTorch wheel first so cloud builds avoid ~2.5 GB CUDA downloads
RUN pip install --no-cache-dir torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r /tmp/requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu \
    && rm -f /tmp/requirements.txt

USER user
ENV HOME=/home/user \
    PYTHONPATH=/home/user/app \
    PATH=/home/user/.local/bin:$PATH
WORKDIR /home/user/app

COPY --chown=user:user . .
COPY --from=frontend-builder --chown=user:user /build/frontend/dist ./frontend/dist
RUN mkdir -p /home/user/app/sumo_net/tmp

EXPOSE 7860
CMD ["sh", "-c", "uvicorn backend.server:app --host 0.0.0.0 --port ${PORT:-7860}"]
