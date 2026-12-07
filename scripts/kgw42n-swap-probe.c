/* Bounded ARM32 device test using the KGW42N libc. Link with -e _start.
 * Each private anonymous page gets a distinct, compressible pattern. Check
 * pagemap before readback so resident pages cannot yield a false pass. */
typedef unsigned int u32;
typedef unsigned long long u64;
extern void *mmap(void *, unsigned, int, int, int, long);
extern int open(const char *, int, ...), close(int), read(int, void *, unsigned);
extern int write(int, const void *, unsigned);
extern int pread(int, void *, unsigned, long);
extern int printf(const char *, ...), fflush(void *), usleep(unsigned);
extern unsigned alarm(unsigned);
extern int atoi(const char *);
extern void _exit(int);

enum { PAGE = 4096, STEP = 1024, STEPS = 20, WORDS = PAGE / sizeof(u32) };
static u64 entries[STEP];

static u32 pattern(unsigned page, unsigned word)
{
    return 0x36ac9201u ^ ((page + 1) * 2654435761u) ^ ((word % 16) * 65537u);
}

static int temperature(void)
{
    char buf[16] = {0};
    int fd = open("/sys/class/power_supply/battery/temp", 0);
    if (fd < 0)
        return -1;
    int count = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    return count > 0 ? atoi(buf) : -1;
}

static void finish(int code)
{
    fflush((void *)0);
    _exit(code);
}

void _start(void)
{
    alarm(50);
    int map = open("/proc/self/pagemap", 0);
    u32 *pages = mmap((void *)0, STEPS * STEP * PAGE, 3, 0x22, -1, 0);
    if (map < 0 || pages == (void *)-1)
        finish(2);
    for (unsigned step = 0; step < STEPS; ++step) {
        int temp = temperature();
        if (temp <= 0 || temp >= 390) {
            printf("temperature stop %d\n", temp);
            finish(2);
        }
        unsigned end = (step + 1) * STEP;
        for (unsigned i = step * STEP; i < end; ++i)
            for (unsigned j = 0; j < WORDS; ++j)
                pages[i * WORDS + j] = pattern(i, j);
        if (step == 3) {
            /* Mark this process's first 16 MiB cold before adding pressure. */
            int refs = open("/proc/self/clear_refs", 1);
            if (refs >= 0) {
                write(refs, "1\n", 2);
                close(refs);
            }
        }
        usleep(750000);
        unsigned swapped = 0;
        for (unsigned start = 0; start < end; start += STEP) {
            long offset = (((unsigned long)pages / PAGE) + start) * sizeof(u64);
            if (pread(map, entries, sizeof(entries), offset) != sizeof(entries))
                finish(2);
            for (unsigned n = 0; n < STEP; ++n) {
                if (!(entries[n] & (1ULL << 62)))
                    continue;
                unsigned i = start + n;
                for (unsigned j = 0; j < WORDS; ++j) {
                    if (pages[i * WORDS + j] != pattern(i, j)) {
                        printf("round-trip mismatch at page %u word %u\n", i, j);
                        finish(1);
                    }
                }
                ++swapped;
            }
        }
        printf("allocated_MiB=%u verified_swapped_pages=%u temp_deciC=%d\n",
               (step + 1) * 4, swapped, temp);
        fflush((void *)0);
        if (swapped)
            finish(0);
    }
    finish(3);
}
