package actv.updates;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.net.ConnectException;
import java.net.NoRouteToHostException;
import java.net.SocketTimeoutException;
import java.net.UnknownHostException;
import javax.net.ssl.SSLException;

public final class RequestDiagnosticsTest {
    private static void expect(String label, Throwable cause, boolean headers) {
        String actual = RequestDiagnostics.category(cause, headers);
        if (!label.equals(actual)) throw new AssertionError("Expected " + label + ", got " + actual);
    }

    public static void main(String[] args) {
        expect("dns unresolved", new IOException(new UnknownHostException("private peer")), false);
        expect("tcp error", new ConnectException("private peer"), false);
        expect("tcp error", new NoRouteToHostException(), false);
        expect("tcp timeout", new ConnectException().initCause(new SocketTimeoutException()), false);
        expect("tls error", new SSLException("secret URL"), false);
        expect("tls timeout", new SSLException(new SocketTimeoutException()), false);
        expect("request timeout", new SocketTimeoutException(), false);
        expect("request interrupted", new InterruptedIOException(), false);
        expect("request error", new IOException(), false);
        expect("http timeout", new SocketTimeoutException(), true);
        expect("http timeout", new RequestDiagnostics.ResponseFailure(new SocketTimeoutException()), false);
        expect("http error", new RequestDiagnostics.ResponseFailure(new IOException("private response")), false);
        expect("http error", new IOException(), true);
        expect("http interrupted", new InterruptedIOException(), true);
        expect("http invalid-feed", new GitHubClient.InvalidFeed(), true);
        Throwable hidden = new UnknownHostException();
        for (int i = 0; i < 6; i++) hidden = new IOException(hidden);
        expect("request error", hidden, false);
        System.out.println("RequestDiagnostics tests passed");
    }
}
