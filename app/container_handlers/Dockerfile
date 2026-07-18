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

RUN mkdir -p /sandbox_data/sessions && \
    chown -R root:root /sandbox_data/sessions && \
    chmod -R 775 /sandbox_data/sessions

WORKDIR /sandbox_data

USER ${AGENT}

CMD ["sleep", "infinity"]
