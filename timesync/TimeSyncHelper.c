#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <fcntl.h>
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
static int plistFileGetInt(const char *path, const char *key, int *out);
static int plistFileSetInt(const char *path, const char *key, int v);
static int plistFileSetBool(const char *path, const char *key, int v);

#define SB_PLIST_PATH "/var/mobile/Library/Preferences/com.apple.springboard.plist"
#define AX_PLIST_PATH "/var/mobile/Library/Preferences/com.apple.Accessibility.plist"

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
    if (plistFileGetInt(SB_PLIST_PATH, "SBAutoLockTime", &v)) return (v == -1 || v == 0 || v == INT_MAX);
    if (!readMobileInt("com.apple.springboard", "SBAutoLockTime", &v)) return 0;
    return (v == -1 || v == 0 || v == INT_MAX);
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

static int plistFileGetInt(const char *path, const char *key, int *out);
static int plistFileSetInt(const char *path, const char *key, int v);
static int plistFileSetBool(const char *path, const char *key, int v);

// ---- 直接读写偏好文件：CFPreferences 会被 cfprefsd 内存缓存挡住，必须走文件层 ----
static int plistFileGetInt(const char *path, const char *key, int *out);
static int plistFileSetInt(const char *path, const char *key, int v);
static int plistFileSetBool(const char *path, const char *key, int v);

static CFMutableDictionaryRef plistLoadMutable(const char *path, int createIfMissing)
{
    CFURLRef url = CFURLCreateFromFileSystemRepresentation(NULL, (const UInt8 *)path, strlen(path), false);
    CFMutableDictionaryRef out = NULL;
    if (url) {
        CFReadStreamRef rs = CFReadStreamCreateWithFile(NULL, url);
        CFRelease(url);
        if (rs) {
            if (CFReadStreamOpen(rs)) {
                CFPropertyListRef pl = CFPropertyListCreateWithStream(NULL, rs, 0, kCFPropertyListMutableContainers, NULL, NULL);
                if (pl) {
                    if (CFGetTypeID(pl) == CFDictionaryGetTypeID()) out = (CFMutableDictionaryRef)pl;
                    else CFRelease(pl);
                }
                CFReadStreamClose(rs);
            }
            CFRelease(rs);
        }
    }
    if (!out && createIfMissing)
        out = CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    return out;
}

static int plistSaveFile(CFPropertyListRef pl, const char *path)
{
    char tmp[600];
    snprintf(tmp, sizeof(tmp), "%s.tsnew", path);
    CFURLRef url = CFURLCreateFromFileSystemRepresentation(NULL, (const UInt8 *)tmp, strlen(tmp), false);
    if (!url) return 0;
    CFWriteStreamRef ws = CFWriteStreamCreateWithFile(NULL, url);
    CFRelease(url);
    if (!ws) return 0;
    int ok = 0;
    if (CFWriteStreamOpen(ws)) {
        CFIndex wrote = CFPropertyListWrite(pl, ws, kCFPropertyListBinaryFormat_v1_0, 0, NULL);
        CFWriteStreamClose(ws);
        if (wrote > 0) {
            chown(tmp, 501, 501);
            chmod(tmp, 0644);
            if (rename(tmp, path) == 0) ok = 1;
            else unlink(tmp);
        }
    }
    CFRelease(ws);
    return ok;
}

static int plistFileSetInt(const char *path, const char *key, int v)
{
    CFMutableDictionaryRef d = plistLoadMutable(path, 1);
    if (!d) return 0;
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFNumberRef n = CFNumberCreate(NULL, kCFNumberIntType, &v);
    CFDictionarySetValue(d, k, n);
    int ok = plistSaveFile(d, path);
    CFRelease(n);
    CFRelease(k);
    CFRelease(d);
    return ok;
}

static int plistFileSetBool(const char *path, const char *key, int v)
{
    CFMutableDictionaryRef d = plistLoadMutable(path, 1);
    if (!d) return 0;
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8);
    CFDictionarySetValue(d, k, v ? kCFBooleanTrue : kCFBooleanFalse);
    int ok = plistSaveFile(d, path);
    CFRelease(k);
    CFRelease(d);
    return ok;
}

static int plistFileGetInt(const char *path, const char *key, int *out)
{
    CFMutableDictionaryRef d = plistLoadMutable(path, 0);
    if (!d) return 0;
    int ok = 0;
    CFTypeRef v = CFDictionaryGetValue(d, CFStringCreateWithCString(NULL, key, kCFStringEncodingUTF8));
    if (v) {
        if (CFGetTypeID(v) == CFNumberGetTypeID()) {
            int iv = 0;
            if (CFNumberGetValue((CFNumberRef)v, kCFNumberIntType, &iv)) { *out = iv; ok = 1; }
        } else if (v == kCFBooleanTrue) { *out = 1; ok = 1; }
        else if (v == kCFBooleanFalse) { *out = 0; ok = 1; }
    }
    CFRelease(d);
    return ok;
}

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
    int real = setAutoLockNeverReal();          // PUEU：maxInactivity = 2147483647
    // 显示与亮度里「自动锁定」拨到「永不」= SBAutoLockTime(-1)。
    // 走文件层写，CFPreferences 会被 cfprefsd 的缓存吃掉。
    plistFileSetInt(SB_PLIST_PATH, "SBAutoLockTime", -1);
    plistFileSetInt(SB_PLIST_PATH, "SBLockScreenAutoLockTime", INT_MAX);
    writeMobileInt("com.apple.springboard", "SBAutoLockTime", -1);   // 兼容（cfprefsd 在的时候）
    notifySpringBoardKey("SBAutoLockTime");
    killProcByName("profiled");
    int sbVal = 0;
    plistFileGetInt(SB_PLIST_PATH, "SBAutoLockTime", &sbVal);
    printf("autolock=never pueu=%d sbfile=%d verify=%d\n", real, sbVal, autoLockNeverReal());
    fflush(stdout);
}

// ---- 竖排方向锁定：打开 ----
static int orientationLockOnNow(void)
{
    int v = 0;
    if (plistFileGetInt(SB_PLIST_PATH, "SBOrientationLock", &v) && v) return 1;
    if (plistFileGetInt(SB_PLIST_PATH, "SBDeviceOrientationLock", &v) && v) return 1;
    if (readMobileBool("com.apple.springboard", "SBOrientationLock")) return 1;
    return 0;
}

// 竖屏/旋转锁定（控制中心那个锁）：状态在 SpringBoard。
// 不同系统版本键名不完全一致，几个候选一起写，写完由 applyUiForced 让 SpringBoard 重读。
static void setOrientationLockOn(void)
{
    const char *keys[] = { "SBOrientationLock", "SBDeviceOrientationLock", "SBOrientationLockEnabled", NULL };
    for (int i = 0; keys[i]; i++) {
        plistFileSetBool(SB_PLIST_PATH, keys[i], 1);          // 文件层（真正落盘）
        writeMobileBool("com.apple.springboard", keys[i], 1);  // 兼容
        notifySpringBoardKey(keys[i]);
    }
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


// ---- 辅助触控（小白点）：一键开 / 关 + 顶层菜单只留「主屏幕」 + 常驻守护强制保持 ----
// 设置 App 自己是通过 AccessibilityUtilities 的 AXSettings 改这些开关的，
// 只写偏好文件 assistivetouchd 未必采信，所以 AXSettings 与偏好两条路都走。
static char g_selfdir[1024];
#define AT_FORCE_FILE   "/var/mobile/Library/Preferences/com.mhgold.at.force"
#define AT_PID_FILE     "/var/mobile/Library/Preferences/com.mhgold.at.watchd.pid"

static id axSettingsInstance(void)
{
    static id inst = nil;
    static int tried = 0;
    if (tried) return inst;
    tried = 1;
    dlopen("/System/Library/PrivateFrameworks/AccessibilityUtilities.framework/AccessibilityUtilities", RTLD_LAZY);
    Class cls = (Class)objc_getClass("AXSettings");
    if (!cls) return nil;
    id (*send0)(id, SEL) = (id (*)(id, SEL))objc_msgSend;
    inst = send0((id)cls, sel_registerName("sharedInstance"));
    return inst;
}

static int objResponds(id o, const char *selName)
{
    if (!o) return 0;
    BOOL (*fn)(id, SEL, SEL) = (BOOL (*)(id, SEL, SEL))objc_msgSend;
    return fn(o, sel_registerName("respondsToSelector:"), sel_registerName(selName)) ? 1 : 0;
}

static int atPlistEnabled(void)
{
    int v = 0;
    if (plistFileGetInt(AX_PLIST_PATH, "AssistiveTouchEnabled", &v)) return v != 0 ? 1 : 0;
    if (readMobileInt("com.apple.Accessibility", "AssistiveTouchEnabled", &v)) return v != 0 ? 1 : 0;
    return 0;
}

static int atEnabledNow(void)
{
    int asMobile = enterMobileUser();
    id s = axSettingsInstance();
    int on = 0;
    if (objResponds(s, "assistiveTouchEnabled")) {
        BOOL (*fn)(id, SEL) = (BOOL (*)(id, SEL))objc_msgSend;
        if (fn(s, sel_registerName("assistiveTouchEnabled"))) on = 1;
    }
    leaveMobileUser(asMobile);
    if (!on) on = atPlistEnabled();
    return on;
}

static void notifyAccessibility(void)
{
    CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(),
                                         CFSTR("com.apple.accessibility.cache.assistivetouch"), NULL, NULL, true);
    CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(),
                                         CFSTR("com.apple.accessibility.api"), NULL, NULL, true);
}

// 「主屏幕」菜单项
static id atMakeHomeItem(void)
{
    Class cls = (Class)objc_getClass("AXAssistiveTouchLayoutItem");
    if (!cls) return nil;
    id (*send1)(id, SEL, id) = (id (*)(id, SEL, id))objc_msgSend;
    id (*send0)(id, SEL) = (id (*)(id, SEL))objc_msgSend;
    if (objResponds((id)cls, "layoutItemWithActionType:"))
        return send1((id)cls, sel_registerName("layoutItemWithActionType:"), (id)CFSTR("Home"));
    if (objResponds((id)cls, "itemWithActionType:"))
        return send1((id)cls, sel_registerName("itemWithActionType:"), (id)CFSTR("Home"));
    id item = send0((id)cls, sel_registerName("alloc"));
    item = send0(item, sel_registerName("init"));
    if (!item) return nil;
    void (*set1)(id, SEL, id) = (void (*)(id, SEL, id))objc_msgSend;
    if (objResponds(item, "setActionType:"))
        set1(item, sel_registerName("setActionType:"), (id)CFSTR("Home"));
    return item;
}

static int atMenuHomeOnly(id s)
{
    if (!objResponds(s, "setAssistiveTouchMainScreenCustomization:")) return 0;
    id item = atMakeHomeItem();
    if (!item) return 0;
    id (*send1)(id, SEL, id) = (id (*)(id, SEL, id))objc_msgSend;
    id arr = send1((id)objc_getClass("NSArray"), sel_registerName("arrayWithObject:"), item);
    if (!arr) return 0;
    void (*set1)(id, SEL, id) = (void (*)(id, SEL, id))objc_msgSend;
    set1(s, sel_registerName("setAssistiveTouchMainScreenCustomization:"), arr);
    return 1;
}

// 偏好层兜底：AXSettings 没有那套方法时，直接写菜单项为只有 Home
static void atPlistMenuHomeOnly(void)
{
    CFStringRef one = CFSTR("Home");
    CFArrayRef arr = CFArrayCreate(NULL, (const void **)&one, 1, &kCFTypeArrayCallBacks);
    if (!arr) return;
    CFStringRef dom = CFSTR("com.apple.Accessibility");
    CFStringRef user = CFSTR("mobile");
    int asMobile = enterMobileUser();
    const char *keys[] = { "AssistiveTouchTopLevelMenuItems", "AssistiveTouchMenuItems", NULL };
    for (int i = 0; keys[i]; i++) {
        CFStringRef k = CFStringCreateWithCString(NULL, keys[i], kCFStringEncodingUTF8);
        if (!k) continue;
        CFPreferencesSetValue(k, arr, dom, user, kCFPreferencesCurrentHost);
        CFPreferencesSynchronize(dom, user, kCFPreferencesCurrentHost);
        CFRelease(k);
    }
    leaveMobileUser(asMobile);
    CFRelease(arr);
}

static void atDumpMenu(id s)
{
    if (!objResponds(s, "assistiveTouchMainScreenCustomization")) {
        printf("at_menu=unavailable\n");
        fflush(stdout);
        return;
    }
    int asMobile = enterMobileUser();
    id (*get0)(id, SEL) = (id (*)(id, SEL))objc_msgSend;
    id cur = get0(s, sel_registerName("assistiveTouchMainScreenCustomization"));
    const char *d = "nil";
    if (cur) {
        id (*desc)(id, SEL) = (id (*)(id, SEL))objc_msgSend;
        id str = desc(cur, sel_registerName("description"));
        if (str) {
            const char *u = ((const char *(*)(id, SEL))objc_msgSend)(str, sel_registerName("UTF8String"));
            if (u) d = u;
        }
    }
    char buf[240];
    snprintf(buf, sizeof(buf), "at_menu=%s", d);
    for (char *p = buf; *p; p++) if (*p == '\n' || *p == '\r') *p = ' ';
    if (strlen(buf) > 200) buf[200] = 0;
    leaveMobileUser(asMobile);
    printf("%s\n", buf);
    fflush(stdout);
}

// 强制写一次目标状态；返回是否已达成
static int atApply(int on)
{
    int viaAX = 0, menuOK = -1;
    int asMobile = enterMobileUser();
    id s = axSettingsInstance();
    if (objResponds(s, "setAssistiveTouchEnabled:")) {
        void (*setB)(id, SEL, BOOL) = (void (*)(id, SEL, BOOL))objc_msgSend;
        setB(s, sel_registerName("setAssistiveTouchEnabled:"), on ? (BOOL)1 : (BOOL)0);
        viaAX = 1;
    }
    if (on) menuOK = atMenuHomeOnly(s);
    leaveMobileUser(asMobile);

    plistFileSetBool(AX_PLIST_PATH, "AssistiveTouchEnabled", on ? 1 : 0);
    writeMobileBool("com.apple.Accessibility", "AssistiveTouchEnabled", on ? 1 : 0);
    if (on && menuOK != 1) atPlistMenuHomeOnly();
    notifyAccessibility();
    killProcByName("cfprefsd");
    (void)viaAX;
    return atEnabledNow() == on;
}

// ---- 强制保持：目标状态落盘 + 常驻守护 ----
static int atForceTarget(void)
{
    FILE *f = fopen(AT_FORCE_FILE, "r");
    if (!f) return -1;
    int c = fgetc(f);
    fclose(f);
    if (c == '1') return 1;
    if (c == '0') return 0;
    return -1;
}

static void atForceSetTarget(int v)
{
    FILE *f = fopen(AT_FORCE_FILE, "w");
    if (!f) return;
    fputc(v ? '1' : '0', f);
    fclose(f);
    chown(AT_FORCE_FILE, 501, 501);
    chmod(AT_FORCE_FILE, 0644);
}

static int atDaemonPid(void)
{
    FILE *f = fopen(AT_PID_FILE, "r");
    if (!f) return 0;
    long pid = -1;
    if (fscanf(f, "%ld", &pid) != 1) pid = -1;
    fclose(f);
    if (pid <= 1) return 0;
    if (kill((pid_t)pid, 0) == 0) return (int)pid;
    return 0;
}

static void atWritePid(pid_t pid)
{
    FILE *f = fopen(AT_PID_FILE, "w");
    if (!f) return;
    fprintf(f, "%d", (int)pid);
    fclose(f);
    chown(AT_PID_FILE, 501, 501);
    chmod(AT_PID_FILE, 0644);
}

// 守护主循环：目标变了就强制掰回去。开着时顺带守住「菜单只有主屏幕」。
// 软关闭小白点：走 AXSettings 正规接口 + 通知，不写 plist 缓存、不 kill cfprefsd（不会拖卡系统）
static void atSoftOff(void)
{
    int asMobile = enterMobileUser();
    id s = axSettingsInstance();
    if (objResponds(s, "setAssistiveTouchEnabled:")) {
        void (*setB)(id, SEL, BOOL) = (void (*)(id, SEL, BOOL))objc_msgSend;
        setB(s, sel_registerName("setAssistiveTouchEnabled:"), (BOOL)0);
    }
    leaveMobileUser(asMobile);
    notifyAccessibility();
}

static void atLaunchctl(const char *a, const char *b, const char *c);
static int procExists(const char *name);
static int atLaunchctlRC(const char *a, const char *b, const char *c);
static int respring(void);

// 尝试关一次：AXSettings 关 + 通知，然后重启 assistivetouchd 让它按新配置跑（只杀这一个进程，绝不碰 cfprefsd）
static int g_at_lcrc = -9, g_at_kill = -9, g_at_p1 = -9, g_at_p2 = -9, g_at_w1 = -9, g_at_w2 = -9;

static int g_at_pf = -9;

static int atTryOff(void)
{
    /* 1) 三层都写成关：文件层 + CFPreferences(mobile) + AXSettings 接口 */
    g_at_p1 = plistFileSetBool(AX_PLIST_PATH, "AssistiveTouchEnabled", 0);
    writeMobileBool("com.apple.Accessibility", "AssistiveTouchEnabled", 0);
    atSoftOff();
    notifyAccessibility();
    /* 2) 只清一次 cfprefsd 缓存（不循环、不节流外重复），让 SpringBoard 真正重读成关 */
    int cfk = killProcByName("cfprefsd");
    usleep(1000000);
    /* 3) 杀掉正在画小白点的 assistivetouchd */
    g_at_kill = killProcByName("assistivetouchd");
    usleep(1500000);
    g_at_w1 = atEnabledNow();
    g_at_pf = atPlistEnabled();
    int dot = procExists("assistivetouchd");
    g_at_lcrc = cfk;
    if (!dot && g_at_w1 == 0 && g_at_pf == 0) return 1;
    return 0;
}

static int atDaemonRun(void)
{
    int want = atForceTarget();
    if (want < 0) { printf("at daemon: no target\n"); fflush(stdout); return 2; }
    atWritePid(getpid());
    int fail = 0, tick = 0;
    time_t nextTry = 0, lastForce = 0;
    for (;;) {
        int w = atForceTarget();
        if (w < 0) break;                 // 目标被清掉（at stop）→ 守护退出
        if (w != want) { want = w; fail = 0; nextTry = 0; }
        time_t now = time(NULL);
        /* 只看状态：没被系统重新打开就什么都不做（不碰 cfprefsd、不杀进程） */
        int need;
        int live = 0;
        if (!readMobileInt("com.apple.Accessibility", "AssistiveTouchEnabled", &live)) live = 0;
        if (want == 0) {
            need = (atPlistEnabled() != 0) || (atEnabledNow() != 0) || procExists("assistivetouchd") || live != 0;
            if (now - lastForce >= 30) need = 1;      /* 兜底：30 秒无条件压一次，不管看不看得见 */
        } else {
            need = (atPlistEnabled() == 0) || (atEnabledNow() == 0) || live == 0;
        }
        if (need && now >= nextTry) {
            lastForce = now;
            int ok = (want == 0) ? atTryOff() : atApply(1);
            if (ok) {
                fail = 0;
                nextTry = now + 8;               /* 压住后至少 8 秒内不再动手 */
            } else {
                fail++;
                if (fail >= 3) { nextTry = now + 60; fail = 0; }   /* 连续压不住歇 60 秒，防拖卡 */
                else nextTry = now + 8;
            }
        } else if (want == 1 && (tick % 20) == 0) {
            int asMobile = enterMobileUser();
            id s = axSettingsInstance();
            atMenuHomeOnly(s);
            leaveMobileUser(asMobile);
        }
        tick++;
        sleep(2);
    }
    unlink(AT_PID_FILE);
    return 0;
}

static int atDaemonize(void)
{
    int running = atDaemonPid();
    if (running > 0) { printf("at_daemon=already pid=%d\n", running); fflush(stdout); return 0; }
    pid_t p = fork();
    if (p < 0) return -1;
    if (p > 0) { printf("at_daemon=forked pid=%d\n", (int)p); fflush(stdout); return 0; }
    setsid();
    alarm(0);                             /* 守护进程不能被父进程的 alarm 杀掉 */
    int fd = open("/dev/null", O_RDWR);
    if (fd >= 0) {
        dup2(fd, STDIN_FILENO);
        dup2(fd, STDOUT_FILENO);
        dup2(fd, STDERR_FILENO);
        if (fd > 2) close(fd);
    }
    int r = atDaemonRun();
    _exit(r);
}

static const char *launchctlPath(void)
{
    static const char *c[] = { "/bin/launchctl", "/sbin/launchctl", "/usr/bin/launchctl", "/usr/sbin/launchctl",
                               "/var/jb/usr/bin/launchctl", "/var/jb/bin/launchctl", "/var/jb/sbin/launchctl", NULL };
    for (int i = 0; c[i]; i++) if (access(c[i], X_OK) == 0) return c[i];
    return NULL;
}

static void atLaunchctl(const char *a, const char *b, const char *c)
{
    pid_t p = fork();
    if (p == 0) {
        /* 别让 launchctl 继承 App 的输出管道，否则它卡住时 App 会一直等管道关闭，界面永远「正在切换」 */
        int nfd = open("/dev/null", O_RDWR);
        if (nfd >= 0) { dup2(nfd, STDOUT_FILENO); dup2(nfd, STDERR_FILENO); if (nfd > 2) close(nfd); }
        const char *lp = launchctlPath();
        if (!lp) _exit(127);
        if (c) execl(lp, "launchctl", a, b, c, (char *)NULL);
        else if (b) execl(lp, "launchctl", a, b, (char *)NULL);
        else execl(lp, "launchctl", a, (char *)NULL);
        _exit(127);
    } else if (p > 0) {
        int st = 0;
        waitpid(p, &st, 0);
    }
}

static int atLaunchctlRC(const char *a, const char *b, const char *c)
{
    pid_t p = fork();
    if (p == 0) {
        int nfd = open("/dev/null", O_RDWR);
        if (nfd >= 0) { dup2(nfd, STDIN_FILENO); dup2(nfd, STDOUT_FILENO); dup2(nfd, STDERR_FILENO); if (nfd > 2) close(nfd); }
        const char *lp = launchctlPath();
        if (!lp) _exit(127);
        if (c) execl(lp, "launchctl", a, b, c, (char *)NULL);
        else if (b) execl(lp, "launchctl", a, b, (char *)NULL);
        else execl(lp, "launchctl", a, (char *)NULL);
        _exit(127);
    } else if (p > 0) {
        int st = 0; waitpid(p, &st, 0);
        return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
    }
    return -2;
}

static int atServiceDisabledRead(void)
{
    int v = -1;
    if (plistFileGetInt("/var/db/com.apple.xpc.launchd/disabled.plist", "com.apple.assistivetouchd", &v)) return v;
    return -1;
}

#define LAUNCHD_DISABLED_PLIST "/var/db/com.apple.xpc.launchd/disabled.plist"
#define AT_SERVICE_LABEL "com.apple.assistivetouchd"

// 直接改 launchd 的禁用数据库（launchctl 不在时用这条）：launchd 开机时读它，被禁的服务永远起不来
static int g_blk_dir = -1, g_blk_err = 0;

static int atBlockService(int block)
{
    mkdir("/var/db/com.apple.xpc.launchd", 0755);          /* 目录不存在就建（含 /var/db 存在前提） */
    mkdir("/var/db", 0755);
    struct stat stt;
    g_blk_dir = (stat("/var/db/com.apple.xpc.launchd", &stt) == 0) ? 1 : 0;
    CFMutableDictionaryRef d = plistLoadMutable(LAUNCHD_DISABLED_PLIST, 1);
    if (!d) { g_blk_err = errno; return 0; }
    CFStringRef k = CFStringCreateWithCString(NULL, AT_SERVICE_LABEL, kCFStringEncodingUTF8);
    if (block) CFDictionarySetValue(d, k, kCFBooleanTrue);
    else CFDictionaryRemoveValue(d, k);
    errno = 0;
    int ok = plistSaveFile(d, LAUNCHD_DISABLED_PLIST);
    g_blk_err = ok ? 0 : errno;
    if (ok) { chown(LAUNCHD_DISABLED_PLIST, 0, 0); chmod(LAUNCHD_DISABLED_PLIST, 0644); }
    CFRelease(k);
    CFRelease(d);
    return ok;
}

static int atBlockedNow(void)
{
    CFMutableDictionaryRef d = plistLoadMutable(LAUNCHD_DISABLED_PLIST, 0);
    if (!d) return 0;
    CFTypeRef v = CFDictionaryGetValue(d, CFSTR(AT_SERVICE_LABEL));
    int on = (v == kCFBooleanTrue) ? 1 : 0;
    CFRelease(d);
    return on;
}

// 装 launchd 守护（重启手机也自动回来）；装不上就只靠 fork 的守护进程
static int atInstallDaemon(void)
{
    char helper[1200];
    snprintf(helper, sizeof(helper), "%s/TimeSyncHelper", g_selfdir);
    if (access(helper, X_OK) != 0) {
        snprintf(helper, sizeof(helper), "%s/tshelper", g_selfdir);
        if (access(helper, X_OK) != 0) helper[0] = 0;
    }
    int launchdOK = 0;
    const char *plistPath = NULL;
    if (helper[0]) {
        static const char *cands[] = {
            "/Library/LaunchDaemons/com.mhgold.timesync.atwatch.plist",
            "/var/jb/Library/LaunchDaemons/com.mhgold.timesync.atwatch.plist",
            NULL
        };
        char xml[2048];
        snprintf(xml, sizeof(xml),
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n"
            "<plist version=\"1.0\"><dict>"
            "<key>Label</key><string>com.mhgold.timesync.atwatch</string>"
            "<key>ProgramArguments</key><array><string>%s</string><string>at</string><string>daemon</string></array>"
            "<key>RunAtLoad</key><true/>"
            "<key>KeepAlive</key><true/>"
            "<key>ThrottleInterval</key><integer>3</integer>"
            "<key>ProcessType</key><string>Background</string>"
            "</dict></plist>\n", helper);
        for (int i = 0; cands[i] && !launchdOK; i++) {
            FILE *f = fopen(cands[i], "w");
            if (!f) continue;
            fputs(xml, f);
            fclose(f);
            chmod(cands[i], 0644);
            chown(cands[i], 0, 0);
            plistPath = cands[i];
            launchdOK = 1;
        }
    }
    if (launchdOK && plistPath) {
        atLaunchctl("bootstrap", "system", plistPath);
        atLaunchctl("enable", "system/com.mhgold.timesync.atwatch", NULL);
        atLaunchctl("kickstart", "-k", "system/com.mhgold.timesync.atwatch");
        atLaunchctl("load", "-w", plistPath);   // 老系统兜底
    }
    // launchd 不一定成功，自己再 fork 一个（pid 文件保证只有一份）
    if (atDaemonPid() == 0) atDaemonize();
    printf("at_daemon launchd=%d pid=%d\n", launchdOK, atDaemonPid());
    fflush(stdout);
    return 0;
}


static int procExists(const char *name)
{
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL, 0};
    size_t size = 0;
    if (sysctl(mib, 4, NULL, &size, NULL, 0) != 0) return 0;
    struct kinfo_proc *procs = (struct kinfo_proc *)malloc(size);
    if (!procs) return 0;
    if (sysctl(mib, 4, procs, &size, NULL, 0) != 0) { free(procs); return 0; }
    int count = (int)(size / sizeof(struct kinfo_proc));
    int found = 0;
    for (int i = 0; i < count; i++) {
        if (strcmp(procs[i].kp_proc.p_comm, name) == 0) { found = 1; break; }
    }
    free(procs);
    return found;
}

// 彻底停掉保持守护：删目标、bootout/remove launchd 任务、删 plist、并杀掉所有残留的 helper 守护进程（自己除外）
static void atStopWatch(void)
{
    unlink(AT_FORCE_FILE);
    atLaunchctl("bootout", "system/com.mhgold.timesync.atwatch", NULL);
    atLaunchctl("remove", "com.mhgold.timesync.atwatch", NULL);
    atLaunchctl("unload", "-w", "/Library/LaunchDaemons/com.mhgold.timesync.atwatch.plist");
    unlink("/Library/LaunchDaemons/com.mhgold.timesync.atwatch.plist");
    unlink("/var/jb/Library/LaunchDaemons/com.mhgold.timesync.atwatch.plist");
    for (int i = 0; i < 3; i++) {
        int pid = atDaemonPid();
        if (pid > 0) kill((pid_t)pid, SIGKILL);
        int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL, 0};
        size_t size = 0;
        if (sysctl(mib, 4, NULL, &size, NULL, 0) == 0) {
            struct kinfo_proc *procs = (struct kinfo_proc *)malloc(size);
            if (procs && sysctl(mib, 4, procs, &size, NULL, 0) == 0) {
                int count = (int)(size / sizeof(struct kinfo_proc));
                pid_t me = getpid();
                for (int j = 0; j < count; j++) {
                    if (strcmp(procs[j].kp_proc.p_comm, "TimeSyncHelper") == 0 && procs[j].kp_proc.p_pid != me)
                        kill(procs[j].kp_proc.p_pid, SIGKILL);
                }
            }
            if (procs) free(procs);
        }
        usleep(400000);
    }
    unlink(AT_PID_FILE);
}

static int assistiveTouchCommand(const char *mode)
{
    if (!mode) mode = "status";
    if (strcmp(mode, "daemon") != 0) alarm(8);   /* 兜底：launchctl 等卡住时 8 秒自动退出，界面不会一直「正在切换」 */
    if (strcmp(mode, "daemon") == 0) {
        atDaemonRun();
        return 0;
    }
    if (strcmp(mode, "autostart") == 0 || strcmp(mode, "holdoff") == 0) {
        /* 保持关闭：软关闭一次 + fork 一个节流守护（12 秒看一次，不 kill cfprefsd，不装 launchd） */
        atForceSetTarget(0);
        int okk = atTryOff();
        int rs = -9;
        if (okk) rs = respring();            /* 关掉后立刻注销 SpringBoard（不等它起完）：清掉它内存里残留的“开”，从磁盘重读 */
        atInstallDaemon();                   /* fork 兜底守护 */
        printf("hold=%d at=%d pf=%d dot=%d rs=%d watch=%d\n",
               okk, atEnabledNow(), atPlistEnabled(), procExists("assistivetouchd"), rs, atDaemonPid());
        fflush(stdout);
        return 0;
    }
    if (strcmp(mode, "stop") == 0) {
        int pid = atDaemonPid();
        atStopWatch();
        atBlockService(0);                    /* 解除保持：删掉 launchd 禁用标记（重启后恢复可用） */
        atLaunchctl("enable", "system/com.apple.assistivetouchd", NULL);
        printf("at_hold=none pid_was=%d\n", pid);
        fflush(stdout);
        return 0;
    }
    if (strcmp(mode, "status") == 0) {
        id s = axSettingsInstance();
        printf("at=%d force=%d watch=%d dot=%d pf=%d blk=%d\n",
               atEnabledNow(), atForceTarget(), atDaemonPid(), procExists("assistivetouchd"),
               atPlistEnabled(), atBlockedNow());
        if (s) atDumpMenu(s);
        fflush(stdout);
        return 0;
    }

    int on = (strcmp(mode, "on") == 0) ? 1 : 0;
    unlink(AT_FORCE_FILE);                // 不再强制保持
    atApply(on);
    // assistivetouchd 不会自己重读刚写的配置，必须让它重启一次，小白点才会真的出现/消失
    int k = killProcByName("assistivetouchd");
    usleep(1500000);
    atApply(on);
    usleep(800000);
    int dot = procExists("assistivetouchd");
    printf("at_req=%d verify=%d dot_running=%d restarted=%d\n", on, atEnabledNow(), dot, k);
    fflush(stdout);
    return atEnabledNow() == on ? 0 : 1;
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

#define UI_APPLIED_FILE "/var/mobile/Library/Preferences/com.mhgold.ui.applied.v4"

// 把「自动锁定永不 / 竖屏锁定开 / 音量最低静音」一次应用到位。
// 这三项只写进偏好文件，SpringBoard 内存里的旧值不会变（这就是之前"显示已设置、系统没变"的原因），
// 必须让 SpringBoard 重新读一次；所以第一次应用时重启一次桌面，之后不再重启。
static void applyUiForced(int alwaysRespring)
{
    int hadFile = (access(UI_APPLIED_FILE, F_OK) == 0);
    // cfprefsd 手里有内存缓存，会在我们写文件之后把它写回旧值；先干掉它再写。
    killProcByName("cfprefsd");
    usleep(400000);
    setAutoLockNever();
    setOrientationLockOn();
    setVolumeMinAndMute();
    usleep(200000);
    killProcByName("cfprefsd");
    usleep(400000);
    int lockOK = autoLockNeverReal() || autoLockIsNever();
    int oriOK = orientationLockOnNow();
    int sbVal = -999;
    plistFileGetInt(SB_PLIST_PATH, "SBAutoLockTime", &sbVal);
    printf("ui lock=%d orient=%d sb_autolock=%d first=%d\n", lockOK, oriOK, sbVal, hadFile ? 0 : 1);
    fflush(stdout);
    if (alwaysRespring || !hadFile) {
        FILE *f = fopen(UI_APPLIED_FILE, "w");
        if (f) {
            fputs("1", f);
            fclose(f);
            chown(UI_APPLIED_FILE, 501, 501);
            chmod(UI_APPLIED_FILE, 0644);
        }
        usleep(500000);
        int n = respring();
        printf("ui respring killed=%d\n", n);
        fflush(stdout);
    }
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
    } else if (argc >= 2 && strcmp(argv[1], "at") == 0) {
        return assistiveTouchCommand(argc >= 3 ? argv[2] : "status");
    } else if (argc >= 2 && strcmp(argv[1], "ui") == 0) {
        applyUiForced(1);
        return 0;
    } else {
        printf("usage: tshelper set <unix_epoch> | tshelper 24h | tshelper tz | tshelper autolock | tshelper ui | tshelper at on|off|status|stop | tshelper respring | tshelper install <ipa_path>\n");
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

    // 自动锁屏永不过期 / 竖屏强制锁定 / 音量最低并静音（首次会重启一次桌面让系统真正读到）
    int uiFirst = (access(UI_APPLIED_FILE, F_OK) != 0);

    int resp = -3;   // 3 = 不发任何通知、不注销
    printf("24h=1 lang=%s locale=%s notify=none\n", langOK ? "zh-Hans-CN" : "set-zh-Hans-CN", localeOK ? "zh_CN" : "set-zh_CN");
    fflush(stdout);
    applyUiForced(0);
    (void)uiFirst;
    return time_ok ? 0 : 1;
}