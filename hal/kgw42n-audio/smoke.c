/* SPDX-License-Identifier: Apache-2.0 */
#include <dlfcn.h>
#include <errno.h>
#include <hardware/audio.h>
#include <string.h>

/* JNI symbol receives two opaque handles and returns jint, a C int. */
int Java_WiredAudioSmoke_run(void *env, void *clazz)
{
    void *so;
    struct audio_module *module;
    struct hw_device_t *raw = NULL;
    struct audio_hw_device *dev;
    struct audio_stream_out *out = NULL, *other = NULL;
    struct audio_config cfg = { .sample_rate = 48000 };
    char silence[128] = { 0 };
    int result = 0;
    (void)env;
    (void)clazz;
    so = dlopen("/data/local/tmp/kgw42n-audio-smoke/audio.primary.mapphone_umts.so", RTLD_NOW);
    if (!so)
        return 1;
    module = dlsym(so, HAL_MODULE_INFO_SYM_AS_STR);
    if (!module || module->common.tag != HARDWARE_MODULE_TAG ||
        strcmp(module->common.id, AUDIO_HARDWARE_MODULE_ID)) {
        result = 2;
        goto unload;
    }
    if (module->common.methods->open(&module->common, AUDIO_HARDWARE_INTERFACE, &raw) ||
        !raw || raw->version != AUDIO_DEVICE_API_VERSION_2_0) {
        result = 3;
        goto close;
    }
    dev = (struct audio_hw_device *)raw;
    if (dev->open_output_stream(dev, 0, AUDIO_DEVICE_OUT_SPEAKER,
          AUDIO_OUTPUT_FLAG_PRIMARY, &cfg, &out) != -EINVAL || out ||
        cfg.sample_rate != 44100 || cfg.channel_mask != AUDIO_CHANNEL_OUT_STEREO) {
        result = 4;
        goto close;
    }
    if (dev->open_output_stream(dev, 0, AUDIO_DEVICE_OUT_SPEAKER,
          AUDIO_OUTPUT_FLAG_PRIMARY, &cfg, &out) || !out) {
        result = 5;
        goto close;
    }
    if (dev->open_output_stream(dev, 0, AUDIO_DEVICE_OUT_SPEAKER,
          AUDIO_OUTPUT_FLAG_PRIMARY, &cfg, &other) != -EBUSY || other ||
        out->common.get_sample_rate(&out->common) != 44100 ||
        out->common.set_parameters(&out->common, "routing=16") != -EINVAL ||
        out->common.set_parameters(&out->common, "foo=1;routing=8") ||
        out->common.set_parameters(&out->common, "routing=2") ||
        out->write(out, silence, sizeof(silence)) != sizeof(silence) ||
        out->common.standby(&out->common))
        result = 6;
    dev->close_output_stream(dev, out);
close:
    if (raw)
        raw->close(raw);
unload:
    dlclose(so);
    return result;
}
