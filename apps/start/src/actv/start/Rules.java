package actv.start;

/** When Wear may be started. No Android in here, so that a PC can test it. */
final class Rules {
    static final int BATTERY = 20;

    static final String OK = "ok";
    static final String LOW = "low battery";
    static final String NO_STORAGE = "storage not ready";
    static final String NO_WEAR = "no Wear installed";

    private Rules() { }

    static String mayStart(int battery, boolean storage, boolean installed) {
        if (!storage) return NO_STORAGE;
        if (!installed) return NO_WEAR;
        if (battery < BATTERY) return LOW;
        return OK;
    }
}
