# ADAS L3+ Simulator - Streamlit dashboard image.
# Build from the repository root:  docker build -f streamlit_app/Dockerfile -t adas-streamlit .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ADAS_SCENARIO_DIR=/app/scenarios

WORKDIR /app

COPY streamlit_app/requirements.txt /app/streamlit_app/requirements.txt
RUN pip install --no-cache-dir -r /app/streamlit_app/requirements.txt

# The dashboard imports the backend engine and reads the scenarios.
COPY backend /app/backend
COPY scenarios /app/scenarios
COPY configs /app/configs
COPY streamlit_app /app/streamlit_app
COPY .streamlit /app/.streamlit

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8501/_stcore/health').status==200 else 1)"

CMD ["streamlit", "run", "streamlit_app/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
