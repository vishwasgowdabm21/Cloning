# Dockerfile for GCP Cloud Run Dashboard
FROM python:3.9-slim

WORKDIR /app

# Copy requirements
COPY requirements_dashboard.txt .
RUN pip install --no-cache-dir -r requirements_dashboard.txt

# Copy dashboard code
COPY dashboard/ ./dashboard/
COPY claw_memory/ ./claw_memory/

# Ensure data directory exists
RUN mkdir -p dashboard/data

ENV PORT 8080

# Run the server
CMD ["python", "dashboard/server.py"]
