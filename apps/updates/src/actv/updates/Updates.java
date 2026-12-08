package actv.updates;

import android.app.Activity;
import android.content.res.Resources;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.AsyncTask;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import java.io.FileInputStream;
import java.io.IOException;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.SSLException;

public final class Updates extends Activity {
    private static final String INSTALLED = "/system/etc/actv-w1-release";
    private static final String GMS = "com.google.android.gms";
    private static final int MINT = 0xff1ce8b5;
    private Resources stock;
    private FrameLayout surface, checking;
    private LinearLayout result;
    private TextView status;
    private AsyncTask<Void, Void, String> request;
    private boolean eligible;
    private int focusEvents;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        try {
            stock = getPackageManager().getResourcesForApplication(GMS);
        } catch (android.content.pm.PackageManager.NameNotFoundException ignored) {
            // A separate app-only build can still show its own equivalent controls.
        }
        eligible = "KGW42N".equals(Build.ID) && "MOTOACTV".equalsIgnoreCase(Build.MODEL);

        surface = new FrameLayout(this);
        surface.setBackgroundColor(Color.WHITE);
        setContentView(surface);

        checking = new FrameLayout(this);
        surface.addView(checking, new FrameLayout.LayoutParams(-1, -1));
        ProgressBar progress = new ProgressBar(this);
        progress.getIndeterminateDrawable().mutate().setColorFilter(MINT,
                android.graphics.PorterDuff.Mode.SRC_IN);
        checking.addView(progress, new FrameLayout.LayoutParams(dp(64), dp(64), Gravity.CENTER));
        TextView checkingLabel = text(18);
        checkingLabel.setGravity(Gravity.CENTER);
        checkingLabel.setText("Checking for updates");
        FrameLayout.LayoutParams labelParams = new FrameLayout.LayoutParams(-1, -2,
                Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        labelParams.bottomMargin = dp(15);
        checking.addView(checkingLabel, labelParams);

        result = new LinearLayout(this);
        result.setOrientation(LinearLayout.VERTICAL);
        result.setPadding(dp(16), dp(18), dp(16), dp(16));
        surface.addView(result, new FrameLayout.LayoutParams(-1, -1));
        status = text(18);
        status.setGravity(Gravity.TOP);
        result.addView(status, new LinearLayout.LayoutParams(-1, 0, 1));
        FrameLayout actions = new FrameLayout(this);
        result.addView(actions, new LinearLayout.LayoutParams(-1, dp(64)));
        View close = circle("ic_boot_cancel", "×", "Close", 0xffc1c1c1);
        actions.addView(close, new FrameLayout.LayoutParams(dp(64), dp(64), Gravity.LEFT));
        close.setOnClickListener(v -> finish());
        if (eligible) {
            String check = stockText("system_update_check_now_button_text", "Check now");
            View retry = circle("ic_cc_checkmark", "✓", check, MINT);
            actions.addView(retry, new FrameLayout.LayoutParams(dp(64), dp(64), Gravity.RIGHT));
            retry.setOnClickListener(v -> startCheck());
            startCheck();
        } else {
            showResult("For MOTOACTV 4.4W.1 only.");
        }
    }

    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private TextView text(int size) {
        TextView v = new TextView(this);
        v.setTextSize(size);
        v.setTextColor(Color.BLACK);
        v.setTypeface(Typeface.create("sans-serif-condensed-light", Typeface.NORMAL));
        return v;
    }

    private String stockText(String name, String fallback) {
        int id = stock == null ? 0 : stock.getIdentifier(name, "string", GMS);
        return id == 0 ? fallback : stock.getString(id);
    }

    private View circle(String icon, String fallback, String description, int color) {
        int id = stock == null ? 0 : stock.getIdentifier(icon, "drawable", GMS);
        View view;
        if (id != 0) {
            ImageView image = new ImageView(this);
            image.setImageDrawable(stock.getDrawable(id));
            image.setScaleType(ImageView.ScaleType.CENTER);
            view = image;
        } else {
            TextView label = text(32);
            label.setText(fallback);
            label.setGravity(Gravity.CENTER);
            view = label;
        }
        GradientDrawable background = new GradientDrawable();
        background.setShape(GradientDrawable.OVAL);
        background.setColor(color);
        view.setBackgroundDrawable(background);
        view.setContentDescription(description);
        view.setFocusable(true);
        return view;
    }

    private void showResult(String message) {
        checking.setVisibility(View.GONE);
        result.setVisibility(View.VISIBLE);
        status.setText(message);
    }

    private void startCheck() {
        if (!eligible || request != null) return;
        checking.setVisibility(View.VISIBLE);
        result.setVisibility(View.GONE);
        request = new AsyncTask<Void, Void, String>() {
            @Override protected String doInBackground(Void... unused) {
                try {
                    GitHubClient.Feed page = GitHubClient.latest();
                    if (page.count == 0) {
                        Log.i("ActvUpdates", "terminal empty-feed");
                        return "No published releases found.";
                    }
                    int latest = page.latest;
                    if (latest == 0) {
                        Log.i("ActvUpdates", "terminal no-matching-release");
                        return "No stable W.1 release on this page.";
                    }
                    Log.i("ActvUpdates", "terminal release-found");
                    int current = installed();
                    String tag = Releases.tag(latest);
                    if (current == 0) return "Update available\n" + tag + "\nReview on PC.";
                    if (latest > current) return "Update available\n" + tag + "\nReview on PC.";
                    if (latest == current) {
                        return stockText("system_update_no_update_content_text", "System is up to date.");
                    }
                    return "Installed build is newer. No downgrade.";
                } catch (SSLException error) {
                    Log.i("ActvUpdates", "terminal tls");
                    return "GitHub TLS unavailable. Try again or check on PC.";
                } catch (GitHubClient.InvalidFeed error) {
                    Log.i("ActvUpdates", "terminal feed");
                    return "GitHub response not understood.";
                } catch (IOException error) {
                    Log.i("ActvUpdates", "terminal io " + RequestDiagnostics.category(error, false));
                    return error instanceof RequestDiagnostics.ResponseFailure
                            ? "Couldn't read the GitHub Releases response."
                            : "Couldn't check for updates. Check the phone link.";
                }
            }
            @Override protected void onPostExecute(String message) {
                request = null;
                showResult(message);
                noteScreen("result", hasWindowFocus());
            }
        };
        request.execute();
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (eligible && focusEvents++ < 6) noteScreen("focus", focused);
    }

    private void noteScreen(String event, boolean focused) {
        PowerManager power = (PowerManager) getSystemService(POWER_SERVICE);
        Log.i("ActvUpdates", "activity " + event + " focus=" + focused
                + " screen=" + (power == null ? "unknown" : Boolean.toString(power.isScreenOn())));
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
