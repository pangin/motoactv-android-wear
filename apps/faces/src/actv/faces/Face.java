package actv.faces;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.os.BatteryManager;
import android.os.Bundle;
import android.text.format.DateFormat;
import android.view.View;
import java.util.Calendar;
import java.util.Locale;
import java.util.TimeZone;

/**
 * A watch face for Android Wear 4.4W: an activity that the home embeds as its background
 * (category HOME_BACKGROUND in the manifest). Everything is drawn from the size the view gets,
 * so a face fills a rectangle of any shape; they are laid out for the MOTOACTV's 220x176.
 * Redrawn once a minute, and when the battery's state or the time zone changes.
 */
public abstract class Face extends Activity {
    protected static final int BACK = 0xff000000;
    protected static final int FORE = 0xffffffff;
    protected static final int SOFT = 0xff9e9e9e;
    protected static final int ACCENT = 0xff33b5e5;
    protected static final int LOW = 0xffff4444;

    protected final Calendar now = Calendar.getInstance();
    protected final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    protected final Typeface light = Typeface.create("sans-serif-light", Typeface.NORMAL);
    protected final Typeface condensed = Typeface.create("sans-serif-condensed", Typeface.NORMAL);
    protected int battery = -1;
    protected boolean charging;
    private final RectF box = new RectF();
    private View view;
    private boolean listening;

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            String action = intent.getAction();
            if (Intent.ACTION_BATTERY_CHANGED.equals(action)) {
                int level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                battery = level < 0 || scale <= 0 ? -1 : level * 100 / scale;
                charging = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
            } else if (Intent.ACTION_TIMEZONE_CHANGED.equals(action)) {
                now.setTimeZone(TimeZone.getDefault());
            }
            view.invalidate();
        }
    };

    /** Draws the face for the time in {@link #now} into a canvas of w by h pixels. */
    protected abstract void draw(Canvas c, int w, int h);

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        view = new View(this) {
            @Override protected void onDraw(Canvas c) {
                now.setTimeInMillis(System.currentTimeMillis());
                Face.this.draw(c, getWidth(), getHeight());
            }
        };
        setContentView(view);
    }

    @Override protected void onStart() {
        super.onStart();
        IntentFilter filter = new IntentFilter(Intent.ACTION_TIME_TICK);
        filter.addAction(Intent.ACTION_TIME_CHANGED);
        filter.addAction(Intent.ACTION_TIMEZONE_CHANGED);
        filter.addAction(Intent.ACTION_BATTERY_CHANGED);
        registerReceiver(receiver, filter);
        listening = true;
        now.setTimeZone(TimeZone.getDefault());
        view.invalidate();
    }

    @Override protected void onStop() {
        if (listening) {
            unregisterReceiver(receiver);
            listening = false;
        }
        super.onStop();
    }

    protected static String two(int n) {
        return n < 10 ? "0" + n : String.valueOf(n);
    }

    /** The hour as the user's setting wants it: 0 to 23, or 1 to 12. */
    protected int hour() {
        if (DateFormat.is24HourFormat(this)) return now.get(Calendar.HOUR_OF_DAY);
        int h = now.get(Calendar.HOUR);
        return h == 0 ? 12 : h;
    }

    protected String upper(CharSequence pattern) {
        return DateFormat.format(pattern, now).toString().toUpperCase(Locale.getDefault());
    }

    /** Text of the given height with its baseline at y; x is left, centre or right by align. */
    protected void text(Canvas c, String s, float x, float y, float size, int color, Typeface face, Paint.Align align) {
        paint.setStyle(Paint.Style.FILL);
        paint.setTypeface(face);
        paint.setTextSize(size);
        paint.setColor(color);
        paint.setTextAlign(align);
        c.drawText(s, x, y, paint);
    }

    /** A battery of w by h pixels with its top left corner at x, y, filled to the charge. */
    protected void batteryIcon(Canvas c, float x, float y, float w, float h) {
        if (battery < 0) return;
        int color = battery <= 15 && !charging ? LOW : charging ? ACCENT : FORE;
        float nub = h * 0.2f;
        paint.setColor(SOFT);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(1.5f);
        box.set(x, y, x + w - nub, y + h);
        c.drawRect(box, paint);
        paint.setStyle(Paint.Style.FILL);
        c.drawRect(x + w - nub, y + h * 0.3f, x + w, y + h * 0.7f, paint);
        paint.setColor(color);
        float inner = (w - nub - 4) * battery / 100f;
        c.drawRect(x + 2, y + 2, x + 2 + inner, y + h - 2, paint);
    }
}
