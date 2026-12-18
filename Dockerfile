FROM python:3.11-slim
WORKDIR /project
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY server/requirements.txt /project/
RUN pip install --no-cache-dir -r requirements.txt cryptography
COPY server/ /project/server/
COPY can_sim/server.py /project/can_sim/server.py
USER 65534:65534
CMD ["python","-m","uvicorn","server:app","--app-dir","server","--host","0.0.0.0","--port","8766","--no-access-log"]
