FROM python:3.12-slim

RUN useradd -r ctf -u 1000

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
  chown -R 1000:1000 /app

COPY . .

USER 1000

EXPOSE 12120

CMD ["python", "src/dodecacrypt.py"]
