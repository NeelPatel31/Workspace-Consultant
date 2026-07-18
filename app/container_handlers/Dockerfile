FROM python:3.12-slim

ARG AGENT=agent
ARG AGENT_UID=1000

# Install common Linux tools
RUN apt-get update && apt-get install -y \
    git \
    nano \
    wget \
    curl \
    unzip \
    zip \
    tar \
    gzip \
    xz-utils \
    procps \
    htop \
    tree \
    less \
    jq \
    file \
    poppler-utils \
    bubblewrap \
    gosu \
    && rm -rf /var/lib/apt/lists/*

# Common Python packages useful for AI agents
RUN pip install --no-cache-dir \
    # core data stack
    pandas numpy \
    # Excel / sheets
    openpyxl xlsxwriter xlrd \
    # Documents
    python-docx docx2txt python-pptx \
    # Images and media
    pillow \
    # PDF processing
    pymupdf pypdf reportlab pdfplumber \
    # Plotting and Visualization
    matplotlib seaborn plotly \
    # Web & Parsing
    beautifulsoup4 lxml \
    # Text & Markup
    markdown-it-py  pyyaml rich tqdm \
    # Data validation & config
    pydantic python-dotenv \
    # Utilities and ML Basics
    networkx python-magic

RUN groupadd --gid ${AGENT_UID} ${AGENT} \
    && useradd --create-home --uid ${AGENT_UID} --gid ${AGENT_UID} --shell /bin/bash ${AGENT}

# Passed to the entrypoint so it knows which user to drop to.
ENV AGENT_USER=${AGENT}

# NOTE: /sandbox_data is a bind mount at runtime, so its ownership/permissions
# come from the host and CANNOT be usefully set here. The entrypoint (running as
# root) fixes the shared tree's access on container start, then drops to ${AGENT}
# via gosu. We deliberately do NOT set `USER`: the entrypoint needs root to
# chmod the root-owned mount. The net runtime user is still ${AGENT}.
COPY app/container_handlers/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/entrypoint.sh \
    && chmod +x /usr/local/bin/entrypoint.sh

WORKDIR /sandbox_data

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["sleep", "infinity"]
