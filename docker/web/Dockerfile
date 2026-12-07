# BitStock web: Nginx serving the built React store, proxying /api and /admin to the API, and HTTPS.
# Built from the repository root by docker-compose.prod.yml.

# Stage 1: type-check and build the store.
FROM node:22-alpine AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Nginx with the built files.
FROM nginx:1.27-alpine
RUN rm /etc/nginx/conf.d/default.conf
COPY docker/web/app.conf /etc/nginx/snippets/app.conf
COPY docker/web/sites/ /etc/nginx/sites/
COPY docker/web/choose-site.sh /docker-entrypoint.d/18-choose-site.sh
RUN chmod +x /docker-entrypoint.d/18-choose-site.sh
COPY --from=build /src/dist /usr/share/nginx/html
