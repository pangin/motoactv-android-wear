package actv.updates;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.Charset;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class Releases {
    static final String REPO = "pangin/motoactv-android-wear";
    static final int PAGE_SIZE = 20;
    static final String API = "https://api.github.com/repos/" + REPO + "/releases?per_page=" + PAGE_SIZE;
    static final String PAGE = "https://github.com/" + REPO + "/releases";
    static final int MAX_BYTES = 256 * 1024;
    private static final Charset UTF8 = Charset.forName("UTF-8");
    private static final Pattern TAG = Pattern.compile("motoactv-w([12])-([1-9][0-9]{0,5})");

    /** The releases a build follows: 1 for 4.4W.1, 2 for 4.4W.2, 0 for a build without any. */
    static int line(String buildId) {
        return "KGW42N".equals(buildId) ? 1 : "KNX01S".equals(buildId) ? 2 : 0;
    }

    static int number(Object tag, int line) {
        if (!(tag instanceof String)) return 0;
        Matcher match = TAG.matcher((String) tag);
        return match.matches() && Integer.parseInt(match.group(1)) == line ? Integer.parseInt(match.group(2)) : 0;
    }

    static String tag(int number, int line) {
        if (number < 1 || number > 999999) throw new IllegalArgumentException("Invalid release number");
        return "motoactv-w" + line + "-" + number;
    }

    static String releaseOffer(int latest, int current, int line) {
        String heading = current == 0 ? "Published W." + line + " release" : "Update available";
        return heading + "\n" + tag(latest, line) + "\nReview on PC.";
    }

    static int stable(Object tag, Object draft, Object prerelease, Object publishedAt, int line) {
        return Boolean.FALSE.equals(draft) && Boolean.FALSE.equals(prerelease)
            && publishedAt instanceof String && !((String) publishedAt).isEmpty() ? number(tag, line) : 0;
    }

    static String read(InputStream stream, int limit, long deadlineNanos) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        while (true) {
            if (Thread.currentThread().isInterrupted()) throw new java.io.InterruptedIOException("Request interrupted");
            if (System.nanoTime() - deadlineNanos >= 0) {
                throw new java.net.SocketTimeoutException("Request timed out");
            }
            int count = stream.read(buffer);
            if (count < 0) break;
            if (count > limit - out.size()) throw new IOException("Response too large");
            out.write(buffer, 0, count);
        }
        return new String(out.toByteArray(), UTF8);
    }

    private Releases() {}
}
