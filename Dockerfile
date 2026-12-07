FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY data ./data
COPY examples ./examples
COPY scripts ./scripts
RUN pip install --no-cache-dir -e ".[web]"
ENTRYPOINT ["python", "-m", "claimcheck"]
CMD ["bench"]
