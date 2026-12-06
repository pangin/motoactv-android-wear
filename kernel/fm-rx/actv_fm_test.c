// SPDX-License-Identifier: GPL-2.0-only
/* One-shot, silent WL1273 ROM receiver test for the KGW42N development slot. */
#include <linux/module.h>
#include <linux/completion.h>
#include <linux/delay.h>
#include <linux/skbuff.h>
#include <linux/ti_wilink_st.h>

enum {
	STEREO = 0, RSSI = 1, FLAGS = 3, FREQUENCY = 10, BAND = 16,
	IRQ_MASK = 26, AUDIO_ENABLE = 29, RX_POWER = 32, HILO = 35,
	ASIC_VERSION = 42, ASIC_ID = 43, TUNER_MODE = 45,
	FM_POWER = 254, INTERRUPT = 255, CHANNEL = 8,
};

static unsigned int freq_khz[16];
static int freq_count;
module_param_array(freq_khz, uint, &freq_count, 0444);
MODULE_PARM_DESC(freq_khz, "Preset frequencies in kHz (empty for identity only)");
static bool cycle_rx;
module_param(cycle_rx, bool, 0444);
MODULE_PARM_DESC(cycle_rx, "On a previously identified board, try one muted RX power cycle for a zero ID");

static DECLARE_COMPLETION(registered);
static DECLARE_COMPLETION(response);
static DECLARE_COMPLETION(interrupt);
static DEFINE_SPINLOCK(reply_lock);
static int registration_error;
static bool pending, reading;
static u8 expected_op, chip_status;
static u16 reply;

static void registration_done(void *unused, char status)
{
	registration_error = (signed char)status;
	complete(&registered);
}

static long receive(void *unused, struct sk_buff *skb)
{
	const u8 *p = skb->data; /* ST has removed the channel byte. */
	unsigned long flags;

	if (skb->cb[0] != CHANNEL || skb->len < 6 ||
	    p[0] + 1 != skb->len || p[5] + 6 != skb->len)
		goto out;
	if (p[3] == INTERRUPT && !p[1]) {
		complete(&interrupt);
		goto out;
	}
	spin_lock_irqsave(&reply_lock, flags);
	if (pending && p[3] == expected_op && p[4] == reading &&
	    (p[1] || p[5] == (reading ? 2 : 0))) {
		chip_status = p[1];
		if (!chip_status && reading)
			reply = (p[6] << 8) | p[7];
		pending = false;
		complete(&response);
	}
	spin_unlock_irqrestore(&reply_lock, flags);
out:
	kfree_skb(skb);
	return 0;
}

static struct st_proto_s radio = {
	.type = ST_FM, .recv = receive, .reg_complete_cb = registration_done,
	.chnl_id = CHANNEL, .max_frame_size = 255, .hdr_len = 1,
	.offset_len_in_hdr = 0, .len_size = 1, .reserve = 1,
};

/* Only one process issues commands. A non-NULL destination requests a read. */
static int command(u8 op, u16 value, u16 *dest)
{
	u8 frame[] = { CHANNEL, dest ? 3 : 5, op, !!dest, 2, value >> 8, value };
	int len = dest ? 5 : 7;
	struct sk_buff *skb = alloc_skb(len, GFP_KERNEL);
	unsigned long flags;
	long err;

	if (!skb)
		return -ENOMEM;
	memcpy(skb_put(skb, len), frame, len);
	spin_lock_irqsave(&reply_lock, flags);
	INIT_COMPLETION(response);
	expected_op = op;
	reading = !!dest;
	pending = true;
	spin_unlock_irqrestore(&reply_lock, flags);
	err = radio.write(skb);
	if (err < 0)
		kfree_skb(skb);
	else if (!wait_for_completion_timeout(&response, msecs_to_jiffies(1200)))
		err = -ETIMEDOUT;
	else if (chip_status) {
		printk(KERN_WARNING "actv_fm_test: op=%u chip_status=%u\n", op, chip_status);
		err = -EIO;
	} else {
		if (dest)
			*dest = reply;
		err = 0;
	}
	spin_lock_irqsave(&reply_lock, flags);
	pending = false;
	spin_unlock_irqrestore(&reply_lock, flags);
	if (err)
		printk(KERN_WARNING "actv_fm_test: op=%u read=%u error=%ld\n", op, !!dest, err);
	return err;
}

static int sample(unsigned int khz)
{
	u16 index = (khz - 87500) / 50;
	u16 flags, seen = 0, tuned, rssi, stereo;
	unsigned long deadline;
	bool notified = false;
	int i, err;

	err = command(FREQUENCY, index, NULL);
	if (err)
		return err;
	err = command(FLAGS, 0, &flags);
	if (err)
		return err;
	INIT_COMPLETION(interrupt);
	err = command(IRQ_MASK, 3, NULL);
	if (err)
		return err;
	err = command(TUNER_MODE, 1, NULL);
	if (err)
		return err;
	deadline = jiffies + 5 * HZ;
	do {
		if (wait_for_completion_timeout(&interrupt, msecs_to_jiffies(200)))
			notified = true;
		err = command(FLAGS, 0, &flags);
		if (err)
			return err;
		seen |= flags;
	} while (!(seen & 3) && time_before(jiffies, deadline));
	err = command(FREQUENCY, 0, &tuned);
	if (err)
		return err;
	pr_info("actv_fm_test: requested_khz=%u tuned_khz=%u flags=%04x irq=%d\n",
		khz, 87500 + tuned * 50, seen, notified);
	for (i = 0; i < 3; i++) {
		msleep(150);
		err = command(RSSI, 0, &rssi);
		if (err)
			return err;
		err = command(STEREO, 0, &stereo);
		if (err)
			return err;
		pr_info("actv_fm_test: khz=%u sample=%d rssi=%d stereo=%u\n",
			khz, i + 1, (s16)rssi, stereo);
	}
	if (!(seen & 3))
		return -ETIMEDOUT;
	return index == tuned && (seen & 1) && !(seen & 2) ? 0 : -EIO;
}

static int identify(bool *zero_id)
{
	u16 id, version;
	int err = command(ASIC_ID, 0, &id);

	if (err)
		return err;
	err = command(ASIC_VERSION, 0, &version);
	if (err)
		return err;
	pr_info("actv_fm_test: asic=%04x version=%u\n", id, version);
	*zero_id = !id && !version;
	return id == 0x1273 && version == 2 ? 0 : -ENODEV;
}

static int start_muted_rx(void)
{
	int err = command(AUDIO_ENABLE, 0, NULL);
	if (err)
		return err;
	err = command(RX_POWER, 1, NULL); /* RX only, RDS off */
	if (err)
		return err;
	return command(AUDIO_ENABLE, 0, NULL);
}

static int measure(void)
{
	int i, err = command(BAND, 0, NULL);
	if (err)
		return err;
	err = command(HILO, 2, NULL);
	if (err)
		return err;
	for (i = 0; !err && i < freq_count; i++)
		err = sample(freq_khz[i]);
	return err;
}

static int __init run_test(void)
{
	int i, err, off, removed;
	bool zero_id = false, rx_started = false;

	for (i = 0; i < freq_count; i++)
		if (freq_khz[i] < 87500 || freq_khz[i] > 108000 || freq_khz[i] % 50)
			return -EINVAL;
	err = st_register(&radio);
	if (err == -EINPROGRESS) {
		if (!wait_for_completion_timeout(&registered, 6 * HZ))
			err = -ETIMEDOUT;
		else
			err = registration_error;
		if (err)
			goto release;
	} else if (err) {
		return err;
	}
	if (!radio.write) {
		err = -ENODEV;
		goto release;
	}
	err = command(FM_POWER, 1, NULL);
	if (!err) {
		msleep(20);
		err = identify(&zero_id);
	}
	if (cycle_rx && zero_id) {
		/* WL1273 RX POWER_SET controls just the receiver. No board reset. */
		err = command(RX_POWER, 0, NULL);
		if (!err) {
			msleep(100);
			rx_started = true;
			err = start_muted_rx();
		}
		if (!err) {
			msleep(100);
			err = identify(&zero_id);
		}
	}
	if (!err && freq_count) {
		if (!rx_started) {
			rx_started = true;
			err = start_muted_rx();
		}
		if (!err)
			err = measure();
	}
	if (rx_started) {
		off = command(RX_POWER, 0, NULL);
		pr_info("actv_fm_test: rx_power_off=%d\n", off);
		if (!err)
			err = off;
	}
	off = command(FM_POWER, 0, NULL);
	pr_info("actv_fm_test: power_off=%d\n", off);
	if (!err)
		err = off;
release:
	removed = st_unregister(&radio);
	pr_info("actv_fm_test: unregister=%d result=%d\n", removed, err);
	return err ? err : removed;
}

static void __exit finish(void) {}
module_init(run_test);
module_exit(finish);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("KGW42N silent FM receiver measurements over TI ST channel 8");
