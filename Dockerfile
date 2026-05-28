# Cloud Run container for the stub-mode demo.
# pip install . installs the src-layout package plus FastAPI/uvicorn, so
# main.py's `import gemini_dynatrace_agent` resolves at runtime.
FROM python:3.12-slim

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir .

# Cloud Run injects PORT (default 8080). Stub mode is the default in main.py.
ENV PORT=8080
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
