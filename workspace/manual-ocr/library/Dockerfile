FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 OMP_THREAD_LIMIT=2
CMD ["sleep", "infinity"]

FROM base AS ocr
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-jpn tesseract-ocr-eng \
    && apt-get clean
USER 65534:65534

FROM base AS writer
COPY --chmod=0444 store.py /store.py
