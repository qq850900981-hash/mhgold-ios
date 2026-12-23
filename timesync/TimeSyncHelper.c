#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <sys/time.h>
#include <time.h>

int main(int argc, char **argv)
{
    if (argc < 3 || strcmp(argv[1], "set") != 0) {
        printf("usage: TimeSyncHelper set <unix_epoch>\n");
        return 2;
    }
    long long target = atoll(argv[2]);
    if (target < 1500000000LL) {
        printf("invalid target=%lld\n", target);
        return 3;
    }

    struct timeval tv;
    tv.tv_sec = (time_t)target;
    tv.tv_usec = 0;

    errno = 0;
    int r = settimeofday(&tv, NULL);
    int e = errno;
    printf("uid=%d euid=%d settimeofday=%d errno=%d (%s)\n", getuid(), geteuid(), r, e, strerror(e));
    fflush(stdout);
    if (r != 0) {
        struct timespec ts;
        ts.tv_sec = (time_t)target;
        ts.tv_nsec = 0;
        errno = 0;
        int r2 = clock_settime(CLOCK_REALTIME, &ts);
        printf("clock_settime=%d errno=%d (%s)\n", r2, errno, strerror(errno));
        fflush(stdout);
        return r2 == 0 ? 0 : 1;
    }
    return 0;
}