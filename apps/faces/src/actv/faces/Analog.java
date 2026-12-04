package actv.faces;

import android.graphics.Canvas;
import android.graphics.Paint;
import java.util.Calendar;

/**
 * A dial as high as the panel at the left, and what a wide panel has room for beside it: the
 * day of the week, the day of the month and the battery. On a panel that is not wider than
 * high by a column, the date goes into the dial.
 */
public class Analog extends Face {
    @Override protected void draw(Canvas c, int w, int h) {
        c.drawColor(BACK);
        float side = w - h;                 // what is left beside a dial of the panel's height
        boolean column = side >= h * 0.2f;
        float cx = column ? h / 2f : w / 2f;
        float cy = h / 2f;
        float r = Math.min(column ? h : w, h) / 2f - 3;

        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeCap(Paint.Cap.BUTT);
        for (int i = 0; i < 60; i++) {
            boolean hour = i % 5 == 0;
            boolean quarter = i % 15 == 0;
            double a = Math.toRadians(i * 6);
            float sin = (float) Math.sin(a), cos = (float) Math.cos(a);
            float in = r * (quarter ? 0.80f : hour ? 0.86f : 0.95f);
            paint.setColor(hour ? FORE : SOFT);
            paint.setStrokeWidth(quarter ? 3.5f : hour ? 2f : 1f);
            c.drawLine(cx + sin * in, cy - cos * in, cx + sin * r, cy - cos * r, paint);
        }

        int minute = now.get(Calendar.MINUTE);
        if (!column) {
            text(c, upper("EEE d"), cx, cy + r * 0.5f, r * 0.2f, SOFT, condensed, Paint.Align.CENTER);
        }
        hand(c, cx, cy, (now.get(Calendar.HOUR) + minute / 60f) * 30, r * 0.52f, 5.5f, FORE);
        hand(c, cx, cy, minute * 6, r * 0.82f, 3.5f, FORE);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(ACCENT);
        c.drawCircle(cx, cy, 4.5f, paint);

        if (column) {
            float x = h + side / 2f;
            float unit = side / 44f;        // the column is 44 pixels wide on 220x176
            text(c, upper("EEE"), x, h * 0.30f, 15 * unit, ACCENT, condensed, Paint.Align.CENTER);
            text(c, String.valueOf(now.get(Calendar.DAY_OF_MONTH)), x, h * 0.30f + 30 * unit, 30 * unit, FORE, light,
                    Paint.Align.CENTER);
            if (battery >= 0) {
                float bw = 24 * unit;
                batteryIcon(c, x - bw / 2f, h * 0.74f, bw, 11 * unit);
                text(c, battery + "%", x, h * 0.74f + 26 * unit, 13 * unit, SOFT, condensed, Paint.Align.CENTER);
            }
        }
    }

    private void hand(Canvas c, float cx, float cy, float degrees, float length, float width, int color) {
        double a = Math.toRadians(degrees);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeWidth(width);
        paint.setColor(color);
        c.drawLine(cx, cy, cx + (float) Math.sin(a) * length, cy - (float) Math.cos(a) * length, paint);
    }
}
