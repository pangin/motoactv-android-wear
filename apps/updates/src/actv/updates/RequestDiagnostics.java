package actv.updates;

import java.io.InterruptedIOException;
import java.net.ConnectException;
import java.net.NoRouteToHostException;
import java.net.SocketTimeoutException;
import java.net.UnknownHostException;
import javax.net.ssl.SSLException;

/** Classify bounded, local observations; never print exception messages or network data. */
final class RequestDiagnostics {
    static String category(Throwable error, boolean receivedHeaders) {
        boolean tls = false;
        boolean tcp = false;
        boolean timeout = false;
        boolean interrupted = false;
        for (int depth = 0; error != null && depth < 6; depth++, error = error.getCause()) {
            if (error instanceof UnknownHostException) return "dns unresolved";
            if (error instanceof GitHubClient.InvalidFeed) return "http invalid-feed";
            if (error instanceof SSLException) tls = true;
            if (error instanceof ConnectException || error instanceof NoRouteToHostException) tcp = true;
            if (error instanceof SocketTimeoutException) timeout = true;
            else if (error instanceof InterruptedIOException) interrupted = true;
        }
        // Header receipt is observed; pre-header timeouts cannot always be placed precisely.
        if (receivedHeaders) return timeout ? "http timeout" : interrupted ? "http interrupted" : "http error";
        if (tls) return timeout ? "tls timeout" : "tls error";
        if (tcp) return timeout ? "tcp timeout" : "tcp error";
        if (timeout) return "request timeout";
        return interrupted ? "request interrupted" : "request error";
    }

    private RequestDiagnostics() {}
}
