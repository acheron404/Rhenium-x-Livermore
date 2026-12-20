#!/usr/bin/env bash
set -euo pipefail
set +x
if [[ -e .signing ]];then echo ".signing уже существует. Сохранённый ключ не изменён.";exit 1;fi
umask 077
command -v keytool >/dev/null || { echo 'Нужен keytool из JDK 17';exit 1; }
mkdir .signing
keytool -genkeypair -keystore .signing/studio.p12 -storetype PKCS12 -alias studio -keyalg RSA -keysize 3072 -validity 10000 -dname "CN=Studio Android"
base64 <.signing/studio.p12 | tr -d '\r\n' >.signing/KEYSTORE_BASE64.txt
echo 'KEY_ALIAS=studio. KEYSTORE_PASSWORD и KEY_PASSWORD совпадают с введённым паролем.'
echo 'KEYSTORE_BASE64 находится в .signing/KEYSTORE_BASE64.txt. Сохраните .p12 и пароль отдельно от репозитория.'
