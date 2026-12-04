/*
 * cpcapreg - read registers of the MOTOACTV's power management chip, the CPCAP.
 * Part of motoactv-android-wear. GPL-2.0.
 *
 *   cpcapreg <register> [...]        for example: cpcapreg CRM CCC1 INTS2
 *
 * Prints one line per register: its name and its 16 bits in hexadecimal. Names are the kernel's
 * (enum cpcap_reg in include/linux/spi/cpcap.h) without the CPCAP_REG_ prefix. Needs root:
 * /dev/cpcap belongs to root.
 *
 * It reads and nothing else: the only request it ever makes is CPCAP_IOCTL_TEST_READ_REG, which
 * the driver answers with cpcap_regacc_read(). What it is for: the charger is programmed through
 * the register CRM by a program of the stock firmware (battd), not by the kernel, so whether and
 * how a system in the recovery slot charges the battery can only be read from the chip.
 *
 * Built like slotguard, without a C library. regs.h, ioctls.h and names.h are cut out of the
 * kernel tree's header when it is built (slot/cpcapreg/build.sh), so the numbers are the
 * kernel's own.
 */

#include "regs.h"
#include "ioctls.h"

#define SYS_exit    1
#define SYS_write   4
#define SYS_open    5
#define SYS_ioctl  54

struct cpcap_regacc {
    unsigned short reg;
    unsigned short value;
    unsigned short mask;
};

/* _IOWR(0, CPCAP_IOCTL_NUM_TEST_READ_REG, struct cpcap_regacc *) */
#define READ_REG ((3UL << 30) | (sizeof(struct cpcap_regacc *) << 16) | CPCAP_IOCTL_NUM_TEST_READ_REG)

static const struct {
    const char *name;
    int reg;
} names[] = {
#include "names.h"
};

static long sc(long n, long a, long b, long c)
{
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r7 __asm__("r7") = n;
    __asm__ __volatile__("svc #0"
                         : "+r"(r0)
                         : "r"(r1), "r"(r2), "r"(r7)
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

static int same(const char *a, const char *b)
{
    while (*a && *a == *b) {
        a++;
        b++;
    }
    return *a == *b;
}

static void out(const char *s)
{
    sc(SYS_write, 1, (long)s, len(s));
}

static void quit(long status)
{
    sc(SYS_exit, status, 0, 0);
    for (;;)
        ;
}

void cpcapreg_main(long *sp)
{
    long argc = sp[0];
    char **argv = (char **)(sp + 1);
    long fd, i, k, status = 0;

    if (argc < 2) {
        out("usage: cpcapreg <register> [...]   (kernel names without CPCAP_REG_, for example CRM)\n");
        quit(2);
    }
    fd = sc(SYS_open, (long)"/dev/cpcap", 0 /* O_RDONLY */, 0);
    if (fd < 0) {
        out("cannot open /dev/cpcap (root?)\n");
        quit(1);
    }
    for (i = 1; i < argc; i++) {
        struct cpcap_regacc acc;
        static char hex[] = "0x0000\n";     /* static: no copy, and so no memcpy from a library */
        long found = -1;

        for (k = 0; k < (long)(sizeof(names) / sizeof(names[0])); k++)
            if (same(argv[i], names[k].name))
                found = names[k].reg;
        out(argv[i]);
        if (found < 0) {
            out(" unknown register\n");
            status = 1;
            continue;
        }
        acc.reg = (unsigned short)found;
        acc.value = 0;
        acc.mask = 0;
        if (sc(SYS_ioctl, fd, (long)READ_REG, (long)&acc) < 0) {
            out(" read failed\n");
            status = 1;
            continue;
        }
        for (k = 0; k < 4; k++)
            hex[2 + k] = "0123456789abcdef"[(acc.value >> (12 - 4 * k)) & 15];
        out(" ");
        out(hex);
    }
    quit(status);
}

/* The kernel starts us with sp pointing at argc, argv[], NULL, envp[]. */
void __attribute__((naked)) _start(void)
{
    __asm__ __volatile__("mov r0, sp\n\t"
                         "bl cpcapreg_main\n\t"
                         "b .\n");
}
