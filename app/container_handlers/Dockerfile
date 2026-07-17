FROM python:3.12-slim

ARG AGENT=agent
ARG AGENT_UID=1000
ARG CODE=dev
ARG CODE_UID=1001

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
    && useradd --create-home --uid ${AGENT_UID} --gid ${AGENT_UID} --shell /bin/bash ${AGENT} \
    && groupadd --gid ${CODE_UID} ${CODE} \
    && useradd --create-home --uid ${CODE_UID} --gid ${CODE_UID} --shell /bin/bash ${CODE}

RUN mkdir -p /sandbox_data/sessions /sandbox_data/default_skills

WORKDIR /sandbox_data

ARG SKILL_LINK=https://github.com/anthropics/skills.git

RUN git clone ${SKILL_LINK}

RUN mv /sandbox_data/skills/skills/pdf \
       /sandbox_data/skills/skills/docx \
       /sandbox_data/skills/skills/xlsx \
       /sandbox_data/default_skills && rm -rf /sandbox_data/skills/

RUN chown -R ${CODE}:${CODE} /sandbox_data/default_skills \
    && chmod -R 755 /sandbox_data/default_skills \
    && chown -R ${CODE}:${CODE} /sandbox_data/sessions \
    && chmod -R 755 /sandbox_data/sessions

USER ${AGENT}

CMD ["sleep", "infinity"]
