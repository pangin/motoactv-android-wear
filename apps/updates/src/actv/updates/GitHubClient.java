package actv.updates;

import android.util.JsonReader;
import android.util.JsonToken;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.io.StringReader;
import java.net.InetAddress;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLException;
import javax.net.ssl.SSLHandshakeException;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

final class GitHubClient {
    static final class Feed {
        final int count;
        final int latest;

        Feed(int count, int latest) {
            this.count = count;
            this.latest = latest;
        }
    }

    static Feed latest(int line) throws IOException {
        URL url = new URL(Releases.API);
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(20);
        try {
            return fetch(url, null, deadline, line);
        } catch (SSLException stockError) {
            boolean missingAnchor = stockError instanceof SSLHandshakeException
                    && GitHubTrust.missingStockAnchor((SSLHandshakeException) stockError);
            logTls(missingAnchor ? "stock missing anchor" : "stock TLS", stockError);
            if (!missingAnchor) throw stockError;
            SSLSocketFactory fallback;
            try {
                fallback = GitHubTrust.fallbackFactory(url);
            } catch (IOException error) {
                logTls("fallback setup", error);
                throw error;
            }
            try {
                return fetch(url, fallback, deadline, line);
            } catch (SSLException error) {
                logTls("fallback handshake", error);
                throw error;
            }
        }
    }

    private static void logTls(String phase, Throwable error) {
        // Never log peer data, account information, IPs, exception messages or stacks.
        StringBuilder classes = new StringBuilder(phase);
        for (int i = 0; error != null && i < 6; i++, error = error.getCause()) {
            classes.append(' ').append(error.getClass().getSimpleName());
        }
        android.util.Log.w("ActvUpdates", classes.toString());
    }

    private static Feed fetch(URL url, SSLSocketFactory fallback, long deadline, int line) throws IOException {
        if (!GitHubTrust.approvedEndpoint(url)) throw new SSLException("Unexpected update endpoint");
        long remaining = deadline - System.nanoTime();
        if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException("Request interrupted");
        if (remaining <= 0) throw new SocketTimeoutException("Request timed out");
        int timeout = (int) Math.max(1, Math.min(7000, TimeUnit.NANOSECONDS.toMillis(remaining)));
        HttpsURLConnection connection = (HttpsURLConnection) url.openConnection();
        final String path = fallback == null ? "stock" : "fallback";
        boolean headers = false;
        try {
            android.util.Log.i("ActvUpdates", path + " request start");
            SSLSocketFactory delegate = fallback == null ? connection.getSSLSocketFactory() : fallback;
            connection.setSSLSocketFactory(new Tls12(delegate));
            connection.setHostnameVerifier(GitHubTrust.scopedHostnameVerifier());
            connection.setInstanceFollowRedirects(false);
            connection.setUseCaches(false);
            connection.setConnectTimeout(timeout);
            connection.setReadTimeout(timeout);
            connection.setRequestProperty("Accept", "application/vnd.github+json");
            connection.setRequestProperty("User-Agent", "MOTOACTV-W1-Updates/1");
            connection.setRequestProperty("X-GitHub-Api-Version", "2022-11-28");
            int code = connection.getResponseCode();
            headers = code >= 100 && code <= 599;
            if (headers) android.util.Log.i("ActvUpdates", path + " HTTP status " + code);
            if (code != 200) throw new IOException("GitHub HTTP " + code);
            if (connection.getContentLength() > Releases.MAX_BYTES) throw new IOException("Response too large");
            try (InputStream stream = connection.getInputStream()) {
                Feed page = latestFromJson(Releases.read(stream, Releases.MAX_BYTES, deadline), line);
                android.util.Log.i("ActvUpdates", fallback == null
                        ? "stock HTTP 200 feed verified" : "fallback HTTP 200 feed verified");
                return page;
            }
        } catch (IOException error) {
            logTls(path + " request failure " + RequestDiagnostics.category(error, headers), error);
            if (headers && !(error instanceof InvalidFeed)) throw new RequestDiagnostics.ResponseFailure(error);
            throw error;
        } finally {
            connection.disconnect();
        }
    }

    static final class InvalidFeed extends IOException {
        InvalidFeed() { super("Unexpected release response"); }
    }

    static Feed latestFromJson(String input, int line) throws IOException {
        try (JsonReader reader = new JsonReader(new StringReader(input))) {
            int latest = 0;
            int count = 0;
            reader.beginArray();
            while (reader.hasNext()) {
                if (++count > Releases.PAGE_SIZE) throw new InvalidFeed();
                String tag = null;
                String publishedAt = null;
                Boolean draft = null;
                Boolean prerelease = null;
                boolean sawPublished = false;
                reader.beginObject();
                while (reader.hasNext()) {
                    String name = reader.nextName();
                    JsonToken type = reader.peek();
                    switch (name) {
                        case "tag_name":
                            if (tag != null || type != JsonToken.STRING) throw new InvalidFeed();
                            tag = reader.nextString();
                            break;
                        case "published_at":
                            if (sawPublished) throw new InvalidFeed();
                            sawPublished = true;
                            if (type == JsonToken.NULL) reader.nextNull();
                            else if (type == JsonToken.STRING) publishedAt = reader.nextString();
                            else throw new InvalidFeed();
                            break;
                        case "draft":
                            if (draft != null || type != JsonToken.BOOLEAN) throw new InvalidFeed();
                            draft = reader.nextBoolean();
                            break;
                        case "prerelease":
                            if (prerelease != null || type != JsonToken.BOOLEAN) throw new InvalidFeed();
                            prerelease = reader.nextBoolean();
                            break;
                        default:
                            reader.skipValue();
                    }
                }
                reader.endObject();
                if (tag == null || draft == null || prerelease == null || !sawPublished) {
                    throw new InvalidFeed();
                }
                latest = Math.max(latest, Releases.stable(tag, draft, prerelease, publishedAt, line));
            }
            reader.endArray();
            if (reader.peek() != JsonToken.END_DOCUMENT) throw new InvalidFeed();
            return new Feed(count, latest);
        } catch (IOException | IllegalStateException badJson) {
            throw new InvalidFeed();
        }
    }

    // KitKat supports TLS 1.2 but may not enable it for client sockets by default.
    // Retain Android's certificate trust, hostname verification and factory configuration.
    static final class Tls12 extends SSLSocketFactory {
        private final SSLSocketFactory delegate;
        Tls12(SSLSocketFactory delegate) { this.delegate = delegate; }

        private Socket set(Socket socket) throws IOException {
            if (socket instanceof SSLSocket) {
                SSLSocket ssl = (SSLSocket) socket;
                for (String protocol : ssl.getSupportedProtocols()) {
                    if ("TLSv1.2".equals(protocol)) {
                        ssl.setEnabledProtocols(new String[] {protocol});
                        return socket;
                    }
                }
            }
            socket.close();
            throw new SSLException("TLS 1.2 is not available");
        }

        @Override public Socket createSocket() throws IOException {
            return set(delegate.createSocket());
        }
        @Override public Socket createSocket(Socket s, String host, int port, boolean autoClose)
                throws IOException {
            return set(delegate.createSocket(s, host, port, autoClose));
        }
        @Override public Socket createSocket(String host, int port) throws IOException {
            return set(delegate.createSocket(host, port));
        }
        @Override public Socket createSocket(String host, int port, InetAddress local, int localPort)
                throws IOException {
            return set(delegate.createSocket(host, port, local, localPort));
        }
        @Override public Socket createSocket(InetAddress host, int port) throws IOException {
            return set(delegate.createSocket(host, port));
        }
        @Override public Socket createSocket(InetAddress host, int port, InetAddress local, int localPort)
                throws IOException {
            return set(delegate.createSocket(host, port, local, localPort));
        }
        @Override public String[] getDefaultCipherSuites() { return delegate.getDefaultCipherSuites(); }
        @Override public String[] getSupportedCipherSuites() { return delegate.getSupportedCipherSuites(); }
    }

    private GitHubClient() {}
}
