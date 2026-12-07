FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
ENV FONTS_DIR=/app PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
