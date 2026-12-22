FROM nginxinc/nginx-unprivileged:1.31.9-alpine

USER root

RUN apk update && \
    apk upgrade && \
    rm /etc/nginx/conf.d/default.conf
COPY ./frontend-beheer-2024/dist /app/selfserviceformulier
COPY ./frontend-beheer-2024/nginx /etc/nginx
RUN chown -R nginx:nginx /app /etc/nginx

USER nginx
CMD ["nginx", "-g", "daemon off;"]

# Expose ports
EXPOSE 8080:8080
