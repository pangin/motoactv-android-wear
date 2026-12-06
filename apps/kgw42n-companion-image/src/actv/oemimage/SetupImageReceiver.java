package actv.oemimage;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;

/** Adds only a product-image resource to Clockwork's existing OEM setup defaults. */
public final class SetupImageReceiver extends BroadcastReceiver {
    private static final String ACTION = "com.google.android.wearable.action.GET_SETUP_DEFAULTS";

    @Override public void onReceive(Context context, Intent intent) {
        if (!ACTION.equals(intent.getAction()) || !isOrderedBroadcast()
                || !"KGW42N".equals(Build.ID) || !"MOTOACTV".equals(Build.MODEL)) {
            return;
        }
        Bundle defaults = getResultExtras(true);
        if (defaults.containsKey("product_image_resid")
                || defaults.containsKey("product_image_package")) {
            return;
        }
        defaults.putInt("product_image_resid", R.raw.motoactv);
        defaults.putString("product_image_package", context.getPackageName());
        Log.i("ActvOemImage", "Supplied MOTOACTV image to OEM setup");
    }
}
