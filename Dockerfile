# Minimal production image for Zippto Night Owl (Node.js + Vite + Express + Python 3 stdlib SQL engine)
FROM node:22-slim

# Install Python 3 for scripts/assistant_cli.py (uses only stdlib + sqlite3)
RUN apt-get update \
  && apt-get install -y --no-install-recommends python3 \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Node dependencies (includes tsx for running server.ts & react-is for Recharts)
COPY package.json package-lock.json* ./
RUN npm install --legacy-peer-deps \
  && (node -e "require.resolve('react-is')" || npm install --no-save --legacy-peer-deps react-is)

# Copy application source, SQLite mirror/docs/reports
COPY . .

# Build React + Vite production bundle into dist/
RUN npm run build

ENV NODE_ENV=production
ENV PORT=3000
EXPOSE 3000

CMD ["npm", "run", "start"]
