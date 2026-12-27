FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; pip install --no-cache-dir -r requirements.txt && mkdir data && chown 10001 data
COPY app.py demo.csv ./
COPY backend/ backend/
COPY static/ static/
RUN chmod -R a+rX /app/backend /app/static /app/app.py /app/demo.csv
USER 10001
ENV HOST=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python","app.py"]
