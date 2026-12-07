#!/bin/sh
# Runs when the Nginx container starts, before the image fills ${DOMAIN} into the templates.
# Serves HTTPS once a Let's Encrypt certificate exists for $DOMAIN; until then, plain HTTP, so that
# certbot can prove the domain and fetch the first certificate.
set -e
mkdir -p /etc/nginx/templates
if [ -f "/etc/letsencrypt/live/${DOMAIN}/fullchain.pem" ]; then
    cp /etc/nginx/sites/https.conf.template /etc/nginx/templates/bitstock.conf.template
    echo "choose-site: certificate found, serving HTTPS for ${DOMAIN}"
else
    cp /etc/nginx/sites/http.conf.template /etc/nginx/templates/bitstock.conf.template
    echo "choose-site: no certificate for ${DOMAIN} yet, serving HTTP only"
fi
