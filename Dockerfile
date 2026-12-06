FROM python:3.12-slim

WORKDIR /app

# Install dependencies first so Docker can cache this layer
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only the app code
COPY arena/ arena/
COPY main.py .
COPY static/ static/

# Don't run as root inside the container
RUN useradd --create-home appuser
USER appuser
ENV DATABASE_URL=sqlite:////home/appuser/arena.db

EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')"
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
