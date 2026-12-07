/* SPDX-License-Identifier: Apache-2.0 */
/** No PCM device is opened; the live audio stack remains untouched. */
public final class WiredAudioSmoke {
    private static native int run();
    public static void main(String[] args) {
        System.load("/data/local/tmp/kgw42n-audio-smoke/libwired_audio_smoke.so");
        int result = run();
        if (result != 0)
            throw new IllegalStateException("wired audio ABI step " + result);
        System.out.println("PASS: module load, HAL 2.0, stream contract, silent default, close");
    }
}
