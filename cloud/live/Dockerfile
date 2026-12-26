FROM mcr.microsoft.com/playwright/python:v1.61.0-noble

WORKDIR /app
COPY cloud/live/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY get_past_data.py .
COPY scripts/live_monitor.py scripts/

ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "scripts.live_monitor"]
