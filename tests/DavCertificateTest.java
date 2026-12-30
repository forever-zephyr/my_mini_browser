package org.minibrowser.mmb.dev;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import static java.nio.charset.StandardCharsets.US_ASCII;

public final class DavCertificateTest {
    private static void reject(String name, byte[] data) {
        try {
            DavCertificate.read(new ByteArrayInputStream(data));
        } catch (IOException | GeneralSecurityException expected) {
            return;
        }
        throw new AssertionError("Unexpectedly accepted " + name);
    }

    public static void main(String[] args) throws Exception {
        byte[] der = Files.readAllBytes(Path.of("issuer.der"));
        byte[] pem = Files.readAllBytes(Path.of("issuer.pem"));
        byte[] padded = Arrays.copyOf(pem, 65537);
        Arrays.fill(padded, pem.length, padded.length, (byte)' ');
        for (byte[] data : new byte[][] {der, pem, Arrays.copyOf(padded, 65536)}) {
            DavCertificate cert = DavCertificate.read(new ByteArrayInputStream(data));
            if (!Arrays.equals(pem, cert.pem) ||
                !args[0].equalsIgnoreCase(cert.fingerprint.replace("\n", ""))) {
                throw new AssertionError("PEM normalization or fingerprint changed");
            }
        }
        for (String name : new String[] {"expired", "future", "leaf", "wrongUsage"}) {
            reject(name, Files.readAllBytes(Path.of(name + ".der")));
        }
        String body = new String(pem, US_ASCII);
        reject("empty", new byte[0]);
        reject("two certificates", (body + body).getBytes(US_ASCII));
        reject("private key block", (body + "-----BEGIN PRIVATE KEY-----\nAA==\n-----END PRIVATE KEY-----\n").getBytes(US_ASCII));
        reject("oversized", padded);
        reject("trailing DER bytes", Arrays.copyOf(der, der.length + 1));
        reject("incomplete DER", Arrays.copyOf(der, der.length - 1));
        System.out.println("WebDAV CA reader verified normalization, fingerprint, size, validity, usage and single-certificate input");
    }
}
