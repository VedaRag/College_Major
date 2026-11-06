# syntax=docker/dockerfile:1
# check=skip=SecretsUsedInArgOrEnv

# ── Stage 1: Build the React Application ──
FROM node:20-alpine AS builder

WORKDIR /app

# Enable pnpm 10 (pinned to match lockfile and avoid pnpm 12 ERR_PNPM_IGNORED_BUILDS)
RUN corepack enable && corepack prepare pnpm@10.6.1 --activate

# Copy dependency definitions
COPY frontend/package.json frontend/pnpm-lock.yaml* ./

# Install project dependencies
RUN pnpm install --frozen-lockfile

# Copy frontend source code
COPY frontend/ ./

# Optional build arguments for API endpoints
ARG VITE_API_BASE_URL
ARG VITE_SUPABASE_URL
ARG VITE_SUPABASE_ANON_KEY

ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
ENV VITE_SUPABASE_URL=${VITE_SUPABASE_URL}
ENV VITE_SUPABASE_ANON_KEY=${VITE_SUPABASE_ANON_KEY}

# Compile TypeScript and bundle with Vite
RUN pnpm build

# ── Stage 2: High-Performance Nginx Web Server ──
FROM nginx:alpine

# Copy custom Nginx SPA routing configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy production static assets
COPY --from=builder /app/dist /usr/share/nginx/html

# Expose HTTP port
EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
