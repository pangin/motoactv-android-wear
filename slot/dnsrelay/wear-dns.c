/* Loopback DNS-over-TCP relay. GPL-2.0. No libc; ARMv7 EABI. */
enum {
    NR_exit = 1, NR_read = 3, NR_close = 6, NR_getppid = 64, NR_poll = 168, NR_prctl = 172,
    NR_setgroups = 206, NR_setuid = 213, NR_setgid = 214,
    NR_clock_gettime = 263, NR_socket = 281, NR_bind = 282, NR_connect = 283,
    NR_sendto = 290, NR_recvfrom = 292, NR_getsockopt = 295
};
/* Whose connections the relay's are (build.sh --uid). 4.4W.1 sends every user's TCP to the phone,
 * so nobody (9999) does. 4.4W.2 sends those of packages on the system image and of root only. */
#ifndef RELAY_UID
#define RELAY_UID 9999
#endif
enum {
    AF_INET = 2, SOCK_STREAM = 1, SOCK_DGRAM = 2, SOCK_NONBLOCK = 04000,
    POLLIN = 1, POLLOUT = 4, SOL_SOCKET = 1, SO_ERROR = 4,
    MSG_NOSIGNAL = 0x4000, EINTR = 4, EAGAIN = 11, EINPROGRESS = 115,
    MAX_DNS = 4096, DEADLINE_MS = 2400
};
struct address {
    unsigned short family;
    unsigned char port[2], ip[4], pad[8];
};
struct pollfd { int fd; short events, revents; };
struct stamp { long sec, nsec; };

static long sys6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    register long r7 __asm__("r7") = n;
    __asm__ __volatile__("svc #0" : "+r"(r0) :
        "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory", "cc");
    return r0;
}
#define SYS(n,a,b,c,d,e,f) sys6(NR_##n,(long)(a),(long)(b),(long)(c),(long)(d),(long)(e),(long)(f))

static int now_ms(void)
{
    struct stamp t;
    if (SYS(clock_gettime, 1, &t, 0, 0, 0, 0) < 0)
        return -1;
    /* Limit the epoch for old 32-bit kernels; callers also reject a wrap. */
    return (t.sec & 0xfffff) * 1000 + t.nsec / 1000000;
}

static int wait_fd(int fd, int events, int start)
{
    struct pollfd p = {fd, events, 0};
    int left;
    long n;
    do {
        int now = now_ms();
        if (now < start || start < 0 || (left = DEADLINE_MS - (now - start)) <= 0)
            return -1;
        n = SYS(poll, &p, 1, left, 0, 0, 0);
    } while (n == -EINTR);
    return n == 1 && (p.revents & events) ? 0 : -1;
}

static int transfer(int fd, unsigned char *data, int size, int sending, int start)
{
    int done = 0;
    while (done < size) {
        long n;
        if (wait_fd(fd, sending ? POLLOUT : POLLIN, start) < 0)
            return -1;
        n = sending ? SYS(sendto, fd, data + done, size - done, MSG_NOSIGNAL, 0, 0)
                    : SYS(read, fd, data + done, size - done, 0, 0, 0);
        if (n == -EINTR || n == -EAGAIN)
            continue;
        if (n <= 0)
            return -1;
        done += n;
    }
    return 0;
}

static int relay(const struct address *server, unsigned char *query, int bytes,
                 unsigned char *reply)
{
    unsigned char prefix[2];
    int length = -1, error = 0, error_len = sizeof(error), start = now_ms();
    int fd = SYS(socket, AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0, 0, 0, 0);
    long connected;
    if (fd < 0)
        return -1;
    connected = SYS(connect, fd, server, sizeof(*server), 0, 0, 0);
    if (connected == -EINPROGRESS) {
        if (wait_fd(fd, POLLOUT, start) < 0 ||
            SYS(getsockopt, fd, SOL_SOCKET, SO_ERROR, &error, &error_len, 0) < 0 || error)
            goto close;
    } else if (connected < 0) {
        goto close;
    }
    prefix[0] = bytes >> 8;
    prefix[1] = bytes;
    if (transfer(fd, prefix, 2, 1, start) < 0 ||
        transfer(fd, query, bytes, 1, start) < 0 ||
        transfer(fd, prefix, 2, 0, start) < 0)
        goto close;
    length = (prefix[0] << 8) | prefix[1];
    if (length < 12 || length > MAX_DNS || transfer(fd, reply, length, 0, start) < 0 ||
        reply[0] != query[0] || reply[1] != query[1] || !(reply[2] & 0x80))
        length = -1;
close:
    SYS(close, fd, 0, 0, 0, 0, 0);
    return length;
}

static int local_peer(const struct address *a)
{
    return a->family == AF_INET &&
        (a->ip[0] == 127 ||
         (a->ip[0] == 192 && a->ip[1] == 168 && a->ip[2] == 167 && a->ip[3] == 239));
}

static int run(void)
{
    /* Keep each Android resolver destination separate. The firewall maps only
     * its two original DNS IPs/UDP port 53 to these loopback listeners. */
    static const struct address local[2] = {
        {AF_INET, {0x3b, 0xf9}, {127, 0, 0, 1}, {0}},
        {AF_INET, {0x3b, 0xfa}, {127, 0, 0, 1}, {0}}
    };
    static const struct address upstream[2] = {
        {AF_INET, {0, 53}, {8, 8, 8, 8}, {0}},
        {AF_INET, {0, 53}, {8, 8, 4, 4}, {0}}
    };
    struct pollfd listeners[2];
    static unsigned char q[MAX_DNS + 1], r[MAX_DNS];
    int i, inet_group = 3003;
    long parent = SYS(getppid, 0, 0, 0, 0, 0, 0);
    /* The board supervisor needs root for the firewall. DNS data never does. */
    if (SYS(setgroups, 1, &inet_group, 0, 0, 0, 0) < 0 ||
        SYS(setgid, 9999, 0, 0, 0, 0, 0) < 0 ||
        SYS(setuid, RELAY_UID, 0, 0, 0, 0, 0) < 0 ||
        /* Set PR_SET_PDEATHSIG after the UID change, which clears it. */
        SYS(prctl, 1, 15, 0, 0, 0, 0) < 0 || parent <= 1 ||
        SYS(getppid, 0, 0, 0, 0, 0, 0) != parent)
        return 1;
    for (i = 0; i < 2; ++i) {
        listeners[i].fd = SYS(socket, AF_INET, SOCK_DGRAM | SOCK_NONBLOCK, 0, 0, 0, 0);
        listeners[i].events = POLLIN;
        if (listeners[i].fd < 0 || SYS(bind, listeners[i].fd, &local[i], sizeof(local[i]), 0, 0, 0) < 0)
            return 2;
    }
    for (;;) {
        long ready = SYS(poll, listeners, 2, -1, 0, 0, 0);
        if (ready < 0 && ready != -EINTR)
            return 3;
        if (ready <= 0)
            continue;
        for (i = 0; i < 2; ++i) {
            struct address peer;
            int peer_len = sizeof(peer), bytes, answer;
            if (!(listeners[i].revents & POLLIN))
                continue;
            bytes = SYS(recvfrom, listeners[i].fd, q, sizeof(q), 0, &peer, &peer_len);
            if (bytes < 12 || bytes > MAX_DNS || peer_len != sizeof(peer) ||
                !local_peer(&peer) || (q[2] & 0x80))
                continue;
            answer = relay(&upstream[i], q, bytes, r);
            if (answer >= 12)
                SYS(sendto, listeners[i].fd, r, answer, MSG_NOSIGNAL, &peer, peer_len);
        }
    }
}

__attribute__((noreturn)) void _start(void)
{
    SYS(exit, run(), 0, 0, 0, 0, 0);
    for (;;) {}
}
