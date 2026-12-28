FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY gateway.py app.js index.html styles.css ./
COPY assets assets
USER 10001:10001
CMD ["python","gateway.py","--bind","0.0.0.0","--go","http://go:8080","--python","http://api:5000"]
