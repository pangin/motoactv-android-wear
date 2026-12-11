/*
 * slotguard - keeps an image in the recovery slot of a MOTOACTV reachable and makes it go home.
 * Part of motoactv-android-wear. GPL-2.0.
 *
 *   slotguard <seconds> [-n] [-r]
 *
 * 1. During the first 30 seconds, every 3 seconds, it selects the USB gadget mode the stock
 *    firmware uses for adb by writing "eth_adb" to /dev/usb_device_mode. The driver ignores a mode
 *    that is already active. The node is opened without O_CREAT, so a plain file is never created
 *    in its place when the device is not there yet.
 * 2. When <seconds> have passed, unless /tmp/stay exists, it flushes the file systems and restarts
 *    the watch with a plain restart, which brings it back to the stock firmware.
 * 3. While it counts it holds a wake lock named "slotguard". An Android kernel suspends as soon
 *    as no wake lock is held, and a suspended watch does not count the seconds: a system that
 *    puts the watch to sleep would otherwise stop the countdown. The lock is given back when
 *    slotguard stays.
 *
 * 4. A second process counts 30 seconds longer and then asks the kernel for an emergency restart
 *    (SysRq "b"), which flushes nothing and leads to the stock firmware as well. Flushing can
 *    block for good on a system that is out of memory, since /data is behind a loop device on a
 *    file system whose writes need memory themselves: on 2026-12-10 a 4.4W system stopped
 *    answering and did not restart when the time was up. Both processes are kept from the
 *    kernel's out-of-memory killer.
 *
 * -r is for an image in the boot partition, with the stock firmware's boot image in the recovery
 * slot: there a plain restart leads back to the image itself. The restart of point 2 is then one
 * into the recovery, and VOLUME UP, held for three seconds during the first 30, asks for it at
 * once. The emergency restart of point 4 cannot ask for the recovery. Needs a kernel command line
 * without actv_clear_fota.
 *
 * -n is a dry run for trying the binary on the stock firmware: no USB write, no wake lock, no
 * restart. It says when either process would restart the watch.
 *
 * Why a binary and not a shell script: an image in the slot must find its way back even when the
 * system partition did not mount, and the ramdisk has no shell of its own. So: no C library,
 * ARM EABI system calls only, a few kilobytes. Messages go to the kernel log (dmesg).
 */

#define SYS_exit        1
#define SYS_fork        2
#define SYS_write       4
#define SYS_open        5
#define SYS_close       6
#define SYS_access     33
#define SYS_sync       36
#define SYS_ioctl      54
#define SYS_reboot     88
#define SYS_nanosleep 162

#define O_RDONLY 0
#define O_WRONLY 1
#define F_OK     0

#define LINUX_REBOOT_MAGIC1      0xfee1dead
#define LINUX_REBOOT_MAGIC2      672274793
#define LINUX_REBOOT_CMD_RESTART 0x01234567
#define LINUX_REBOOT_CMD_RESTART2 0xa1b2c3d4

#define USB_PHASE   30     /* seconds during which the USB mode is (re)selected */
#define USB_EVERY    3
#define GRACE       30     /* seconds the plain restart gets before the emergency one */
#define TRIGGER     "/proc/sysrq-trigger"
#define KEY_BYTES   96
#define EVIOCGKEY   0x80604518UL    /* _IOC(_IOC_READ, 'E', 0x18, KEY_BYTES) */
#define KEY_VOLUMEUP 115

static long sc(long n, long a, long b, long c, long d)
{
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r7 __asm__("r7") = n;
    __asm__ __volatile__("svc #0"
                         : "+r"(r0)
                         : "r"(r1), "r"(r2), "r"(r3), "r"(r7)
                         : "memory");
    return r0;
}

static long len(const char *s)
{
    long n = 0;
    while (s[n])
        n++;
    return n;
}

/* One line to the kernel log, or to stderr when /dev/kmsg cannot be opened.
 * Numbers are printed by subtracting powers of ten: the Cortex-A8 has no divide instruction and
 * there is no library here to provide one. */
static void say(const char *what, long number)
{
    static const long powers[] = { 100000, 10000, 1000, 100, 10, 1 };
    char line[96];
    const char *prefix = "<6>slotguard: ";
    long n = 0, i;

    for (i = 0; prefix[i] && n < 60; i++)
        line[n++] = prefix[i];
    for (i = 0; what[i] && n < 80; i++)
        line[n++] = what[i];
    if (number >= 0 && number < 1000000) {
        int started = 0;
        line[n++] = ' ';
        for (i = 0; i < 6; i++) {
            char digit = '0';
            while (number >= powers[i]) {
                number -= powers[i];
                digit++;
            }
            if (digit != '0' || started || i == 5) {
                line[n++] = digit;
                started = 1;
            }
        }
    }
    line[n++] = '\n';

    {
        long fd = sc(SYS_open, (long)"/dev/kmsg", O_WRONLY, 0, 0);
        if (fd >= 0) {
            sc(SYS_write, fd, (long)line, n, 0);
            sc(SYS_close, fd, 0, 0, 0);
        } else {
            sc(SYS_write, 2, (long)line + 3, n - 3, 0);   /* without the "<6>" level */
        }
    }
}

static void nap(long seconds)
{
    long ts[2];
    ts[0] = seconds;
    ts[1] = 0;
    sc(SYS_nanosleep, (long)ts, 0, 0, 0);
}

static void select_usb_mode(void)
{
    long fd = sc(SYS_open, (long)"/dev/usb_device_mode", O_WRONLY, 0, 0);
    if (fd >= 0) {
        sc(SYS_write, fd, (long)"eth_adb", 7, 0);
        sc(SYS_close, fd, 0, 0, 0);
    }
}

/* Take or give back the wake lock. Without the interface (a kernel that is not Android's) the
 * open fails and nothing happens. */
static void wake_lock(int hold)
{
    long fd = sc(SYS_open, (long)(hold ? "/sys/power/wake_lock" : "/sys/power/wake_unlock"), O_WRONLY, 0, 0);
    if (fd >= 0) {
        sc(SYS_write, fd, (long)"slotguard", 9, 0);
        sc(SYS_close, fd, 0, 0, 0);
    }
}

static int staying(void)
{
    return sc(SYS_access, (long)"/tmp/stay", F_OK, 0, 0) == 0;
}

/* Is VOLUME UP down on any of the input devices? */
static int volume_up(void)
{
    static char path[] = "/dev/input/event0";
    unsigned char keys[KEY_BYTES];
    long i, j, fd, got;

    for (i = 0; i < 10; i++) {
        path[sizeof path - 2] = '0' + i;
        fd = sc(SYS_open, (long)path, O_RDONLY, 0, 0);
        if (fd < 0)
            continue;
        for (j = 0; j < KEY_BYTES; j++)
            ((volatile unsigned char *)keys)[j] = 0;
        got = sc(SYS_ioctl, fd, (long)EVIOCGKEY, (long)keys, 0);
        sc(SYS_close, fd, 0, 0, 0);
        if (got >= 0 && (keys[KEY_VOLUMEUP / 8] >> (KEY_VOLUMEUP % 8) & 1))
            return 1;
    }
    return 0;
}

static void quit(long status);

/* The second process. What it needs at the end it opens now, while there is memory to do it. */
static void last_resort(long total, int dry)
{
    long trigger, t;

    if (sc(SYS_fork, 0, 0, 0, 0) != 0)
        return;                     /* the first process, or no second one to be had */
    trigger = dry ? -1 : sc(SYS_open, (long)TRIGGER, O_WRONLY, 0, 0);
    for (t = 0; t < total + GRACE; t++) {
        nap(1);
        if (t >= USB_PHASE && staying())
            quit(0);
    }
    if (dry) {
        say("dry run: emergency restart would come now", -1);
        quit(0);
    }
    sc(SYS_write, trigger, (long)"b", 1, 0);
    quit(1);
}

static void spare_from_oom(void)
{
    long fd = sc(SYS_open, (long)"/proc/self/oom_adj", O_WRONLY, 0, 0);
    if (fd >= 0) {
        sc(SYS_write, fd, (long)"-17", 3, 0);
        sc(SYS_close, fd, 0, 0, 0);
    }
}

static long parse_seconds(const char *s)
{
    long v = 0;
    if (!s || !*s)
        return -1;
    for (; *s; s++) {
        if (*s < '0' || *s > '9' || v > 100000)
            return -1;
        v = v * 10 + (*s - '0');
    }
    return v;
}

static void quit(long status)
{
    sc(SYS_exit, status, 0, 0, 0);
    for (;;)
        ;
}

void slotguard_main(long *sp)
{
    long argc = sp[0];
    char **argv = (char **)(sp + 1);
    long total = argc > 1 ? parse_seconds(argv[1]) : -1;
    int dry = 0, recovery = 0, held = 0;
    long t = 0, usb = 0, i;

    for (i = 2; i < argc; i++) {
        dry |= argv[i][0] == '-' && argv[i][1] == 'n' && argv[i][2] == 0;
        recovery |= argv[i][0] == '-' && argv[i][1] == 'r' && argv[i][2] == 0;
    }

    if (total < 0) {
        say("usage: slotguard <seconds> [-n] [-r]", -1);
        quit(2);
    }
    say(dry ? "dry run, would restart after seconds:" : "restart after seconds:", total);
    if (!dry) {
        wake_lock(1);
        spare_from_oom();           /* the second process inherits it */
    }
    last_resort(total, dry);

    while (t < total) {
        if (t < USB_PHASE && !dry && t == usb) {
            select_usb_mode();
            usb += USB_EVERY;      /* counted: there is no division here */
        }
        if (recovery && t < USB_PHASE) {
            held = volume_up() ? held + 1 : 0;
            if (held == 4) {
                say("VOLUME UP is held", -1);
                break;
            }
        }
        if (t >= USB_PHASE && staying()) {
            say("/tmp/stay found, staying", -1);
            if (!dry)
                wake_lock(0);
            quit(0);
        }
        nap(1);
        t++;
    }

    if (held < 4 && staying()) {
        say("/tmp/stay found, staying", -1);
        if (!dry)
            wake_lock(0);
        quit(0);
    }
    if (dry) {
        say("dry run: would restart now", -1);
        quit(0);
    }
    say("restarting into the stock firmware", -1);
    /* Twice. /data may be an image file on the media partition, behind a loop device. A pass
     * flushes the media partition's file system before ext4, so what ext4 then writes without a
     * barrier stays in the page cache of the image file until the next pass. */
    sc(SYS_sync, 0, 0, 0, 0);
    nap(1);
    sc(SYS_sync, 0, 0, 0, 0);
    nap(1);
    if (recovery)
        sc(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, (long)"recovery");
    sc(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART, 0);
    say("restart failed", -1);
    quit(1);
}

/* The kernel starts us with sp pointing at argc, argv[], NULL, envp[]. */
void __attribute__((naked)) _start(void)
{
    __asm__ __volatile__("mov r0, sp\n\t"
                         "bl slotguard_main\n\t"
                         "b .\n");
}
