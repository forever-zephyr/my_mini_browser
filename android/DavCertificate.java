package org.minibrowser.mmb.dev;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.Base64;
import static java.nio.charset.StandardCharsets.US_ASCII;

// Only canonical public certificate bytes reach JNI. Read the document once
// so the CA used for the operation is the one whose fingerprint was shown.
final class DavCertificate {
    private static final String BEGIN="-----BEGIN CERTIFICATE-----";
    private static final String END="-----END CERTIFICATE-----";
    final byte[] pem;
    final String fingerprint;

    private DavCertificate(byte[] der) throws GeneralSecurityException {
        String encoded=Base64.getMimeEncoder(64,new byte[]{'\n'}).encodeToString(der);
        pem=(BEGIN+"\n"+encoded+"\n"+END+"\n").getBytes(US_ASCII);
        byte[] digest=MessageDigest.getInstance("SHA-256").digest(der);
        String hex="0123456789ABCDEF";
        StringBuilder result=new StringBuilder();
        for(int i=0;i<digest.length;i++) {
            if(i!=0 && i%8==0) result.append('\n');
            result.append(hex.charAt((digest[i]&255)>>>4)).append(hex.charAt(digest[i]&15));
        }
        fingerprint=result.toString();
    }

    static DavCertificate read(InputStream input) throws IOException,GeneralSecurityException {
        if(input==null) throw new IOException();
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        byte[] block=new byte[4096];
        for(int n;(n=input.read(block))!=-1;) {
            if(n==0 || bytes.size()+n>65536) throw new IOException();
            bytes.write(block,0,n);
        }
        byte[] der=bytes.toByteArray();
        if(der.length==0) throw new IOException();
        if(der[0]!=0x30) {
            String text=new String(der,US_ASCII);
            int first=0,last=text.length();
            while(first<last && " \t\r\n".indexOf(text.charAt(first))>=0) first++;
            while(first<last && " \t\r\n".indexOf(text.charAt(last-1))>=0) last--;
            text=text.substring(first,last);
            if(!text.startsWith(BEGIN) || !text.endsWith(END)) throw new IOException();
            String body=text.substring(BEGIN.length(),text.length()-END.length()).replaceAll("[ \\t\\r\\n]","");
            try { der=Base64.getDecoder().decode(body); }
            catch(IllegalArgumentException e) { throw new IOException(); }
            if(!Base64.getEncoder().encodeToString(der).equals(body)) throw new IOException();
        }
        X509Certificate cert=(X509Certificate)CertificateFactory.getInstance("X.509")
            .generateCertificate(new ByteArrayInputStream(der));
        boolean[] usage=cert.getKeyUsage();
        if(!Arrays.equals(der,cert.getEncoded()) || cert.getBasicConstraints()<0 ||
           (usage!=null && (usage.length<=5 || !usage[5]))) throw new GeneralSecurityException();
        cert.checkValidity();
        return new DavCertificate(der);
    }
}
