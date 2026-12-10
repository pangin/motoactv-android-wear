package actv.start;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** The watch was switched on: start Wear, if its owner asked for that. */
public class PowerOn extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (!Start.settings(context).getBoolean(Start.AUTO, false)) return;
        context.startActivity(new Intent(context, Start.class)
                .putExtra(Start.AUTO, true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }
}
