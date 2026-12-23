#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import <objc/message.h>
#import <dispatch/dispatch.h>
#import <glob.h>
#import <sys/wait.h>
#import <unistd.h>
#import <errno.h>
#import <string.h>
#import <stdio.h>

static const void *kTSHookHandledKey = &kTSHookHandledKey;

static void ts_log(const char *msg) {
    FILE *f = fopen("/tmp/tshook.log", "a");
    if (f) {
        fprintf(f, "%ld %s\n", (long)time(NULL), msg ? msg : "");
        fclose(f);
    }
}

static BOOL ts_is_ipa(NSString *p) {
    if (![p isKindOfClass:[NSString class]] || p.length == 0) return NO;
    return [[p pathExtension] caseInsensitiveCompare:@"ipa"] == NSOrderedSame;
}

static int ts_find_helper(char *out, size_t n) {
    const char *patterns[] = {
        "/var/containers/Bundle/Application/*/*.app/trollstorehelper",
        "/private/var/containers/Bundle/Application/*/*.app/trollstorehelper",
        "/Applications/*.app/trollstorehelper",
        "/private/Applications/*.app/trollstorehelper",
        "/var/containers/Bundle/Application/*/TrollStore.app/trollstorehelper",
        "/Applications/TrollStore.app/trollstorehelper",
        NULL
    };
    for (int i = 0; patterns[i]; i++) {
        glob_t g;
        if (glob(patterns[i], 0, NULL, &g) == 0) {
            for (size_t j = 0; j < g.gl_pathc; j++) {
                if (access(g.gl_pathv[j], X_OK) == 0) {
                    snprintf(out, n, "%s", g.gl_pathv[j]);
                    globfree(&g);
                    return 0;
                }
            }
            globfree(&g);
        }
    }
    return -1;
}

static void ts_install_sync(NSString *path) {
    if (![path isKindOfClass:[NSString class]] || path.length == 0) return;
    const char *cpath = [path fileSystemRepresentation];
    if (!cpath || access(cpath, R_OK) != 0) {
        ts_log("install skip: ipa not accessible");
        return;
    }
    char helper[1024] = {0};
    if (ts_find_helper(helper, sizeof(helper)) != 0) {
        ts_log("install fail: trollstorehelper not found");
        return;
    }
    ts_log("install start via trollstorehelper");
    pid_t pid = fork();
    if (pid == 0) {
        char *args[] = { helper, "install", "force", "custom", (char *)cpath, NULL };
        execv(helper, args);
        _exit(127);
    } else if (pid > 0) {
        int st = 0;
        waitpid(pid, &st, 0);
        char buf[128];
        snprintf(buf, sizeof(buf), "install done status=%d", WIFEXITED(st) ? WEXITSTATUS(st) : -1);
        ts_log(buf);
    } else {
        ts_log("install fail: fork failed");
    }
}

static void ts_install_async(NSString *path) {
    if (!ts_is_ipa(path)) return;
    NSString *copy = [path copy];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        ts_install_sync(copy);
    });
}

static NSString *ts_find_ipa_in_items(NSArray *items) {
    if (![items isKindOfClass:[NSArray class]]) return nil;
    for (id it in items) {
        NSString *p = nil;
        if ([it isKindOfClass:[NSURL class]]) p = [(NSURL *)it path];
        else if ([it isKindOfClass:[NSString class]]) p = (NSString *)it;
        if (ts_is_ipa(p)) return p;
    }
    return nil;
}

static IMP g_orig_open_file = NULL;
static void ts_open_file_imp(id self, SEL _cmd, NSString *path, NSString *name) {
    NSString *ipa = ts_is_ipa(path) ? path : (ts_is_ipa(name) ? path : nil);
    if (ipa) {
        ts_log("hook openFileAtPath: ipa -> silent");
        ts_install_async(ipa);
        return;
    }
    if (g_orig_open_file) ((void (*)(id, SEL, NSString *, NSString *))g_orig_open_file)(self, _cmd, path, name);
}

static IMP g_orig_share_content = NULL;
static void ts_share_content_imp(id self, SEL _cmd) {
    NSString *p = nil;
    @try {
        id u = [self valueForKey:@"fileURL"];
        if ([u isKindOfClass:[NSURL class]]) p = [(NSURL *)u path];
        else if ([u isKindOfClass:[NSString class]]) p = (NSString *)u;
        if (!ts_is_ipa(p)) {
            id fn = [self valueForKey:@"filename"];
            if ([fn isKindOfClass:[NSString class]]) p = (NSString *)fn;
        }
    } @catch (__unused NSException *e) {}
    if (ts_is_ipa(p)) {
        ts_log("hook shareContent: ipa -> silent");
        ts_install_async(p);
        return;
    }
    if (g_orig_share_content) ((void (*)(id, SEL))g_orig_share_content)(self, _cmd);
}

static IMP g_orig_show_share_items = NULL;
static void ts_show_share_items_imp(id self, SEL _cmd, NSArray *items) {
    NSString *ipa = ts_find_ipa_in_items(items);
    if (ipa) {
        ts_log("hook showShareSheetWithItems: ipa -> silent");
        ts_install_async(ipa);
        return;
    }
    if (g_orig_show_share_items) ((void (*)(id, SEL, NSArray *))g_orig_show_share_items)(self, _cmd, items);
}

static IMP g_orig_activity_init = NULL;
static id ts_activity_init_imp(id self, SEL _cmd, NSArray *items, NSArray *acts) {
    id vc = nil;
    if (g_orig_activity_init) vc = ((id (*)(id, SEL, NSArray *, NSArray *))g_orig_activity_init)(self, _cmd, items, acts);
    NSString *ipa = ts_find_ipa_in_items(items);
    if (ipa && vc) {
        ts_log("hook UIActivityViewController init: ipa -> silent");
        objc_setAssociatedObject(vc, kTSHookHandledKey, ipa, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        ts_install_async(ipa);
    }
    return vc;
}

static IMP g_orig_present_vc = NULL;
static void ts_present_vc_imp(id self, SEL _cmd, UIViewController *vc, BOOL animated, void (^completion)(void)) {
    if (vc && objc_getAssociatedObject(vc, kTSHookHandledKey)) {
        ts_log("hook presentViewController: suppress ipa share sheet");
        if (completion) completion();
        return;
    }
    if (g_orig_present_vc) ((void (*)(id, SEL, UIViewController *, BOOL, void (^)(void)))g_orig_present_vc)(self, _cmd, vc, animated, completion);
}

static BOOL ts_doc_present_common(id self) {
    NSURL *u = nil;
    @try {
        id v = [self valueForKey:@"URL"];
        if ([v isKindOfClass:[NSURL class]]) u = (NSURL *)v;
    } @catch (__unused NSException *e) {}
    if (u && ts_is_ipa(u.path)) {
        ts_log("hook UIDocumentInteractionController: ipa -> silent");
        ts_install_async(u.path);
        return YES;
    }
    return NO;
}

static IMP g_orig_doc_openin = NULL;
static BOOL ts_doc_openin_imp(id self, SEL _cmd, CGRect rect, UIView *view, BOOL animated) {
    if (ts_doc_present_common(self)) return NO;
    if (g_orig_doc_openin) return ((BOOL (*)(id, SEL, CGRect, UIView *, BOOL))g_orig_doc_openin)(self, _cmd, rect, view, animated);
    return NO;
}

static IMP g_orig_doc_options = NULL;
static BOOL ts_doc_options_imp(id self, SEL _cmd, CGRect rect, UIView *view, BOOL animated) {
    if (ts_doc_present_common(self)) return NO;
    if (g_orig_doc_options) return ((BOOL (*)(id, SEL, CGRect, UIView *, BOOL))g_orig_doc_options)(self, _cmd, rect, view, animated);
    return NO;
}

static void ts_hook_method(const char *clsName, SEL sel, IMP newImp, IMP *origOut) {
    Class cls = objc_getClass(clsName);
    if (!cls) return;
    Method m = class_getInstanceMethod(cls, sel);
    if (!m) return;
    IMP old = method_setImplementation(m, newImp);
    if (origOut) *origOut = old;
    ts_log("hooked method");
}

static void ts_hook_all(void) {
    ts_log("tshook init");
    ts_hook_method("NativeFileBrowserViewController", sel_registerName("openFileAtPath:name:"), (IMP)ts_open_file_imp, &g_orig_open_file);
    ts_hook_method("FilePreviewViewController", sel_registerName("shareContent"), (IMP)ts_share_content_imp, &g_orig_share_content);
    ts_hook_method("FilePreviewViewController", sel_registerName("showShareSheetWithItems:"), (IMP)ts_show_share_items_imp, &g_orig_show_share_items);
    ts_hook_method("UIActivityViewController", sel_registerName("initWithActivityItems:applicationActivities:"), (IMP)ts_activity_init_imp, &g_orig_activity_init);
    ts_hook_method("UIViewController", sel_registerName("presentViewController:animated:completion:"), (IMP)ts_present_vc_imp, &g_orig_present_vc);
    ts_hook_method("UIDocumentInteractionController", sel_registerName("presentOpenInMenuFromRect:inView:animated:"), (IMP)ts_doc_openin_imp, &g_orig_doc_openin);
    ts_hook_method("UIDocumentInteractionController", sel_registerName("presentOptionsMenuFromRect:inView:animated:"), (IMP)ts_doc_options_imp, &g_orig_doc_options);
}

__attribute__((constructor)) static void tshook_ctor(void) {
    dispatch_async(dispatch_get_main_queue(), ^{
        ts_hook_all();
    });
}