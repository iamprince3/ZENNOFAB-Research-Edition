FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml ./
COPY bess ./bess
COPY zenno ./zenno
COPY frontend/dist ./frontend/dist
RUN pip install --no-cache-dir fastapi uvicorn pydantic sqlalchemy openpyxl reportlab python-docx python-pptx numpy scipy scikit-learn pillow pandas

EXPOSE 8000
CMD ["python", "-m", "zenno", "--host", "0.0.0.0", "--port", "8000"]
