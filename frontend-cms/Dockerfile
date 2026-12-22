FROM nginxinc/nginx-unprivileged:1.31.9-alpine

USER root

RUN apk update && \
    apk upgrade && \
    rm /etc/nginx/conf.d/default.conf
COPY ./frontend-cms/dist /app/cms
COPY ./frontend-cms/nginx /etc/nginx
RUN chown -R nginx:nginx /app /etc/nginx

USER nginx
CMD ["nginx", "-g", "daemon off;"]

# Expose ports
EXPOSE 8080:8080
