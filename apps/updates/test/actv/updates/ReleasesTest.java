package actv.updates;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.net.Socket;
import java.nio.charset.Charset;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

public final class ReleasesTest {
    private static void eq(Object actual, Object expected) {
        if (!expected.equals(actual)) throw new AssertionError(actual + " != " + expected);
    }

    private static ByteArrayInputStream data(String s) {
        return new ByteArrayInputStream(s.getBytes(Charset.forName("UTF-8")));
    }

    public static void main(String[] args) throws Exception {
        String date = "2026-12-07T00:00:00Z";
        eq(Releases.number("motoactv-w1-1", 1), 1);
        eq(Releases.number("motoactv-w1-999999", 1), 999999);
        eq(Releases.tag(200, 1), "motoactv-w1-200");
        eq(Releases.releaseOffer(12, 0, 1), "Published W.1 release\nmotoactv-w1-12\nReview on PC.");
        eq(Releases.releaseOffer(12, 11, 1), "Update available\nmotoactv-w1-12\nReview on PC.");
        eq(Releases.line("KGW42N"), 1);
        eq(Releases.line("KNX01S"), 2);
        eq(Releases.line("KGW42R"), 0);
        eq(Releases.line(null), 0);
        // Each build follows its own releases only.
        eq(Releases.number("motoactv-w2-3", 2), 3);
        eq(Releases.number("motoactv-w1-3", 2), 0);
        eq(Releases.number("motoactv-w3-3", 3), 0);
        eq(Releases.number("motoactv-w1-3", 0), 0);
        eq(Releases.tag(3, 2), "motoactv-w2-3");
        eq(Releases.releaseOffer(3, 0, 2), "Published W.2 release\nmotoactv-w2-3\nReview on PC.");
        eq(Releases.stable("motoactv-w2-3", false, false, date, 2), 3);
        for (String bad : new String[] {"motoactv-w2-999", "motoactv-w1-0", "motoactv-w1-01",
                "motoactv-w1-9999999", "motoactv-w1-2-rc1", "https://x", "motoactv-w1-2\n"}) {
            eq(Releases.number(bad, 1), 0);
        }
        eq(Releases.stable("motoactv-w1-9", true, false, date, 1), 0);
        eq(Releases.stable("motoactv-w1-8", false, true, date, 1), 0);
        eq(Releases.stable("motoactv-w1-7", "false", false, date, 1), 0);
        eq(Releases.stable("motoactv-w1-6", false, false, null, 1), 0);
        eq(Releases.stable("motoactv-w1-5", false, false, date, 1), 5);
        eq(Releases.API, "https://api.github.com/repos/pangin/motoactv-android-wear/releases?per_page=20");
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
        eq(Releases.read(data("abc"), 3, deadline), "abc");
        try {
            Releases.read(data("abcd"), 3, deadline);
            throw new AssertionError("Oversize response accepted");
        } catch (IOException expected) {
            eq(expected.getMessage(), "Response too large");
        }
        try {
            Releases.read(data("a"), 3, System.nanoTime() - 1);
            throw new AssertionError("Expired deadline accepted");
        } catch (IOException expected) {
            eq(expected.getMessage(), "Request timed out");
        }
        try (Socket socket = new GitHubClient.Tls12((SSLSocketFactory) SSLSocketFactory.getDefault()).createSocket()) {
            String[] enabled = ((SSLSocket) socket).getEnabledProtocols();
            eq(enabled.length, 1);
            eq(enabled[0], "TLSv1.2");
        }
        System.out.println("ReleasesTest passed");
    }
}
