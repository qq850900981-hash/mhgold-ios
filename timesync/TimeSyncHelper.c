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
#include <glob.h>
#include <sys/wait.h>
#include <dlfcn.h>
#include <sys/stat.h>
#include <limits.h>
#include <CoreFoundation/CoreFoundation.h>
#include <objc/message.h>
#include <objc/runtime.h>

// 以 mobile(501) 身份写偏好：系统设置 App 就是 mobile 身份写的，
// 这样 cfprefsd 才会把改动实时推给正在运行的 SpringBoard 等进程（尽量不注销也立刻生效）。
// 返回 1 表示已切换，用完要调 leaveMobileUser() 切回 root。
static int enterMobileUser(void)
{
    if (geteuid() == 0 && seteuid(501) == 0) return 1;
    return 0;
}

static void leaveMobileUser(int asMobile)
{
    if (asMobile) seteuid(0);
}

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
    int asMobile = enterMobileUser();
    CFPreferencesSetValue(k, value ? kCFBooleanTrue : kCFBooleanFalse, d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    CFPreferencesSynchronize(d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    leaveMobileUser(asMobile);
    CFRelease(d);
    CFRelease(k);
}

static void writeMobileBoolAnyHost(const char *domain, const char *key, int value)
{
    CFStringRef d = CFStringCreateWithCString(NULL, domain, kCFStringEncodingUTF8);
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    int asMobile = enterMobileUser();
    CFPreferencesSetValue(k, value ? kCFBooleanTrue : kCFBooleanFalse, d, CFSTR("mobile"), kCFPreferencesAnyHost);
    CFPreferencesSynchronize(d, CFSTR("mobile"), kCFPreferencesAnyHost);
    leaveMobileUser(asMobile);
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
    int asMobile = enterMobileUser();
    CFPreferencesSetValue(k, v, d, user, host);
    CFPreferencesSynchronize(d, user, host);
    leaveMobileUser(asMobile);
    CFRelease(v);
    CFRelease(d);
    CFRelease(k);
}

// 读取 mobile 用户的整数偏好（返回 1 表示读到值）
static int readMobileInt(const char *domain, const char *key, int *out)
{
    CFStringRef d = CFStringCreateWithCString(NULL, domain, kCFStringEncodingUTF8);
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFPropertyListRef v = CFPreferencesCopyValue(k, d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    int ok = 0;
    if (v) {
        if (CFGetTypeID(v) == CFNumberGetTypeID()) {
            int val = 0;
            if (CFNumberGetValue((CFNumberRef)v, kCFNumberIntType, &val)) {
                if (out) *out = val;
                ok = 1;
            }
        }
        CFRelease(v);
    }
    CFRelease(d);
    CFRelease(k);
    return ok;
}

static void writeMobileInt(const char *domain, const char *key, int value)
{
    CFStringRef d = CFStringCreateWithCString(NULL, domain, kCFStringEncodingUTF8);
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFNumberRef n = CFNumberCreate(NULL, kCFNumberIntType, &value);
    int asMobile = enterMobileUser();
    CFPreferencesSetValue(k, n, d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    CFPreferencesSynchronize(d, CFSTR("mobile"), kCFPreferencesCurrentHost);
    leaveMobileUser(asMobile);
    CFRelease(n);
    CFRelease(d);
    CFRelease(k);
}

// ---- 自动锁屏：改成「永不」 ----
// 系统把自动锁屏时间存在 mobile 的 com.apple.springboard 偏好里，键 SBAutoLockTime（单位秒），-1 就是「永不」
static int autoLockIsNever(void)
{
    int v = 0;
    if (!readMobileInt("com.apple.springboard", "SBAutoLockTime", &v)) return 0;
    return v == -1;
}

static int killProcByName(const char *name)
{
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL, 0};
    size_t size = 0;
    if (sysctl(mib, 4, NULL, &size, NULL, 0) != 0) return 0;
    struct kinfo_proc *procs = (struct kinfo_proc *)malloc(size);
    if (!procs) return 0;
    if (sysctl(mib, 4, procs, &size, NULL, 0) != 0) { free(procs); return 0; }
    int count = (int)(size / sizeof(struct kinfo_proc));
    int killed = 0;
    for (int i = 0; i < count; i++) {
        if (strcmp(procs[i].kp_proc.p_comm, name) == 0) {
            pid_t pid = procs[i].kp_proc.p_pid;
            if (pid > 1 && kill(pid, SIGKILL) == 0) killed++;
        }
    }
    free(procs);
    return killed;
}

// 通知 SpringBoard 某个偏好键变了（不注销、不 respring）
static void notifySpringBoardKey(const char *key)
{
    void *gs = dlopen("/System/Library/PrivateFrameworks/GraphicsServices.framework/GraphicsServices", RTLD_LAZY);
    if (!gs) return;
    void (*sendChanged)(CFStringRef, CFStringRef) =
        (void (*)(CFStringRef, CFStringRef))dlsym(gs, "GSSendAppPreferencesChanged");
    if (sendChanged && key) {
        CFStringRef d = CFStringCreateWithCString(NULL, "com.apple.springboard", kCFStringEncodingUTF8);
        CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
        sendChanged(d, k);
        CFRelease(d);
        CFRelease(k);
    }
    dlclose(gs);
}

// ---- 自动锁定「永不」的真路径 ----
// iOS 实际从 UserConfigurationProfiles 的 maxInactivity 读自动锁定秒数：
// 30/60/120/180 是秒，2147483647 表示「永不」。只写 springboard 的 SBAutoLockTime 不生效。
#define PUEU_PLIST "/private/var/mobile/Library/UserConfigurationProfiles/PublicInfo/PublicEffectiveUserSettings.plist"

static CFMutableDictionaryRef pueu_load(void)
{
    CFURLRef url = CFURLCreateFromFileSystemRepresentation(
        NULL, (const UInt8 *)PUEU_PLIST, strlen(PUEU_PLIST), false);
    if (!url) return NULL;
    CFReadStreamRef rs = CFReadStreamCreateWithFile(NULL, url);
    CFRelease(url);
    if (!rs) return NULL;
    if (!CFReadStreamOpen(rs)) { CFRelease(rs); return NULL; }
    CFPropertyListRef pl = CFPropertyListCreateWithStream(
        NULL, rs, 0, kCFPropertyListMutableContainers, NULL, NULL);
    CFReadStreamClose(rs);
    CFRelease(rs);
    if (!pl) return NULL;
    if (CFGetTypeID(pl) != CFDictionaryGetTypeID()) { CFRelease(pl); return NULL; }
    return (CFMutableDictionaryRef)pl;
}

static int pueu_save(CFPropertyListRef pl)
{
    char tmp[600];
    snprintf(tmp, sizeof(tmp), "%s.tsnew", PUEU_PLIST);
    CFURLRef url = CFURLCreateFromFileSystemRepresentation(
        NULL, (const UInt8 *)tmp, strlen(tmp), false);
    if (!url) return 0;
    CFWriteStreamRef ws = CFWriteStreamCreateWithFile(NULL, url);
    CFRelease(url);
    if (!ws) return 0;
    if (!CFWriteStreamOpen(ws)) { CFRelease(ws); return 0; }
    CFIndex wrote = CFPropertyListWrite(pl, ws, kCFPropertyListBinaryFormat_v1_0, 0, NULL);
    CFWriteStreamClose(ws);
    CFRelease(ws);
    if (wrote <= 0) { unlink(tmp); return 0; }
    chown(tmp, 501, 501);
    chmod(tmp, 0644);
    if (rename(tmp, PUEU_PLIST) != 0) { unlink(tmp); return 0; }
    return 1;
}

static CFMutableDictionaryRef findMaxInactivity(CFDictionaryRef d, int depth)
{
    if (!d || depth > 3) return NULL;
    CFTypeRef v = CFDictionaryGetValue(d, CFSTR("maxInactivity"));
    if (v && CFGetTypeID(v) == CFDictionaryGetTypeID())
        return (CFMutableDictionaryRef)v;
    CFIndex n = CFDictionaryGetCount(d);
    if (n <= 0 || n > 600) return NULL;
    const void **keys = (const void **)malloc(sizeof(void *) * (size_t)n);
    const void **vals = (const void **)malloc(sizeof(void *) * (size_t)n);
    if (!keys || !vals) { free(keys); free(vals); return NULL; }
    CFDictionaryGetKeysAndValues(d, keys, vals);
    CFMutableDictionaryRef found = NULL;
    for (CFIndex i = 0; i < n && !found; i++) {
        if (CFGetTypeID(vals[i]) == CFDictionaryGetTypeID())
            found = findMaxInactivity((CFDictionaryRef)vals[i], depth + 1);
    }
    free(keys);
    free(vals);
    return found;
}

static int autoLockNeverReal(void)
{
    CFMutableDictionaryRef root = pueu_load();
    if (!root) return 0;
    CFMutableDictionaryRef mi = findMaxInactivity((CFDictionaryRef)root, 0);
    int ok = 0;
    if (mi) {
        CFTypeRef v = CFDictionaryGetValue(mi, CFSTR("value"));
        if (v && CFGetTypeID(v) == CFNumberGetTypeID()) {
            int val = 0;
            if (CFNumberGetValue((CFNumberRef)v, kCFNumberIntType, &val))
                ok = (val == INT_MAX || val <= 0) ? 1 : 0;
        }
    }
    CFRelease(root);
    return ok;
}

static int setAutoLockNeverReal(void)
{
    CFMutableDictionaryRef root = pueu_load();
    if (!root) return 0;
    CFMutableDictionaryRef mi = findMaxInactivity((CFDictionaryRef)root, 0);
    int ok = 0;
    if (mi) {
        int v = INT_MAX;
        CFNumberRef n = CFNumberCreate(NULL, kCFNumberIntType, &v);
        CFDictionarySetValue(mi, CFSTR("value"), n);
        CFRelease(n);
        ok = pueu_save(root);
    }
    CFRelease(root);
    return ok;
}

static void setAutoLockNever(void)
{
    int real = setAutoLockNeverReal();          // 真路径：maxInactivity = 2147483647
    int sbWas = autoLockIsNever();
    // 兼容旧路径，一并写上（无害）
    writeMobileInt("com.apple.springboard", "SBAutoLockTime", -1);
    writeMobileInt("com.apple.springboard", "SBLockScreenAutoLockTime", INT_MAX);
    notifySpringBoardKey("SBAutoLockTime");
    notifySpringBoardKey("SBLockScreenAutoLockTime");
    // 让读取这个 plist 的 profiled 重新加载（纯用户态，不注销）
    killProcByName("profiled");
    printf("autolock=never plist_write=%d verify=%d sb_was=%d\n", real, autoLockNeverReal(), sbWas);
    fflush(stdout);
}

// ---- 竖排方向锁定：打开 ----
static void setOrientationLockOn(void)
{
    writeMobileBool("com.apple.springboard", "SBOrientationLock", 1);
    writeMobileBool("com.apple.springboard", "SBDeviceOrientationLock", 1);
    writeMobileBoolAnyHost("com.apple.springboard", "SBOrientationLock", 1);
    notifySpringBoardKey("SBOrientationLock");
    notifySpringBoardKey("SBDeviceOrientationLock");
    printf("orientlock=1\n");
    fflush(stdout);
}

// ---- 系统音量：最低 + 静音 ----
static void setVolumeMinAndMute(void)
{
    dlopen("/System/Library/PrivateFrameworks/AVSystemController.framework/AVSystemController", RTLD_LAZY);
    Class cls = (Class)objc_getClass("AVSystemController");
    if (!cls) {
        printf("volume=skip (no AVSystemController)\n");
        fflush(stdout);
        return;
    }
    id (*send0)(id, SEL) = (id (*)(id, SEL))objc_msgSend;
    id av = send0((id)cls, sel_registerName("sharedAVSystemController"));
    int okv = 0, okm = 0;
    if (av) {
        int (*setVol)(id, SEL, float, id, id *) =
            (int (*)(id, SEL, float, id, id *))objc_msgSend;
        okv = setVol(av, sel_registerName("setVolumeTo:forCategory:error:"),
                     0.0f, (id)CFSTR("Audio/Video"), NULL);
        int (*setAttr)(id, SEL, id, id, id *) =
            (int (*)(id, SEL, id, id, id *))objc_msgSend;
        okm = setAttr(av, sel_registerName("setAttribute:forKey:error:"),
                      (id)kCFBooleanTrue, (id)CFSTR("ApplicationMuted"), NULL);
        setAttr(av, sel_registerName("setAttribute:forKey:error:"),
                (id)kCFBooleanTrue, (id)CFSTR("Mute"), NULL);
    }
    printf("volume=0 vol_ok=%d mute_ok=%d\n", okv, okm);
    fflush(stdout);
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
    int asMobile = enterMobileUser();
    CFPreferencesSetValue(k, arr, d, user, kCFPreferencesCurrentHost);
    CFPreferencesSynchronize(d, user, kCFPreferencesCurrentHost);
    CFPreferencesSetValue(k, arr, d, user, kCFPreferencesAnyHost);
    CFPreferencesSynchronize(d, user, kCFPreferencesAnyHost);
    leaveMobileUser(asMobile);
    CFRelease(arr);
}

// 注销（respring）：结束 SpringBoard 进程，launchd 会立刻拉起一个新的 SpringBoard。
// 现在只有 App 里手动点「注销」按钮才会走到这里（对时流程不会自动调）。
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

// ---- 时区：写成中国（UTC+8） ----
// 系统时间本身是对的，但时区不是中国时，状态栏和 App 显示会差好几个小时
#define TZ_NAME "Asia/Shanghai"
#define TZ_ZONE "/var/db/timezone/zoneinfo/Asia/Shanghai"
#define TZ_LINK "/var/db/timezone/localtime"

static int timezoneIsChina(void)
{
    char buf[1024];
    ssize_t n = readlink(TZ_LINK, buf, sizeof(buf) - 1);
    if (n <= 0) return 0;
    buf[n] = 0;
    if (strstr(buf, "Asia/Shanghai")) return 1;
    if (strstr(buf, "/PRC")) return 1;
    return 0;
}

// 不同 iOS / 越狱环境 zoneinfo 位置不一样，按顺序找一个能用的
static const char *tzZonePath(void)
{
    static const char *cands[] = {
        "/var/db/timezone/zoneinfo/Asia/Shanghai",
        "/private/var/db/timezone/zoneinfo/Asia/Shanghai",
        "/usr/share/zoneinfo/Asia/Shanghai",
        NULL
    };
    for (int i = 0; cands[i]; i++) {
        if (access(cands[i], F_OK) == 0) return cands[i];
    }
    return NULL;
}

// 改 localtime 符号链接（先建临时链再 rename，原子替换，不会出现没时区的空档），
// 再往偏好里写一份，最后只发系统时区通知，不 respring、不注销
static int setTimezoneChina(void)
{
    int changed = 0;
    if (!timezoneIsChina()) {
        const char *zone = tzZonePath();
        if (zone) {
            char old[1024];
            ssize_t n = readlink(TZ_LINK, old, sizeof(old) - 1);
            if (n > 0) { old[n] = 0; } else { old[0] = 0; }
            char tmp[1200];
            snprintf(tmp, sizeof(tmp), "%s.tsnew", TZ_LINK);
            unlink(tmp);
            if (symlink(zone, tmp) == 0 && rename(tmp, TZ_LINK) == 0) {
                changed = 1;
                printf("tz link -> %s (was %s)\n", zone, old[0] ? old : "none");
            } else {
                printf("tz link err=%d (%s)\n", errno, strerror(errno));
                unlink(tmp);
            }
        } else {
            printf("tz zoneinfo missing\n");
        }
    }
    writeMobileString("com.apple.preferences.datetime", "timezone", TZ_NAME, false);
    writeMobileString("com.apple.preferences.datetime", "timezone", TZ_NAME, true);
    CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(),
                                         CFSTR("com.apple.system.timezone"), NULL, NULL, true);
    printf("tz=%s ok=%d changed=%d\n", TZ_NAME, timezoneIsChina(), changed);
    fflush(stdout);
    return changed;
}

static char g_selfdir[1024];

static int find_trollstore_helper(char *out, size_t outsz)
{
    // 1) 优先用自己 bundle 里自带的 helper（tshelper / trollstorehelper）
    if (g_selfdir[0]) {
        char p[1200];
        snprintf(p, sizeof(p), "%s/tshelper", g_selfdir);
        if (access(p, X_OK) == 0) { snprintf(out, outsz, "%s", p); return 0; }
        snprintf(p, sizeof(p), "%s/trollstorehelper", g_selfdir);
        if (access(p, X_OK) == 0) { snprintf(out, outsz, "%s", p); return 0; }
    }
    const char *pats[] = {
        "/var/containers/Bundle/Application/*/*.app/trollstorehelper",
        "/private/var/containers/Bundle/Application/*/*.app/trollstorehelper",
        "/var/containers/Bundle/Application/*/*.app/Root/tshelper",
        "/private/var/containers/Bundle/Application/*/*.app/Root/tshelper",
        "/var/containers/Bundle/Application/*/*.app/tshelper",
        "/private/var/containers/Bundle/Application/*/*.app/tshelper",
        "/Applications/*.app/trollstorehelper",
        "/private/Applications/*.app/trollstorehelper",
        "/Applications/*.app/Root/tshelper",
        "/private/Applications/*.app/Root/tshelper",
        NULL
    };
    for (int i = 0; pats[i]; i++) {
        glob_t g;
        if (glob(pats[i], 0, NULL, &g) == 0) {
            for (size_t j = 0; j < g.gl_pathc; j++) {
                if (access(g.gl_pathv[j], X_OK) == 0) {
                    snprintf(out, outsz, "%s", g.gl_pathv[j]);
                    globfree(&g);
                    return 0;
                }
            }
            globfree(&g);
        }
    }
    return -1;
}

static int install_ipa_silent(const char *ipa)
{
    if (!ipa || !*ipa) return 166;
    if (access(ipa, R_OK) != 0) {
        printf("ipa not accessible: %s errno=%d (%s)\n", ipa, errno, strerror(errno));
        fflush(stdout);
        return 166;
    }
    char helper[1024];
    if (find_trollstore_helper(helper, sizeof(helper)) != 0) {
        printf("trollstorehelper not found\n");
        fflush(stdout);
        return 127;
    }
    printf("install via %s\n", helper);
    fflush(stdout);
    pid_t pid = fork();
    if (pid == 0) {
        char *args[] = { helper, "install", "force", "custom", (char *)ipa, NULL };
        execv(helper, args);
        perror("execv trollstorehelper");
        _exit(127);
    } else if (pid < 0) {
        perror("fork");
        return 1;
    }
    int st = 0;
    waitpid(pid, &st, 0);
    int ret = 1;
    if (WIFEXITED(st)) ret = WEXITSTATUS(st);
    printf("trollstorehelper install ret=%d\n", ret);
    fflush(stdout);
    return ret;
}

int main(int argc, char **argv)
{
    if (argc > 0 && argv[0]) {
        snprintf(g_selfdir, sizeof(g_selfdir), "%s", argv[0]);
        char *sl = strrchr(g_selfdir, '/');
        if (sl) *sl = 0;
    }
    int do_set = 0;
    int do_24h = 0;
    long long target = 0;

    if (argc >= 2 && strcmp(argv[1], "install") == 0 && argc >= 3) {
        return install_ipa_silent(argv[2]);
    }
    if (argc >= 2 && strcmp(argv[1], "respring") == 0) {
        int n = respring();
        printf("respring killed=%d\n", n);
        fflush(stdout);
        return n > 0 ? 0 : 1;
    }
    if (argc >= 2 && strcmp(argv[1], "set") == 0 && argc >= 3) {
        do_set = 1;
        target = atoll(argv[2]);
        if (target < 1500000000LL) {
            printf("invalid target=%lld\n", target);
            return 3;
        }
    } else if (argc >= 2 && strcmp(argv[1], "24h") == 0) {
        do_24h = 1;
    } else if (argc >= 2 && strcmp(argv[1], "tz") == 0) {
        do_24h = 1;   // 只写设置、不动时间
    } else if (argc >= 2 && strcmp(argv[1], "autolock") == 0) {
        do_24h = 1;   // 只写设置（含自动锁屏永不）、不动时间
    } else if (argc >= 2 && strcmp(argv[1], "ui") == 0) {
        setAutoLockNever();
        setOrientationLockOn();
        setVolumeMinAndMute();
        return 0;
    } else {
        printf("usage: tshelper set <unix_epoch> | tshelper 24h | tshelper tz | tshelper autolock | tshelper ui | tshelper respring | tshelper install <ipa_path>\n");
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

    // 时区先写成中国（UTC+8），否则系统时间对了、显示还是差好几个小时
    setTimezoneChina();

    // 写入 24 小时制、简体中文、地区中国（mobile 用户）
    int was24 = readMobileBool(".GlobalPreferences", "AppleICUForce24HourTime");
    int langOK = mobileLanguagesIsChinese();
    int localeOK = mobileStringEquals(".GlobalPreferences", "AppleLocale", "zh_CN");
    writeMobileBool(".GlobalPreferences", "AppleICUForce24HourTime", 1);
    writeMobileBool(".GlobalPreferences", "AppleICUForce12HourTime", 0);
    writeMobileBoolAnyHost(".GlobalPreferences", "AppleICUForce24HourTime", 1);
    writeMobileBoolAnyHost(".GlobalPreferences", "AppleICUForce12HourTime", 0);
    writeMobileBool("com.apple.springboard", "SB24HourTime", 1);
    // 只写 plist，不向系统发任何通知：发 settingschanged / language.changed 会让
    // SpringBoard 重绘界面，屏幕上会闪回锁屏页，所以全部去掉。
    if (!langOK) writeMobileLanguagesChinese();
    if (!localeOK) {
        writeMobileString(".GlobalPreferences", "AppleLocale", "zh_CN", false);
        writeMobileString(".GlobalPreferences", "AppleLocale", "zh_CN", true);
    }

    // 自动锁屏改成「永不」（真路径 maxInactivity + 兼容键）
    setAutoLockNever();
    // 竖排方向锁定：打开
    setOrientationLockOn();
    // 系统音量：最低 + 静音
    setVolumeMinAndMute();

    int resp = -3;   // 3 = 不发任何通知、不注销
    printf("24h=1 lang=%s locale=%s notify=none\n", langOK ? "zh-Hans-CN" : "set-zh-Hans-CN", localeOK ? "zh_CN" : "set-zh_CN");
    fflush(stdout);
    return time_ok ? 0 : 1;
}