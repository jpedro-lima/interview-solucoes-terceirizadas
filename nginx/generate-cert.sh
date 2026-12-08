#!/bin/sh
set -eu

dir=/etc/nginx/cert
crt=$dir/rotacerta.crt
key=$dir/rotacerta.key

if [ -f "$crt" ] && [ -f "$key" ]; then
    exit 0
fi

openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
    -subj "/CN=127.0.0.1" -addext "subjectAltName=IP:127.0.0.1,DNS:localhost" \
    -keyout "$key" -out "$crt" 2>/dev/null

chown "$(stat -c %u:%g "$dir")" "$crt" "$key"

echo "$0: certificado autoassinado gerado em nginx/cert/ (127.0.0.1 e localhost, 365 dias)"
