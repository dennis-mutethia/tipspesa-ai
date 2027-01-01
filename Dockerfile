# Use small python alpine base
FROM python:3.13-alpine

# Set timezone (combined to reduce layers)
RUN apk add --no-cache tzdata ca-certificates && \
    cp /usr/share/zoneinfo/Africa/Nairobi /etc/localtime && \
    echo "Africa/Nairobi" > /etc/timezone

ENV TZ=Africa/Nairobi

# Create working directory
WORKDIR /app

# Install dependencies first (best caching)
COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

EXPOSE 8000

# Run application
ENTRYPOINT ["python", "main.py"]

# ENTRYPOINT ["python", "-m", "run_predictions"]
