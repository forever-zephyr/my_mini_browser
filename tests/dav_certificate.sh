#!/usr/bin/env bash
set -euo pipefail
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
javac --release 17 -d "$temp" android/DavCertificate.java tests/DavCertificateTest.java
cd "$temp"
# Keep all generated keys and test classes out of the Android package.
make_certificate() {
  local label=$1 start=$2 ca=$3 usage=$4
  keytool -genkeypair -alias "$label" -dname "CN=$label" -keyalg EC -groupname secp256r1 \
    -startdate "$start" -validity 3 -ext "BC=ca:$ca" -ext "KU=$usage" \
    -keystore tests.p12 -storepass changeit -noprompt
  keytool -exportcert -alias "$label" -keystore tests.p12 -storepass changeit -file "$label.der"
}
make_certificate issuer -1d true keyCertSign
make_certificate expired -5d true keyCertSign
make_certificate future +1d true keyCertSign
make_certificate leaf -1d false digitalSignature
make_certificate wrongUsage -1d true digitalSignature
openssl x509 -inform DER -in issuer.der -out issuer.pem
java -cp . org.minibrowser.mmb.dev.DavCertificateTest "$(sha256sum issuer.der | cut -d' ' -f1)"
