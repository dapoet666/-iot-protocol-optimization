#!/usr/bin/env bash
# Generate LOCAL-ONLY lab certificates with explicit server IP SAN. Do not commit server.key.
set -euo pipefail
if [ "$#" -ne 1 ]; then
  echo "Usage: bash mqtt/make_k6_lab_certs.sh /ABSOLUTE/PRIVATE/CERT_DIRECTORY"
  exit 2
fi
DIR="$1"
if [ -e "$DIR/server.key" ] || [ -e "$DIR/ca.key" ]; then
  echo "Key files already exist. Refusing to overwrite; choose a new empty directory."
  exit 1
fi
mkdir -p "$DIR"
DIR="$(cd "$DIR" && pwd)"
umask 077
openssl req -x509 -newkey rsa:3072 -sha256 -nodes -days 3 \
  -subj "/CN=Group11 K6 Lab CA" -keyout "$DIR/ca.key" -out "$DIR/ca.crt"
openssl req -newkey rsa:3072 -nodes -keyout "$DIR/server.key" \
  -subj "/CN=10.0.3.2" -out "$DIR/server.csr"
cat > "$DIR/server.ext" <<'EOF'
subjectAltName=IP:10.0.3.2
extendedKeyUsage=serverAuth
keyUsage=digitalSignature,keyEncipherment
EOF
openssl x509 -req -in "$DIR/server.csr" -CA "$DIR/ca.crt" \
  -CAkey "$DIR/ca.key" -CAcreateserial -out "$DIR/server.crt" \
  -days 3 -sha256 -extfile "$DIR/server.ext"
openssl verify -CAfile "$DIR/ca.crt" "$DIR/server.crt"
echo "Created matching local-only TLS certificates in $DIR"
echo "Do NOT commit/share private keys. Delete lab keys after finishing the experiment."
