FROM node:20-bookworm-slim AS base

WORKDIR /app

COPY package.json package-lock.json ./
# `npm ci` can skip the platform-specific rollup native package on this lockfile
# (npm/cli#4828), breaking `vite build` with "Cannot find module
# @rollup/rollup-linux-*". Drop the lock and let npm resolve native deps for the
# container's own platform (linux) instead of the host's (darwin).
RUN rm -f package-lock.json && npm install --legacy-peer-deps

FROM base AS dev

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM base AS build

ARG VITE_API_BASE=/
ARG VITE_STRIPE_PUBLISHABLE_KEY=
ARG VITE_PAYPAL_CLIENT_ID=

ENV VITE_API_BASE=${VITE_API_BASE} \
    VITE_STRIPE_PUBLISHABLE_KEY=${VITE_STRIPE_PUBLISHABLE_KEY} \
    VITE_PAYPAL_CLIENT_ID=${VITE_PAYPAL_CLIENT_ID}

COPY . .

RUN npm run build

FROM nginx:1.27-alpine AS prod

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
