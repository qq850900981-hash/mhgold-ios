// 投屏对时 - 独立 iOS 授时模块
// 自动从 NTP / HTTP Date / 电脑投屏授时服务取时间，并通过 root helper 设置系统时间
#import <UIKit/UIKit.h>
#import <Foundation/Foundation.h>
#import <CoreLocation/CoreLocation.h>
#import <sys/time.h>
#import <sys/socket.h>
#import <netdb.h>
#import <arpa/inet.h>
#import <netinet/in.h>
#import <ifaddrs.h>
#import <unistd.h>
#include <stdlib.h>
#include <sys/wait.h>
#import <spawn.h>
#import <errno.h>
#import <string.h>
#include <limits.h>

#define POSIX_SPAWN_PERSONA_FLAGS_OVERRIDE 1
extern int posix_spawnattr_set_persona_np(const posix_spawnattr_t * __restrict, uid_t, uint32_t);
extern int posix_spawnattr_set_persona_uid_np(const posix_spawnattr_t * __restrict, uid_t);
extern int posix_spawnattr_set_persona_gid_np(const posix_spawnattr_t * __restrict, uid_t);

static const double kEpochMin = 1500000000.0; // 2017-07-14

static NSString *formatTime(time_t t)
{
    NSDateFormatter *df = [NSDateFormatter new];
    df.locale = [NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
    df.dateFormat = @"yyyy-MM-dd HH:mm:ss";
    return [df stringFromDate:[NSDate dateWithTimeIntervalSince1970:t]];
}

// 当前时区：名字 + UTC 偏移，一眼看出是不是中国时区
static NSString *tzDesc(void)
{
    NSTimeZone *tz = [NSTimeZone localTimeZone];
    NSInteger h = [tz secondsFromGMT] / 3600;
    BOOL cn = [tz.name isEqualToString:@"Asia/Shanghai"];
    return [NSString stringWithFormat:@"%@ UTC%+ld%@", tz.name, (long)h, cn ? @"" : @" ⚠ 非中国时区"];
}

static BOOL tzIsChina(void)
{
    return [[NSTimeZone localTimeZone].name isEqualToString:@"Asia/Shanghai"];
}

// 自动锁屏是否已设为「永不」：以 UserConfigurationProfiles 的 maxInactivity 为准（2147483647 = 永不）
static BOOL autoLockIsNever(void)
{
    NSString *p = @"/private/var/mobile/Library/UserConfigurationProfiles/PublicInfo/PublicEffectiveUserSettings.plist";
    NSDictionary *root = [NSDictionary dictionaryWithContentsOfFile:p];
    if (root) {
        NSDictionary *mi = root[@"maxInactivity"];
        if ([mi isKindOfClass:[NSDictionary class]]) {
            id v = mi[@"value"];
            if ([v respondsToSelector:@selector(intValue)]) {
                int val = [v intValue];
                if (val == INT_MAX || val <= 0) return YES;
            }
        }
    }
    // 兼容旧路径
    CFPropertyListRef v = CFPreferencesCopyValue(CFSTR("SBAutoLockTime"), CFSTR("com.apple.springboard"), CFSTR("mobile"), kCFPreferencesCurrentHost);
    BOOL never = NO;
    if (v) {
        if (CFGetTypeID(v) == CFNumberGetTypeID()) {
            int val = 0;
            if (CFNumberGetValue((CFNumberRef)v, kCFNumberIntType, &val)) never = (val == -1);
        }
        CFRelease(v);
    }
    return never;
}

// 竖排方向锁定是否已打开
static BOOL orientationLockOn(void)
{
    CFPropertyListRef v = CFPreferencesCopyValue(CFSTR("SBOrientationLock"), CFSTR("com.apple.springboard"), CFSTR("mobile"), kCFPreferencesCurrentHost);
    BOOL on = NO;
    if (v) {
        if (CFGetTypeID(v) == CFBooleanGetTypeID()) on = CFBooleanGetValue((CFBooleanRef)v) ? YES : NO;
        CFRelease(v);
    }
    return on;
}

// ---- SNTP (UDP 123) ----
static double ntpQuery(NSString *host, double timeoutSec)
{
    struct addrinfo hints;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_DGRAM;
    struct addrinfo *res = NULL;
    if (getaddrinfo(host.UTF8String, "123", &hints, &res) != 0 || !res) return 0;

    int fd = socket(res->ai_family, res->ai_socktype, 0);
    if (fd < 0) { freeaddrinfo(res); return 0; }

    struct timeval tv;
    tv.tv_sec = (time_t)timeoutSec;
    tv.tv_usec = (suseconds_t)((timeoutSec - (time_t)timeoutSec) * 1000000.0);
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    unsigned char pkt[48];
    memset(pkt, 0, sizeof(pkt));
    pkt[0] = 0x1B; // LI=0 VN=3 Mode=3 client

    double result = 0;
    if (sendto(fd, pkt, sizeof(pkt), 0, res->ai_addr, res->ai_addrlen) == (ssize_t)sizeof(pkt)) {
        ssize_t n = recvfrom(fd, pkt, sizeof(pkt), 0, NULL, NULL);
        if (n >= 48) {
            uint32_t sec;
            memcpy(&sec, pkt + 40, 4);
            sec = ntohl(sec);
            result = (double)sec - 2208988800.0; // NTP epoch -> Unix epoch
        }
    }
    close(fd);
    freeaddrinfo(res);
    if (result < kEpochMin || result > 4102444800.0) return 0;
    return result;
}

// ---- HTTP Date 头 (纯 TCP，不依赖系统时间证书校验) ----
static double httpDateQuery(NSString *host, double timeoutSec)
{
    struct addrinfo hints;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    struct addrinfo *res = NULL;
    if (getaddrinfo(host.UTF8String, "80", &hints, &res) != 0 || !res) return 0;

    int fd = socket(res->ai_family, res->ai_socktype, 0);
    if (fd < 0) { freeaddrinfo(res); return 0; }

    struct timeval tv;
    tv.tv_sec = (time_t)timeoutSec;
    tv.tv_usec = (suseconds_t)((timeoutSec - (time_t)timeoutSec) * 1000000.0);
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    double result = 0;
    if (connect(fd, res->ai_addr, res->ai_addrlen) == 0) {
        char req[512];
        int len = snprintf(req, sizeof(req),
                           "GET / HTTP/1.0\r\nHost: %s\r\nUser-Agent: TimeSync/1.0\r\nConnection: close\r\n\r\n",
                           host.UTF8String);
        if (send(fd, req, len, 0) > 0) {
            char buf[8192];
            ssize_t n = recv(fd, buf, sizeof(buf) - 1, 0);
            if (n > 0) {
                buf[n] = 0;
                char *p = strcasestr(buf, "\r\nDate:");
                if (p) {
                    p += 2;
                    char *end = strstr(p, "\r\n");
                    if (end) *end = 0;
                    NSString *line = [NSString stringWithUTF8String:p];
                    if ([line hasPrefix:@"Date:"]) line = [line substringFromIndex:5];
                    line = [line stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceCharacterSet]];
                    NSDateFormatter *df = [NSDateFormatter new];
                    df.locale = [NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
                    df.timeZone = [NSTimeZone timeZoneWithName:@"GMT"];
                    df.dateFormat = @"EEE, dd MMM yyyy HH:mm:ss 'GMT'";
                    NSDate *date = [df dateFromString:line];
                    if (!date) {
                        df.dateFormat = @"EEE, dd MMM yyyy HH:mm:ss z";
                        date = [df dateFromString:line];
                    }
                    if (date) result = date.timeIntervalSince1970;
                }
            }
        }
    }
    close(fd);
    freeaddrinfo(res);
    if (result < kEpochMin || result > 4102444800.0) return 0;
    return result;
}

// ---- 电脑投屏授时服务 http://ip:port/time ----
static double localServerQuery(NSString *urlString, double timeoutSec)
{
    if (urlString.length == 0) return 0;
    NSURL *url = [NSURL URLWithString:urlString];
    if (!url) return 0;
    NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url];
    req.timeoutInterval = timeoutSec;
    req.cachePolicy = NSURLRequestReloadIgnoringLocalAndRemoteCacheData;

    __block double result = 0;
    dispatch_semaphore_t sema = dispatch_semaphore_create(0);
    NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
    cfg.timeoutIntervalForRequest = timeoutSec;
    cfg.timeoutIntervalForResource = timeoutSec;
    NSURLSession *session = [NSURLSession sessionWithConfiguration:cfg];
    [[session dataTaskWithRequest:req completionHandler:^(NSData *data, NSURLResponse *resp, NSError *err) {
        if (data.length > 0) {
            NSString *s = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
            if (s.length == 0) s = [[NSString alloc] initWithData:data encoding:NSASCIIStringEncoding];
            if (s.length > 0) {
                // 支持纯数字 epoch，或 JSON 里带 "epoch"
                NSRegularExpression *re = [NSRegularExpression regularExpressionWithPattern:@"1[5-9][0-9]{8}" options:0 error:nil];
                NSTextCheckingResult *m = [re firstMatchInString:s options:0 range:NSMakeRange(0, s.length)];
                if (m) {
                    double v = [[s substringWithRange:m.range] doubleValue];
                    if (v >= kEpochMin) result = v;
                }
            }
        }
        dispatch_semaphore_signal(sema);
    }] resume];
    dispatch_semaphore_wait(sema, dispatch_time(DISPATCH_TIME_NOW, (int64_t)((timeoutSec + 1.0) * NSEC_PER_SEC)));
    [session invalidateAndCancel];
    return result;
}

// ---- 以 root 身份启动 helper 设置系统时间 ----
// 通用：以 root 身份跑 helper 子命令（persona 99 + uid/gid 0）
static int runRootHelper(NSString *helperPath, NSArray<NSString *> *argv, NSString **output)
{
    const char *path = helperPath.UTF8String;
    NSUInteger n = argv.count;
    char **args = calloc(n + 2, sizeof(char *));
    if (!args) return -1;
    args[0] = strdup(path);
    for (NSUInteger i = 0; i < n; i++) args[i + 1] = strdup(argv[i].UTF8String);
    args[n + 1] = NULL;

    posix_spawnattr_t attr;
    posix_spawnattr_init(&attr);
    posix_spawnattr_set_persona_np(&attr, 99, POSIX_SPAWN_PERSONA_FLAGS_OVERRIDE);
    posix_spawnattr_set_persona_uid_np(&attr, 0);
    posix_spawnattr_set_persona_gid_np(&attr, 0);

    int outPipe[2] = {-1, -1};
    posix_spawn_file_actions_t action;
    posix_spawn_file_actions_init(&action);
    pipe(outPipe);
    posix_spawn_file_actions_adddup2(&action, outPipe[1], STDOUT_FILENO);
    posix_spawn_file_actions_adddup2(&action, outPipe[1], STDERR_FILENO);
    posix_spawn_file_actions_addclose(&action, outPipe[0]);

    pid_t pid = 0;
    int err = posix_spawn(&pid, path, &action, &attr, args, NULL);
    posix_spawnattr_destroy(&attr);
    posix_spawn_file_actions_destroy(&action);
    close(outPipe[1]);

    if (err != 0) {
        for (NSUInteger i = 0; i <= n; i++) free(args[i]);
        free(args);
        close(outPipe[0]);
        if (output) *output = [NSString stringWithFormat:@"posix_spawn 失败 errno=%d (%s)", err, strerror(err)];
        return err;
    }

    NSMutableData *outData = [NSMutableData data];
    char buf[512];
    ssize_t rd;
    while ((rd = read(outPipe[0], buf, sizeof(buf))) > 0) {
        [outData appendBytes:buf length:rd];
    }
    close(outPipe[0]);

    int status = -1;
    waitpid(pid, &status, 0);
    for (NSUInteger i = 0; i <= n; i++) free(args[i]);
    free(args);

    if (output) {
        NSString *s = [[NSString alloc] initWithData:outData encoding:NSUTF8StringEncoding];
        *output = s ?: @"";
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

// 写授时时间（helper 的 set 分支里会顺便把时区/24 小时制/语言/地区写中国）
static int runRootSetTime(NSString *helperPath, NSString *epochString, NSString **output)
{
    return runRootHelper(helperPath, @[@"set", epochString], output);
}

// 只写时区（中国），不改时间
static int runRootSetTimezone(NSString *helperPath, NSString **output)
{
    return runRootHelper(helperPath, @[@"tz"], output);
}

// ==================== 内置静默安装 HTTP 接口 ====================
// GET  /              状态（端口/地址/上次安装结果）
// GET  /ping          心跳
// GET  /sync          立即对时
// GET  /install?name=<ipa 文件名>   在常用目录里找同名 ipa 并安装
// GET  /install?path=<ipa 绝对路径> 直接安装
// POST /install       body 直接是 ipa 文件内容
// 安装由 bundle 内 TimeSyncHelper install <ipa> 完成（它调 trollstorehelper 静默安装）
#include <stdio.h>

#define TS_HTTP_PORT 8767
#define TS_API_VER "1.1"

static NSString *ts_last_install = nil;

static NSString *ts_helper_path(void)
{
    return [[NSBundle mainBundle].bundlePath stringByAppendingPathComponent:@"TimeSyncHelper"];
}

static NSString *ts_wifi_ip(void)
{
    struct ifaddrs *ifa = NULL;
    if (getifaddrs(&ifa) != 0) return @"";
    NSString *res = @"";
    for (struct ifaddrs *p = ifa; p; p = p->ifa_next) {
        if (!p->ifa_addr || p->ifa_addr->sa_family != AF_INET) continue;
        NSString *nm = p->ifa_name ? [NSString stringWithUTF8String:p->ifa_name] : @"";
        if (![nm isEqualToString:@"en0"]) continue;
        char ip[INET_ADDRSTRLEN] = {0};
        struct sockaddr_in *sin = (struct sockaddr_in *)p->ifa_addr;
        if (inet_ntop(AF_INET, &sin->sin_addr, ip, sizeof(ip))) res = [NSString stringWithUTF8String:ip];
        break;
    }
    freeifaddrs(ifa);
    return res;
}

// 以 root(persona 0) 执行任意可执行文件，收 stdout+stderr
static int runRootExec(NSString *exePath, NSArray<NSString *> *argsList, NSString **output)
{
    const char *path = exePath.UTF8String;
    if (!path) return 1;
    NSUInteger n = argsList.count;
    char **args = (char **)calloc(n + 2, sizeof(char *));
    if (!args) return 1;
    args[0] = strdup(path);
    for (NSUInteger i = 0; i < n; i++) args[i + 1] = strdup(argsList[i].UTF8String);
    args[n + 1] = NULL;

    posix_spawnattr_t attr;
    posix_spawnattr_init(&attr);
    posix_spawnattr_set_persona_np(&attr, 99, POSIX_SPAWN_PERSONA_FLAGS_OVERRIDE);
    posix_spawnattr_set_persona_uid_np(&attr, 0);
    posix_spawnattr_set_persona_gid_np(&attr, 0);

    int outPipe[2] = {-1, -1};
    if (pipe(outPipe) != 0) {
        posix_spawnattr_destroy(&attr);
        for (NSUInteger i = 0; i <= n; i++) if (args[i]) free(args[i]);
        free(args);
        if (output) *output = @"pipe failed";
        return 1;
    }
    posix_spawn_file_actions_t action;
    posix_spawn_file_actions_init(&action);
    posix_spawn_file_actions_adddup2(&action, outPipe[1], STDOUT_FILENO);
    posix_spawn_file_actions_adddup2(&action, outPipe[1], STDERR_FILENO);
    posix_spawn_file_actions_addclose(&action, outPipe[0]);

    pid_t pid = 0;
    int err = posix_spawn(&pid, path, &action, &attr, args, NULL);
    posix_spawnattr_destroy(&attr);
    posix_spawn_file_actions_destroy(&action);
    close(outPipe[1]);
    for (NSUInteger i = 0; i <= n; i++) if (args[i]) free(args[i]);
    free(args);

    if (err != 0) {
        close(outPipe[0]);
        if (output) *output = [NSString stringWithFormat:@"spawn err=%d (%s)", err, strerror(err)];
        return err;
    }

    NSMutableData *outData = [NSMutableData data];
    char rbuf[1024];
    ssize_t rn;
    while ((rn = read(outPipe[0], rbuf, sizeof(rbuf))) > 0) {
        [outData appendBytes:rbuf length:(NSUInteger)rn];
    }
    close(outPipe[0]);

    int status = -1;
    waitpid(pid, &status, 0);
    if (output) {
        NSString *s = [[NSString alloc] initWithData:outData encoding:NSUTF8StringEncoding];
        *output = s ?: @"";
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static NSString *ts_trim(NSString *s)
{
    if (!s) return @"";
    return [s stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
}

static NSString *ts_install_ipa(NSString *ipa)
{
    if (ipa.length == 0) return @"FAIL empty path";
    NSFileManager *fm = [NSFileManager defaultManager];
    if (![fm fileExistsAtPath:ipa]) return [@"FAIL not found " stringByAppendingString:ipa];
    NSString *helper = ts_helper_path();
    if (![fm isExecutableFileAtPath:helper]) return @"FAIL TimeSyncHelper missing";
    NSString *out = @"";
    int rc = runRootExec(helper, @[@"install", ipa], &out);
    NSString *msg = [NSString stringWithFormat:@"%@ rc=%d %@",
                     rc == 0 ? @"OK" : @"FAIL", rc, ts_trim(out)];
    ts_last_install = msg;
    NSLog(@"[tsapi] install %@ -> %@", ipa, msg);
    [[NSNotificationCenter defaultCenter] postNotificationName:@"tsapi_install" object:nil];
    return msg;
}

static NSString *ts_find_ipa(NSString *name)
{
    if (name.length == 0) return nil;
    NSMutableArray *dirs = [NSMutableArray array];
    NSArray *docs = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES);
    if (docs.count) [dirs addObject:docs[0]];
    [dirs addObjectsFromArray:@[
        @"/var/mobile/Media/uploads",
        @"/var/mobile/Media/com.nx.RootCore/uploads",
        @"/var/mobile/Media/手机基座/接收文件",
        @"/var/mobile/Documents",
        @"/tmp"
    ]];
    NSFileManager *fm = [NSFileManager defaultManager];
    for (NSString *d in dirs) {
        NSString *p = [d stringByAppendingPathComponent:name];
        if ([fm fileExistsAtPath:p]) return p;
    }
    return nil;
}

static int ts_send_all(int fd, const void *buf, size_t len)
{
    const char *p = (const char *)buf;
    size_t off = 0;
    while (off < len) {
        ssize_t n = send(fd, p + off, len - off, 0);
        if (n <= 0) return -1;
        off += (size_t)n;
    }
    return 0;
}

static void ts_http_reply(int fd, NSString *body)
{
    NSData *d = [body dataUsingEncoding:NSUTF8StringEncoding];
    if (!d) d = [NSData data];
    char hdr[512];
    int hl = snprintf(hdr, sizeof(hdr),
                      "HTTP/1.1 200 OK\r\n"
                      "Content-Type: text/plain; charset=utf-8\r\n"
                      "Content-Length: %lu\r\n"
                      "Cache-Control: no-store\r\n"
                      "Access-Control-Allow-Origin: *\r\n"
                      "Connection: close\r\n\r\n",
                      (unsigned long)d.length);
    ts_send_all(fd, hdr, (size_t)hl);
    if (d.length > 0) ts_send_all(fd, d.bytes, d.length);
}

static NSString *ts_url_decode(NSString *s)
{
    if (s.length == 0) return @"";
    NSMutableString *out = [NSMutableString string];
    const char *c = s.UTF8String;
    if (!c) return s;
    size_t len = strlen(c);
    for (size_t i = 0; i < len; i++) {
        if (c[i] == '%' && i + 2 < len) {
            char hex[3] = {c[i + 1], c[i + 2], 0};
            unsigned int v = 0;
            if (sscanf(hex, "%2x", &v) == 1) {
                [out appendFormat:@"%c", (char)v];
                i += 2;
                continue;
            }
        }
        if (c[i] == '+') {
            [out appendString:@" "];
            continue;
        }
        [out appendFormat:@"%c", c[i]];
    }
    return out;
}

static NSString *ts_status_text(void)
{
    NSString *ip = ts_wifi_ip();
    return [NSString stringWithFormat:
            @"TIMESYNC " TS_API_VER @"\nport=%d\nip=%@\nhelper=%@\nlast_install=%@\n\n"
            @"API:\n"
            @"  GET  /ping\n"
            @"  GET  /sync\n"
            @"  GET  /install?name=<ipa文件名>\n"
            @"  GET  /install?path=<ipa绝对路径>\n"
            @"  POST /install   (body=ipa)\n",
            TS_HTTP_PORT,
            ip.length ? ip : @"?",
            ts_helper_path(),
            ts_last_install ?: @"(none)"];
}

static void ts_http_handle(int fd)
{
    struct timeval tv;
    tv.tv_sec = 180;
    tv.tv_usec = 0;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    NSMutableData *buf = [NSMutableData data];
    char chunk[8192];
    NSData *sep = [@"\r\n\r\n" dataUsingEncoding:NSUTF8StringEncoding];
    NSUInteger headerEnd = (NSUInteger)NSNotFound;
    while (buf.length < 65536) {
        NSRange r = [buf rangeOfData:sep options:0 range:NSMakeRange(0, buf.length)];
        if (r.location != NSNotFound) {
            headerEnd = r.location + sep.length;
            break;
        }
        ssize_t n = recv(fd, chunk, sizeof(chunk), 0);
        if (n <= 0) return;
        [buf appendBytes:chunk length:(NSUInteger)n];
    }
    if (headerEnd == (NSUInteger)NSNotFound) {
        ts_http_reply(fd, @"FAIL bad request\n");
        return;
    }

    NSString *headStr = [[NSString alloc] initWithData:[buf subdataWithRange:NSMakeRange(0, headerEnd)]
                                              encoding:NSUTF8StringEncoding];
    if (!headStr) headStr = @"";
    NSArray *lines = [headStr componentsSeparatedByString:@"\r\n"];
    NSString *first = lines.count ? lines[0] : @"";
    NSArray *parts = [first componentsSeparatedByString:@" "];
    NSString *method = parts.count > 0 ? parts[0] : @"";
    NSString *target = parts.count > 1 ? parts[1] : @"/";
    NSString *path = target;
    NSString *query = @"";
    NSRange qr = [target rangeOfString:@"?"];
    if (qr.location != NSNotFound) {
        path = [target substringToIndex:qr.location];
        query = [target substringFromIndex:qr.location + 1];
    }

    long long contentLen = 0;
    BOOL expect100 = NO;
    for (NSString *ln in lines) {
        NSString *low = [ln lowercaseString];
        if ([low hasPrefix:@"content-length:"]) {
            contentLen = [[ln substringFromIndex:15] longLongValue];
        } else if ([low hasPrefix:@"expect:"] && [low rangeOfString:@"100-continue"].location != NSNotFound) {
            expect100 = YES;
        }
    }
    if (expect100) ts_send_all(fd, "HTTP/1.1 100 Continue\r\n\r\n", 25);

    NSString *qPath = nil;
    NSString *qName = nil;
    for (NSString *kv in [query componentsSeparatedByString:@"&"]) {
        NSRange eq = [kv rangeOfString:@"="];
        if (eq.location == NSNotFound) continue;
        NSString *k = [kv substringToIndex:eq.location];
        NSString *v = ts_url_decode([kv substringFromIndex:eq.location + 1]);
        if ([k isEqualToString:@"path"]) qPath = v;
        else if ([k isEqualToString:@"name"]) qName = v;
    }

    if ([method isEqualToString:@"POST"] && [path isEqualToString:@"/install"]) {
        if (contentLen <= 0) {
            ts_http_reply(fd, @"FAIL need Content-Length\n");
            return;
        }
        NSString *tmp = [NSTemporaryDirectory() stringByAppendingPathComponent:
                         [NSString stringWithFormat:@"ts_upload_%d.ipa", (int)time(NULL)]];
        FILE *fp = fopen(tmp.UTF8String, "wb");
        if (!fp) {
            ts_http_reply(fd, @"FAIL open tmp\n");
            return;
        }
        long long already = 0;
        if (buf.length > headerEnd) {
            NSData *pre = [buf subdataWithRange:NSMakeRange(headerEnd, buf.length - headerEnd)];
            fwrite(pre.bytes, 1, pre.length, fp);
            already = (long long)pre.length;
        }
        long long remain = contentLen - already;
        char wbuf[65536];
        while (remain > 0) {
            long long want = remain < (long long)sizeof(wbuf) ? remain : (long long)sizeof(wbuf);
            ssize_t n = recv(fd, wbuf, (size_t)want, 0);
            if (n <= 0) break;
            fwrite(wbuf, 1, (size_t)n, fp);
            remain -= (long long)n;
        }
        fclose(fp);
        if (remain > 0) {
            [[NSFileManager defaultManager] removeItemAtPath:tmp error:nil];
            ts_http_reply(fd, [NSString stringWithFormat:@"FAIL upload incomplete remain=%lld\n", remain]);
            return;
        }
        NSString *res = ts_install_ipa(tmp);
        if ([res hasPrefix:@"OK"]) [[NSFileManager defaultManager] removeItemAtPath:tmp error:nil];
        ts_http_reply(fd, [res stringByAppendingString:@"\n"]);
        return;
    }

    if ([path isEqualToString:@"/install"]) {
        NSString *ipa = nil;
        if (qPath.length) ipa = qPath;
        else if (qName.length) ipa = ts_find_ipa(qName);
        if (!ipa) {
            ts_http_reply(fd, @"FAIL missing path/name or file not found\n");
            return;
        }
        ts_http_reply(fd, [ts_install_ipa(ipa) stringByAppendingString:@"\n"]);
        return;
    }

    if ([path isEqualToString:@"/sync"] || [path isEqualToString:@"/timesync"]) {
        id app = [UIApplication sharedApplication].delegate;
        SEL sel = NSSelectorFromString(@"syncNow:");
        if ([app respondsToSelector:sel]) {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Warc-performSelector-leaks"
            [app performSelector:sel withObject:nil];
#pragma clang diagnostic pop
        }
        ts_http_reply(fd, @"OK sync started\n");
        return;
    }

    ts_http_reply(fd, ts_status_text());
}

static void ts_start_http_server(void)
{
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        int srv = socket(AF_INET, SOCK_STREAM, 0);
        if (srv < 0) {
            NSLog(@"[tsapi] socket failed");
            return;
        }
        int on = 1;
        setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on));
        struct sockaddr_in a;
        memset(&a, 0, sizeof(a));
        a.sin_family = AF_INET;
        a.sin_port = htons(TS_HTTP_PORT);
        a.sin_addr.s_addr = htonl(INADDR_ANY);
        if (bind(srv, (struct sockaddr *)&a, sizeof(a)) != 0) {
            NSLog(@"[tsapi] bind %d failed errno=%d", TS_HTTP_PORT, errno);
            close(srv);
            return;
        }
        if (listen(srv, 16) != 0) {
            NSLog(@"[tsapi] listen failed errno=%d", errno);
            close(srv);
            return;
        }
        NSLog(@"[tsapi] listening on %d", TS_HTTP_PORT);
        while (1) {
            int c = accept(srv, NULL, NULL);
            if (c < 0) {
                usleep(200000);
                continue;
            }
            ts_http_handle(c);
            close(c);
        }
    });
}

@interface AppDelegate : UIResponder <UIApplicationDelegate, CLLocationManagerDelegate>
@property (strong, nonatomic) UIWindow *window;
@property (strong, nonatomic) UILabel *nowLabel;
@property (strong, nonatomic) UILabel *tzLabel;
@property (strong, nonatomic) UILabel *statusLabel;
@property (strong, nonatomic) UITextField *serverField;
@property (strong, nonatomic) UIButton *syncButton;
@property (strong, nonatomic) UIButton *respringButton;
@property (strong, nonatomic) UIButton *atButton;
@property (nonatomic) BOOL atBusy;
@property (strong, nonatomic) NSTimer *timer;
@property (strong, nonatomic) UILabel *apiLabel;
@property (assign, nonatomic) UIBackgroundTaskIdentifier bgTask;
- (NSString *)apiText;
- (void)refreshApiLabel;
- (void)keepAlive;
@property (strong, nonatomic) CLLocationManager *locationManager;
@property (assign, nonatomic) BOOL syncing;
@end

@implementation AppDelegate

- (void)startBootAutoRefresh
{
    if (![CLLocationManager locationServicesEnabled]) return;
    if (!self.locationManager) {
        self.locationManager = [[CLLocationManager alloc] init];
        self.locationManager.delegate = self;
        self.locationManager.desiredAccuracy = kCLLocationAccuracyThreeKilometers;
        self.locationManager.pausesLocationUpdatesAutomatically = NO;
        if (@available(iOS 9.0, *)) {
            self.locationManager.allowsBackgroundLocationUpdates = YES;
        }
    }
    CLAuthorizationStatus st = [CLLocationManager authorizationStatus];
    if (st == kCLAuthorizationStatusNotDetermined) {
        [self.locationManager requestAlwaysAuthorization];
    }
    [self.locationManager startMonitoringSignificantLocationChanges];
}

- (void)locationManager:(CLLocationManager *)manager didChangeAuthorizationStatus:(CLAuthorizationStatus)status
{
    if (status == kCLAuthorizationStatusAuthorizedAlways || status == kCLAuthorizationStatusAuthorizedWhenInUse) {
        [manager startMonitoringSignificantLocationChanges];
    }
}

- (void)locationManager:(CLLocationManager *)manager didUpdateLocations:(NSArray<CLLocation *> *)locations
{
    if (!self.syncing) {
        [self syncNow:nil];
    }
}

- (void)locationManager:(CLLocationManager *)manager didFailWithError:(NSError *)error
{
}

- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)launchOptions
{
    BOOL fromLocation = (launchOptions[UIApplicationLaunchOptionsLocationKey] != nil);
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    UIViewController *vc = [UIViewController new];
    vc.view.backgroundColor = [UIColor colorWithRed:0.08 green:0.09 blue:0.11 alpha:1.0];
    self.window.rootViewController = vc;
    [self.window makeKeyAndVisible];
    [self buildUIInView:vc.view];
    [self startBootAutoRefresh];
    [self refreshNow];
    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(refreshApiLabel)
                                                 name:@"tsapi_install"
                                               object:nil];
    ts_start_http_server();
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(fromLocation ? 0.1 : 0.5) * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        [self syncNow:nil];
    });
    return YES;
}

// 外部调用接口：梦幻投屏/投屏服务可用 openUrl("mhgoldtimesync://sync") 或直接 runApp("com.mhgold.timesync")
- (BOOL)application:(UIApplication *)application openURL:(NSURL *)url options:(NSDictionary<UIApplicationOpenURLOptionsKey, id> *)options
{
    if (!self.syncing) {
        dispatch_async(dispatch_get_main_queue(), ^{
            [self syncNow:nil];
        });
    }
    return YES;
}

- (void)applicationDidBecomeActive:(UIApplication *)application
{
    [self startBootAutoRefresh];
    [self refreshNow];
    [self refreshApiLabel];
    if (!self.syncing) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.3 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            [self syncNow:nil];
        });
    }
}

// 后台续命：让 8767 安装接口在 App 被切后台后仍然可用
- (void)keepAlive
{
    UIApplication *app = [UIApplication sharedApplication];
    self.bgTask = [app beginBackgroundTaskWithExpirationHandler:^{
        if (self.bgTask != UIBackgroundTaskInvalid) {
            [app endBackgroundTask:self.bgTask];
            self.bgTask = UIBackgroundTaskInvalid;
        }
    }];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(25.0 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        if (self.bgTask != UIBackgroundTaskInvalid) {
            [app endBackgroundTask:self.bgTask];
            self.bgTask = UIBackgroundTaskInvalid;
        }
        [self keepAlive];
    });
}

- (void)applicationDidEnterBackground:(UIApplication *)application
{
    [self keepAlive];
}

- (void)buildUIInView:(UIView *)view
{
    CGRect bounds = UIScreen.mainScreen.bounds;
    CGFloat w = bounds.size.width;
    CGFloat y = 90;
    UILabel *title = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 44)];
    title.text = @"投屏对时";
    title.textColor = [UIColor colorWithRed:1.0 green:0.83 blue:0.35 alpha:1.0];
    title.font = [UIFont boldSystemFontOfSize:32];
    title.textAlignment = NSTextAlignmentCenter;
    [view addSubview:title];
    y += 64;

    self.nowLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 36)];
    self.nowLabel.textColor = [UIColor whiteColor];
    self.nowLabel.font = [UIFont monospacedDigitSystemFontOfSize:22 weight:UIFontWeightMedium];
    self.nowLabel.textAlignment = NSTextAlignmentCenter;
    [view addSubview:self.nowLabel];
    y += 44;

    self.tzLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 22)];
    self.tzLabel.text = @"自动从网络或投屏电脑获取时间并校准";
    self.tzLabel.textColor = [UIColor colorWithWhite:0.65 alpha:1.0];
    self.tzLabel.font = [UIFont systemFontOfSize:14];
    self.tzLabel.textAlignment = NSTextAlignmentCenter;
    self.tzLabel.adjustsFontSizeToFitWidth = YES;
    self.tzLabel.minimumScaleFactor = 0.7;
    [view addSubview:self.tzLabel];
    y += 60;

    self.statusLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 132)];
    self.statusLabel.textColor = [UIColor colorWithRed:0.55 green:0.95 blue:0.68 alpha:1.0];
    self.statusLabel.font = [UIFont systemFontOfSize:16];
    self.statusLabel.numberOfLines = 0;
    self.statusLabel.textAlignment = NSTextAlignmentCenter;
    self.statusLabel.text = @"准备对时…";
    [view addSubview:self.statusLabel];
    y += 150;

    self.serverField = [[UITextField alloc] initWithFrame:CGRectMake(20, y, w - 40, 44)];
    self.serverField.borderStyle = UITextBorderStyleRoundedRect;
    self.serverField.backgroundColor = [UIColor colorWithWhite:0.16 alpha:1.0];
    self.serverField.textColor = [UIColor whiteColor];
    self.serverField.font = [UIFont systemFontOfSize:15];
    self.serverField.autocapitalizationType = UITextAutocapitalizationTypeNone;
    self.serverField.autocorrectionType = UITextAutocorrectionTypeNo;
    self.serverField.keyboardType = UIKeyboardTypeURL;
    self.serverField.placeholder = @"投屏授时地址（可选）";
    NSString *saved = [[NSUserDefaults standardUserDefaults] stringForKey:@"time_server"];
    if (saved.length == 0) saved = @"http://192.168.3.2:8765/time";
    self.serverField.text = saved;
    [view addSubview:self.serverField];
    y += 60;

    CGFloat rowW = w - 40;
    CGFloat syncW = rowW * 0.62;
    self.syncButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.syncButton.frame = CGRectMake(20, y, syncW, 52);
    self.syncButton.backgroundColor = [UIColor colorWithRed:1.0 green:0.78 blue:0.25 alpha:1.0];
    self.syncButton.layer.cornerRadius = 12;
    [self.syncButton setTitle:@"立即对时" forState:UIControlStateNormal];
    [self.syncButton setTitleColor:[UIColor colorWithRed:0.18 green:0.12 blue:0.02 alpha:1.0] forState:UIControlStateNormal];
    self.syncButton.titleLabel.font = [UIFont boldSystemFontOfSize:19];
    [self.syncButton addTarget:self action:@selector(syncNow:) forControlEvents:UIControlEventTouchUpInside];
    [view addSubview:self.syncButton];

    // 手动注销（重启 SpringBoard）：让刚写入的时区/24 小时制/自动锁屏立刻按新值走
    self.respringButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.respringButton.frame = CGRectMake(20 + syncW + 10, y, rowW - syncW - 10, 52);
    self.respringButton.backgroundColor = [UIColor colorWithRed:0.30 green:0.33 blue:0.40 alpha:1.0];
    self.respringButton.layer.cornerRadius = 12;
    [self.respringButton setTitle:@"注销" forState:UIControlStateNormal];
    [self.respringButton setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    self.respringButton.titleLabel.font = [UIFont boldSystemFontOfSize:18];
    [self.respringButton addTarget:self action:@selector(respringNow:) forControlEvents:UIControlEventTouchUpInside];
    [view addSubview:self.respringButton];
    y += 64;

    self.atButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.atButton.frame = CGRectMake(20, y, rowW, 46);
    self.atButton.backgroundColor = [UIColor colorWithRed:0.30 green:0.33 blue:0.40 alpha:1.0];
    self.atButton.layer.cornerRadius = 12;
    [self.atButton setTitle:@"保持关闭：读取中…" forState:UIControlStateNormal];
    [self.atButton setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    self.atButton.titleLabel.font = [UIFont boldSystemFontOfSize:17];
    [self.atButton addTarget:self action:@selector(toggleAT:) forControlEvents:UIControlEventTouchUpInside];
    [view addSubview:self.atButton];
    y += 58;

    UILabel *foot = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 70)];
    foot.text = @"优先 HTTP / NTP 授时，自动设置 24 小时制\n简体中文 / 中国地区 · 自动锁屏永不过期\n竖屏强制锁定 · 音量最低并静音\n保持关闭：小白点不会自己弹出来（可点一下解除）";
    foot.textColor = [UIColor colorWithWhite:0.45 alpha:1.0];
    foot.font = [UIFont systemFontOfSize:12];
    foot.numberOfLines = 0;
    foot.textAlignment = NSTextAlignmentCenter;
    [view addSubview:foot];
    y += 84;

    self.apiLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 76)];
    self.apiLabel.textColor = [UIColor colorWithWhite:0.55 alpha:1.0];
    self.apiLabel.font = [UIFont systemFontOfSize:12];
    self.apiLabel.numberOfLines = 0;
    self.apiLabel.textAlignment = NSTextAlignmentCenter;
    self.apiLabel.text = [self apiText];
    [view addSubview:self.apiLabel];

    [self refreshATState];
}

- (NSString *)apiText
{
    NSString *ip = ts_wifi_ip();
    NSString *addr = [NSString stringWithFormat:@"http://%@:%d", ip.length ? ip : @"本机IP", TS_HTTP_PORT];
    NSString *last = ts_last_install ? [NSString stringWithFormat:@"\n上次安装：%@", ts_last_install] : @"";
    return [NSString stringWithFormat:
            @"静默安装接口 " TS_API_VER @"  %@\nPOST %@/install 传 ipa；GET %@/install?name=文件名%@",
            addr, addr, addr, last];
}

- (void)refreshApiLabel
{
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.apiLabel) self.apiLabel.text = [self apiText];
    });
}

- (void)refreshNow
{
    self.nowLabel.text = [@"手机时间  " stringByAppendingString:formatTime(time(NULL))];
    BOOL cn = tzIsChina();
    self.tzLabel.text = [NSString stringWithFormat:@"时区  %@", tzDesc()];
    self.tzLabel.textColor = cn ? [UIColor colorWithWhite:0.65 alpha:1.0]
                               : [UIColor colorWithRed:1.0 green:0.6 blue:0.35 alpha:1.0];
}

- (void)setStatus:(NSString *)text color:(UIColor *)color
{
    dispatch_async(dispatch_get_main_queue(), ^{
        self.statusLabel.text = text;
        if (color) self.statusLabel.textColor = color;
    });
}

// 辅助触控：保持关闭（防止手机自己把小白点打开）；可随时解除，交回系统设置手动开关
- (void)updateATTitle:(BOOL)holdOff
{
    self.atButton.backgroundColor = holdOff ? [UIColor colorWithRed:0.20 green:0.55 blue:0.40 alpha:1.0]
                                            : [UIColor colorWithRed:0.30 green:0.33 blue:0.40 alpha:1.0];
    [self.atButton setTitle:(holdOff ? @"保持关闭：开（点一下解除）"
                                     : @"保持关闭：关（点一下开启）")
                   forState:UIControlStateNormal];
}

- (void)refreshATState
{
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSString *helper = [[NSBundle mainBundle].bundlePath stringByAppendingPathComponent:@"TimeSyncHelper"];
        NSString *warm = @"";
        runRootHelper(helper, @[@"at", @"autostart"], &warm);   // 每次启动默认开启保持关闭（App 升级后路径会变）
        NSString *out = @"";
        runRootHelper(helper, @[@"at", @"status"], &out);
        BOOL holdOff = [out containsString:@"force=0"];
        dispatch_async(dispatch_get_main_queue(), ^{ [self updateATTitle:holdOff]; });
    });
}

- (void)toggleAT:(id)sender
{
    if (self.atBusy) return;
    self.atBusy = YES;
    dispatch_async(dispatch_get_main_queue(), ^{
        self.atButton.enabled = NO;
        [self.atButton setTitle:@"正在切换…" forState:UIControlStateNormal];
    });
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSString *helper = [[NSBundle mainBundle].bundlePath stringByAppendingPathComponent:@"TimeSyncHelper"];
        NSString *cur = @"", *res = @"";
        runRootHelper(helper, @[@"at", @"status"], &cur);
        BOOL wasHold = [cur containsString:@"force=0"];
        if (wasHold) runRootHelper(helper, @[@"at", @"stop"], &res);
        else runRootHelper(helper, @[@"at", @"holdoff"], &res);
        dispatch_async(dispatch_get_main_queue(), ^{
            self.atBusy = NO;
            self.atButton.enabled = YES;
            [self updateATTitle:!wasHold];
            self.statusLabel.textColor = [UIColor colorWithRed:0.55 green:0.95 blue:0.68 alpha:1.0];
            if (wasHold) {
                self.statusLabel.text = @"已解除保持\n小白点现在由系统设置手动开关";
            } else {
                self.statusLabel.text = @"保持关闭已开启\n小白点被打开也会立刻关回去";
            }
        });
    });
}

// 手动注销（重启 SpringBoard）：让刚写入的时区/24 小时制/自动锁屏立刻按新值走
    self.respringButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.respringButton.frame = CGRectMake(20 + syncW + 10, y, rowW - syncW - 10, 52);
    self.respringButton.backgroundColor = [UIColor colorWithRed:0.30 green:0.33 blue:0.40 alpha:1.0];
    self.respringButton.layer.cornerRadius = 12;
    [self.respringButton setTitle:@"注销" forState:UIControlStateNormal];
    [self.respringButton setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    self.respringButton.titleLabel.font = [UIFont boldSystemFontOfSize:18];
    [self.respringButton addTarget:self action:@selector(respringNow:) forControlEvents:UIControlEventTouchUpInside];
    [view addSubview:self.respringButton];
    y += 64;

    self.atButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.atButton.frame = CGRectMake(20, y, rowW, 46);
    self.atButton.backgroundColor = [UIColor colorWithRed:0.30 green:0.33 blue:0.40 alpha:1.0];
    self.atButton.layer.cornerRadius = 12;
    [self.atButton setTitle:@"保持关闭：读取中…" forState:UIControlStateNormal];
    [self.atButton setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    self.atButton.titleLabel.font = [UIFont boldSystemFontOfSize:17];
    [self.atButton addTarget:self action:@selector(toggleAT:) forControlEvents:UIControlEventTouchUpInside];
    [view addSubview:self.atButton];
    y += 58;

    UILabel *foot = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 70)];
    foot.text = @"优先 HTTP / NTP 授时，自动设置 24 小时制\n简体中文 / 中国地区 · 自动锁屏永不过期\n竖屏强制锁定 · 音量最低并静音";
    foot.textColor = [UIColor colorWithWhite:0.45 alpha:1.0];
    foot.font = [UIFont systemFontOfSize:12];
    foot.numberOfLines = 0;
    foot.textAlignment = NSTextAlignmentCenter;
    [view addSubview:foot];
    y += 84;

    self.apiLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 76)];
    self.apiLabel.textColor = [UIColor colorWithWhite:0.55 alpha:1.0];
    self.apiLabel.font = [UIFont systemFontOfSize:12];
    self.apiLabel.numberOfLines = 0;
    self.apiLabel.textAlignment = NSTextAlignmentCenter;
    self.apiLabel.text = [self apiText];
    [view addSubview:self.apiLabel];

    [self refreshATState];
}

- (NSString *)apiText
{
    NSString *ip = ts_wifi_ip();
    NSString *addr = [NSString stringWithFormat:@"http://%@:%d", ip.length ? ip : @"本机IP", TS_HTTP_PORT];
    NSString *last = ts_last_install ? [NSString stringWithFormat:@"\n上次安装：%@", ts_last_install] : @"";
    return [NSString stringWithFormat:
            @"静默安装接口 " TS_API_VER @"  %@\nPOST %@/install 传 ipa；GET %@/install?name=文件名%@",
            addr, addr, addr, last];
}

- (void)refreshApiLabel
{
    dispatch_async(dispatch_get_main_queue(), ^{
        if (self.apiLabel) self.apiLabel.text = [self apiText];
    });
}

- (void)refreshNow
{
    self.nowLabel.text = [@"手机时间  " stringByAppendingString:formatTime(time(NULL))];
    BOOL cn = tzIsChina();
    self.tzLabel.text = [NSString stringWithFormat:@"时区  %@", tzDesc()];
    self.tzLabel.textColor = cn ? [UIColor colorWithWhite:0.65 alpha:1.0]
                               : [UIColor colorWithRed:1.0 green:0.6 blue:0.35 alpha:1.0];
}

- (void)setStatus:(NSString *)text color:(UIColor *)color
{
    dispatch_async(dispatch_get_main_queue(), ^{
        self.statusLabel.text = text;
        if (color) self.statusLabel.textColor = color;
    });
}

// 辅助触控（小白点）：一键开 / 关；顶层菜单只有「主屏幕」；常驻守护强制保持，不让系统改回去
- (void)updateATTitle:(BOOL)on
{
    self.atButton.backgroundColor = on ? [UIColor colorWithRed:0.20 green:0.55 blue:0.40 alpha:1.0]
                                       : [UIColor colorWithRed:0.30 green:0.33 blue:0.40 alpha:1.0];
    [self.atButton setTitle:(on ? @"辅助触控：开 · 已强制保持（点一下关）"
                               : @"辅助触控：关 · 已强制保持（点一下开）")
                   forState:UIControlStateNormal];
}

- (void)refreshATState
{
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSString *helper = [[NSBundle mainBundle].bundlePath stringByAppendingPathComponent:@"TimeSyncHelper"];
        NSString *warm = @"";
        runRootHelper(helper, @[@"at", @"autostart"], &warm);   // 每次启动把守护重新拉起来（App 升级后路径会变）
        NSString *out = @"";
        runRootHelper(helper, @[@"at", @"status"], &out);
        BOOL on = [out containsString:@"at=1"];
        dispatch_async(dispatch_get_main_queue(), ^{ [self updateATTitle:on]; });
    });
}

- (void)toggleAT:(id)sender
{
    if (self.atBusy) return;
    self.atBusy = YES;
    dispatch_async(dispatch_get_main_queue(), ^{
        self.atButton.enabled = NO;
        [self.atButton setTitle:@"正在切换…" forState:UIControlStateNormal];
    });
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSString *helper = [[NSBundle mainBundle].bundlePath stringByAppendingPathComponent:@"TimeSyncHelper"];
        NSString *cur = @"", *res = @"", *chk = @"";
        runRootHelper(helper, @[@"at", @"status"], &cur);
        BOOL wasOn = [cur containsString:@"at=1"];
        int rc = runRootHelper(helper, @[@"at", wasOn ? @"off" : @"on"], &res);
        runRootHelper(helper, @[@"at", @"status"], &chk);
        BOOL nowOn = [chk containsString:@"at=1"];
        BOOL dotUp = [res containsString:@"dot_running=1"];
        dispatch_async(dispatch_get_main_queue(), ^{
            self.atBusy = NO;
            self.atButton.enabled = YES;
            [self updateATTitle:nowOn];
            BOOL ok = (nowOn != wasOn) && (rc == 0);
            self.statusLabel.textColor = ok ? [UIColor colorWithRed:0.55 green:0.95 blue:0.68 alpha:1.0]
                                            : [UIColor colorWithRed:1.0 green:0.45 blue:0.45 alpha:1.0];
            NSString *line1 = nowOn ? (dotUp ? @"辅助触控：已开启" : @"辅助触控：已开启（小白点正在加载）")
                                    : @"辅助触控：已关闭";
            NSString *line2 = ok ? @"守护运行中，系统改不回去" : @"没生效，再点一次";
            self.statusLabel.text = [NSString stringWithFormat:@"%@\n%@", line1, line2];
        });
    });
}

// 手动注销（重启 SpringBoard）：让刚写入的时区 / 24 小时制 / 自动锁屏立刻按新值走
- (void)respringNow:(id)sender
{
    dispatch_async(dispatch_get_main_queue(), ^{
        self.respringButton.enabled = NO;
        self.syncButton.enabled = NO;
        self.statusLabel.textColor = [UIColor colorWithWhite:0.85 alpha:1.0];
        self.statusLabel.text = @"正在注销（重启桌面）…";
    });
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSString *helper = [[NSBundle mainBundle].bundlePath stringByAppendingPathComponent:@"TimeSyncHelper"];
        NSString *out = @"";
        int rc = runRootHelper(helper, @[@"respring"], &out);
        NSString *clean = [out stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        dispatch_async(dispatch_get_main_queue(), ^{
            self.respringButton.enabled = YES;
            self.syncButton.enabled = YES;
            if (rc == 0) {
                self.statusLabel.textColor = [UIColor colorWithRed:0.55 green:0.95 blue:0.68 alpha:1.0];
                self.statusLabel.text = @"已注销，桌面马上重载 ✓";
            } else {
                self.statusLabel.textColor = [UIColor colorWithRed:1.0 green:0.45 blue:0.45 alpha:1.0];
                self.statusLabel.text = [NSString stringWithFormat:@"注销失败 rc=%d\n%@", rc, clean.length ? clean : @""];
            }
        });
    });
}

- (void)syncNow:(id)sender
{
    if (self.syncing) return;
    self.syncing = YES;
    dispatch_async(dispatch_get_main_queue(), ^{
        self.syncButton.enabled = NO;
        self.statusLabel.textColor = [UIColor colorWithWhite:0.85 alpha:1.0];
        self.statusLabel.text = @"正在获取正确时间…";
        [self.window.rootViewController.view endEditing:YES];
    });
    NSString *server = self.serverField.text.length ? self.serverField.text : @"";
    [[NSUserDefaults standardUserDefaults] setObject:server forKey:@"time_server"];
    [[NSUserDefaults standardUserDefaults] synchronize];

    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        double epoch = 0;
        NSString *source = @"";
        // 1) HTTP Date（纯 TCP，不依赖系统时间与证书，通常最快）
        NSArray *httpHosts = @[@"www.baidu.com", @"www.apple.com", @"www.cloudflare.com"];
        for (NSString *h in httpHosts) {
            epoch = httpDateQuery(h, 1.8);
            if (epoch > 0) { source = [@"HTTP Date " stringByAppendingString:h]; break; }
        }
        // 2) NTP（公网）
        if (epoch <= 0) {
            NSArray *ntpHosts = @[@"ntp.aliyun.com", @"ntp.tencent.com", @"time.apple.com", @"cn.pool.ntp.org"];
            for (NSString *h in ntpHosts) {
                epoch = ntpQuery(h, 1.2);
                if (epoch > 0) { source = [@"NTP " stringByAppendingString:h]; break; }
            }
        }
        // 3) 投屏电脑授时服务
        if (epoch <= 0) {
            epoch = localServerQuery(server, 1.5);
            if (epoch > 0) source = [@"投屏电脑 " stringByAppendingString:server];
        }

        if (epoch <= 0) {
            // 时间没取到也照样把时区/24 小时制/语言/地区刷成中国，不用再去设置里手改
            NSString *helper0 = [[NSBundle mainBundle].bundlePath stringByAppendingPathComponent:@"TimeSyncHelper"];
            BOOL wasCN = tzIsChina();
            BOOL wasLock = autoLockIsNever();
            NSString *tzOut = @"";
            if (!wasCN || !wasLock) {
                runRootSetTimezone(helper0, &tzOut);
                usleep(300000);
            }
            BOOL tzNow = tzIsChina();
            BOOL lockNow = autoLockIsNever();
            NSString *tzLine = wasCN ? @"时区：中国 ✓"
                                     : (tzNow ? @"时区：已改为中国 ✓"
                                              : @"时区：写入失败（仍是外区时区）");
            NSMutableString *failMsg = [NSMutableString stringWithFormat:
                @"对时失败：没取到网络时间\n%@\n自动锁屏：%@\n竖排锁定：%@\n音量：最低 + 静音\n可在下方填写投屏电脑授时地址后重试",
                tzLine, lockNow ? @"永不（已启用）" : @"写入失败", orientationLockOn() ? @"开（已锁定）" : @"未打开"];
            if (!tzNow) {
                NSString *clean0 = [tzOut stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                if (clean0.length > 0) [failMsg appendFormat:@"\n%@", clean0];
            }
            [self setStatus:failMsg color:[UIColor colorWithRed:1.0 green:0.45 blue:0.45 alpha:1.0]];
            dispatch_async(dispatch_get_main_queue(), ^{
                self.syncing = NO;
                self.syncButton.enabled = YES;
                [self refreshNow];
            });
            return;
        }

        double now = [[NSDate date] timeIntervalSince1970];
        BOOL alreadyAccurate = (fabs(now - epoch) < 2.0);

        // 每次都对时并顺便写入 24 小时制（时间已准确时也会执行，保证 24 小时制生效）
        NSString *helper = [[NSBundle mainBundle].bundlePath stringByAppendingPathComponent:@"TimeSyncHelper"];
        NSString *out = @"";
        int st = runRootSetTime(helper, [NSString stringWithFormat:@"%.0f", epoch], &out);
        usleep(300000);
        time_t after = time(NULL);
        BOOL ok = (labs((long)(after - (time_t)epoch)) < 5);
        // helper 的 set 分支已顺手写中国时区；万一没生效（符号链接被占等）再单独补一次
        if (!tzIsChina()) {
            NSString *outTz = @"";
            runRootSetTimezone(helper, &outTz);
            usleep(200000);
        }
        BOOL tzOK = tzIsChina();
        BOOL lockOK = autoLockIsNever();
        BOOL oriOK = orientationLockOn();
        NSMutableString *msg = [NSMutableString stringWithFormat:@"%@\n来源：%@\n目标：%@\n手机：%@\n时区：%@ %@\n24 小时制 · 简体中文 · 中国地区\n自动锁屏：%@\n竖排锁定：%@\n音量：最低 + 静音",
                                ok ? (alreadyAccurate ? @"时间已准确 ✓" : @"对时成功 ✓") : @"对时未生效 ✗", source,
                                formatTime((time_t)epoch), formatTime(after),
                                tzDesc(), tzOK ? @"" : @"（写入失败，仍是外区时区）",
                                lockOK ? @"永不（已启用）" : @"写入失败",
                                oriOK ? @"开（已锁定）" : @"未打开"];
        if (!ok) {
            NSString *clean = [out stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
            if (clean.length > 0) [msg appendFormat:@"\n%@", clean];
        }
        [self setStatus:msg color:ok ? [UIColor colorWithRed:0.55 green:0.95 blue:0.68 alpha:1.0] : [UIColor colorWithRed:1.0 green:0.45 blue:0.45 alpha:1.0]];
        dispatch_async(dispatch_get_main_queue(), ^{
            self.syncing = NO;
            self.syncButton.enabled = YES;
            [self refreshNow];
        });
    });
}

@end

int main(int argc, char *argv[])
{
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass([AppDelegate class]));
    }
}