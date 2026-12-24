#!/usr/bin/env bash
# Makes the release signing key in keystore/ (never in git). Back it up: every update must be signed with it.
set -euo pipefail
cd "$(dirname "$0")"
JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@21}"
[ -x "$JAVA_HOME/bin/keytool" ] || JAVA_HOME="$HOME/.local/opt/jdk-21"
[ -f keystore/keystore.properties ] && { echo "keystore/ already has a key." >&2; exit 1; }
mkdir -p keystore; chmod 700 keystore
PASS="$(openssl rand -hex 24)"
export PASS
"$JAVA_HOME/bin/keytool" -genkeypair -keystore keystore/tradeloft-release.jks -alias tradeloft -keyalg RSA -keysize 4096 -validity 10950 \
  -storepass:env PASS -keypass:env PASS -dname "CN=Tradeloft, O=OpenVibes" >/dev/null 2>&1
( umask 077; printf 'storeFile=tradeloft-release.jks\nstorePassword=%s\nkeyAlias=tradeloft\nkeyPassword=%s\n' "$PASS" "$PASS" > keystore/keystore.properties )
chmod 600 keystore/*
echo "Made keystore/tradeloft-release.jks"
