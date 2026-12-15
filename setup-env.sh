#!/bin/sh
set -eu
umask 077
touch .env
temp=$(mktemp .env.XXXXXX)
trap 'rm -f "$temp" "$temp.server"' EXIT
# Retire the old multi-file setting and fill blank entries from the template.
awk '!/^COMPOSE_FILE=/ && !/^[A-Z0-9_]+=[[:space:]]*$/ {print}' .env > "$temp"
while IFS='=' read -r key value; do
    case "$key" in
        ''|'#'*) continue ;;
    esac
    if grep -q "^$key=" "$temp"; then
        continue
    fi
    case "$key" in
        SECRET_KEY|*_PASSWORD) value=$(openssl rand -hex 32) ;;
    esac
    printf '%s=%s\n' "$key" "$value" >> "$temp"
done < .env.example
if [ "${1:-}" = "--server" ]; then
    sed -e 's/^COMPOSE_PROFILES=.*/COMPOSE_PROFILES=tunnel/' \
        -e 's/^SECURE_COOKIES=.*/SECURE_COOKIES=true/' "$temp" > "$temp.server"
    mv "$temp.server" "$temp"
fi
mv "$temp" .env
