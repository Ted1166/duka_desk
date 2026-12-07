FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    TRUST_PROXY=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY duka ./duka
COPY data ./data

RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8000

CMD ["python", "-m", "duka.server"]
