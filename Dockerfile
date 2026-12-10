FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -r requirements.txt && pip install --no-cache-dir -e .
COPY . .

ENV PORT=10000
EXPOSE 10000
CMD ["sh", "scripts/start.sh"]
