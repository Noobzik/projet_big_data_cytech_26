FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN pip install --no-cache-dir uv==0.13.9 \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin dashboard

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY app.py taxi_zones.geojson ./
RUN chown -R dashboard:dashboard /app

USER dashboard
ENV PATH="/app/.venv/bin:${PATH}"

EXPOSE 8501

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8501/_stcore/health', timeout=2)"

ENTRYPOINT ["streamlit", "run", "app.py", "--server.headless", "true", "--server.address", "0.0.0.0", "--server.port", "8501"]
