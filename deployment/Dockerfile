# Multi-stage Dockerfile for Sikich Assistant FastAPI backend
# Base image: Python 3.12 slim for smaller footprint

FROM python:3.12-slim AS base

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies required by some Python packages
# - tesseract-ocr: for pytesseract (OCR processing)
# - poppler-utils: for pdf2image
# - libmagic1: for filetype detection
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    poppler-utils \
    libmagic1 \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first for better layer caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the entire application
COPY . .

# Create necessary directories for runtime
RUN mkdir -p logs templates

# Expose FastAPI default port
EXPOSE 8000

# Health check using the FastAPI health endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health').read()"

# Run the FastAPI application with uvicorn
# --host 0.0.0.0: Listen on all network interfaces
# --port 8000: Default port
# --workers 1: Single worker (scale horizontally via container orchestration)
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
