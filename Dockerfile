# Python runtime with minimal Debian 13 environment
FROM python:3.15.2-slim-trixie

# Python runtime settings
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    HOME=/tmp

# Enable Debian contrib repository
RUN sed -i 's/Components: main/Components: main contrib/' /etc/apt/sources.list.d/debian.sources

# Update Debian package index
RUN apt-get update

# Install Pandoc and LaTeX dependencies
RUN apt-get install -y --no-install-recommends \
    pandoc \
    lmodern \
    texlive-latex-recommended \
    texlive-latex-extra \
    texlive-plain-generic \
    texlive-fonts-recommended \
    texlive-xetex

# Install fonts and font management
RUN apt-get install -y --no-install-recommends \
    fontconfig \
    fonts-inter \
    fonts-ibm-plex

# Clean up downloaded package indexes
RUN rm -rf /var/lib/apt/lists/*

# Set application working directory
WORKDIR /app

# Copy project metadata
COPY pyproject.toml ./

# Copy application source code
COPY src/ ./src/

# Install application and Python dependencies
RUN pip install --no-cache-dir .

# Copy runtime configuration, LaTeX template and Lua layout
COPY palette.toml template.tex layout.lua ./

# Run the worker as an unprivileged user by default
USER 10001:10001

# Start the worker module
ENTRYPOINT ["python", "-m", "md2pdf.worker"]
