package actv.updates;

import java.net.URL;
import java.security.KeyStore;
import java.security.cert.CertPathValidatorException;
import java.security.cert.CertificateException;
import java.security.cert.CertificateExpiredException;
import java.security.cert.CertificateNotYetValidException;
import java.security.cert.X509Certificate;
import java.util.Base64;
import java.util.Date;
import javax.net.ssl.SSLException;
import javax.net.ssl.SSLSession;
import javax.net.ssl.SSLHandshakeException;
import javax.net.ssl.TrustManager;
import javax.net.ssl.TrustManagerFactory;
import javax.net.ssl.X509TrustManager;

public final class GitHubTrustTest {
    private static void check(boolean value) {
        if (!value) throw new AssertionError();
    }

    private static SSLHandshakeException handshake(Throwable cause) {
        SSLHandshakeException e = new SSLHandshakeException("test handshake");
        e.initCause(cause);
        return e;
    }

    private static SSLSession session(String protocol) {
        return (SSLSession) java.lang.reflect.Proxy.newProxyInstance(
            GitHubTrustTest.class.getClassLoader(), new Class<?>[]{SSLSession.class},
            (proxy, method, args) -> {
                if ("getProtocol".equals(method.getName())) return protocol;
                throw new AssertionError("Unexpected SSLSession call");
            });
    }

    public static void main(String[] args) throws Exception {
        URL actual = new URL(Releases.API);
        check(GitHubTrust.approvedEndpoint(actual));
        check(GitHubTrust.fallbackFactory(actual) != null);
        for (String bad : new String[] {
            Releases.API.replace("https", "http"), Releases.API.replace("github.com", "github.com.evil.invalid"),
            Releases.API.replace("api.github.com", "github.com"),
            Releases.API.replace("api.github.com", "api.github.com:444"),
            Releases.API.replace("api.github.com", "user@api.github.com"),
            Releases.API.replace("/releases", "/other"), Releases.API + "#fragment"
        }) {
            URL other = new URL(bad);
            check(!GitHubTrust.approvedEndpoint(other));
            try {
                GitHubTrust.fallbackFactory(other);
                throw new AssertionError("Allowed wrong URL");
            } catch (SSLException expected) {}
        }
        check(GitHubTrust.missingStockAnchor(handshake(new CertificateException(
            new CertPathValidatorException("Trust anchor for certification path not found.")))));
        for (Throwable bad : new Throwable[] {
            new CertificateExpiredException(), new CertificateNotYetValidException(),
            new CertPathValidatorException("Certificate path is not properly pinned."),
            new CertificateException("Trust anchor for certification path not found."),
            new CertificateException("Host does not match"), new SSLException("protocol_version")
        }) {
            check(!GitHubTrust.missingStockAnchor(handshake(bad)));
        }
        SSLSession tls12 = session("TLSv1.2");
        check(GitHubTrust.scopedHostnameVerifier((host, session) -> true).verify("api.github.com", tls12));
        check(!GitHubTrust.scopedHostnameVerifier((host, session) -> true).verify("github.com", tls12));
        check(!GitHubTrust.scopedHostnameVerifier((host, session) -> false).verify("api.github.com", tls12));
        for (String bad : new String[] {"SSLv3", "TLSv1", "TLSv1.1", "NONE"}) {
            check(!GitHubTrust.scopedHostnameVerifier((host, session) -> true).verify("api.github.com", session(bad)));
        }
        check(!GitHubTrust.scopedHostnameVerifier((host, session) -> true).verify("api.github.com", null));

        X509Certificate real = GitHubTrust.approvedRoot();
        try {
            real.checkValidity(new Date(1388534400000L)); // 2014-01-01: bad watch RTC
            throw new AssertionError("Root accepted before notBefore");
        } catch (CertificateNotYetValidException expected) {}
        try {
            real.checkValidity(new Date(2500000000000L)); // 2049, after root expiration
            throw new AssertionError("Expired root accepted");
        } catch (CertificateExpiredException expected) {}
        TrustManagerFactory standard = TrustManagerFactory.getInstance(
            TrustManagerFactory.getDefaultAlgorithm());
        standard.init((KeyStore) null);
        X509Certificate wrong = null;
        for (TrustManager tm : standard.getTrustManagers()) {
            if (!(tm instanceof X509TrustManager)) continue;
            for (X509Certificate candidate : ((X509TrustManager) tm).getAcceptedIssuers()) {
                if (!candidate.equals(real)) {
                    wrong = candidate;
                    break;
                }
            }
        }
        check(wrong != null);
        try {
            String pem = "-----BEGIN CERTIFICATE-----\n"
                + Base64.getMimeEncoder(64, new byte[]{10}).encodeToString(wrong.getEncoded())
                + "\n-----END CERTIFICATE-----\n";
            GitHubTrust.vettedRoot(pem);
            throw new AssertionError("Different trusted host root accepted");
        } catch (CertificateException expected) {}
        System.out.println("GitHubTrustTest passed");
    }
}
