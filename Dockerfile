FROM python:3.12-slim
WORKDIR /service
RUN pip install --no-cache-dir "gunicorn>=23,<28" && useradd --system --create-home ledger && mkdir -p /state /service/output && chown -R ledger /state /service
COPY *.py ./
COPY web/ web/
COPY data/ data/
ENV LEDGER_DB=/state/demo.sqlite PYTHONUNBUFFERED=1
USER ledger
EXPOSE 8000
CMD ["sh","-c","test -n \"$WEBHOOK_SECRET\" || { echo 'Set WEBHOOK_SECRET'; exit 1; }; python app.py --export-only && exec gunicorn --workers 1 --threads 4 --timeout 90 --bind 0.0.0.0:${PORT:-8000} app:app"]
