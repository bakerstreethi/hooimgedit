# Hosted HooImgEdit: MCP over HTTP, upload addresses and shareable editor links.
# Not built or run in CI yet; see docs/hosted.md.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-eng fonts-noto-cjk libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir ".[cutout]"
ENV HOOIMGEDIT_DATA=/data
VOLUME /data
EXPOSE 8080
# Set HOOIMGEDIT_API_KEY and HOOIMGEDIT_PUBLIC_URL when you run the container.
CMD ["hooimgedit", "serve-remote", "--host", "0.0.0.0", "--port", "8080"]
