FROM python:3.12-slim-bookworm
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pipeline.py schema.sql ./
COPY data/ data/
COPY sql/ sql/
ENV PYTHONUNBUFFERED=1
CMD ["python", "pipeline.py", "--mode", "all"]
