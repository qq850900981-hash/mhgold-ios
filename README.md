# 梦幻金币 iOS 版（1.0.17）

安卓版的 iOS 版，界面、功能、数据结构与安卓 v1.0.17 完全一致。

## 结构

```
ios-shell/
├─ Sources/App.swift        原生壳：WKWebView + 本机 HTTP 服务（静态页面 + 请求转发）
├─ web/                     页面本体（与安卓版同源，只多了 ios-prep.js / ios-patch.js）
├─ Info.plist               允许明文 HTTP、允许访问局域网、竖屏
├─ project.yml              XcodeGen 工程描述（无需手写 pbxproj）
└─ .github/workflows/build-ipa.yml   GitHub Actions 自动出未签名 ipa
```

## 网络是怎么走的

iOS 网页里没有"同步原生 HTTP"，而页面逻辑是同步取数据的。所以壳内起了一个本机小服务：

- 页面里的请求 → `http://127.0.0.1:18080/...`（同步 XHR，同源，不触发跨域）
- 本机服务按请求头 `X-Target`（就是设置页里填的后台地址）转发到真实后台，原样回传
- 群控 WebSocket 不走代理，页面直接从后台地址拼 `ws://主机:9000/UserAdminControl` 直连

改后端地址、账号密码都在 App 内的设置页，跟安卓一样。

## 出 ipa（需要 macOS，走 GitHub Actions）

本机是 Windows，编不了 iOS。用 GitHub 的免费 macOS 机器出包：

1. 在 GitHub 新建一个空仓库（Private 也行）
2. 把本目录**里面的所有内容**（含 `.github` 文件夹）作为仓库根上传
3. 打开仓库 → Actions → 左侧 `build-ipa` → Run workflow
4. 跑完（约 5~8 分钟）在本次运行页面底部下载 `MHGold-unsigned-ipa`，里面是 `MHGold-unsigned.ipa`

## 装到 iPhone

1. 把 `MHGold-unsigned.ipa` 交给你的企业签名服务（上传 ipa + 填 bundle id `com.mh.gold`）
2. 拿到签名后的安装链接，用 iPhone 的 **Safari** 打开安装
3. 装完去 设置 → 通用 → VPN与设备管理，信任对应描述文件
4. 首次打开 App 会弹"允许访问本地网络"，必须点允许，否则连不上后台

## 说明

- bundle id 固定 `com.mh.gold`，版本 1.0.17（Build 18），企业签名换 bundle id 时同步改 `project.yml`
- 掉签后 App 打不开，重新签名安装即可，数据在 App 里（localStorage），重装会清空，账号密码需要重填
- 设置页的"退出App"在 iOS 上是空操作（苹果不允许程序自杀），按 Home 退出即可
