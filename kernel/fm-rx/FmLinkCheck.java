import java.net.URL;
import javax.net.ssl.HttpsURLConnection;

/** Runs on the watch VM to exercise DNS, the phone proxy and TLS. */
public final class FmLinkCheck {
    public static void main(String[] args) throws Exception {
        HttpsURLConnection connection = (HttpsURLConnection)
                new URL("https://example.com/").openConnection();
        try {
            connection.setUseCaches(false);
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(5000);
            connection.setReadTimeout(5000);
            int status = connection.getResponseCode();
            System.out.println("watch HTTPS " + status);
            if (status != 200) {
                throw new IllegalStateException("unexpected HTTP status");
            }
        } finally {
            connection.disconnect();
        }
    }
}
