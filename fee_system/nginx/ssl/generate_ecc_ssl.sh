#!/bin/bash
# Generate high-performance Elliptic Curve Cryptography (ECC / ECDSA) SSL certificate using OpenSSL
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Generating Elliptic Curve Cryptography (ECC P-256) SSL Key and Certificate ==="

# 1. Generate ECC private key using prime256v1 / secp256r1 curve
openssl ecparam -name prime256v1 -genkey -noout -out ecc_server.key

# 2. Generate self-signed certificate valid for 10 years (3650 days) with SAN
openssl req -new -x509 -key ecc_server.key -out ecc_server.crt -days 3650 \
    -subj "/C=PK/ST=Punjab/L=Lahore/O=Govt. Islamia Graduate College Civil Lines/OU=BS Fee Portal/CN=gigccl.edu.pk" \
    -addext "subjectAltName=DNS:localhost,DNS:gigccl.edu.pk,DNS:*.gigccl.edu.pk,IP:127.0.0.1"

chmod 600 ecc_server.key
chmod 644 ecc_server.crt

echo "ECC SSL Certificate generated successfully: ecc_server.key & ecc_server.crt"
