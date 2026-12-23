#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <signal.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/sysctl.h>
#include <time.h>
#include <CoreFoundation/CoreFoundation.h>

// 读取 mobile 用户的布尔偏好
static int readMobileBool(const char *domain, const char *key)
{
    CFStringRef d = CFStringCreateWithCString(NULL, domain, kCFStringEncodingUTF8);
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFPropertyListRef v = CFPreferencesCopyValue(k, d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    int result = 0;
    if (v) {
        if (CFGetTypeID(v) == CFBooleanGetTypeID()) {
            result = CFBooleanGetValue((CFBooleanRef)v) ? 1 : 0;
        }
        CFRelease(v);
    }
    CFRelease(d);
    CFRelease(k);
    return result;
}

static void writeMobileBool(const char *domain, const char *key, int value)
{
    CFStringRef d = CFStringCreateWithCString(NULL, domain, kCFStringEncodingUTF8);
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFPreferencesSetValue(k, value ? kCFBooleanTrue : kCFBooleanFalse, d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    CFPreferencesSynchronize(d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    CFRelease(d);
    CFRelease(k);
}

static void writeMobileBoolAnyHost(const char *domain, const char *key, int value)
{
    CFStringRef d = CFStringCreateWithCString(NULL, domain, kCFStringEncodingUTF8);
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFPreferencesSetValue(k, value ? kCFBooleanTrue : kCFBooleanFalse, d, CFSTR("mobile"), kCFPreferencesAnyHost);
    CFPreferencesSynchronize(d, CFSTR("mobile"), kCFPreferencesAnyHost);
    CFRelease(d);
    CFRelease(k);
}

// 读取 mobile 用户的字符串偏好
static int mobileStringEquals(const char *domain, const char *key, const char *expected)
{
    CFStringRef d = CFStringCreateWithCString(NULL, domain, kCFStringEncodingUTF8);
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFPropertyListRef v = CFPreferencesCopyValue(k, d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    int eq = 0;
    if (v && CFGetTypeID(v) == CFStringGetTypeID()) {
        CFStringRef s = (CFStringRef)v;
        CFStringRef e = CFStringCreateWithCString(NULL, expected, kCFStringEncodingUTF8);
        eq = CFEqual(s, e) ? 1 : 0;
        CFRelease(e);
    }
    if (v) CFRelease(v);
    CFRelease(d);
    CFRelease(k);
    return eq;
}

static void writeMobileString(const char *domain, const char *key, const char *value, Boolean anyHost)
{
    CFStringRef d = CFStringCreateWithCString(NULL, domain, kCFStringEncodingUTF8);
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFStringRef v = CFStringCreateWithCString(NULL, value, kCFStringEncodingUTF8);
    CFStringRef user = CFSTR("mobile");
    CFStringRef host = anyHost ? kCFPreferencesAnyHost : kCFPreferencesCurrentHost;
    CFPreferencesSetValue(k, v, d, user, host);
    CFPreferencesSynchronize(d, user, host);
    CFRelease(v);
    CFRelease(d);
    CFRelease(k);
}

static int mobileLanguagesIsChinese(void)
{
    CFStringRef d = CFSTR(".GlobalPreferences");
    CFStringRef k = CFSTR("AppleLanguages");
    CFPropertyListRef v = CFPreferencesCopyValue(k, d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    int ok = 0;
    if (v && CFGetTypeID(v) == CFArrayGetTypeID()) {
        CFArrayRef arr = (CFArrayRef)v;
        if (CFArrayGetCount(arr) > 0) {
            CFPropertyListRef first = CFArrayGetValueAtIndex(arr, 0);
            if (first && CFGetTypeID(first) == CFStringGetTypeID()) {
                CFStringRef s = (CFStringRef)first;
                if (CFStringHasPrefix(s, CFSTR("zh-Hans"))) ok = 1;
            }
        }
    }
    if (v) CFRelease(v);
    return ok;
}

static void writeMobileLanguagesChinese(void)
{
    CFStringRef d = CFSTR(".GlobalPreferences");
    CFStringRef k = CFSTR("AppleLanguages");
    CFStringRef langs[2];
    langs[0] = CFSTR("zh-Hans-CN");
    langs[1] = CFSTR("zh-Hans");
    CFArrayRef arr = CFArrayCreate(NULL, (const void **)langs, 2, &kCFTypeArrayCallBacks);
    CFStringRef user = CFSTR("mobile");
    CFPreferencesSetValue(k, arr, d, user, kCFPreferencesCurrentHost);
    CFPreferencesSynchronize(d, user, kCFPreferencesCurrentHost);
    CFPreferencesSetValue(k, arr, d, user, kCFPreferencesAnyHost);
    CFPreferencesSynchronize(d, user, kCFPreferencesAnyHost);
    CFRelease(arr);
}

// 找到 SpringBoard 进程并结束，触发重新加载（桌面状态栏刷新 24 小时制）
static int respring(void)
{
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL, 0};
    size_t size = 0;
    if (sysctl(mib, 4, NULL, &size, NULL, 0) != 0) {
        return -1;
    }
    struct kinfo_proc *procs = (struct kinfo_proc *)malloc(size);
    if (!procs) return -1;
    if (sysctl(mib, 4, procs, &size, NULL, 0) != 0) {
        free(procs);
        return -1;
    }
    int count = (int)(size / sizeof(struct kinfo_proc));
    int killed = 0;
    for (int i = 0; i < count; i++) {
        if (strcmp(procs[i].kp_proc.p_comm, "SpringBoard") == 0) {
            pid_t pid = procs[i].kp_proc.p_pid;
            if (pid > 1) {
                if (kill(pid, SIGTERM) == 0) killed++;
            }
        }
    }
    free(procs);
    return killed;
}

int main(int argc, char **argv)
{
    int do_set = 0;
    int do_24h = 0;
    long long target = 0;

    if (argc >= 2 && strcmp(argv[1], "set") == 0 && argc >= 3) {
        do_set = 1;
        target = atoll(argv[2]);
        if (target < 1500000000LL) {
            printf("invalid target=%lld\n", target);
            return 3;
        }
    } else if (argc >= 2 && strcmp(argv[1], "24h") == 0) {
        do_24h = 1;
    } else {
        printf("usage: tshelper set <unix_epoch> | tshelper 24h\n");
        return 2;
    }

    int time_ok = 1;
    if (do_set) {
        struct timeval tv;
        tv.tv_sec = (time_t)target;
        tv.tv_usec = 0;
        errno = 0;
        int r = settimeofday(&tv, NULL);
        int e = errno;
        time_ok = (r == 0);
        printf("uid=%d euid=%d settimeofday=%d errno=%d (%s)\n", getuid(), geteuid(), r, e, strerror(e));
        fflush(stdout);
    }

    // 写入 24 小时制、简体中文、地区中国（mobile 用户）
    int was24 = readMobileBool(".GlobalPreferences", "AppleICUForce24HourTime");
    int langOK = mobileLanguagesIsChinese();
    int localeOK = mobileStringEquals(".GlobalPreferences", "AppleLocale", "zh_CN");
    writeMobileBool(".GlobalPreferences", "AppleICUForce24HourTime", 1);
    writeMobileBool(".GlobalPreferences", "AppleICUForce12HourTime", 0);
    writeMobileBoolAnyHost(".GlobalPreferences", "AppleICUForce24HourTime", 1);
    writeMobileBoolAnyHost(".GlobalPreferences", "AppleICUForce12HourTime", 0);
    writeMobileBool("com.apple.springboard", "SB24HourTime", 1);
    if (!langOK) writeMobileLanguagesChinese();
    if (!localeOK) {
        writeMobileString(".GlobalPreferences", "AppleLocale", "zh_CN", false);
        writeMobileString(".GlobalPreferences", "AppleLocale", "zh_CN", true);
    }
    if (!langOK || !localeOK) {
        CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(), CFSTR("com.apple.language.changed"), NULL, NULL, true);
        CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(), CFSTR("com.apple.locale.changed"), NULL, NULL, true);
    }

    int resp = 0;
    if (!was24 || !langOK || !localeOK || do_24h) {
        resp = respring();
    }
    printf("24h=1 lang=%s locale=%s respring=%d\n", langOK ? "zh-Hans-CN" : "set-zh-Hans-CN", localeOK ? "zh_CN" : "set-zh_CN", resp);
    fflush(stdout);
    return time_ok ? 0 : 1;
}