FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "waitress>=3.0.2,<4"
COPY app.py table_codes.py postgres_store.py cloud.py ./
COPY web.zip .
RUN python -m zipfile -e web.zip .
COPY templates/ templates/
COPY static/ static/
ENV RESTAURANT_HTTPS=1 TZ=Asia/Kolkata
EXPOSE 8000
USER 10001:10001
CMD ["python", "cloud.py"]
