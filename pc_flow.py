# -*- coding: utf-8 -*-
"""梦幻投屏金币版 · 一键连流程远程脚本（云端热载入，改完推送几秒内生效，不用打包）

机制：本文件在 ui_tweak 模块命名空间里 exec。定义/覆盖同名函数即可接管一键连流程的识别与操作。
推送：把本文件更新到 github qq850900981-hash/mhgold-ios main 分支的 pc_flow.py
（或大屏面板日志框上方点「流程同步」立刻拉取）。
必须保留 FLOW_VER；载入只覆盖变化的函数，脚本出错自动保留旧版。
"""
import re as _flow_re

FLOW_VER = "2026-12-23e"

if not callable(globals().get("_flow_orig_quick_login_page")):
    _flow_orig_quick_login_page = _ocr_is_quick_login_page
if not callable(globals().get("_flow_orig_login_state_q")):
    _flow_orig_login_state_q = _ocr_login_state_q


def _flow_ocr_text(img, full=False):
    """OCR 文字：full=False 只读 clean OCR（裁切区）；full=True 再并上全屏 OCR。"""
    out = []
    fns = ("_clean_ocr_q", "_aux_ocr_q") if full else ("_clean_ocr_q",)
    for fn in fns:
        try:
            for it in (globals()[fn](img) or []):
                out.append(str(it.get("text") or ""))
        except Exception:
            pass
    return "".join(out).replace(" ", "").replace("\u3000", "")


def _flow_saved_account_login(img):
    """已记账号的「账号登录页」：梦幻西游 logo + 上次登录 + 红色「登录」+ 底部「其他账号登录」。
    与带红色易头像的快速登录页不同：头像是青绿色图标、账号是掩码（167****3858）。"""
    try:
        txt = _flow_ocr_text(img, False)
    except Exception:
        return False
    if ("其他账号登录" in txt) and (
            ("上次登录" in txt) or bool(_flow_re.search(r"\d{3}\*+\d{3,4}", txt))):
        return True
    # clean OCR 裁切区（y 0.20~0.86）可能裁掉底部按钮：页面像登录页时再用全屏 OCR 看一次
    if ("登录" not in txt) and ("账号" not in txt):
        return False
    try:
        txt2 = _flow_ocr_text(img, True)
    except Exception:
        return False
    return ("其他账号登录" in txt2) and (
        ("上次登录" in txt2) or bool(_flow_re.search(r"\d{3}\*+\d{3,4}", txt2)))


def _ocr_is_quick_login_page(img):
    """快速登录页：原红色易头像判定，外加已记账号的账号登录页（同样点「其他账号登录」进下一步）。"""
    try:
        if _flow_orig_quick_login_page(img):
            return True
    except Exception:
        pass
    try:
        return _flow_saved_account_login(img)
    except Exception:
        return False


# ==================== 登录安全验证页（要发送6位验证码） ====================
def _flow_is_verify_code_page(img):
    """「登录安全验证」页：账号存在安全风险…发送 909174 至 1069…（立即发送 / 已发送）。
    注意它不是「当前设备有风险」页（那种页面文字是“当前设备有风险/其他设备登录”，没有“安全风险”+“发送”）。"""
    def _hit(t):
        return ("登录安全验证" in t) or (("安全风险" in t) and ("发送" in t))
    try:
        t = _flow_ocr_text(img, False)
    except Exception:
        t = ""
    if _hit(t):
        return True
    # clean OCR 裁切区没框到正文时，页面像登录/验证页才用全屏 OCR 再确认一次
    if ("验证" in t) or ("发送" in t) or ("安全" in t) or ("客服" in t):
        try:
            if _hit(_flow_ocr_text(img, True)):
                return True
        except Exception:
            pass
    return False


def _flow_verify_code_step(w, stop_fn=None, status_fn=None, attempts=3):
    """登录安全验证（6位验证码）页：识别投屏上的6位验证码 → 填侧栏六位框 → 发送 → 等发送成功 → 点投屏「已发送」。"""
    def _st(s):
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass
        _log("flow verify %s" % s)

    for i in range(max(1, int(attempts or 1))):
        try:
            if stop_fn is not None and stop_fn():
                return False
        except Exception:
            pass
        info = None
        try:
            info = _ocr_verify_screen(w)
        except Exception:
            info = None
        code = str((info or {}).get("code") or "")
        _st("验证码页：识别到%s，自动发送（第%d次）" % (code or "?", i + 1))
        ok = False
        try:
            ok = bool(_verify_auto_worker(w, stop_fn, status_fn, True))
        except Exception as e:
            _log("flow verify worker err %r" % (e,))
        try:
            _time.sleep(0.8)
        except Exception:
            pass
        if ok:
            info2 = None
            try:
                info2 = _ocr_verify_screen(w)
            except Exception:
                info2 = None
            if not (info2 or {}).get("code"):
                _st("验证码页：已发送并离开该页")
                return True
            try:
                _verify_tap_sent_retry(w, status_fn, 2)
            except Exception:
                pass
            try:
                _time.sleep(0.8)
            except Exception:
                pass
            try:
                info3 = _ocr_verify_screen(w)
            except Exception:
                info3 = None
            if not (info3 or {}).get("code"):
                _st("验证码页：补点已发送后已离开该页")
                return True
        try:
            _time.sleep(0.6)
        except Exception:
            pass
    return False


def _ocr_login_state_q(img):
    """登录流程界面识别：先走原判定；把「登录安全验证（发6位验证码）页」单独认成 verify_code，
    避免被“设备有风险”误判成 device_risk 直接停掉。"""
    st = _flow_orig_login_state_q(img)
    if st in ("device_risk", "unknown", "safe_verify", "tips", "in_game", "menu"):
        try:
            if _flow_is_verify_code_page(img):
                return "verify_code"
        except Exception:
            pass
    return st


try:
    _LOGIN_STATE_CN = dict(_LOGIN_STATE_CN)
    _LOGIN_STATE_CN["verify_code"] = "登录安全验证页（发6位验证码）"
except Exception:
    pass


# ==================== 覆盖后的流程（原函数拷贝 + verify_code 分支） ====================
def _prepare_email_password_page(w, stop_fn=None, status_fn=None, timeout=28.0):
    """识别当前界面并继续走到邮箱账号密码页：
    标题页→右上角用户→用户中心→切换账号→快速登录页点「其他账号登录」→
    其他账号页勾选协议→点「网易邮箱」→（协议弹窗同意并登录）→邮箱账号密码页；
    若当前已经在其中任一后续界面，就从该界面开始继续。"""
    def _st(s):
        _log("prep[login] %s" % s)
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    def _stop():
        return stop_fn is not None and stop_fn()

    def _tapf(fx, fy):
        img = _dev_shot_image(w)
        sw, sh = (img.width(), img.height()) if img is not None else (736, 414)
        _tap_screen_xy(w, fx * sw, fy * sh, sw, sh)
        _time.sleep(0.12)

    try:
        from PySide6.QtGui import QImage
        t0 = _time.monotonic()
        last_tap = {}
        agree_checked = False
        _last_state = [None]
        _none_n = 0
        def _can_tap(key, gap=2.2):
            now = _time.monotonic()
            if now - last_tap.get(key, 0.0) < gap:
                return False
            last_tap[key] = now
            return True
        while _time.monotonic() - t0 < max(4.0, float(timeout or 28.0)):
            if _stop():
                return False
            img = _dev_shot_image(w)
            if img is None:
                _none_n += 1
                if _none_n == 5:
                    _st("取设备截图失败，重试中…")
                _time.sleep(0.35)
                continue
            _none_n = 0
            qimg = img.convertToFormat(QImage.Format_RGB888)
            state = _ocr_login_state_q(qimg)
            if state != _last_state[0]:
                _last_state[0] = state
                _st("当前界面：%s" % _login_state_cn(state))
            if state == "email_pw":
                return True
            if state == "verify_code":
                _st("当前停在登录安全验证页（要发6位验证码），自动识别→发送→已发送")
                _flow_verify_code_step(w, stop_fn, status_fn)
                _time.sleep(0.9)
                continue
            # 异常/设备类界面：不在这里硬等，立刻交回调用方按当前界面转异常账号流程（识别到哪就从哪续做）
            if state == "device_risk":
                _st("出现「当前设备有风险」页面＝设备问题，已停止")
                return False
            if state in ("face", "safe_verify"):
                _st("当前停在%s（异常账号界面），转异常账号处理" % _login_state_cn(state))
                return False
            if state == "tips" and _ocr_tips_is_abnormal_q(qimg):
                _st("当前停在温馨提示弹窗（异常账号界面），转异常账号处理")
                return False
            if state in ("settings", "logout_confirm"):
                # 设置页/确认登出弹窗：按登出流程点下去（这里只负责把账号切出，之后识别到哪个界面再从哪继续）
                if state == "settings":
                    if _can_tap("prep_settings_switch", 2.2):
                        _st("系统设置页：点切换账号")
                        _tapf(0.290, 0.860)
                else:
                    if _can_tap("prep_logout_yes", 2.2):
                        _st("确认登出：点登出")
                        _tapf(0.583, 0.574)
                _time.sleep(0.6)
                continue
            if state == "title":
                # 标题页：一律点「用户」→切换账号，不点「登录游戏」
                cnt = int(last_tap.get("_title_n", 0) or 0) + 1
                last_tap["_title_n"] = cnt
                if _can_tap("title_act", 2.0):
                    if _title_page_action(w, qimg) == "user":
                        _st("标题页：点「用户」→切换账号")
                    elif cnt > 3:
                        _tapf(0.943, 0.082)
                _time.sleep(0.55)
                continue
            if state == "user_center":
                # 用户中心（截图2）：点右上角「切换账号」
                if _can_tap("uc_switch", 2.2):
                    _st("用户中心：点切换账号")
                    _tapf(0.764, 0.316)
                _time.sleep(0.55)
                continue
            if state == "phone_login":
                # 手机号登录页（+86/下一步）：就停在这个界面，直接从本页的「网易邮箱」进邮箱账号密码页，
                # 不回退到快速登录页/其他账号登录页
                now = _time.monotonic()
                if not agree_checked:
                    agree_checked = True
                    last_tap["other_netease"] = now
                    if _ocr_agree_box_checked_q(qimg):
                        _st("用户协议已勾选，跳过")
                    else:
                        _st("勾选用户协议")
                        _tapf(0.361, 0.737)
                        _time.sleep(0.35)
                    _st("点网易邮箱")
                    _tapf(0.478, 0.671)
                    _time.sleep(0.7)
                    continue
                if _can_tap("other_netease", 2.2):
                    _st("点网易邮箱")
                    _tapf(0.478, 0.671)
                _time.sleep(0.7)
                continue
            if state == "quick_login":
                agree_checked = False
                if _can_tap("quick_other", 2.2):
                    _st("点其他账号登录")
                    _tp = _ocr_find_text_center(qimg, "其他账号登录")
                    if _tp is not None:
                        _tap_screen_xy(w, _tp[0] * qimg.width(), _tp[1] * qimg.height(),
                                       qimg.width(), qimg.height())
                        _time.sleep(0.12)
                    else:
                        _tapf(0.501, 0.732)
                _time.sleep(0.6)
                continue
            if state == "other_login":
                now = _time.monotonic()
                if not agree_checked:
                    agree_checked = True
                    last_tap["other_netease"] = now
                    if _ocr_agree_box_checked_q(qimg):
                        _st("用户协议已勾选，跳过")
                    else:
                        # 截图2：未勾选时才点「我已详细阅读并同意」，已勾选不能再点否则会取消
                        _st("勾选用户协议")
                        _tapf(0.361, 0.737)
                        _time.sleep(0.35)
                    _st("点网易邮箱")
                    _tapf(0.478, 0.671)
                    _time.sleep(0.7)
                    continue
                if _can_tap("other_netease", 2.2):
                    _st("点网易邮箱")
                    _tapf(0.478, 0.671)
                _time.sleep(0.7)
                continue
            if state in ("tips", "unknown"):
                # 用户协议弹窗：底部红色「同意并登录」按钮
                try:
                    res = _ocr_find_send_btn_rgb(qimg)
                except Exception:
                    res = None
                if res is not None:
                    (bx, by), _box = res
                    if (float(by) / qimg.height()) >= 0.62 and not _ocr_is_email_login_page(qimg):
                        _st("点同意并登录")
                        _tap_screen_xy(w, bx, by, qimg.width(), qimg.height())
                        _time.sleep(1.1)
                        continue
            _time.sleep(0.35)
        _st("等待邮箱账号登录页超时（最后界面：%s）" % _login_state_cn(_last_state[0]))
        return False
    except Exception as e:
        _log("prepare login err %r" % (e,))
        return False


def _clean_nav_to_list(w, stop_fn=None, status_fn=None, timeout=85.0):
    """从当前游戏界面走到账号列表展开状态（标题页/用户中心/切换账号/登录页/游戏内均可）。"""
    def _st(s):
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    def _stop():
        return stop_fn is not None and stop_fn()

    last_tap = {}
    tries = {}

    def _tapf(fx, fy, q):
        now = _time.monotonic()
        if now - float(last_tap.get("any", 0.0) or 0.0) < 0.55:
            _time.sleep(0.2)
            return False
        last_tap["any"] = now
        return _clean_tap_norm(w, fx, fy, q)

    t0 = _time.monotonic()
    while _time.monotonic() - t0 < max(12.0, float(timeout or 85.0)):
        if _stop():
            return None
        q = _clean_q(w)
        if q is None:
            _time.sleep(0.35)
            continue
        try:
            if _clean_list_open_q(q):
                return q
        except Exception:
            pass
        state = _ocr_login_state_q(q)
        key = state
        if state == "phone_login" and _is_phone_login_page(w, q):
            # 停在手机号登录页＝账号列表本来就干净，无需清理，直接跳过
            _st("清理：识别到手机号登录页，无需清理，跳过清理流程")
            return "__phone_login__"
        if state == "verify_code":
            _st("清理：当前停在登录安全验证页（要发6位验证码），自动发送验证码…")
            _flow_verify_code_step(w, stop_fn, status_fn)
            _time.sleep(0.8)
            continue
        if state == "device_risk":
            _st("清理：「当前设备有风险」页面＝设备问题，已停止")
            return "__device_risk__"
        if state == "quick_login":
            tries[key] = tries.get(key, 0) + 1
            if tries[key] <= 1:
                _st("清理：打开账号下拉列表")
            _tapf(0.668, 0.459, q)
            _time.sleep(0.75)
            q2 = _clean_q(w)
            if q2 is not None:
                if _clean_list_open_q(q2):
                    return q2
                items2 = _clean_ocr_q(q2)
                if _clean_find_word(items2, ("添加新账号", "删除记录", "除记录", "完成"), fy0=0.44, fy1=0.90) is not None:
                    return q2
            continue
        if state == "title":
            tries[key] = tries.get(key, 0) + 1
            if tries[key] == 1:
                _st("清理：标题页点「用户」→切换账号")
            if _title_page_action(w, q) != "user":
                _tapf(0.943, 0.082, q)
            _time.sleep(0.85)
            continue
        if state == "user_center":
            _tapf(0.764, 0.316, q)
            _time.sleep(0.65)
            continue
        if state == "settings":
            _tapf(0.290, 0.860, q)
            _time.sleep(0.65)
            continue
        if state == "logout_confirm":
            _tapf(0.583, 0.574, q)
            _time.sleep(0.65)
            continue
        if state in ("in_game", "menu"):
            _st("清理：当前在游戏内，先切出账号…")
            _logout_to_email_login(w, stop_fn=stop_fn, status_fn=status_fn, acct="", timeout=32.0)
            continue
        if state == "email_pw":
            _st("清理：返回账号登录页")
            _tapf(0.298, 0.252, q)
            _time.sleep(0.7)
            continue
        if state == "other_login":
            tries[key] = tries.get(key, 0) + 1
            if tries[key] <= 2:
                _st("清理：返回快速登录页")
                _tapf(0.298, 0.252, q)
                _time.sleep(0.7)
            else:
                _st("清理：关闭其他登录页")
                _tapf(0.702, 0.264, q)
                _time.sleep(0.7)
            continue
        # 未知界面：若停在确认删除弹窗则先取消；否则稍等
        items = _clean_ocr_q(q)
        if _clean_find_word(items, ("确认删除",)) is not None:
            _tapf(0.396, 0.612, q)
            _time.sleep(0.5)
            continue
        tries["unknown"] = tries.get("unknown", 0) + 1
        if tries["unknown"] % 8 == 0:
            _st("清理：识别当前画面中…")
        _time.sleep(0.45)
    return None


# ==================== 云端拉取改走 GitHub API（无 CDN 缓存，推送后秒级生效） ====================
def _flow_rt_token():
    """从本机 .mhgold/github.json 取 token/owner/repo，用于直连 GitHub API。"""
    import os as _os, json as _json
    cands = []
    try:
        cands.append(_os.path.join(_os.path.expanduser("~"), ".mhgold", "github.json"))
    except Exception:
        pass
    cands.append("C:\\Users\\Z\\Doubao\\.mhgold\\github.json")
    for p in cands:
        try:
            with open(p, "r", encoding="utf-8") as f:
                g = _json.load(f)
            if g.get("token") and g.get("owner"):
                return g
        except Exception:
            continue
    return {}


def _flow_rt_fetch(timeout=15):
    """拉云端流程：GitHub Contents API（带 token，绕过 CDN 缓存）→ raw → jsdelivr。"""
    import urllib.request
    g = _flow_rt_token()
    if g:
        try:
            url = ("https://api.github.com/repos/%s/%s/contents/pc_flow.py?ref=main&t=%d"
                   % (g.get("owner"), g.get("repo") or "mhgold-ios", int(_time.time())))
            req = urllib.request.Request(url, headers={
                "Authorization": "Bearer " + str(g.get("token")),
                "User-Agent": "mhgold",
                "Accept": "application/vnd.github.raw",
                "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=max(6, int(timeout))) as r:
                body = r.read().decode("utf-8", "ignore")
            if body and "FLOW_VER" in body:
                return body
        except Exception as e:
            _log("flow rt api err %r" % (e,))
    for u in _FLOW_RT_URLS:
        try:
            sep = "&" if "?" in u else "?"
            req = urllib.request.Request(
                u + sep + "t=%d" % int(_time.time()),
                headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode("utf-8", "ignore")
            if body and "FLOW_VER" in body:
                return body
        except Exception:
            continue
    return ""


# ==================== 登录填写：框里已有同一账号就不重复填 ====================
def _flow_field_text(w, fx0, fx1, fy0, fy1):
    """读登录框某一块区域里的 OCR 文字（设备截图的归一化坐标）。"""
    try:
        q = _clean_q(w)
    except Exception:
        q = None
    if q is None:
        return ""
    for fn in ("_aux_ocr_q", "_clean_ocr_q"):
        try:
            items = globals()[fn](q) or []
        except Exception:
            items = []
        got = []
        for it in items:
            try:
                fx = float(it.get("fx") or 0)
                fy = float(it.get("fy") or 0)
            except Exception:
                continue
            if fx0 <= fx <= fx1 and fy0 <= fy <= fy1:
                got.append(str(it.get("text") or ""))
        if got:
            return "".join(got).replace(" ", "").replace("\u3000", "")
    return ""


def _flow_same_text(cur, target):
    """框里的字是否就是（或已包含）要填的内容：防重复追加成 a@163.coma@163.com。"""
    c = str(cur or "").lower().replace(" ", "")
    a = str(target or "").lower().replace(" ", "")
    if not a or not c:
        return False
    if c == a:
        return True
    core = a.split("@")[0]
    if len(core) >= 6 and core in c:
        return True
    if len(a) >= 10 and a[:10] in c:
        return True
    return False


def _login_with_credentials(w, acct, pwd):
    """按现有登录手势填账号密码；框里已有同一账号/密码就不重复填写（原来会追加成两串）。"""
    canvas = getattr(w, "canvas", None)
    touch = getattr(canvas, "touch", None) if canvas is not None else None
    if canvas is None or touch is None:
        return False, "设备未连接"
    try:
        ox, oy, dw, dh = _image_rect(canvas)
        p_acct = _to_dev(canvas, ox + dw * 0.495, oy + dh * 0.364)
        p_pwd_a = _to_dev(canvas, ox + dw * 0.647, oy + dh * 0.483)
        p_pwd_b = _to_dev(canvas, ox + dw * 0.647, oy + dh * 0.300)
        p_blank = _to_dev(canvas, ox + dw * 0.832, oy + dh * 0.468)
        p_login = _to_dev(canvas, ox + dw * 0.495, oy + dh * 0.599)
    except Exception:
        return False, "计算登录框失败"
    if not p_acct or not p_pwd_a or not p_pwd_b or not p_blank or not p_login:
        return False, "无法计算登录框位置"

    def _tap(pt):
        _send_cmd(touch, {"cmd": "touchdown", "id": 1,
                          "x": int(round(pt[0])), "y": int(round(pt[1]))})
        _time.sleep(0.06)
        _send_cmd(touch, {"cmd": "touchup", "id": 1})

    # 先读框里已有内容，再决定要不要填
    cur_acct = _flow_field_text(w, 0.20, 0.72, 0.24, 0.42)
    cur_pwd = _flow_field_text(w, 0.20, 0.72, 0.40, 0.57)
    skip_acct = _flow_same_text(cur_acct, acct)
    skip_pwd = bool(cur_pwd) and _flow_same_text(cur_pwd, pwd)
    if not skip_pwd:
        dots = sum(str(cur_pwd or "").count(x) for x in ("\u2022", "\u25cf", "*", "\u00b7"))
        skip_pwd = dots >= 6
    _log("login fields acct=%r pwd_dots=%d skip_acct=%r skip_pwd=%r"
         % (str(cur_acct)[:40], len(str(cur_pwd or "")), skip_acct, skip_pwd))

    try:
        with _GEST_LOCK:
            if not skip_acct:
                _tap(p_acct)
                _time.sleep(0.65)
                _send_cmd(touch, {"cmd": "sendtext", "id": 1, "text": acct})
                _time.sleep(0.45)
            else:
                _log("login: 账号框已有相同账号，跳过填写")
            kb = _keyboard_open(w)
            if skip_pwd:
                _log("login: 密码框已有内容，跳过填写")
            else:
                if kb is False:
                    _tap(p_pwd_a)
                    _time.sleep(0.60)
                else:
                    _tap(p_pwd_b)
                    _time.sleep(0.45)
                _send_cmd(touch, {"cmd": "sendtext", "id": 1, "text": pwd})
                _time.sleep(0.45)
            _tap(p_blank)
            _time.sleep(0.85)
            _tap(p_login)
        return True, ""
    except Exception as e:
        _log("login credential err %r" % (e,))
        return False, "触摸发送失败"
