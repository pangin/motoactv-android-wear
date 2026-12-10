package actv.start;

public class RulesTest {
    static void is(Object want, Object got) {
        if (!want.equals(got)) throw new AssertionError("expected " + want + ", got " + got);
    }
    public static void main(String[] a) {
        is(Rules.OK, Rules.mayStart(false, 0, false, 100, true, true));
        is(Rules.OK, Rules.mayStart(true, 0, false, 20, true, true));
        is(Rules.LOW, Rules.mayStart(true, 0, true, 19, true, true));
        is(Rules.LOW, Rules.mayStart(false, 0, true, 0, true, true));
        is(Rules.NO_STORAGE, Rules.mayStart(true, 0, true, 100, false, false));
        is(Rules.NO_WEAR, Rules.mayStart(false, 0, true, 100, true, false));
        // A Wear that never comes up is started by itself twice, then not again ...
        int tried = 0;
        for (int n = 0; n < Rules.TRIES; n++) {
            is(Rules.OK, Rules.mayStart(true, tried, false, 100, true, true));
            tried = Rules.triedNow(true, tried, false);
        }
        is(Rules.GIVE_UP, Rules.mayStart(true, tried, false, 100, true, true));
        // ... but still by hand, which starts the count again.
        is(Rules.OK, Rules.mayStart(false, tried, false, 100, true, true));
        is(0, Rules.triedNow(false, tried, false));
        // One that comes up is started every time.
        tried = 0;
        for (int n = 0; n < 50; n++) {
            is(Rules.OK, Rules.mayStart(true, tried, true, 100, true, true));
            tried = Rules.triedNow(true, tried, true);
        }
        System.out.println("RulesTest ok");
    }
}
