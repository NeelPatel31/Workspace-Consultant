# Use an official lightweight Python image
FROM python:3.12-slim

# Set system environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV UV_COMPILE_BYTECODE=1

# Set the working directory inside the container
WORKDIR /app

# Install system dependencies (curl and docker CLI for managing the sandbox container)
RUN apt-get update && apt-get install -y curl && \
    ARCH=$(uname -m) && \
    if [ "$ARCH" = "aarch64" ]; then DOCKER_ARCH="aarch64"; else DOCKER_ARCH="x86_64"; fi && \
    curl -fsSL "https://download.docker.com/linux/static/stable/${DOCKER_ARCH}/docker-26.1.4.tgz" | tar -xz -C /usr/local/bin --strip-components=1 docker/docker && \
    rm -rf /var/lib/apt/lists/*


# Install uv using the official pre-built binary
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy project configuration files first to optimize docker layer caching
COPY pyproject.toml uv.lock ./

# Install python dependencies using uv (without installing the project itself as a package)
RUN uv sync --frozen --no-install-project --no-dev

# Copy the rest of your app code into the container
COPY . .

# Expose standard ports (FastAPI: 4000, Streamlit: 8501)
EXPOSE 4000
EXPOSE 8501

# Place virtual environment binaries at the front of PATH so they are used by default
ENV PATH="/app/.venv/bin:$PATH"