package actv.updates;

public final class FeedTest {
    private static String item(String tag, boolean draft, boolean pre, String published) {
        return "{\"tag_name\":\"" + tag + "\",\"draft\":" + draft + ",\"prerelease\":" + pre
            + ",\"published_at\":" + published + ",\"assets\":[{\"name\":\"ignored.img\"}]}";
    }

    private static void eq(int actual, int expected) {
        if (actual != expected) throw new AssertionError(actual + " != " + expected);
    }

    public static void main(String[] args) throws Exception {
        String date = "\"2026-12-07T00:00:00Z\"";
        eq(GitHubClient.latestFromJson("[]"), 0);
        eq(GitHubClient.latestFromJson("[" + item("motoactv-w2-20", false, false, date) + ","
            + item("motoactv-w1-19", true, false, date) + "," + item("motoactv-w1-18", false, true, date)
            + "," + item("motoactv-w1-17", false, false, "null") + "," + item("motoactv-w1-9", false, false, date)
            + "," + item("motoactv-w1-11", false, false, date) + "]"), 11);
        for (String bad : new String[] {"{}", "[null]", "[{}]", "[]x",
                "[{\"tag_name\":\"motoactv-w1-9\",\"draft\":false,\"draft\":true,\"prerelease\":false,\"published_at\":" + date + "}]",
                "[{\"tag_name\":\"motoactv-w1-9\",\"draft\":\"false\",\"prerelease\":false,\"published_at\":" + date + "}]"}) {
            try {
                GitHubClient.latestFromJson(bad);
                throw new AssertionError("Accepted malformed feed: " + bad);
            } catch (GitHubClient.InvalidFeed expected) {}
        }
        System.out.println("FeedTest passed");
    }
}
