package actv.updates;

import android.app.Activity;
import android.os.AsyncTask;
import android.os.Build;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.FileInputStream;
import java.io.IOException;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.SSLException;

public final class Updates extends Activity {
    private static final String INSTALLED = "/system/etc/actv-w1-release";
    private Button check;
    private TextView status;
    private AsyncTask<Void, Void, String> request;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        ScrollView scroll = new ScrollView(this);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(6, 5, 6, 5);
        scroll.addView(panel);
        check = new Button(this);
        check.setText("Check GitHub");
        status = new TextView(this);
        status.setTextSize(13);
        status.setText("W.1 releases\n" + Releases.REPO);
        panel.addView(check);
        panel.addView(status);
        setContentView(scroll);
        if (!"KGW42N".equals(Build.ID) || !"MOTOACTV".equalsIgnoreCase(Build.MODEL)) {
            status.setText("For MOTOACTV 4.4W.1 only.");
            check.setEnabled(false);
        } else {
            check.setOnClickListener(v -> startCheck());
        }
    }

    private void startCheck() {
        check.setEnabled(false);
        status.setText("Checking GitHub…");
        request = new AsyncTask<Void, Void, String>() {
            @Override protected String doInBackground(Void... unused) {
                try {
                    int latest = GitHubClient.latest();
                    if (latest == 0) return "No W.1 release found in this GitHub page.";
                    int current = installed();
                    String tag = Releases.tag(latest);
                    if (current == 0) return "Found: " + tag + "\nInstalled release unknown. Review on PC.";
                    if (latest > current) return "Update found: " + tag + "\nReview on PC.";
                    if (latest == current) return "Up to date: " + tag;
                    return "Installed build is newer than the release found. No downgrade.";
                } catch (SSLException error) {
                    return "GitHub TLS unavailable. Check the watch date or use a PC.";
                } catch (GitHubClient.InvalidFeed error) {
                    return "GitHub response not understood. Check Releases on a PC.";
                } catch (IOException error) {
                    return "Can't check GitHub. Check the phone link or use a PC.";
                }
            }
            @Override protected void onPostExecute(String result) {
                request = null;
                status.setText(result);
                check.setEnabled(true);
            }
        };
        request.execute();
    }

    private static int installed() {
        try (FileInputStream file = new FileInputStream(INSTALLED)) {
            String tag = Releases.read(file, 40, System.nanoTime() + TimeUnit.SECONDS.toNanos(1));
            return Releases.number(tag.trim());
        } catch (IOException ignored) {
            return 0;
        }
    }

    @Override protected void onDestroy() {
        if (request != null) request.cancel(true);
        super.onDestroy();
    }
}
