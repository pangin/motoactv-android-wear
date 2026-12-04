package actv.faces;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.text.format.DateFormat;
import java.util.Calendar;

/**
 * The time in large digits across the width, the date under it, the battery at the top right.
 * The top left corner stays empty: the home puts its own status icons there.
 */
public class Digital extends Face {
    @Override protected void draw(Canvas c, int w, int h) {
        c.drawColor(BACK);
        boolean h24 = DateFormat.is24HourFormat(this);
        String time = (h24 ? two(hour()) : String.valueOf(hour())) + ":" + two(now.get(Calendar.MINUTE));

        // The digits: as tall as half the panel, narrowed until "00:00" leaves a margin.
        float size = h * 0.52f;
        paint.setTypeface(light);
        paint.setTextSize(size);
        float wide = paint.measureText("00:00");
        if (wide > w * 0.92f) size *= w * 0.92f / wide;
        float base = h * 0.5f + size * 0.30f;
        text(c, time, w / 2f, base, size, FORE, light, Paint.Align.CENTER);

        float small = h * 0.115f;
        float under = base + small * 1.75f;
        text(c, upper("EEE d MMM"), w / 2f, under, small, ACCENT, condensed, Paint.Align.CENTER);
        if (!h24) {
            text(c, now.get(Calendar.AM_PM) == Calendar.AM ? "AM" : "PM", w * 0.05f, under, small, SOFT, condensed,
                    Paint.Align.LEFT);
        }

        float top = h * 0.07f;
        if (battery >= 0) {
            float bw = small * 1.9f;
            batteryIcon(c, w * 0.95f - bw, top, bw, small * 0.85f);
            text(c, battery + "%", w * 0.95f - bw - small * 0.4f, top + small * 0.8f, small, SOFT, condensed,
                    Paint.Align.RIGHT);
        }
    }
}
