# Base stage
FROM node:20-alpine AS base
WORKDIR /app

# Copy package files (will fail if not present, so we create empty ones just in case for phase0)
# In actual phase3, these will be overwritten.
RUN echo "{}" > package.json && echo "{}" > package-lock.json
# COPY frontend/package*.json ./
# RUN npm install

# Development stage
FROM base AS development
# Install vite globally just in case
RUN npm install -g vite
CMD ["npm", "run", "dev", "--", "--host"]

# Build stage
FROM base AS build
COPY frontend/ /app/
# RUN npm run build

# Production stage
FROM nginx:alpine AS production
# COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
