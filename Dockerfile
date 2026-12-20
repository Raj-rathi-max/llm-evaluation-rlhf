FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY evalstudio evalstudio
COPY data data
COPY web web
RUN useradd --create-home evalstudio && mkdir /app/runtime && chown evalstudio:evalstudio /app/runtime
USER evalstudio
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "evalstudio.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
