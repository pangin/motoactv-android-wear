package actv.start;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.os.BatteryManager;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.File;

/**
 * Starts Android Wear from the stock firmware without a PC: the watch restarts into its recovery
 * slot, where Wear is. Needs the root that installing Wear needed.
 */
public class Start extends Activity {
    static final String AUTO = "auto";
    private static final String TRIED = "tried";
    private static final int WAIT = 15;

    private final Handler handler = new Handler();
    private TextView text;
    private Button go, auto;
    private int left = -1;

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (left < 0) return;
            if (left == 0) {
                left = -1;
                start(true);
                return;
            }
            text.setText("Android Wear in " + left + " s");
            go.setText("Stop");
            left--;
            handler.postDelayed(this, 1000);
        }
    };

    static SharedPreferences settings(Context context) {
        return context.getSharedPreferences("start", 0);
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER);
        text = new TextView(this);
        text.setTextSize(18);
        text.setGravity(Gravity.CENTER);
        go = new Button(this);
        go.setTextSize(18);
        auto = new Button(this);
        auto.setTextSize(14);
        page.addView(text);
        page.addView(go, new LinearLayout.LayoutParams(-1, -2));
        page.addView(auto, new LinearLayout.LayoutParams(-1, -2));
        setContentView(page);

        go.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                if (left >= 0) stop();
                else start(false);
            }
        });
        auto.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                stop();
                boolean on = !settings(Start.this).getBoolean(AUTO, false);
                settings(Start.this).edit().putBoolean(AUTO, on).putInt(TRIED, 0).commit();
                show(null);
            }
        });
        show(null);
        begin(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        begin(intent);
    }

    @Override
    protected void onDestroy() {
        left = -1;
        handler.removeCallbacks(tick);
        super.onDestroy();
    }

    private void begin(Intent intent) {
        if (intent == null || !intent.getBooleanExtra(AUTO, false)) return;
        intent.removeExtra(AUTO);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED);
        handler.removeCallbacks(tick);
        left = WAIT;
        handler.post(tick);
    }

    private void stop() {
        left = -1;
        handler.removeCallbacks(tick);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        show(null);
    }

    private void show(String message) {
        text.setText(message == null ? "MOTOACTV" : message);
        go.setText("Start Android Wear");
        auto.setText(settings(this).getBoolean(AUTO, false)
                ? "At power-on: Android Wear" : "At power-on: MOTOACTV");
    }

    private void start(boolean byItself) {
        File wear = new File(Environment.getExternalStorageDirectory(), "actv-wear/KGW42N");
        File mark = new File(wear, "started");
        boolean storage = Environment.MEDIA_MOUNTED.equals(Environment.getExternalStorageState());
        boolean cameUp = storage && mark.exists();
        int tried = settings(this).getInt(TRIED, 0);
        String may = Rules.mayStart(byItself, tried, cameUp, battery(), storage,
                storage && new File(wear, "system.img").exists());
        if (may != Rules.OK) {
            if (may == Rules.GIVE_UP) settings(this).edit().putBoolean(AUTO, false).putInt(TRIED, 0).commit();
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            show(may);
            return;
        }
        mark.delete();
        settings(this).edit().putInt(TRIED, Rules.triedNow(byItself, tried, cameUp)).commit();
        show("starting ...");
        go.setEnabled(false);
        new Thread() {
            @Override public void run() {
                boolean asked = false;
                try {
                    asked = Runtime.getRuntime().exec(new String[] {"su", "-c", "sync; reboot recovery"}).waitFor() == 0;
                } catch (Exception e) {
                    // Said below.
                }
                if (asked) return;
                handler.post(new Runnable() {
                    @Override public void run() {
                        go.setEnabled(true);
                        show("root was refused");
                    }
                });
            }
        }.start();
    }

    private int battery() {
        Intent now = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        return now == null ? 0 : now.getIntExtra(BatteryManager.EXTRA_LEVEL, 0);
    }
}
