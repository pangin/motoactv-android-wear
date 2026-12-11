package actv.start;

public class RulesTest {
    static void is(Object want, Object got) {
        if (!want.equals(got)) throw new AssertionError("expected " + want + ", got " + got);
    }
    public static void main(String[] a) {
        is(Rules.OK, Rules.mayStart(100, true, true));
        is(Rules.OK, Rules.mayStart(20, true, true));
        is(Rules.LOW, Rules.mayStart(19, true, true));
        is(Rules.LOW, Rules.mayStart(0, true, true));
        is(Rules.NO_STORAGE, Rules.mayStart(100, false, false));
        is(Rules.NO_WEAR, Rules.mayStart(100, true, false));
        System.out.println("RulesTest ok");
    }
}
