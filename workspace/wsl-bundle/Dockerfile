FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 OMP_THREAD_LIMIT=2 HOME=/tmp
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr-jpn tesseract-ocr-eng tesseract-ocr libreoffice-writer fonts-noto-cjk \
    libgomp1 libgl1 libglib2.0-0 ffmpeg && apt-get clean && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY app/requirements.txt .
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export SSL_CERT_FILE=/run/secrets/build_ca PIP_CERT=/run/secrets/build_ca; fi && \
    pip install --no-cache-dir uv==0.13.9 && \
    uv pip install --system --no-cache --torch-backend cpu -r requirements.txt
COPY app/ ./
COPY relay.py entry.py ./
RUN chmod -R a+rX /app
USER 1000:1000
ENTRYPOINT ["python", "/app/entry.py"]
