FROM python:3.12-slim AS backend

WORKDIR /app
COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --no-cache-dir .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM node:22-alpine AS frontend-builder

WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM node:22-alpine AS frontend-dev

WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
EXPOSE 5173
CMD ["npm", "run", "dev"]

FROM nginx:1.27-alpine AS nginx

ENV FRONTEND_MODE=static
ENV BACKEND_ORIGIN=http://backend:8000
ENV FRONTEND_DEV_ORIGIN=http://frontend-dev:5173
COPY --from=frontend-builder /app/dist /usr/share/nginx/html
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
