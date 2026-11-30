#!/usr/bin/env bash
# Encrypt or decrypt a file with the HARVEST_PASSPHRASE environment variable (AES-256-CBC, PBKDF2).
#   scripts/crypt.sh encrypt <in> <out>
#   scripts/crypt.sh decrypt <in> <out>
# Without HARVEST_PASSPHRASE (only allowed in a private repository) the file is copied as is.
set -euo pipefail

mode=${1:?encrypt|decrypt}
in=${2:?input file}
out=${3:?output file}

if [ -z "${HARVEST_PASSPHRASE:-}" ]; then
  cp "$in" "$out"
  exit 0
fi

case "$mode" in
  encrypt) flags=(-e) ;;
  decrypt) flags=(-d) ;;
  *) echo "usage: $0 encrypt|decrypt <in> <out>" >&2; exit 2 ;;
esac

openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt "${flags[@]}" -pass env:HARVEST_PASSPHRASE -in "$in" -out "$out"
