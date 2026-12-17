FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/twitter
COPY requirements/base.txt requirements/
RUN pip install --no-cache-dir -r requirements/base.txt
RUN useradd --create-home --uid 10001 twitter

FROM base AS development
COPY requirements/dev.txt requirements/
RUN pip install --no-cache-dir -r requirements/dev.txt
COPY . .
USER twitter
CMD ["sh", "scripts/check.sh"]

FROM base AS production
COPY alembic.ini .
COPY migrations migrations
COPY app app
COPY dist dist
USER twitter
EXPOSE 8000
CMD ["sh", "-ec", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
