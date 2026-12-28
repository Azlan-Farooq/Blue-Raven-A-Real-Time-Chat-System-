FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check && useradd --create-home --uid 10001 br
COPY --chown=br:br app app
COPY --chown=br:br migrations migrations
COPY --chown=br:br scripts scripts
COPY --chown=br:br alembic.ini .
USER br
EXPOSE 5000
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","5000","--no-access-log"]
