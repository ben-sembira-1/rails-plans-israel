#!/usr/bin/env bash
# Creates a local HTTPS certificate, so the dev server can be opened from a phone on the same network
# (`npm run dev:https`). Browsers allow location only on HTTPS pages (or localhost), so testing "my location" on a
# real iPhone or Android phone needs it. Development only: nothing here is used by the build, CI or the site.
#
#   npm run dev:cert            # create (or renew) the certificate for this computer's current addresses
#   npm run dev:cert -- --new-ca   # also replace the local certificate authority (phones must trust it again)
#
# Everything goes to .certs/ (git-ignored; never commit it):
#   dev-ca.key / dev-ca.pem   a small certificate authority of your own. It is name-constrained to localhost, .local
#                             names and private network addresses, so even if its key leaked it couldn't be used to
#                             impersonate a real website. Install dev-ca.crt on the phone once (see below).
#   dev.key / dev.pem         the dev server's certificate, signed by it: localhost, 127.0.0.1, ::1, <host>.local
#                             and this computer's private IPv4 addresses. Run again when your IP address changes.
#
# The server certificate follows Apple's rules for TLS certificates (subject alternative names, serverAuth, valid
# for at most 825 days), which iOS enforces even for a CA the user installed.
set -euo pipefail

cd "$(dirname "$0")/.."
DIR=.certs
CA_KEY="$DIR/dev-ca.key"
CA_PEM="$DIR/dev-ca.pem"
CA_CRT="$DIR/dev-ca.crt"
KEY="$DIR/dev.key"
CERT="$DIR/dev.pem"
CA_DAYS=1825
CERT_DAYS=825
PORT=5173

if ! command -v openssl >/dev/null 2>&1; then
  echo "openssl is needed (macOS and Linux have it; on Windows use Git Bash or WSL)." >&2
  exit 1
fi

new_ca=0
for a in "$@"; do
  case "$a" in
    --new-ca) new_ca=1 ;;
    -h | --help)
      sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $a (see --help)" >&2
      exit 1
      ;;
  esac
done

# Only private IPv4 addresses: the CA may only sign those (and a phone reaches the computer on one of them).
private_ips() {
  {
    if command -v ip >/dev/null 2>&1; then
      ip -4 -o addr show scope global 2>/dev/null | awk '{ split($4, a, "/"); print a[1] }'
    elif command -v ifconfig >/dev/null 2>&1; then
      ifconfig 2>/dev/null | awk '$1 == "inet" { sub("addr:", "", $2); print $2 }'
    fi
  } | { grep -E '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' || true; } | sort -u
}

# The computer's mDNS name (<name>.local), lowercase; empty if it can't be found.
local_name() {
  local n=""
  if command -v scutil >/dev/null 2>&1; then n="$(scutil --get LocalHostName 2>/dev/null || true)"; fi
  if [ -z "$n" ]; then n="$(hostname -s 2>/dev/null || hostname 2>/dev/null || true)"; fi
  n="$(printf '%s' "$n" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9-')"
  if [ -n "$n" ]; then printf '%s.local' "$n"; fi
}

mkdir -p "$DIR"
chmod 700 "$DIR"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

if [ "$new_ca" = 1 ] || [ ! -f "$CA_KEY" ] || [ ! -f "$CA_PEM" ]; then
  echo "Creating the local certificate authority…"
  cat >"$work/ca.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no
x509_extensions = v3_ca

[dn]
CN = rails-plans-israel local development CA ($(hostname 2>/dev/null || echo dev))
O = rails-plans-israel (development only)

[v3_ca]
basicConstraints = critical, CA:TRUE, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
nameConstraints = critical, @allowed

[allowed]
permitted;DNS.0 = localhost
permitted;DNS.1 = local
permitted;IP.0 = 127.0.0.0/255.0.0.0
permitted;IP.1 = 10.0.0.0/255.0.0.0
permitted;IP.2 = 172.16.0.0/255.240.0.0
permitted;IP.3 = 192.168.0.0/255.255.0.0
permitted;IP.4 = ::1/ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff
EOF
  openssl ecparam -name prime256v1 -genkey -noout -out "$CA_KEY"
  openssl req -new -x509 -sha256 -days "$CA_DAYS" -key "$CA_KEY" -out "$CA_PEM" -config "$work/ca.cnf"
  # The same certificate with a .crt name, which phones recognize when it is sent to them.
  cp "$CA_PEM" "$CA_CRT"
  rm -f "$CERT" "$KEY"
fi

ips="$(private_ips)"
mdns="$(local_name)"

{
  echo "DNS.1 = localhost"
  if [ -n "$mdns" ]; then
    echo "DNS.2 = $mdns"
  fi
  echo "IP.1 = 127.0.0.1"
  echo "IP.2 = ::1"
  j=3
  for ip in $ips; do
    echo "IP.$j = $ip"
    j=$((j + 1))
  done
} >"$work/san.txt"

cat >"$work/leaf.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no

[dn]
CN = localhost
O = rails-plans-israel (development only)

[v3_leaf]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature
extendedKeyUsage = serverAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
subjectAltName = @san

[san]
$(cat "$work/san.txt")
EOF

echo "Creating the dev server's certificate…"
openssl ecparam -name prime256v1 -genkey -noout -out "$KEY"
openssl req -new -sha256 -key "$KEY" -out "$work/dev.csr" -config "$work/leaf.cnf"
openssl x509 -req -sha256 -days "$CERT_DAYS" -in "$work/dev.csr" -CA "$CA_PEM" -CAkey "$CA_KEY" \
  -CAcreateserial -CAserial "$work/ca.srl" -out "$CERT" -extfile "$work/leaf.cnf" -extensions v3_leaf
chmod 600 "$CA_KEY" "$KEY"
openssl verify -CAfile "$CA_PEM" "$CERT" >/dev/null

echo
echo "Done. The certificate covers:"
sed 's/^/  /' "$work/san.txt"
echo
echo "Run the dev server with:  npm run dev:https   (or npm run preview:https after a build)"
for ip in $ips; do
  echo "  open on the phone:  https://$ip:$PORT/rails-plans-israel/"
done
if [ -z "$ips" ]; then
  echo "  (no private network address found: connect to Wi-Fi and run this again)"
fi
cat <<EOF

The phone must trust the local CA once ($CA_CRT; send it by AirDrop, email or cable):
  iPhone:  open the file → Settings → "Profile Downloaded" → Install. Then Settings → General → About →
           Certificate Trust Settings → turn on full trust for "rails-plans-israel local development CA".
  Android: Settings → Security (or "Security & privacy") → More → Encryption & credentials → Install a
           certificate → CA certificate → choose the file. Chrome trusts certificates installed this way.
Remove it from the phone when you are done testing.

The Google Maps key used locally must allow https://<the address above>:$PORT/* (see docs/LIVE_LOCATION.md).
EOF
