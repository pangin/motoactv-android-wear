package actv.updates;

import java.io.ByteArrayInputStream;
import java.net.URL;
import java.nio.charset.Charset;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.CertPathValidatorException;
import java.security.cert.CertificateException;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import javax.net.ssl.HostnameVerifier;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLException;
import javax.net.ssl.SSLHandshakeException;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManagerFactory;

final class GitHubTrust {
    static final String HOST = "api.github.com";
    private static final String E46_SHA256 =
        "c90f26f0fb1b4018b22227519b5ca2b53e2ca5b3be5cf18efe1bef47380c5383";
    private static final String NO_ANCHOR = "Trust anchor for certification path not found.";
    private static final Charset ASCII = Charset.forName("US-ASCII");
    // DER digest from the Sectigo migration page certificate; cross-checked against Mozilla NSS.
    private static final String E46_PEM =
        "-----BEGIN CERTIFICATE-----\n" +
        "MIICOjCCAcGgAwIBAgIQQvLM2htpN0RfFf51KBC49DAKBggqhkjOPQQDAzBfMQsw\n" +
        "CQYDVQQGEwJHQjEYMBYGA1UEChMPU2VjdGlnbyBMaW1pdGVkMTYwNAYDVQQDEy1T\n" +
        "ZWN0aWdvIFB1YmxpYyBTZXJ2ZXIgQXV0aGVudGljYXRpb24gUm9vdCBFNDYwHhcN\n" +
        "MjEwMzIyMDAwMDAwWhcNNDYwMzIxMjM1OTU5WjBfMQswCQYDVQQGEwJHQjEYMBYG\n" +
        "A1UEChMPU2VjdGlnbyBMaW1pdGVkMTYwNAYDVQQDEy1TZWN0aWdvIFB1YmxpYyBT\n" +
        "ZXJ2ZXIgQXV0aGVudGljYXRpb24gUm9vdCBFNDYwdjAQBgcqhkjOPQIBBgUrgQQA\n" +
        "IgNiAAR2+pmpbiDt+dd34wc7qNs9Xzjoq1WmVk/WSOrsfy2qw7LFeeyZYX8QeccC\n" +
        "WvkEN/U0NSt3zn8gj1KjAIns1aeibVvjS5KToID1AZTc8GgHHs3u/iVStSBDHBv+\n" +
        "6xnOQ6OjQjBAMB0GA1UdDgQWBBTRItpMWfFLXyY4qp3W7usNw/upYTAOBgNVHQ8B\n" +
        "Af8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAKBggqhkjOPQQDAwNnADBkAjAn7qRa\n" +
        "qCG76UeXlImldCBteU/IvZNeWBj7LRoAasm4PdCkT0RHlAFWovgzJQxC36oCMB3q\n" +
        "4S6ILuH5px0CMk7yn2xVdOOurvulGu7t0vzCAxHrRVxgED1cf5kDW21USAGKcw==\n" +
        "-----END CERTIFICATE-----\n";

    static boolean approvedEndpoint(URL url) {
        // Exact literal includes HTTPS, default port, repository path and expected query.
        return Releases.API.equals(url.toExternalForm());
    }

    static HostnameVerifier scopedHostnameVerifier() {
        return scopedHostnameVerifier(HttpsURLConnection.getDefaultHostnameVerifier());
    }

    static HostnameVerifier scopedHostnameVerifier(HostnameVerifier platform) {
        return (host, session) -> HOST.equals(host) && session != null
                && "TLSv1.2".equals(session.getProtocol()) && platform.verify(host, session);
    }

    static boolean missingStockAnchor(SSLHandshakeException error) {
        boolean missing = false;
        Throwable cause = error;
        for (int depth = 0; cause != null && depth < 12; depth++, cause = cause.getCause()) {
            if (cause instanceof CertPathValidatorException) {
                // Exact Conscrypt 4.4.4 signal. Expiry, pin mismatch, and other PKIX failures
                // are not retryable. Unknown providers or changed error messages fail closed.
                if (!NO_ANCHOR.equals(cause.getMessage())) return false;
                missing = true;
            }
        }
        return cause == null && missing;
    }

    static X509Certificate vettedRoot(String pem) throws GeneralSecurityException {
        X509Certificate root = (X509Certificate) CertificateFactory.getInstance("X.509")
            .generateCertificate(new ByteArrayInputStream(pem.getBytes(ASCII)));
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(root.getEncoded());
        byte[] expected = new byte[32];
        for (int i = 0; i < expected.length; i++) {
            expected[i] = (byte) Integer.parseInt(E46_SHA256.substring(i * 2, i * 2 + 2), 16);
        }
        if (!MessageDigest.isEqual(digest, expected) || root.getBasicConstraints() < 0
                || !root.getSubjectX500Principal().equals(root.getIssuerX500Principal())) {
            throw new CertificateException("Unexpected E46 root");
        }
        root.checkValidity();
        root.verify(root.getPublicKey());
        return root;
    }

    static X509Certificate approvedRoot() throws GeneralSecurityException {
        return vettedRoot(E46_PEM);
    }

    static SSLSocketFactory fallbackFactory(URL url) throws SSLException {
        if (!approvedEndpoint(url)) throw new SSLException("Outside GitHub update endpoint");
        try {
            KeyStore onlyE46 = KeyStore.getInstance(KeyStore.getDefaultType());
            onlyE46.load(null, null);
            onlyE46.setCertificateEntry("sectigo-e46", approvedRoot());
            TrustManagerFactory factory = TrustManagerFactory.getInstance(
                TrustManagerFactory.getDefaultAlgorithm());
            factory.init(onlyE46);
            SSLContext context = SSLContext.getInstance("TLSv1.2");
            context.init(null, factory.getTrustManagers(), null);
            return context.getSocketFactory();
        } catch (GeneralSecurityException | java.io.IOException failure) {
            SSLException closed = new SSLException("GitHub E46 trust unavailable");
            closed.initCause(failure);
            throw closed;
        }
    }

    private GitHubTrust() {}
}
