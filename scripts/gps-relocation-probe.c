/* Offline ARM32 probe for the digest-pinned, restored G2 library.
 * Run under the KGW42N linker. /lab contains two identical private copies. */
typedef unsigned int word;
typedef struct {
    const char *filename;
    void *base;
    const char *symbol;
    void *address;
} Dl_info;

extern void *dlopen(const char *, int);
extern char *dlerror(void);
extern void *dlsym(void *, const char *);
extern int dladdr(const void *, Dl_info *);
extern int dlclose(void *);
extern int open(const char *, int, ...);
extern int pread(int, void *, unsigned, long);
extern int close(int);
extern int printf(const char *, ...);
extern int fflush(void *);
extern void _exit(int);

static word verify(const char *path, void **handle)
{
    Dl_info info;
    int fd, index;
    void *symbol;
    *handle = dlopen(path, 2); /* RTLD_NOW */
    if (!*handle) {
        printf("dlopen failed: %s\n", dlerror());
        return 0;
    }
    symbol = dlsym(*handle, "kiFillProcessGlobalInfo");
    if (!symbol || !dladdr(symbol, &info) || !info.base)
        return 0;
    fd = open(path, 0);
    if (fd < 0)
        return 0;
    for (index = 0; index < 43; ++index) {
        word rel[2], addend;
        /* Both PT_LOADs in this particular input have p_vaddr == p_offset. */
        if (pread(fd, rel, 8, 0x4668 + index * 8) != 8 || rel[1] != 23 ||
            pread(fd, &addend, 4, rel[0]) != 4 ||
            *(word *)((char *)info.base + rel[0]) != (word)info.base + addend) {
            printf("failed at local relocation %d\n", index);
            close(fd);
            return 0;
        }
    }
    close(fd);
    return (word)info.base;
}

void _start(void)
{
    void *first, *second;
    word a = verify("/lab/libgki-a.so", &first);
    word b = verify("/lab/libgki-b.so", &second);
    int passed = a && b && a != b && a != 0x9f100000 && b != 0x9f100000;
    if (passed)
        passed = dlclose(second) == 0 && dlclose(first) == 0;
    printf("bases=%08x,%08x two loads and finalizers: %s\n", a, b, passed ? "PASS" : "FAIL");
    fflush((void *)0);
    _exit(passed ? 0 : 1);
}
