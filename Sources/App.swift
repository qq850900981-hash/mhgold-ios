import UIKit
import WebKit
import Network
import Speech
import AVFoundation

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        let w = UIWindow(frame: UIScreen.main.bounds)
        w.rootViewController = WebVC()
        w.makeKeyAndVisible()
        window = w
        return true
    }
}

final class WebVC: UIViewController, WKScriptMessageHandler {
    private var server: LocalServer?
    private var web: WKWebView!
    private let port: UInt16 = 18080

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .white

        let cfg = WKWebViewConfiguration()
        cfg.allowsInlineMediaPlayback = true
        cfg.mediaTypesRequiringUserActionForPlayback = []
        cfg.websiteDataStore = .default()

        let ucc = WKUserContentController()
        let prep = "window.__IOS_PROXY = 'http://127.0.0.1:\(port)';"
        ucc.addUserScript(WKUserScript(source: prep,
                                       injectionTime: .atDocumentStart,
                                       forMainFrameOnly: true))
        ucc.add(self, name: "clip")
        ucc.add(self, name: "voice")
        ucc.add(self, name: "voiceStart")
        ucc.add(self, name: "voiceStop")
        cfg.userContentController = ucc

        web = WKWebView(frame: view.bounds, configuration: cfg)
        web.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        web.scrollView.bounces = false
        if #available(iOS 11.0, *) {
            web.scrollView.contentInsetAdjustmentBehavior = .never
        }
        web.isOpaque = false
        web.backgroundColor = .clear
        view.addSubview(web)

        server = LocalServer(port: port)
        server?.start()

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self = self, let u = URL(string: "http://127.0.0.1:\(self.port)/index.html") else { return }
            self.web.load(URLRequest(url: u))
        }
    }

    override var preferredStatusBarStyle: UIStatusBarStyle { .darkContent }
    override var prefersHomeIndicatorAutoHidden: Bool { false }

    // MARK: - 剪贴板读取（收货文本粘贴）

    private func js(_ code: String) {
        DispatchQueue.main.async { [weak self] in
            self?.web?.evaluateJavaScript(code, completionHandler: nil)
        }
    }

    private static func jsLiteral(_ s: String) -> String {
        let data = (try? JSONSerialization.data(withJSONObject: [s], options: [])) ?? Data()
        let arr = String(data: data, encoding: .utf8) ?? "[\"\"]"
        return String(arr.dropFirst().dropLast())
    }


    // MARK: - 语音识别（按住说话，松手出结果）

    private var engine: AVAudioEngine?
    private var recReq: SFSpeechAudioBufferRecognitionRequest?
    private var recTask: SFSpeechRecognitionTask?
    private var lastText = ""
    private var sent = false
    private var holdTimer: DispatchWorkItem?
    private let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "zh-CN"))

    private func holdStart() {
        SFSpeechRecognizer.requestAuthorization { [weak self] st in
            guard let self = self else { return }
            guard st == .authorized else {
                self.js("window.voiceCb&&window.voiceCb('','没给语音识别权限')")
                return
            }
            AVAudioSession.sharedInstance().requestRecordPermission { ok in
                guard ok else {
                    self.js("window.voiceCb&&window.voiceCb('','没给麦克风权限')")
                    return
                }
                DispatchQueue.main.async { self.beginRecog() }
            }
        }
    }

    private func holdStop() {
        recReq?.endAudio()
        /* 松手后等最终结果，最多 1.2 秒，超时就把已经听到的交出去 */
        let w = DispatchWorkItem { [weak self] in
            guard let self = self, !self.sent else { return }
            self.finishVoice(self.lastText)
        }
        holdTimer?.cancel()
        holdTimer = w
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.2, execute: w)
    }

    private func finishVoice(_ t: String) {
        guard !sent else { return }
        sent = true
        holdTimer?.cancel()
        holdTimer = nil
        js("window.voiceCb&&window.voiceCb(" + WebVC.jsLiteral(t) + ",'')")
        endVoice()
    }

    private func endVoice() {
        holdTimer?.cancel()
        holdTimer = nil
        recTask?.cancel()
        recTask = nil
        if let e = engine, e.isRunning { e.stop() }
        engine?.inputNode.removeTap(onBus: 0)
        engine = nil
        recReq?.endAudio()
        recReq = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    private func beginRecog() {
        endVoice()
        sent = false
        lastText = ""
        guard let rec = recognizer, rec.isAvailable else {
            js("window.voiceCb&&window.voiceCb('','这台机器语音识别不可用')")
            return
        }
        do {
            let sess = AVAudioSession.sharedInstance()
            try sess.setCategory(.record, mode: .measurement, options: .duckOthers)
            try sess.setActive(true, options: .notifyOthersOnDeactivation)
            let req = SFSpeechAudioBufferRecognitionRequest()
            req.shouldReportPartialResults = true
            recReq = req
            let e = AVAudioEngine()
            engine = e
            let input = e.inputNode
            input.installTap(onBus: 0, bufferSize: 1024, format: input.outputFormat(forBus: 0)) { buf, _ in
                req.append(buf)
            }
            e.prepare()
            try e.start()
            recTask = rec.recognitionTask(with: req) { [weak self] result, err in
                guard let self = self else { return }
                if let r = result {
                    let t = r.bestTranscription.formattedString
                    if !t.isEmpty {
                        self.lastText = t
                        self.js("window.voicePartial&&window.voicePartial(" + WebVC.jsLiteral(t) + ")")
                    }
                    if r.isFinal && !self.sent {
                        DispatchQueue.main.async { self.finishVoice(self.lastText) }
                    }
                }
                if err != nil && !self.sent {
                    let t = self.lastText
                    DispatchQueue.main.async {
                        if t.isEmpty { self.finishVoice("") } else { self.finishVoice(t) }
                    }
                }
            }
        } catch {
            js("window.voiceCb&&window.voiceCb('','麦克风启动失败')")
        }
    }

    func userContentController(_ userContentController: WKUserContentController,
                               didReceive message: WKScriptMessage) {
        if message.name == "voiceStart" { holdStart(); return }
        if message.name == "voiceStop" { holdStop(); return }
        if message.name == "voice" { holdStart(); return }
        guard message.name == "clip" else { return }
        let s = UIPasteboard.general.string ?? ""
        js("window.__clip && window.__clip(" + WebVC.jsLiteral(s) + ")")
    }
}

// MARK: - 本机 HTTP 服务（静态页面 + 同步代理）

final class LocalServer {
    private let port: UInt16
    private var listener: NWListener?
    private let webRoot: URL
    private let queue = DispatchQueue(label: "local.server", qos: .userInitiated, attributes: .concurrent)

    init(port: UInt16) {
        self.port = port
        self.webRoot = Bundle.main.url(forResource: "web", withExtension: nil) ?? Bundle.main.bundleURL
    }

    func start() {
        guard let p = NWEndpoint.Port(rawValue: port) else { return }
        let params = NWParameters.tcp
        params.allowLocalEndpointReuse = true
        do {
            let l = try NWListener(using: params, on: p)
            l.newConnectionHandler = { [weak self] conn in
                guard let self = self else { return }
                conn.start(queue: self.queue)
                self.read(conn, buf: Data())
            }
            l.start(queue: queue)
            listener = l
        } catch {
            NSLog("listen fail: \(error)")
        }
    }

    private func read(_ conn: NWConnection, buf: Data) {
        conn.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] data, _, done, err in
            guard let self = self else { conn.cancel(); return }
            var b = buf
            if let d = data { b.append(d) }
            if let r = b.range(of: Data("\r\n\r\n".utf8)) {
                let headData = b.subdata(in: 0..<r.lowerBound)
                let head = String(data: headData, encoding: .utf8) ?? ""
                let lines = head.components(separatedBy: "\r\n")
                var clen = 0
                var headers: [String: String] = [:]
                for l in lines.dropFirst() {
                    let kv = l.split(separator: ":", maxSplits: 1, omittingEmptySubsequences: false)
                    if kv.count == 2 {
                        let k = kv[0].trimmingCharacters(in: .whitespaces).lowercased()
                        let v = kv[1].trimmingCharacters(in: .whitespaces)
                        headers[k] = v
                        if k == "content-length" { clen = Int(v) ?? 0 }
                    }
                }
                let start = r.upperBound
                let need = start + clen
                if b.count < need {
                    self.read(conn, buf: b)
                    return
                }
                let body = clen > 0 ? b.subdata(in: start..<need) : Data()
                let rest = b.count > need ? b.subdata(in: need..<b.count) : Data()
                let close = (headers["connection"] ?? "").lowercased().contains("close")
                self.route(conn, request: lines.first ?? "", headers: headers, body: body, rest: rest, close: close)
                return
            }
            if done || err != nil { conn.cancel(); return }
            self.read(conn, buf: b)
        }
    }

    private func route(_ conn: NWConnection, request: String, headers: [String: String], body: Data, rest: Data, close: Bool) {
        let parts = request.split(separator: " ")
        guard parts.count >= 2 else { self.reply(conn, code: 400, body: Data(), type: "text/plain", rest: rest, close: close); return }
        let method = String(parts[0])
        var path = String(parts[1])
        if path.hasPrefix("/__ping") {
            self.reply(conn, code: 200, body: Data("ok".utf8), type: "text/plain", rest: rest, close: close)
            return
        }
        if method == "POST" {
            self.proxy(conn, path: path, headers: headers, body: body, rest: rest, close: close)
            return
        }
        if let q = path.firstIndex(of: "?") { path = String(path[..<q]) }
        if path == "/" { path = "/index.html" }
        let name = path.hasPrefix("/") ? String(path.dropFirst()) : path
        let file = webRoot.appendingPathComponent(name)
        guard let data = try? Data(contentsOf: file) else {
            self.reply(conn, code: 404, body: Data("404".utf8), type: "text/plain; charset=utf-8", rest: rest, close: close)
            return
        }
        self.reply(conn, code: 200, body: data, type: LocalServer.mime(name), rest: rest, close: close)
    }

    private func proxy(_ conn: NWConnection, path: String, headers: [String: String], body: Data, rest: Data, close: Bool) {
        var target = headers["x-target"] ?? ""
        if target.isEmpty { target = "http://192.25.102.45:9090" }
        if !target.hasPrefix("http://") && !target.hasPrefix("https://") { target = "http://" + target }
        guard let base = URL(string: target),
              let url = URL(string: path, relativeTo: base)?.absoluteURL else {
            self.reply(conn, code: 502, body: Data("##ERR##目标地址无效".utf8), type: "text/plain; charset=utf-8", rest: rest, close: close)
            return
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 55
        req.httpBody = body
        req.setValue(headers["content-type"] ?? "application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("XMLHttpRequest", forHTTPHeaderField: "X-Requested-With")
        if let tk = headers["token"], !tk.isEmpty {
            if tk.hasPrefix("Bearer ") { req.setValue(tk, forHTTPHeaderField: "Authorization") }
            else { req.setValue(tk, forHTTPHeaderField: "token") }
        }

        let sem = DispatchSemaphore(value: 0)
        var out = Data()
        var code = 200
        var netErr = ""
        let task = URLSession.shared.dataTask(with: req) { d, r, err in
            if let d = d { out = d }
            if let h = r as? HTTPURLResponse { code = h.statusCode }
            if let err = err, d == nil { netErr = err.localizedDescription }
            sem.signal()
        }
        task.resume()
        let ok = sem.wait(timeout: .now() + 60) == .success
        if !ok {
            self.reply(conn, code: 504, body: Data("##ERR##请求超时".utf8), type: "text/plain; charset=utf-8", rest: rest, close: close)
            return
        }
        if !netErr.isEmpty && out.isEmpty {
            self.reply(conn, code: 502, body: Data("##ERR##".utf8) + Data(netErr.utf8), type: "text/plain; charset=utf-8", rest: rest, close: close)
            return
        }
        self.reply(conn, code: 200, body: out, type: "application/json; charset=utf-8", rest: rest, close: close)
    }

    private func reply(_ conn: NWConnection, code: Int, body: Data, type: String, rest: Data, close: Bool) {
        let connHdr = close ? "close" : "keep-alive"
        let head = "HTTP/1.1 \(code) OK\r\nContent-Type: \(type)\r\nContent-Length: \(body.count)\r\nCache-Control: no-store\r\nAccess-Control-Allow-Origin: *\r\nConnection: \(connHdr)\r\n\r\n"
        var out = Data(head.utf8)
        out.append(body)
        conn.send(content: out, contentContext: .defaultMessage, isComplete: false,
                  completion: .contentProcessed { [weak self] _ in
            guard let self = self else { conn.cancel(); return }
            if close {
                conn.cancel()
            } else {
                /* 保持长连接继续读下一个请求，避免 WebKit 复用已关闭连接时报网络错误 */
                self.read(conn, buf: rest)
            }
        })
    }

    private static func mime(_ name: String) -> String {
        let lower = name.lowercased()
        if lower.hasSuffix(".html") { return "text/html; charset=utf-8" }
        if lower.hasSuffix(".js") { return "application/javascript; charset=utf-8" }
        if lower.hasSuffix(".css") { return "text/css; charset=utf-8" }
        if lower.hasSuffix(".json") { return "application/json; charset=utf-8" }
        if lower.hasSuffix(".png") { return "image/png" }
        if lower.hasSuffix(".jpg") || lower.hasSuffix(".jpeg") { return "image/jpeg" }
        if lower.hasSuffix(".svg") { return "image/svg+xml" }
        if lower.hasSuffix(".woff2") { return "font/woff2" }
        return "application/octet-stream"
    }
}
