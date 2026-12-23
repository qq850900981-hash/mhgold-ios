// 投屏对时 - 独立 iOS 授时模块
// 自动从 NTP / HTTP Date / 电脑投屏授时服务取时间，并通过 root helper 设置系统时间
#import <UIKit/UIKit.h>
#import <Foundation/Foundation.h>
#import <CoreLocation/CoreLocation.h>
#import <sys/time.h>
#import <sys/socket.h>
#import <netdb.h>
#import <arpa/inet.h>
#import <unistd.h>
#include <stdlib.h>
#include <sys/wait.h>
#import <spawn.h>
#import <errno.h>
#import <string.h>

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
static int runRootSetTime(NSString *helperPath, NSString *epochString, NSString **output)
{
    const char *path = helperPath.UTF8String;
    char *args[4];
    args[0] = strdup(path);
    args[1] = strdup("set");
    args[2] = strdup(epochString.UTF8String);
    args[3] = NULL;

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
        for (int i = 0; i < 3; i++) free(args[i]);
        close(outPipe[0]);
        if (output) *output = [NSString stringWithFormat:@"posix_spawn 失败 errno=%d (%s)", err, strerror(err)];
        return err;
    }

    NSMutableData *outData = [NSMutableData data];
    char buf[512];
    ssize_t n;
    while ((n = read(outPipe[0], buf, sizeof(buf))) > 0) {
        [outData appendBytes:buf length:n];
    }
    close(outPipe[0]);

    int status = -1;
    waitpid(pid, &status, 0);
    for (int i = 0; i < 3; i++) free(args[i]);

    if (output) {
        NSString *s = [[NSString alloc] initWithData:outData encoding:NSUTF8StringEncoding];
        *output = s ?: @"";
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

@interface AppDelegate : UIResponder <UIApplicationDelegate, CLLocationManagerDelegate>
@property (strong, nonatomic) UIWindow *window;
@property (strong, nonatomic) UILabel *nowLabel;
@property (strong, nonatomic) UILabel *statusLabel;
@property (strong, nonatomic) UITextField *serverField;
@property (strong, nonatomic) UIButton *syncButton;
@property (strong, nonatomic) NSTimer *timer;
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
    if (!self.syncing) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.3 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            [self syncNow:nil];
        });
    }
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

    UILabel *hint = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 22)];
    hint.text = @"自动从网络或投屏电脑获取时间并校准";
    hint.textColor = [UIColor colorWithWhite:0.65 alpha:1.0];
    hint.font = [UIFont systemFontOfSize:14];
    hint.textAlignment = NSTextAlignmentCenter;
    [view addSubview:hint];
    y += 60;

    self.statusLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 100)];
    self.statusLabel.textColor = [UIColor colorWithRed:0.55 green:0.95 blue:0.68 alpha:1.0];
    self.statusLabel.font = [UIFont systemFontOfSize:17];
    self.statusLabel.numberOfLines = 0;
    self.statusLabel.textAlignment = NSTextAlignmentCenter;
    self.statusLabel.text = @"准备对时…";
    [view addSubview:self.statusLabel];
    y += 130;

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

    self.syncButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.syncButton.frame = CGRectMake(20, y, w - 40, 52);
    self.syncButton.backgroundColor = [UIColor colorWithRed:1.0 green:0.78 blue:0.25 alpha:1.0];
    self.syncButton.layer.cornerRadius = 12;
    [self.syncButton setTitle:@"立即对时" forState:UIControlStateNormal];
    [self.syncButton setTitleColor:[UIColor colorWithRed:0.18 green:0.12 blue:0.02 alpha:1.0] forState:UIControlStateNormal];
    self.syncButton.titleLabel.font = [UIFont boldSystemFontOfSize:19];
    [self.syncButton addTarget:self action:@selector(syncNow:) forControlEvents:UIControlEventTouchUpInside];
    [view addSubview:self.syncButton];
    y += 74;

    UILabel *foot = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 70)];
    foot.text = @"优先 HTTP / NTP 授时，自动设置 24 小时制\n简体中文 / 中国地区 · 已开启后台刷新";
    foot.textColor = [UIColor colorWithWhite:0.45 alpha:1.0];
    foot.font = [UIFont systemFontOfSize:12];
    foot.numberOfLines = 0;
    foot.textAlignment = NSTextAlignmentCenter;
    [view addSubview:foot];
}

- (void)refreshNow
{
    self.nowLabel.text = [@"手机时间  " stringByAppendingString:formatTime(time(NULL))];
}

- (void)setStatus:(NSString *)text color:(UIColor *)color
{
    dispatch_async(dispatch_get_main_queue(), ^{
        self.statusLabel.text = text;
        if (color) self.statusLabel.textColor = color;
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
            [self setStatus:@"对时失败：没取到网络时间\n可在下方填写投屏电脑授时地址后重试" color:[UIColor colorWithRed:1.0 green:0.45 blue:0.45 alpha:1.0]];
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
        NSMutableString *msg = [NSMutableString stringWithFormat:@"%@\n来源：%@\n目标：%@\n手机：%@\n24 小时制 · 简体中文 · 中国地区",
                                ok ? (alreadyAccurate ? @"时间已准确 ✓" : @"对时成功 ✓") : @"对时未生效 ✗", source,
                                formatTime((time_t)epoch), formatTime(after)];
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