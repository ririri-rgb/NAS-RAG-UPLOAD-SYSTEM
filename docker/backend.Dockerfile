# Base stage
FROM python:3.12-slim AS base
WORKDIR /app

# Install system dependencies required for psycopg2, EasyOCR, Docling, etc.
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    curl \
    libgl1 \
    libglib2.0-0 \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Install uv (python package manager requested by some workflows, or standard pip)
# Actually, using standard pip with a requirements file is safer for general use unless uv is specified.
COPY backend/requirements.txt ./
# For phase0, requirements.txt might not exist yet, we can create a dummy one or ignore if not present.
# To prevent failure if requirements.txt doesn't exist yet:
RUN touch requirements.txt && pip install --no-cache-dir -r requirements.txt

# Development stage
FROM base AS development
# Install watchfiles or other dev tools if needed
RUN pip install uvicorn[standard] watchfiles
# Command will be overridden in docker-compose for dev
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# Production stage
FROM base AS production
COPY backend/ /app/backend/
# Expose port
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
