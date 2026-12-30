FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home velvet
COPY alembic.ini .
COPY alembic alembic
COPY app app
COPY data data
USER velvet
EXPOSE 8000
# Registry only: data are absent from this public source distribution.
# User-supplied snapshots can be explicitly imported from a separate RO mount.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed --catalog-only && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
