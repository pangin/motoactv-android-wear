/* SPDX-License-Identifier: Apache-2.0 */
/* MOTOACTV wired media playback, Android 4.4 audio device API 2.0. */
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <hardware/audio.h>
#include <tinyalsa/asoundlib.h>

#define WIRED (AUDIO_DEVICE_OUT_WIRED_HEADSET | AUDIO_DEVICE_OUT_WIRED_HEADPHONE)
#define RATE 44100U
#define PERIOD 1024U
#define PERIODS 4U
#define FRAME_BYTES 4U
#define XSP_LIMIT 45 /* CS42L73 input attenuation scale: -18 dB. */

struct board_out {
    struct audio_stream_out api;
    pthread_mutex_t lock;
    audio_devices_t requested;
    struct pcm *pcm;
    struct mixer *mix;
    struct mixer_ctl *target, *gain;
    int old_target, old_left, old_right;
    bool saved;
};

struct board_dev {
    struct audio_hw_device api;
    pthread_mutex_t lock;
    struct board_out *out;
};

static const struct pcm_config output_cfg = {
    .channels = 2, .rate = RATE, .period_size = PERIOD,
    .period_count = PERIODS, .format = PCM_FORMAT_S16_LE,
};

static bool jack_present(void)
{
    char state = 0;
    int fd = open("/sys/class/switch/h2w/state", O_RDONLY);
    ssize_t n;
    if (fd < 0)
        return false;
    n = read(fd, &state, 1);
    close(fd);
    return n == 1 && (state == '1' || state == '2');
}

static int set_pair(struct mixer_ctl *ctl, int left, int right)
{
    int rc = mixer_ctl_set_value(ctl, 0, left);
    return rc ? rc : mixer_ctl_set_value(ctl, 1, right);
}

static void release_locked(struct board_out *o)
{
    if (o->saved)
        set_pair(o->gain, 0, 0);
    if (o->pcm)
        pcm_close(o->pcm);
    if (o->saved) {
        mixer_ctl_set_value(o->target, 0, o->old_target);
        set_pair(o->gain, o->old_left, o->old_right);
    }
    if (o->mix)
        mixer_close(o->mix);
    o->pcm = NULL;
    o->mix = NULL;
    o->saved = false;
}

static int start_locked(struct board_out *o)
{
    struct pcm_config cfg = output_cfg;
    o->mix = mixer_open(0);
    if (!o->mix)
        return -ENODEV;
    o->target = mixer_get_ctl_by_name(o->mix, "Audio Target");
    o->gain = mixer_get_ctl_by_name(o->mix, "HL-XSP Attenuation Volume");
    if (!o->target || !o->gain || mixer_ctl_get_num_values(o->gain) != 2)
        goto fail;
    o->old_target = mixer_ctl_get_value(o->target, 0);
    o->old_left = mixer_ctl_get_value(o->gain, 0);
    o->old_right = mixer_ctl_get_value(o->gain, 1);
    if (o->old_target < 0 || o->old_left < 0 || o->old_right < 0)
        goto fail;
    o->saved = true;
    if (set_pair(o->gain, 0, 0))
        goto fail;
    if (mixer_ctl_set_enum_by_string(o->target, "Headphone"))
        goto fail;
    /* Device 0 is the OMAP McBSP XSP link. FM PCM 5 is not a DMA endpoint. */
    o->pcm = pcm_open(0, 0, PCM_OUT, &cfg);
    if (!o->pcm || !pcm_is_ready(o->pcm) || !jack_present())
        goto fail;
    if (set_pair(o->gain, XSP_LIMIT, XSP_LIMIT))
        goto fail;
    return 0;
fail:
    release_locked(o);
    return -EIO;
}

static ssize_t out_write(struct audio_stream_out *stream, const void *data, size_t n)
{
    struct board_out *o = (struct board_out *)stream;
    int rc = 0;
    bool sink;
    if (!n)
        return 0;
    if (n % FRAME_BYTES || n > 65536)
        return -EINVAL;
    pthread_mutex_lock(&o->lock);
    sink = !(o->requested & WIRED) || !jack_present();
    if (sink)
        release_locked(o);
    else {
        if (!o->pcm)
            rc = start_locked(o);
        if (!rc && pcm_write(o->pcm, data, n)) {
            release_locked(o);
            rc = -EIO;
        }
    }
    pthread_mutex_unlock(&o->lock);
    /* Keep the required logical default output; this board has no speaker. */
    if (sink || rc)
        usleep((unsigned int)((n / FRAME_BYTES) * 1000000ULL / RATE));
    return rc ? rc : (ssize_t)n;
}

static int standby(struct audio_stream *s)
{
    struct board_out *o = (struct board_out *)s;
    pthread_mutex_lock(&o->lock);
    release_locked(o);
    pthread_mutex_unlock(&o->lock);
    return 0;
}

static int route(struct audio_stream *s, const char *pairs)
{
    struct board_out *o = (struct board_out *)s;
    const char *v;
    char *end;
    unsigned long dev;
    if (!pairs)
        return -EINVAL;
    while (*pairs) {
        if (!strncmp(pairs, "routing=", 8)) {
            v = pairs + 8;
            dev = strtoul(v, &end, 10);
            if (end == v || (*end && *end != ';') ||
                    (dev & ~(unsigned long)(WIRED | AUDIO_DEVICE_OUT_SPEAKER)))
                return -EINVAL;
            pthread_mutex_lock(&o->lock);
            if (o->requested != (audio_devices_t)dev) {
                release_locked(o);
                o->requested = (audio_devices_t)dev;
            }
            pthread_mutex_unlock(&o->lock);
            return 0;
        }
        pairs = strchr(pairs, ';');
        if (!pairs)
            break;
        ++pairs;
    }
    return 0;
}

static uint32_t out_rate(const struct audio_stream *s) { (void)s; return RATE; }
static size_t out_size(const struct audio_stream *s) { (void)s; return PERIOD * FRAME_BYTES; }
static audio_channel_mask_t out_channels(const struct audio_stream *s)
{ (void)s; return AUDIO_CHANNEL_OUT_STEREO; }
static audio_format_t out_format(const struct audio_stream *s)
{ (void)s; return AUDIO_FORMAT_PCM_16_BIT; }
static int set_rate(struct audio_stream *s, uint32_t v) { (void)s; return v == RATE ? 0 : -EINVAL; }
static int set_format(struct audio_stream *s, audio_format_t v)
{ (void)s; return v == AUDIO_FORMAT_PCM_16_BIT ? 0 : -EINVAL; }
static int out_dump(const struct audio_stream *s, int fd) { (void)s; (void)fd; return 0; }
static char *out_get(const struct audio_stream *s, const char *k) { (void)s; (void)k; return strdup(""); }
static int effect(const struct audio_stream *s, effect_handle_t h) { (void)s; (void)h; return 0; }
static uint32_t latency(const struct audio_stream_out *s) { (void)s; return PERIOD * PERIODS * 1000 / RATE; }
static int out_volume(struct audio_stream_out *s, float l, float r) { (void)s; (void)l; (void)r; return -ENOSYS; }
static int render(const struct audio_stream_out *s, uint32_t *p) { (void)s; (void)p; return -ENOSYS; }
static int timestamp(const struct audio_stream_out *s, int64_t *p) { (void)s; (void)p; return -ENOSYS; }

static int open_out(struct audio_hw_device *api, audio_io_handle_t handle,
                    audio_devices_t devices, audio_output_flags_t flags,
                    struct audio_config *cfg, struct audio_stream_out **stream)
{
    struct board_dev *d = (struct board_dev *)api;
    struct board_out *o;
    bool compatible;
    (void)handle;
    *stream = NULL;
    compatible = (!cfg->sample_rate || cfg->sample_rate == RATE) &&
                 (!cfg->channel_mask || cfg->channel_mask == AUDIO_CHANNEL_OUT_STEREO) &&
                 (!cfg->format || cfg->format == AUDIO_FORMAT_PCM_16_BIT);
    cfg->sample_rate = RATE;
    cfg->channel_mask = AUDIO_CHANNEL_OUT_STEREO;
    cfg->format = AUDIO_FORMAT_PCM_16_BIT;
    if (!compatible || flags & (AUDIO_OUTPUT_FLAG_DIRECT | AUDIO_OUTPUT_FLAG_COMPRESS_OFFLOAD))
        return -EINVAL;
    pthread_mutex_lock(&d->lock);
    if (d->out) {
        pthread_mutex_unlock(&d->lock);
        return -EBUSY;
    }
    o = calloc(1, sizeof(*o));
    if (!o) {
        pthread_mutex_unlock(&d->lock);
        return -ENOMEM;
    }
    pthread_mutex_init(&o->lock, NULL);
    o->requested = devices;
    o->api.common.get_sample_rate = out_rate;
    o->api.common.set_sample_rate = set_rate;
    o->api.common.get_buffer_size = out_size;
    o->api.common.get_channels = out_channels;
    o->api.common.get_format = out_format;
    o->api.common.set_format = set_format;
    o->api.common.standby = standby;
    o->api.common.dump = out_dump;
    o->api.common.set_parameters = route;
    o->api.common.get_parameters = out_get;
    o->api.common.add_audio_effect = effect;
    o->api.common.remove_audio_effect = effect;
    o->api.get_latency = latency;
    o->api.set_volume = out_volume;
    o->api.write = out_write;
    o->api.get_render_position = render;
    o->api.get_next_write_timestamp = timestamp;
    d->out = o;
    *stream = &o->api;
    pthread_mutex_unlock(&d->lock);
    return 0;
}

static void close_out(struct audio_hw_device *api, struct audio_stream_out *s)
{
    struct board_dev *d = (struct board_dev *)api;
    struct board_out *o = (struct board_out *)s;
    pthread_mutex_lock(&d->lock);
    standby(&s->common);
    d->out = NULL;
    pthread_mutex_destroy(&o->lock);
    free(o);
    pthread_mutex_unlock(&d->lock);
}

static int init_check(const struct audio_hw_device *d) { (void)d; return 0; }
static int mode(struct audio_hw_device *d, audio_mode_t v) { (void)d; (void)v; return 0; }
static int volume(struct audio_hw_device *d, float v) { (void)d; (void)v; return -ENOSYS; }
static int set_mute(struct audio_hw_device *d, bool v) { (void)d; (void)v; return -ENOSYS; }
static int get_mute(const struct audio_hw_device *d, bool *v) { (void)d; *v = false; return -ENOSYS; }
static int dev_set(struct audio_hw_device *d, const char *v) { (void)d; (void)v; return 0; }
static char *dev_get(const struct audio_hw_device *d, const char *v) { (void)d; (void)v; return strdup(""); }
static size_t in_size(const struct audio_hw_device *d, const struct audio_config *c) { (void)d; (void)c; return 0; }
static int in_open(struct audio_hw_device *d, audio_io_handle_t h, audio_devices_t v,
                   struct audio_config *c, struct audio_stream_in **s)
{ (void)d; (void)h; (void)v; (void)c; *s = NULL; return -ENOSYS; }
static void in_close(struct audio_hw_device *d, struct audio_stream_in *s) { (void)d; (void)s; }
static int dev_dump(const struct audio_hw_device *d, int fd) { (void)d; (void)fd; return 0; }

static int close_dev(struct hw_device_t *api)
{
    struct board_dev *d = (struct board_dev *)api;
    if (d->out)
        close_out(&d->api, &d->out->api);
    pthread_mutex_destroy(&d->lock);
    free(d);
    return 0;
}

static int open_dev(const struct hw_module_t *m, const char *name, struct hw_device_t **device)
{
    struct board_dev *d;
    *device = NULL;
    if (!name || strcmp(name, AUDIO_HARDWARE_INTERFACE))
        return -EINVAL;
    d = calloc(1, sizeof(*d));
    if (!d)
        return -ENOMEM;
    pthread_mutex_init(&d->lock, NULL);
    d->api.common.tag = HARDWARE_DEVICE_TAG;
    d->api.common.version = AUDIO_DEVICE_API_VERSION_2_0;
    d->api.common.module = (struct hw_module_t *)m;
    d->api.common.close = close_dev;
    d->api.init_check = init_check;
    d->api.set_voice_volume = volume;
    d->api.set_master_volume = volume;
    d->api.set_mode = mode;
    d->api.set_mic_mute = set_mute;
    d->api.get_mic_mute = get_mute;
    d->api.set_parameters = dev_set;
    d->api.get_parameters = dev_get;
    d->api.get_input_buffer_size = in_size;
    d->api.open_output_stream = open_out;
    d->api.close_output_stream = close_out;
    d->api.open_input_stream = in_open;
    d->api.close_input_stream = in_close;
    d->api.dump = dev_dump;
    *device = &d->api.common;
    return 0;
}

static struct hw_module_methods_t methods = { .open = open_dev };
struct audio_module HAL_MODULE_INFO_SYM = { .common = {
    .tag = HARDWARE_MODULE_TAG, .module_api_version = AUDIO_MODULE_API_VERSION_0_1,
    .hal_api_version = HARDWARE_HAL_API_VERSION, .id = AUDIO_HARDWARE_MODULE_ID,
    .name = "MOTOACTV wired audio", .author = "MOTOACTV Android Wear port",
    .methods = &methods,
} };
