FROM node:20-slim

RUN apt-get update && apt-get install -y git openssh-client python3 make g++ && rm -rf /var/lib/apt/lists/*

# إجبار git على استخدام HTTPS بدلاً من SSH لتجنب خطأ رمز 128
RUN git config --global url."https://github.com/".insteadOf "ssh://git@github.com/" && \
    git config --global url."https://github.com/".insteadOf "git@github.com:"

WORKDIR /app

COPY package.json ./
RUN npm install --legacy-peer-deps

COPY . .

EXPOSE 8000

CMD ["node", "index.js"]
