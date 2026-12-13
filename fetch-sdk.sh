#!/usr/bin/env bash
# Download the official Rebocap Linux x86-64 Python SDK into vendor/.
set -euo pipefail
cd "$(dirname "$0")"
url=https://doc.rebocap.com/img/files/Rebocap_Linux_x86_64_Python.tar.gz
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
curl -fsSL "$url" -o "$tmp/sdk.tar.gz"
tar xzf "$tmp/sdk.tar.gz" -C "$tmp"
rm -rf vendor/rebocap_ws_sdk; mkdir -p vendor
cp -r "$tmp/rebocap_ws_sdk" vendor/
echo "SDK を vendor/rebocap_ws_sdk に配置しました"
