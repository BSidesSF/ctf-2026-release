FROM python:3.12-slim

RUN useradd -r ctf -u 1000

WORKDIR /app

COPY src/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./
RUN ln -sf /app/ambience/ghost_icon.png /app/favicon.ico && \
  chown -R 1000:1000 /app

USER 1000

EXPOSE 5000

CMD ["python", "app.py"]
