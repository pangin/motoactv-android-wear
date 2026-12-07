/* MOTOACTV KGW42N experiment: initialize only the volatile zram0 device. */
#include <asm/stat.h>
typedef unsigned int u32;
static unsigned char page[4096] __attribute__((aligned(4096)));
static const char size_normal[] = "33554432";
/* 1048576 KiB - 248824 KiB measured MemTotal + 8 KiB swap overhead. */
static const char size_moto360_2x[] = "818954240";
static const char node[] = "/dev/block/zram0";
static const char disksize[] = "/sys/block/zram0/disksize";
static const char flag[] = "actv_zram=";
static const char magic[] = "SWAPSPACE2";

static inline int sys(int nr, unsigned a, unsigned b, unsigned c)
{
    register unsigned r0 asm("r0") = a;
    register unsigned r1 asm("r1") = b;
    register unsigned r2 asm("r2") = c;
    register int r7 asm("r7") = nr;
    asm volatile ("svc 0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory", "cc");
    return (int)r0;
}
static int open_path(const char *path, int flags) { return sys(5, (unsigned)path, flags, 0); }
static void close_fd(int fd) { sys(6, fd, 0, 0); }

static int opt_in(void)
{
    int i, j, n, profile = 0, fd = open_path("/proc/cmdline", 0);
    char buf[1024];
    if (fd < 0) return 0;
    n = sys(3, fd, (unsigned)buf, sizeof(buf));
    close_fd(fd);
    for (i = 0; i + (int)sizeof(flag) < n; i++) {
        if (i && buf[i - 1] != ' ') continue;
        for (j = 0; j < (int)sizeof(flag) - 1 && buf[i + j] == flag[j]; j++);
        if (j != (int)sizeof(flag) - 1) continue;
        if (profile || (buf[i+j] != '1' && buf[i+j] != '2') ||
            (buf[i+j+1] != ' ' && buf[i+j+1] != '\n')) return 0;
        profile = buf[i+j] - '0';
    }
    return profile;
}

/* ARM EABI: O_NOFOLLOW is 0100000 and fstat64 is syscall 197. */
static int expected_zram_device(unsigned *dev)
{
    char b[32];
    unsigned major = 0;
    int n, i = 0;
    int fd = open_path("/sys/block/zram0/dev", 0);
    if (fd < 0) return 0;
    n = sys(3, fd, (unsigned)b, sizeof(b));
    close_fd(fd);
    while (i < n && b[i] >= '0' && b[i] <= '9') {
        major = major * 10 + (unsigned)(b[i++] - '0');
        if (major > 4095) return 0;
    }
    if (!major || n != i + 3 || b[i] != ':' || b[i+1] != '0' || b[i+2] != '\n')
        return 0;
    *dev = major << 8;  /* Linux new_encode_dev with minor 0. */
    return 1;
}

static int trusted_zram_fd(int fd, unsigned expected)
{
    struct stat64 st;
    return sys(197, fd, (unsigned)&st, 0) == 0 &&
           (st.st_mode & 0170077) == 0060000 && st.st_uid == 0 &&
           st.st_rdev == expected;
}

static int activate(void)
{
    int fd, n, i, profile = opt_in();
    unsigned expected_dev, size_len;
    u32 last_page;
    const char *size;
    char old[8];
    if (!profile) return 0;
    if (profile == 2) {
        size = size_moto360_2x;
        size_len = sizeof(size_moto360_2x) - 1;
        last_page = 799760 / 4 - 1;
    } else {
        size = size_normal;
        size_len = sizeof(size_normal) - 1;
        last_page = 8191;
    }
    if (!expected_zram_device(&expected_dev)) return 1;
    /* Open and require an unused zram configuration, never a disk. */
    fd = open_path(disksize, 0);
    if (fd < 0) return 1;
    n = sys(3, fd, (unsigned)old, sizeof(old));
    close_fd(fd);
    if (n != 2 || old[0] != '0' || old[1] != '\n') return 2;
    fd = open_path(disksize, 1);
    if (fd < 0) return 3;
    n = sys(4, fd, (unsigned)size, size_len);
    close_fd(fd);
    if (n != (int)size_len) return 4;
    fd = open_path(node, 1 | 0100000);
    if (fd < 0) return 5;
    if (!trusted_zram_fd(fd, expected_dev)) { close_fd(fd); return 8; }
    ((u32 *)page)[256] = 1;
    ((u32 *)page)[257] = last_page;
    for (i=0; i<10; i++) page[sizeof(page)-10+i] = magic[i];
    n = sys(4, fd, (unsigned)page, sizeof(page));
    close_fd(fd);
    if (n != (int)sizeof(page)) return 6;
    return sys(87, (unsigned)node, 0, 0) == 0 ? 0 : 7;
}
void __attribute__((noreturn)) _start(void)
{
    sys(1, activate(), 0, 0);
    for (;;) {}
}
