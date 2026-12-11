package actv.start;

import android.app.Activity;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.File;

/**
 * Starts Android Wear from the stock firmware without a PC: the watch restarts into its recovery
 * slot, where Wear is. Needs the root that installing Wear needed.
 */
public class Start extends Activity {
    // Not while scripts/slot-write.sh is writing the slot: it keeps that file for as long.
    private static final String RESTART = "[ -e /dev/.actv-slot-image ] && exit 3; sync; reboot recovery";

    private final Handler handler = new Handler();
    private TextView text;
    private Button go;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER);
        text = new TextView(this);
        text.setTextSize(18);
        text.setGravity(Gravity.CENTER);
        text.setText("MOTOACTV");
        go = new Button(this);
        go.setTextSize(18);
        go.setText("Start Android Wear");
        page.addView(text);
        page.addView(go, new LinearLayout.LayoutParams(-1, -2));
        setContentView(page);
        go.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                start();
            }
        });
    }

    private void start() {
        File wear = new File(Environment.getExternalStorageDirectory(), "actv-wear/KGW42N");
        boolean storage = Environment.MEDIA_MOUNTED.equals(Environment.getExternalStorageState());
        String may = Rules.mayStart(battery(), storage, storage && new File(wear, "system.img").exists());
        if (may != Rules.OK) {
            text.setText(may);
            return;
        }
        text.setText("starting ...");
        go.setEnabled(false);
        new Thread() {
            @Override public void run() {
                boolean asked = false;
                try {
                    asked = Runtime.getRuntime().exec(new String[] {"su", "-c", RESTART}).waitFor() == 0;
                } catch (Exception e) {
                    // Said below.
                }
                if (asked) return;
                handler.post(new Runnable() {
                    @Override public void run() {
                        go.setEnabled(true);
                        text.setText("could not restart (root refused?)");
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
