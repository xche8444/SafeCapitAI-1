# CS50_6 "Chart Pattern" frontend (Vite/React) — built as a static SPA and served
# by its own small nginx. The app is built with base=/chart/ so it can live behind
# the main site's gateway at https://<host>/chart/.
FROM node:20-bookworm-slim AS build

WORKDIR /app

COPY package.json package-lock.json* ./
# Match the main frontend approach: drop the lockfile so npm resolves native
# (rollup) deps for the container platform instead of the host's.
RUN rm -f package-lock.json && npm install --legacy-peer-deps

COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS prod

COPY nginx.conf /etc/nginx/conf.d/default.conf
# vite base=/chart/ -> assets reference /chart/... so serve dist under /chart.
COPY --from=build /app/dist /usr/share/nginx/html/chart

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
