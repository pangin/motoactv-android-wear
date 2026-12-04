import android.content.Context;
import android.content.ContextWrapper;
import android.content.pm.ApplicationInfo;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Looper;
import android.os.SystemClock;
import java.util.List;

/**
 * senslog: what Android's sensor service delivers, as text.
 *
 *   CLASSPATH=/data/local/tmp/senslog.jar app_process /system/bin Sens [<sensor type> ...]
 *
 * Lists the sensors, listens to those of the given types (default: 1, the accelerometer, and
 * 5, light) and prints at most four readings a second for each:
 *
 *   <uptime in ms> <type> <events of this type so far> <value> [<value> <value>]
 *
 * A client of the sensor service like any app, without being one: it runs from adb's shell.
 * The sensor manager wants a context only to ask it for the app's target API level.
 */
public class Sens implements SensorEventListener {
    private static final long EVERY_MS = 250;
    private final long[] last = new long[64];
    private final int[] count = new int[64];

    static class Ctx extends ContextWrapper {
        Ctx() { super(null); }
        @Override public ApplicationInfo getApplicationInfo() {
            ApplicationInfo info = new ApplicationInfo();
            info.targetSdkVersion = 19;
            return info;
        }
    }

    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper();
        SensorManager sm = (SensorManager) Class.forName("android.hardware.SystemSensorManager")
                .getConstructor(Context.class, Looper.class)
                .newInstance(new Ctx(), Looper.getMainLooper());
        int[] types = { Sensor.TYPE_ACCELEROMETER, Sensor.TYPE_LIGHT };
        if (args.length > 0) {
            types = new int[args.length];
            for (int i = 0; i < args.length; i++) types[i] = Integer.parseInt(args[i]);
        }
        List<Sensor> all = sm.getSensorList(Sensor.TYPE_ALL);
        for (Sensor s : all) {
            say("sensor type " + s.getType() + ": " + s.getName() + ", range " + s.getMaximumRange()
                    + ", resolution " + s.getResolution() + ", min delay " + s.getMinDelay() + " us");
        }
        Sens listener = new Sens();
        for (int type : types) {
            Sensor s = sm.getDefaultSensor(type);
            if (s == null) {
                say("listen type " + type + ": no such sensor");
                continue;
            }
            boolean ok = sm.registerListener(listener, s, SensorManager.SENSOR_DELAY_NORMAL);
            say("listen type " + type + " (" + s.getName() + "): " + ok);
        }
        Looper.loop();
    }

    private static void say(String line) {
        System.out.println(SystemClock.uptimeMillis() + " " + line);
        System.out.flush();
    }

    @Override public void onSensorChanged(SensorEvent e) {
        int t = e.sensor.getType() & 63;
        count[t]++;
        long now = SystemClock.uptimeMillis();
        if (now - last[t] < EVERY_MS) return;
        last[t] = now;
        StringBuilder b = new StringBuilder();
        b.append(now).append(' ').append(t).append(' ').append(count[t]);
        for (int i = 0; i < e.values.length && i < 3; i++) b.append(' ').append(e.values[i]);
        System.out.println(b);
        System.out.flush();
    }

    @Override public void onAccuracyChanged(Sensor sensor, int accuracy) {
        say("accuracy of type " + sensor.getType() + ": " + accuracy);
    }
}
