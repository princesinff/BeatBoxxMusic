FROM python:3.12-slim

WORKDIR /app

# Railway runs this service as a long-lived worker. Keep logs visible and
# prevent Python from writing bytecode into the runtime image.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Install system dependencies (ffmpeg, curl, unzip, git) and deno
RUN apt-get update -y \
    && apt-get install -y --no-install-recommends ffmpeg curl unzip git \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL https://deno.land/install.sh | sh

ENV DENO_INSTALL="/root/.deno"
ENV PATH="${DENO_INSTALL}/bin:${PATH}"

# Install python dependencies from requirements.txt
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy project
COPY . .

# Default command uses the repository worker entrypoint.
CMD ["python3", "-m", "BeatBoxxMusic"]
