package actv.start;

/** When Wear may be started. No Android in here, so that a PC can test it. */
final class Rules {
    static final int BATTERY = 20;
    static final int TRIES = 2;

    static final String OK = "ok";
    static final String LOW = "low battery";
    static final String NO_STORAGE = "storage not ready";
    static final String NO_WEAR = "no Wear installed";
    static final String GIVE_UP = "Wear did not start";

    private Rules() { }

    /**
     * @param byItself  nobody tapped: the watch was switched on and starts Wear by itself
     * @param tried     starts by itself since Wear was last seen to come up
     * @param cameUp    Wear left its mark since the last start
     */
    static String mayStart(boolean byItself, int tried, boolean cameUp, int battery,
                           boolean storage, boolean installed) {
        if (!storage) return NO_STORAGE;
        if (!installed) return NO_WEAR;
        if (battery < BATTERY) return LOW;
        if (byItself && !cameUp && tried >= TRIES) return GIVE_UP;
        return OK;
    }

    /** The count to keep for the next time, when Wear is about to be started. */
    static int triedNow(boolean byItself, int tried, boolean cameUp) {
        if (!byItself) return 0;
        return (cameUp ? 0 : tried) + 1;
    }
}
