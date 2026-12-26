# Build context: backend/. Lambda Web Adapter proxies Lambda events to uvicorn (a no-op outside Lambda).
FROM public.ecr.aws/docker/library/python:3.12-slim
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.9.1 /lambda-adapter /opt/extensions/lambda-adapter
COPY --from=ghcr.io/astral-sh/uv:0.11.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml .
RUN uv pip install --system --no-cache -r pyproject.toml
COPY app ./app
RUN useradd --uid 10001 --no-create-home app
USER app
ENV PORT=8000 AWS_LWA_PORT=8000 ENV=aws
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
