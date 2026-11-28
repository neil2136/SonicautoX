FROM python:3.12-slim

WORKDIR /app

# Switch apt sources to Tsinghua mirror (deb.debian.org is unreachable/slow from this network)
RUN sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev openssh-client git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# Use Tsinghua mirror for stable/faster downloads in CN network
# pip layer busts on requirements change; playwright layer stays cached
RUN pip install --no-cache-dir --timeout 120 -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
# npmmirror for playwright browser binaries (CDN is slow in CN)
ENV PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright
RUN playwright install chromium --with-deps

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
