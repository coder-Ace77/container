#!/bin/bash
set -e

echo "[*] Creating rootfs directory..."
mkdir -p rootfs
cd rootfs

URL="https://dl-cdn.alpinelinux.org/alpine/v3.20/releases/x86_64/alpine-minirootfs-3.20.0-x86_64.tar.gz"
FILENAME="alpine-minirootfs.tar.gz"

if [ -d "bin" ]; then
    echo "[!] rootfs seems already populated. Skipping download."
    exit 0
fi

echo "[*] Downloading Alpine Linux Mini RootFS..."
wget -O $FILENAME $URL

echo "[*] Extracting rootfs..."
tar -xf $FILENAME
rm $FILENAME

echo "[+] Done! Root filesystem ready in ./rootfs"
