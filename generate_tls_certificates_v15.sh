#!/usr/bin/env bash

# File: generate_tls_certificates_v15.sh
# Commit: Add isolated TLS certificate generator V1.5
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.6.2

set -euo pipefail

umask 077

VERSION="1.5"

APPROVAL="ALLOW_ISOLATED_TLS_V15"

OUTPUT="/tls-output"

SUCCESS=0

# ==========================================
# 1. SAFETY VALIDATION
# ==========================================

test "${DOGE_TLS_TEST_APPROVAL:-}" = "$APPROVAL"

test "${1:-}" = "--generate-local-only"

test "$#" -eq 1

test "$(id -u)" -ne 0

for name in \
    SUPABASE_URL \
    SUPABASE_SERVICE_ROLE_KEY \
    SUPABASE_URL_V2 \
    SUPABASE_SERVICE_ROLE_KEY_V2 \
    DOGE_PROBE_DB_PASSWORD \
    DOGE_DB_TEST_APPROVAL \
    DOGE_PAPER_ACTIVATION \
    DOGE_MARKET_START \
    DATABASE_URL
do

    test -z "${!name:-}"

done

test "$(ls -1 /sys/class/net)" = "lo"

command -v openssl >/dev/null

test -d "$OUTPUT"

test ! -L "$OUTPUT"

test -w "$OUTPUT"

test -z "$(ls -A "$OUTPUT")"

echo "TLS_GENERATOR_VERSION: $VERSION"

echo "LOCAL_APPROVAL_VERIFIED"

echo "NETWORK_ISOLATION_VERIFIED"

echo "PRODUCTION_CREDENTIALS_NOT_USED"

# ==========================================
# 2. TEMPORARY DIRECTORIES
# ==========================================

WORK="$(mktemp -d /tmp/doge-tls-v15.XXXXXXXX)"

cleanup() {

    rm -rf -- "$WORK"

    if [ "$SUCCESS" -ne 1 ]; then

        rm -rf -- \
            "$OUTPUT/client" \
            "$OUTPUT/valid-server" \
            "$OUTPUT/expired-server"

        echo "TLS_GENERATION_FAILED"

    fi

}

trap cleanup EXIT

trap 'exit 1' HUP INT TERM

mkdir -p "$WORK/newcerts"

mkdir -p "$OUTPUT/client"

mkdir -p "$OUTPUT/valid-server"

mkdir -p "$OUTPUT/expired-server"

touch "$WORK/index.txt"

printf '1000\n' > "$WORK/serial"

cd "$WORK"

# ==========================================
# 3. TRUSTED CERTIFICATE AUTHORITY
# ==========================================

openssl genpkey \
    -algorithm RSA \
    -pkeyopt rsa_keygen_bits:3072 \
    -out trusted-ca.key

openssl req \
    -new \
    -x509 \
    -sha256 \
    -days 30 \
    -key trusted-ca.key \
    -out trusted-ca.crt \
    -subj "/CN=DOGE V15 Local Trusted CA" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -addext "subjectKeyIdentifier=hash"

echo "TRUSTED_CA_CREATED"

# ==========================================
# 4. UNTRUSTED CERTIFICATE AUTHORITY
# ==========================================

openssl genpkey \
    -algorithm RSA \
    -pkeyopt rsa_keygen_bits:3072 \
    -out untrusted-ca.key

openssl req \
    -new \
    -x509 \
    -sha256 \
    -days 30 \
    -key untrusted-ca.key \
    -out untrusted-ca.crt \
    -subj "/CN=DOGE V15 Local Untrusted CA" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -addext "subjectKeyIdentifier=hash"

echo "UNTRUSTED_CA_CREATED"

# ==========================================
# 5. OPENSSL CA CONFIGURATION
# ==========================================

cat > "$WORK/openssl-ca.cnf" <<EOF
[ca]
default_ca = local_ca

[local_ca]
dir = $WORK
database = \$dir/index.txt
new_certs_dir = \$dir/newcerts
certificate = \$dir/trusted-ca.crt
private_key = \$dir/trusted-ca.key
serial = \$dir/serial
default_md = sha256
default_days = 7
policy = local_policy
unique_subject = no
copy_extensions = none
x509_extensions = server_extensions

[local_policy]
commonName = supplied

[server_extensions]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature,keyEncipherment
extendedKeyUsage = serverAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
subjectAltName = @server_names

[server_names]
DNS.1 = localhost
IP.1 = 127.0.0.1
EOF

# ==========================================
# 6. VALID SERVER CERTIFICATE
# ==========================================

openssl genpkey \
    -algorithm RSA \
    -pkeyopt rsa_keygen_bits:2048 \
    -out valid-server.key

openssl req \
    -new \
    -sha256 \
    -key valid-server.key \
    -out valid-server.csr \
    -subj "/CN=localhost"

openssl ca \
    -batch \
    -config "$WORK/openssl-ca.cnf" \
    -extensions server_extensions \
    -days 7 \
    -notext \
    -in valid-server.csr \
    -out valid-server.crt

echo "VALID_SERVER_CERTIFICATE_CREATED"

# ==========================================
# 7. EXPIRED SERVER CERTIFICATE
# ==========================================

openssl genpkey \
    -algorithm RSA \
    -pkeyopt rsa_keygen_bits:2048 \
    -out expired-server.key

openssl req \
    -new \
    -sha256 \
    -key expired-server.key \
    -out expired-server.csr \
    -subj "/CN=localhost"

EXPIRED_START="$(date -u \
    -d '3 days ago' +%Y%m%d%H%M%SZ)"

EXPIRED_END="$(date -u \
    -d '1 day ago' +%Y%m%d%H%M%SZ)"

openssl ca \
    -batch \
    -config "$WORK/openssl-ca.cnf" \
    -extensions server_extensions \
    -startdate "$EXPIRED_START" \
    -enddate "$EXPIRED_END" \
    -notext \
    -in expired-server.csr \
    -out expired-server.crt

echo "EXPIRED_SERVER_CERTIFICATE_CREATED"

# ==========================================
# 8. VERIFY VALID CERTIFICATE
# ==========================================

openssl verify \
    -CAfile trusted-ca.crt \
    -purpose sslserver \
    -verify_hostname localhost \
    valid-server.crt

openssl verify \
    -CAfile trusted-ca.crt \
    -purpose sslserver \
    -verify_ip 127.0.0.1 \
    valid-server.crt

openssl x509 \
    -in valid-server.crt \
    -noout \
    -checkend 86400

echo "VALID_CERTIFICATE_CHAIN_VERIFIED"

echo "LOCALHOST_IDENTITY_VERIFIED"

# ==========================================
# 9. VERIFY UNTRUSTED CA REJECTION
# ==========================================

if openssl verify \
    -CAfile untrusted-ca.crt \
    valid-server.crt \
    > "$WORK/untrusted-check.log" 2>&1
then

    echo "UNTRUSTED_CA_UNEXPECTEDLY_ACCEPTED"

    exit 1

fi

grep -Eqi \
    'unable to get local issuer|unable to verify|self.signed' \
    "$WORK/untrusted-check.log"

echo "UNTRUSTED_CA_REJECTION_VERIFIED"

# ==========================================
# 10. VERIFY EXPIRED CERTIFICATE
# ==========================================

if openssl x509 \
    -in expired-server.crt \
    -noout \
    -checkend 0
then

    echo "EXPIRED_CERTIFICATE_STILL_VALID"

    exit 1

fi

# Confirm the certificate chain is valid
# when time validation is excluded.

openssl verify \
    -no_check_time \
    -CAfile trusted-ca.crt \
    -purpose sslserver \
    -verify_hostname localhost \
    expired-server.crt

if openssl verify \
    -CAfile trusted-ca.crt \
    expired-server.crt \
    > "$WORK/expired-check.log" 2>&1
then

    echo "EXPIRED_CERTIFICATE_ACCEPTED"

    exit 1

fi

grep -qi \
    "certificate has expired" \
    "$WORK/expired-check.log"

echo "EXPIRED_CERTIFICATE_REJECTION_VERIFIED"

# ==========================================
# 11. VERIFY HOSTNAME MISMATCH
# ==========================================

if openssl verify \
    -CAfile trusted-ca.crt \
    -verify_hostname invalid.local \
    valid-server.crt \
    > "$WORK/hostname-check.log" 2>&1
then

    echo "INVALID_HOSTNAME_ACCEPTED"

    exit 1

fi

grep -qi \
    "hostname mismatch" \
    "$WORK/hostname-check.log"

echo "HOSTNAME_MISMATCH_REJECTION_VERIFIED"

# ==========================================
# 12. VERIFY KEY AND CERTIFICATE MATCH
# ==========================================

for name in valid-server expired-server
do

    openssl pkey \
        -in "$name.key" \
        -pubout \
        -out "$WORK/$name.key.pub"

    openssl x509 \
        -in "$name.crt" \
        -pubkey \
        -noout \
        > "$WORK/$name.crt.pub"

    cmp -s \
        "$WORK/$name.key.pub" \
        "$WORK/$name.crt.pub"

done

echo "SERVER_PRIVATE_KEYS_VERIFIED"

# ==========================================
# 13. EXPORT MINIMAL CERTIFICATES
# ==========================================

install -m 644 \
    trusted-ca.crt \
    "$OUTPUT/client/trusted-ca.crt"

install -m 644 \
    untrusted-ca.crt \
    "$OUTPUT/client/untrusted-ca.crt"

install -m 644 \
    valid-server.crt \
    "$OUTPUT/valid-server/server.crt"

install -m 600 \
    valid-server.key \
    "$OUTPUT/valid-server/server.key"

install -m 644 \
    expired-server.crt \
    "$OUTPUT/expired-server/server.crt"

install -m 600 \
    expired-server.key \
    "$OUTPUT/expired-server/server.key"

chmod 755 "$OUTPUT/client"

chmod 700 "$OUTPUT/valid-server"

chmod 700 "$OUTPUT/expired-server"

# ==========================================
# 14. FINAL SECURITY VERIFICATION
# ==========================================

test ! -e "$OUTPUT/client/missing-ca.crt"

test ! -L "$OUTPUT/client/missing-ca.crt"

test -z "$(find "$OUTPUT/client" \
    -type f -name '*.key')"

test "$(stat -c '%a' \
    "$OUTPUT/valid-server/server.key")" = "600"

test "$(stat -c '%a' \
    "$OUTPUT/expired-server/server.key")" = "600"

test "$(find "$OUTPUT" \
    -type f | wc -l)" -eq 6

test -z "$(find "$OUTPUT" \
    -type f -name '*ca.key')"

echo "MISSING_ROOT_FIXTURE_VERIFIED"

echo "CLIENT_PRIVATE_KEYS: ZERO"

echo "CA_PRIVATE_KEYS_EXPORTED: ZERO"

echo "SERVER_KEY_PERMISSIONS_VERIFIED"

# ==========================================
# 15. CLEANUP AND SUCCESS
# ==========================================

cd /

rm -rf -- "$WORK"

test ! -e "$WORK"

SUCCESS=1

echo "TEMPORARY_CA_KEYS_REMOVED"

echo "CERTIFICATE_FIXTURES_READY"

echo "PRODUCTION_DATABASE_CONNECTIONS: ZERO"

echo "REAL_MARKET_REQUESTS: ZERO"

echo "PRODUCTION_FINANCIAL_WRITES: ZERO"

echo "KEEP_ALL_CONNECTIONS_LOCKED"

echo "TLS_CERTIFICATE_GENERATOR_V15_SUCCESS"
