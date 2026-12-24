FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TRIAGE_QUOTA_DB=/data/quota.sqlite
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY samples ./samples
RUN pip install --no-cache-dir . && useradd --system --uid 10001 triage && mkdir /data && chown triage:triage /data
USER triage
EXPOSE 8765
VOLUME ["/data"]
CMD ["triage", "dashboard", "--host", "0.0.0.0", "--port", "8765"]
