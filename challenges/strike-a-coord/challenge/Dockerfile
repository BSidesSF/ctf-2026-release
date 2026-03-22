FROM python:3.12-slim

RUN useradd -r ctf -u 1000

WORKDIR /app

COPY src/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY src/app.py /app/app.py
COPY src/flask_index.html /app/flask_index.html
COPY src/samp/ /app/samp/
COPY src/imgs/ /app/imgs/
COPY src/icons/ /app/icons/
COPY earth_icon.png /app/icons/earth_icon.png
COPY source_images/background_tile.png /app/icons/background_tile.png
COPY secret_flag.png /app/secret_flag.png

ENV FLASK_APP=app.py
ENV FLASK_RUN_HOST=0.0.0.0
ENV FLASK_RUN_PORT=5000
ENV PYTHONUNBUFFERED=1

RUN chown -R 1000:1000 /app

USER 1000

EXPOSE 5000

CMD ["flask", "run"]
