# -*- coding: utf-8 -*-
"""梦幻投屏金币版 · 一键连流程远程脚本（云端热载入，改完推送几秒内生效，不用打包）

机制：本文件在 ui_tweak 模块命名空间里 exec。定义/覆盖同名函数即可接管一键连流程的识别与操作。
推送：把本文件更新到 github qq850900981-hash/mhgold-ios main 分支的 pc_flow.py
（或大屏面板日志框上方点「流程同步」立刻拉取）。
必须保留 FLOW_VER；载入只覆盖变化的函数，脚本出错自动保留旧版。
"""
import re as _flow_re

FLOW_VER = "2026-12-23du"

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
# ==================== 异常账号安全验证：左上角关闭按钮 ====================
try:
    _TOPL_OCR
except NameError:
    _TOPL_OCR = {'obj': None, 'err': ''}


def _ocr_region_q(qimg, x0, y0, x1, y1):
    """只对指定区域做 OCR（归一化坐标），返回 [{text,score,fx,fy,x0,x1,y0,y1}]。"""
    try:
        from PySide6.QtGui import QImage
        import numpy as _np
        if qimg is None or qimg.isNull():
            return []
        W, H = qimg.width(), qimg.height()
        ax0 = max(0, int(W * float(x0))); ax1 = min(W, int(W * float(x1)))
        ay0 = max(0, int(H * float(y0))); ay1 = min(H, int(H * float(y1)))
        if ax1 - ax0 < 12 or ay1 - ay0 < 12:
            return []
        sub = qimg.copy(ax0, ay0, ax1 - ax0, ay1 - ay0).convertToFormat(QImage.Format_RGB888)
        sw, sh = sub.width(), sub.height()
        bpl = sub.bytesPerLine()
        arr = _np.frombuffer(bytes(sub.constBits()), dtype=_np.uint8,
                             count=sh * bpl).reshape(sh, bpl)[:, :sw * 3].reshape(sh, sw, 3)
        arr = _np.ascontiguousarray(arr[:, :, ::-1])
        if _TOPL_OCR["obj"] is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
                _TOPL_OCR["obj"] = RapidOCR()
            except Exception as e:
                if _TOPL_OCR["err"] != str(e):
                    _TOPL_OCR["err"] = str(e)
                    _log("topl ocr init err %r" % (e,))
                return []
        res, _el = _TOPL_OCR["obj"](arr)
        out = []
        for it in (res or []):
            try:
                box = it[0]; txt = str(it[1] or "").strip(); sc = float(it[2] or 0)
                xs = [float(p[0]) + ax0 for p in box]
                ys = [float(p[1]) + ay0 for p in box]
                out.append({"text": txt, "score": sc,
                            "fx": (min(xs) + max(xs)) / 2.0 / W,
                            "fy": (min(ys) + max(ys)) / 2.0 / H,
                            "x0": min(xs) / W, "x1": max(xs) / W,
                            "y0": min(ys) / H, "y1": max(ys) / H})
            except Exception:
                continue
        return out
    except Exception as e:
        _log("ocr region err %r" % (e,))
        return []


def _find_x_icon(qimg, rx1=0.11, ry1=0.13):
    """左上角按像素找 ✕ 图标：返回归一化中心 (fx, fy) 或 None。"""
    try:
        from PySide6.QtGui import QImage
        import numpy as _np
        if qimg is None or qimg.isNull():
            return None
        W, H = qimg.width(), qimg.height()
        x1 = max(18, int(W * float(rx1))); y1 = max(18, int(H * float(ry1)))
        sub = qimg.copy(0, 0, x1, y1).convertToFormat(QImage.Format_RGB888)
        sw, sh = sub.width(), sub.height()
        bpl = sub.bytesPerLine()
        arr = _np.frombuffer(bytes(sub.constBits()), dtype=_np.uint8,
                             count=sh * bpl).reshape(sh, bpl)[:, :sw * 3].reshape(sh, sw, 3)
        r = arr[:, :, 0].astype(_np.float32)
        g = arr[:, :, 1].astype(_np.float32)
        b = arr[:, :, 2].astype(_np.float32)
        gray = 0.299 * r + 0.587 * g + 0.114 * b
        mask = gray < 120
        ys, xs = _np.nonzero(mask)
        if len(xs) < 20:
            return None
        bx0, bx1, by0, by1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
        bw = bx1 - bx0 + 1
        bh = by1 - by0 + 1
        if bw < 8 or bh < 8 or bw > 34 or bh > 34:
            return None
        if not (0.65 <= float(bw) / float(bh) <= 1.55):
            return None
        fill = float(len(xs)) / float(bw * bh)
        if fill < 0.12 or fill > 0.62:
            return None
        n = max(6, min(bw, bh))
        d1 = d2 = 0
        for i in range(n):
            px = bx0 + int(i * (bw - 1) / float(n - 1))
            py = by0 + int(i * (bh - 1) / float(n - 1))
            if mask[py, px]:
                d1 += 1
            qx = bx0 + (bw - 1) - int(i * (bw - 1) / float(n - 1))
            if mask[py, qx]:
                d2 += 1
        if d1 / float(n) < 0.55 or d2 / float(n) < 0.55:
            return None
        return ((bx0 + bx1) / 2.0 / float(W), (by0 + by1) / 2.0 / float(H))
    except Exception as e:
        _log("find x icon err %r" % (e,))
        return None


def _topleft_close_pos(qimg):
    """左上角关闭按钮：先认「关闭 / ✕」文字，再按像素认 ✕ 图标，返回 (fx, fy) 或 None。"""
    try:
        for it in _ocr_region_q(qimg, 0.0, 0.0, 0.34, 0.16):
            t = str(it.get("text") or "")
            if ("关闭" in t) or (t in ("✕", "×", "╳", "X", "x")):
                return (it.get("fx"), it.get("fy"))
    except Exception:
        pass
    return _find_x_icon(qimg)


def _safe_verify_invalid_flow(w, stop_fn=None, status_fn=None, acct=""):
    """登录后遇到「安全验证」网页或「账号使用存在安全风险」网页，都视为异常账号：
    点左上角返回箭头 → 如仍在验证网页则点「关闭」→ 点邮箱登录框左上角返回箭头，
    回到其他账号登录页/快速登录页即结束。调用方随后先移入 WPS「盒子无效」，再登录下一账号。"""
    def _st(s):
        _log("safe[%s] %s" % (acct, s))
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    def _stop():
        return stop_fn is not None and stop_fn()

    def _shot_q():
        from PySide6.QtGui import QImage
        img = _dev_shot_image(w)
        if img is None:
            return None
        return img.convertToFormat(QImage.Format_RGB888)

    def _tapf(fx, fy):
        img = _dev_shot_image(w)
        sw, sh = (img.width(), img.height()) if img is not None else (736, 414)
        _tap_screen_xy(w, fx * sw, fy * sh, sw, sh)
        _time.sleep(0.15)

    def _is_on_verify(q):
        return q is not None and (_is_safe_verify_page(q) or _is_account_risk_page(q))

    def _is_account_login(q):
        return q is not None and (_ocr_is_other_login_page(q) or _ocr_is_quick_login_page(q)
                                  or _ocr_is_quick_login_dialog_q(q))

    def _wait_account_login(timeout=4.0):
        t0 = _time.monotonic()
        while _time.monotonic() - t0 < timeout:
            if _stop():
                return None
            q = _shot_q()
            if _is_account_login(q):
                return q
            _time.sleep(0.3)
        return None

    try:
        # 0) 「安全验证」滑块拼图弹窗（请完成安全验证 + 向右拖动滑块填充拼图）：异常登录页，
        #    先点弹窗右上角 ✕ 关掉弹窗；关掉后是「安全验证/输入账号」页，再按下面的安全验证流程走
        for _pcap in range(3):
            if _stop():
                return False
            _qcap = _shot_q()
            if _qcap is None:
                break
            try:
                _cap_kind = _safe_verify_text_kind(_clean_ocr_q(_qcap))
            except Exception:
                _cap_kind = ""
            if _cap_kind != "captcha":
                break
            _st("安全验证：点弹窗右上角 ✕ 关掉滑块拼图%s" % ("（补点）" if _pcap else ""))
            _tapf(0.703, 0.274)
            _time.sleep(1.2)

        # 1) 安全验证/账号风险页：只点最上面那条导航栏的箭头/「关闭」，
        #    不要点网页内容里的「< 返回」（那层退不出去，会一直在页面里打转）
        q0 = _shot_q()
        fx, fy = 0.050, 0.068
        _cpos = None
        try:
            _cpos = _topleft_close_pos(q0)
        except Exception:
            _cpos = None
        if _cpos is not None:
            _st("安全验证：识别到左上角关闭按钮，点击关闭")
            _time.sleep(0.3)
            _tapf(_cpos[0], _cpos[1])
        else:
            _st("安全验证：点最上面的返回箭头")
            _time.sleep(0.5)
            _tapf(fx, fy)
        _time.sleep(1.4)
        for attempt in range(3):
            if _stop():
                return False
            q = _shot_q()
            if q is None or not _is_on_verify(q):
                break
            _cp2 = None
            try:
                _cp2 = _topleft_close_pos(q)
            except Exception:
                _cp2 = None
            if _cp2 is not None:
                _st("安全验证：识别到左上角关闭按钮，点击关闭%s" % ("（补点）" if attempt else ""))
                _tapf(_cp2[0], _cp2[1])
                _time.sleep(1.4)
                continue
            has_close = False
            try:
                for it in (_clean_ocr_q(q) or []):
                    if "关闭" in str(it.get("text") or ""):
                        has_close = True
                        break
            except Exception:
                pass
            if has_close:
                _st("安全验证：点左上角「关闭」")
                _tapf(0.085, 0.068)
            else:
                _st("安全验证：再点一次返回箭头")
                _tapf(fx, fy)
            _time.sleep(1.4)

        # 2) 关闭后会回到邮箱账号密码登录框：点登录框右上角 ✕ 把登录框叉掉
        for attempt in range(3):
            if _stop():
                return False
            q = _shot_q()
            if q is None:
                break
            if _is_account_login(q):
                _st("已回到账号登录页")
                return True
            if _ocr_is_email_login_page(q):
                _st("邮箱登录框：点右上角 ✕ 叉掉登录框" if attempt == 0 else "邮箱登录框：补点 ✕")
                _time.sleep(0.4)
                _tapf(0.724, 0.274)
                _time.sleep(1.3)
                continue
            break

        # 3) 叉掉后回到标题页：点右上角「用户」，继续后面的登录流程
        #    走到「用户中心」页：识别「易」图标后面的账号 → 直接移入 WPS「盒子无效」→ 再继续后面流程
        def _uc_mark(qq_):
            try:
                if qq_ is None or not _ocr_is_user_center_q(qq_):
                    return False
                _uc_acct_ = _user_center_ocr_account(qq_)
                if not _uc_acct_:
                    _st("用户中心：未识别到「易」图标后的账号，继续后面流程")
                    return True
                _st("用户中心：识别到账号 %s，直接移入「盒子无效」…" % _uc_acct_)
                _uc_ok_, _uc_msg_ = _wps_move_account_invalid(_uc_acct_)
                if _uc_ok_:
                    _uc_invalid_remember(w, _uc_acct_)
                    _st("用户中心：账号 %s 已直接移入「盒子无效」%s" % (
                        _uc_acct_, ("（%s）" % _uc_msg_) if _uc_msg_ else ""))
                else:
                    _st("用户中心：账号 %s 移入「盒子无效」失败：%s，继续后面流程" % (_uc_acct_, _uc_msg_))
                return True
            except Exception as _e_uc_:
                _log("safe verify user center step err %r" % (_e_uc_,))
                return False

        for attempt in range(3):
            if _stop():
                return False
            q = _shot_q()
            if q is None:
                break
            st = _ocr_login_state_q(q)
            if st == "user_center":
                _uc_mark(q)
                break
            if st in ("title", "settings") or _ocr_find_login_game_btn_rgb(q) is not None:
                _st("回标题页：点右上角「用户」继续登录流程")
                _tapf(0.943, 0.082)
                _time.sleep(1.3)
                # 等用户中心弹出来，识别「易」图标后面的账号直接移入「盒子无效」
                _t_uc = _time.monotonic()
                while _time.monotonic() - _t_uc < 4.0:
                    if _stop():
                        return False
                    _q_uc = _shot_q()
                    if _q_uc is not None and _uc_mark(_q_uc):
                        break
                    _time.sleep(0.35)
                break
            _time.sleep(0.5)
        _st("安全验证处理完成")
        return True
    except Exception as e:
        _log("safe verify flow err %r" % (e,))
        _st("安全验证关闭流程出错：%s" % str(e)[:40])
        return False


# ==================== 账号清理入口：从当前界面开始操作 ====================

def _clean_nav_to_list(w, stop_fn=None, status_fn=None, timeout=85.0):
    """账号清理入口：识别当前停在哪个界面，就从哪个界面开始操作（标题页/用户中心/登录页/
    已记账号登录页…点登录框右侧箭头展开账号列表），一路走到账号列表展开。"""
    return _flow_clean_nav_inner(w, stop_fn=stop_fn, status_fn=status_fn, timeout=timeout)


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


def _flow_clean_nav_inner(w, stop_fn=None, status_fn=None, timeout=85.0):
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
                _st("清理：点击账号右侧箭头，展开账号列表")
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


# ==================== 流程同步：暂停→同步→等5秒→继续 ====================
def _flow_sync_now_inner(w=None):
    """手动「流程同步」：立刻拉云端流程并热载入。返回 (ok, 中文提示)。"""
    import hashlib as _hl
    old_ver = _FLOW_RT.get("ver") or ""
    src = _flow_rt_fetch(timeout=30)
    if not src:
        return False, "流程同步失败：拉不到云端流程（网络或仓库异常），继续用当前版本 v%s" % (old_ver or "-")
    h = _hl.md5(src.encode("utf-8", "ignore")).hexdigest()
    if h == _FLOW_RT.get("hash"):
        return True, "流程已是最新：v%s" % (old_ver or "?")
    if not _flow_rt_apply(src, "manual"):
        return False, "流程同步失败：云端脚本执行出错，已保留旧版 v%s" % (old_ver or "-")
    try:
        with open(_flow_rt_cache_path(), "w", encoding="utf-8") as f:
            f.write(src)
    except Exception as e:
        _log("flow rt cache write err %r" % (e,))
    return True, "流程已更新：v%s → v%s" % (old_ver or "-", _FLOW_RT.get("ver") or "?")



SYNC_WAIT_SEC = 5.0


def _flow_rt_sync_now(w=None):
    """「流程同步」：先把正在跑的连登流程暂停 → 拉云端热载入 → 等 5 秒确认同步成功 → 继续流程。"""
    active = False
    was_paused = False
    try:
        active = bool(getattr(w, "_mh_lian_running", False) or getattr(w, "_mh_pasting", False))
        was_paused = bool(getattr(w, "_mh_lian_paused", False))
        if active and not was_paused:
            w._mh_lian_paused = True
            _log("flow sync: 流程已暂停，等同步完成")
    except Exception:
        pass
    ok, msg = False, ""
    try:
        ok, msg = _flow_sync_now_inner(w)
    except Exception as e:
        ok, msg = False, "流程同步失败：%r" % (e,)
    _log("flow sync: %s" % str(msg))
    t0 = _time.time()
    while _time.time() - t0 < SYNC_WAIT_SEC:
        _time.sleep(0.2)
    try:
        if active and not was_paused:
            w._mh_lian_paused = False
            if ok:
                msg = "%s｜已等 %d 秒，流程继续" % (msg, int(SYNC_WAIT_SEC))
            else:
                msg = "%s｜已等 %d 秒，用当前版本继续流程" % (msg, int(SYNC_WAIT_SEC))
            _log("flow sync: %s" % ("继续流程" if ok else "同步失败，继续流程（旧版）"))
    except Exception:
        pass
    return ok, msg



# ==================== 异常清理：安全验证界面点关闭后继续 ====================
def _invalid_account_flow(w, stop_fn=None, status_fn=None, acct=""):
    """账号未成功进入游戏（人脸识别/温馨提示/超时等）后的异常清理流程（放慢节奏，每步先确认画面）：
    人脸弹窗点「暂不」→ 耐心等温馨提示出现并点「我知道了」→ 回标题页点右上角「用户」→
    点「切换账号」到账号登录界面后立即结束。
    注意：这里只切换到账号登录界面，禁止继续执行登录下一账号的流程；
    由调用方先把当前账号移入 WPS「盒子无效」，再开始下一账号的登录。"""
    def _st(s):
        _log("invalid[%s] %s" % (acct, s))
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    _stop_logged = [False]

    def _stop():
        if stop_fn is not None and stop_fn():
            if not _stop_logged[0]:
                _stop_logged[0] = True
                _st("已停止")
            return True
        return False

    def _shot():
        return _dev_shot_image(w)

    def _q(img):
        from PySide6.QtGui import QImage
        if img.format() != QImage.Format_RGB888:
            img = img.convertToFormat(QImage.Format_RGB888)
        return img

    def _tapf(fx, fy):
        img = _shot()
        if img is not None:
            sw, sh = img.width(), img.height()
        else:
            sw, sh = 736, 414
        _tap_screen_xy(w, fx * sw, fy * sh, sw, sh)
        _time.sleep(0.15)

    def _wait_state(pred, timeout=3.0):
        t0 = _time.monotonic()
        while _time.monotonic() - t0 < timeout:
            if _stop():
                return None
            img = _shot()
            if img is not None:
                q = _q(img)
                try:
                    if pred(q):
                        return q
                except Exception:
                    pass
            _time.sleep(0.3)
        return None

    def _is_title(q):
        return _ocr_find_login_game_btn_rgb(q) is not None

    def _is_tips(q):
        return _ocr_is_tips_q(q)

    def _tips_btn(q):
        img = None
        res = _ocr_find_modal_red_btn_rgb(q)
        if res is None:
            res = _ocr_wide_red_btn(_ocr_find_send_btn_rgb(q))
        if res is None:
            return None
        (cx, cy), _box = res
        return (float(cx) / max(1, q.width()), float(cy) / max(1, q.height()))

    try:
        # 1) 耐心等人脸识别验证弹窗 / 温馨提示 / 标题页出现（最多 10 秒）
        first_kind = None
        t0 = _time.monotonic()
        while _time.monotonic() - t0 < 10.0:
            if _stop():
                return False
            img = _shot()
            if img is not None:
                q = _q(img)
                # 「当前设备有风险」：设备问题，第一步就停，别进后续清理
                if _is_device_risk_page(q):
                    _st("出现「当前设备有风险」页面＝设备问题，已停止（不清理、不移入盒子无效）")
                    return False
                if _ocr_find_green_btn_rgb(q) is not None:
                    first_kind = "face"
                    break
                if _is_tips(q):
                    first_kind = "tips"
                    break
                if _is_safe_verify_page(q):
                    first_kind = "safe_verify"
                    break
                if _is_title(q):
                    first_kind = "title"
                    break
                # 识别到已在账号登录页/用户中心：前面的步骤已做过，直接从当前界面往下续做
                if _ocr_is_switched_login(q) or _ocr_is_user_center_q(q):
                    first_kind = "login"
                    break
            _time.sleep(0.3)
        if first_kind is None:
            _st("未识别人脸验证弹窗或温馨提示画面，已停止")
            return False

        # 1.5) 停在「安全验证」（请输入任意手机进行安全验证）：点左上角关闭，然后继续流程
        if first_kind == "safe_verify":
            _st("识别到「安全验证」界面，点击左上角关闭，继续流程")
            ok_sv = False
            try:
                ok_sv = _safe_verify_invalid_flow(w, stop_fn=_stop, status_fn=_st, acct=acct)
            except Exception as e:
                _st("安全验证关闭出错：%s" % str(e)[:40])
            if _stop():
                return False
            if ok_sv:
                _st("安全验证已关闭，继续流程")
                return True
            for _i in range(3):
                img = _shot()
                if img is None:
                    break
                q = _q(img)
                if not (_is_safe_verify_page(q) or _is_account_risk_page(q)):
                    _st("安全验证已关闭，继续流程")
                    return True
                pos = None
                try:
                    pos = _topleft_close_pos(q)
                except Exception:
                    pos = None
                if pos is None:
                    pos = (0.085, 0.058)
                _st("安全验证：点左上角关闭%s" % ("" if _i == 0 else "（补点）"))
                _tapf(pos[0], pos[1])
                _time.sleep(1.4)
            img = _shot()
            if img is not None:
                q = _q(img)
                if not (_is_safe_verify_page(q) or _is_account_risk_page(q)):
                    _st("安全验证已关闭，继续流程")
                    return True
            _st("安全验证界面关不掉，已停止")
            return False

        # 2) 人脸识别验证弹窗：慢一点，先等弹窗稳定，再点右侧灰色「暂不」
        if first_kind == "face":
            _st("人脸验证：等待弹窗稳定…")
            _time.sleep(0.9)
            if _stop():
                return False
            for attempt in range(3):
                if _stop():
                    return False
                img = _shot()
                if img is None:
                    _time.sleep(0.5)
                    continue
                q = _q(img)
                gi = _ocr_find_green_btn_rgb(q)
                if gi is None:
                    break
                gx, gy = gi[0]
                fy = max(0.50, min(0.90, float(gy) / max(1, img.height())))
                _st("人脸验证：点暂不" if attempt == 0 else "人脸验证：暂不未点中，重试")
                _time.sleep(0.6)
                _tapf(0.674, fy)
                _st("人脸验证：已点暂不，慢慢等待温馨提示出现…")
                # 温馨提示可能延迟几秒才弹出：这里给足 12 秒，绝不急着判失败
                q2 = _wait_state(lambda qq: _is_tips(qq) or _is_title(qq) or _ocr_is_user_center_q(qq),
                                 12.0)
                if q2 is not None:
                    break
                img2 = _shot()
                if img2 is not None and _ocr_find_green_btn_rgb(_q(img2)) is not None:
                    _st("人脸验证：暂不未生效，等 1.5 秒后重试")
                    _time.sleep(1.5)
                    continue
                break
            # 点完暂不后若人脸弹窗还在，先给一次额外慢等，仍不消失才停止
            img = _shot()
            if img is not None:
                q = _q(img)
                if _ocr_find_green_btn_rgb(q) is not None:
                    _st("人脸验证：弹窗仍在，继续慢等温馨提示…")
                    q2 = _wait_state(lambda qq: _is_tips(qq) or _is_title(qq)
                                     or _ocr_is_user_center_q(qq), 6.0)
                    if q2 is None:
                        _st("人脸验证弹窗未关闭，已停止")
                        return False
        if _stop():
            return False

        # 3) 温馨提示弹窗：可能连续弹多个（普通温馨提示 + 防沉迷温馨提示），逐个点「我知道了」，
        #    每次点完重新识别，直到真正稳定停在标题页/用户中心/账号登录页
        if first_kind == "face":
            _st("等待温馨提示弹窗…")
        tips_clicked = 0
        arrived_title = False
        t0 = _time.monotonic()
        while _time.monotonic() - t0 < 60.0:
            if _stop():
                return False
            img = _shot()
            if img is None:
                _time.sleep(0.35)
                continue
            q = _q(img)
            # 先认「当前设备有风险」：这是设备问题，直接停，绝不走温馨提示/异常账号那套
            if _is_device_risk_page(q):
                _st("出现「当前设备有风险」页面＝设备问题，已停止（不清理、不移入盒子无效）")
                return False
            if _is_tips(q):
                tips_btn = _tips_btn(q)
                if tips_btn is not None:
                    tips_clicked += 1
                    _st("温馨提示：点我知道了" if tips_clicked == 1
                        else "又弹出一个温馨提示（第%d个）：点我知道了" % tips_clicked)
                    _time.sleep(0.8 if tips_clicked == 1 else 0.5)  # 放慢：看清弹窗再点
                    _tapf(tips_btn[0], tips_btn[1])
                    _st("温馨提示：已点我知道了，等待弹窗关闭/下一个提示…")
                    _time.sleep(1.0)
                    continue
            if _ocr_is_user_center_q(q) or _ocr_is_switched_login(q):
                arrived_title = True
                break
            if _is_title(q):
                # 标题页要稳定：刚点完温馨提示，等 0.9 秒看会不会又弹一个提示
                _time.sleep(0.9)
                img2 = _shot()
                q2 = _q(img2) if img2 is not None else None
                if q2 is not None and (_is_tips(q2) or _is_device_risk_page(q2)):
                    continue
                arrived_title = True
                break
            _time.sleep(0.3)
        if not arrived_title:
            _st("温馨提示未关闭，已停止" if tips_clicked else "未识别到温馨提示，已停止")
            return False
        if tips_clicked:
            _st("温馨提示已关闭（共点了%d个）" % tips_clicked)
        if _stop():
            return False

        # 4) 回标题页后，慢一点：点右上角「用户」→ 打开用户中心（或直接弹出账号登录框）
        _time.sleep(0.9)
        img = _shot()
        q = _q(img) if img is not None else None
        if q is None:
            _st("读取画面失败，已停止")
            return False
        if (not _ocr_is_user_center_q(q)) and (not _ocr_is_switched_login(q)):
            if not _is_title(q):
                q = _wait_state(lambda qq: _is_title(qq) or _ocr_is_user_center_q(qq)
                                or _ocr_is_switched_login(qq), 5.0)
                if q is None:
                    _st("未回到标题页，无法打开用户中心，已停止")
                    return False
            if (not _ocr_is_user_center_q(q)) and (not _ocr_is_switched_login(q)):
                opened = None
                for attempt in range(3):
                    if _stop():
                        return False
                    _st("标题页：点右上角用户" if attempt == 0 else "用户中心/登录框：未打开，重试点用户")
                    _time.sleep(0.6)
                    _tapf(0.943, 0.082)
                    opened = _wait_state(lambda qq: _ocr_is_user_center_q(qq)
                                         or _ocr_is_switched_login(qq), 4.0)
                    if opened is not None:
                        break
                if opened is None:
                    _st("未打开用户中心或账号登录框，已停止")
                    return False
                q = opened
        if _stop():
            return False

        # 4.5) 用户中心页：先识别红色「易」图标后面显示的账号，识别完直接移入 WPS「盒子无效」，再继续后面的切换账号流程
        try:
            if _ocr_is_user_center_q(q):
                _uc_acct = _user_center_ocr_account(q)
                if _uc_acct:
                    _st("用户中心：识别到账号 %s，直接移入「盒子无效」…" % _uc_acct)
                    _uc_ok, _uc_msg = _wps_move_account_invalid(_uc_acct)
                    if _uc_ok:
                        _uc_invalid_remember(w, _uc_acct)
                        _st("用户中心：账号 %s 已直接移入「盒子无效」%s" % (
                            _uc_acct, ("（%s）" % _uc_msg) if _uc_msg else ""))
                    else:
                        _st("用户中心：账号 %s 移入「盒子无效」失败：%s，继续后面流程" % (_uc_acct, _uc_msg))
                else:
                    _st("用户中心：未识别到「易」图标后的账号，继续后面流程")
        except Exception as _e_uc:
            _log("invalid flow user center step err %r" % (_e_uc,))
        if _stop():
            return False

        # 5) 用户中心：慢一点，点「切换账号」，确认进入账号登录界面后立即停止本流程
        if not _ocr_is_switched_login(q):
            _st("用户中心：点切换账号")
            _time.sleep(0.7)
            switched = None
            for attempt in range(3):
                if _stop():
                    return False
                if attempt > 0:
                    _st("用户中心：切换账号未进入登录界面，重试")
                    _time.sleep(0.9)
                _tapf(0.764, 0.316)
                switched = _wait_state(_ocr_is_switched_login, 5.0)
                if switched is not None:
                    break
            if switched is None:
                _st("未进入账号登录界面，已停止")
                return False
        _st("已切换到账号登录界面（等待移入盒子无效，再登录下一账号）")
        _time.sleep(0.5)
        return not _stop()
    except Exception as e:
        _log("invalid flow err %r" % (e,))
        _st("异常清号流程出错：%s" % str(e)[:40])
        return False


def _clean_email_in_targets(el, targets):
    """是否是后台换号数据里的账号：宁可多留（判 True 就不删），绝不因 OCR 误读把正确账号当无效删掉。"""
    el = str(el or "").strip().lower()
    if not el:
        return True
    if el in targets:
        return True
    try:
        import difflib
        a1, _s1, _d1 = el.partition("@")
        for t in (targets or ()):
            tt = str(t or "").strip().lower()
            if not tt:
                continue
            if len(el) >= 8 and (tt.startswith(el) or el.startswith(tt)):
                return True
            if abs(len(el) - len(tt)) <= 3 and difflib.SequenceMatcher(None, el, tt).ratio() >= 0.86:
                return True
            a2, _s2, _d2 = tt.partition("@")
            if len(a1) >= 5 and a1 == a2:
                return True
    except Exception:
        pass
    return False


def _clean_img_sig(q):
    """轻量画面指纹：不 OCR，只采样像素，用来判断账号列表画面是不是不再动了。"""
    try:
        w_, h_ = q.width(), q.height()
        pts = []
        for gy in range(12):
            for gx in range(10):
                x = int(w_ * (0.12 + 0.76 * gx / 9.0))
                y = int(h_ * (0.15 + 0.72 * gy / 11.0))
                pts.append(int(q.pixel(x, y)) & 0xFFFFFF)
        return tuple(pts)
    except Exception:
        return None


def _clean_enter_delete_mode(w, stop_fn=None, status_fn=None):
    """账号列表展开后，一直上滑滑到列表最下方：画面不再动（到底）就停，不瞎划；
    到底后再 OCR 一次找「删除记录」并点击进入删除模式。"""
    def _st(s):
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    def _stop():
        return stop_fn is not None and bool(stop_fn())

    def _try_click_delete(q, items):
        if _clean_dmode(q, items):
            return q, items
        allit = list(items or [])
        _cands = []
        for _it in allit:
            _t = str(_it.get("text") or "")
            if ("删除" in _t) or ("添加" in _t):
                _cands.append((_t, round(float(_it.get("fx") or 0), 3), round(float(_it.get("fy") or 0), 3)))
        _log("clean del cands=%r" % (_cands,))
        c = _clean_find_word(allit, ("删除记录", "除记录", "删除"), fy0=0.35, fy1=0.98)
        if c is None:
            c2 = _clean_find_word(allit, ("添加新账号",), fy0=0.35, fy1=0.98)
            if c2 is not None:
                c = (min(0.72, c2[0] + 0.18), c2[1])
        if c is None:
            return None
        _st("清理：点击「删除记录」进入删除模式")
        try:
            q.save(r"C:\wxsniff\clean_pre_del.png")
        except Exception:
            pass
        _log("clean tap del at (%.3f,%.3f)" % (c[0], c[1]))
        _clean_tap_norm(w, c[0], c[1], q)
        _time.sleep(1.10)
        for _wi, _wait in enumerate((0, 0.9)):
            if _wait:
                _time.sleep(_wait)
            q2 = _clean_q(w)
            if q2 is None:
                return None
            try:
                q2.save(r"C:\wxsniff\clean_post_del_%d.png" % _wi)
            except Exception:
                pass
            items2 = list(_clean_ocr_wide(q2) or [])
            if _clean_dmode(q2, items2):
                return q2, items2
        return None

    try:
        _st("清理：滚到列表最下方")
        t0 = _time.monotonic()
        _cv = getattr(w, "canvas", None)
        for _i in range(12):
            if _stop():
                return None, []
            q = _clean_q(w)
            if q is None:
                _time.sleep(0.20)
                continue
            items = list(_clean_ocr_wide(q) or [])
            if _clean_dmode(q, items):
                return q, items
            if (_clean_find_word(items, ("删除记录", "除记录"), fy0=0.35, fy1=0.98) is not None
                    or _clean_find_word(items, ("添加新账号",), fy0=0.35, fy1=0.98) is not None):
                # 到底了，看到底部按钮就立刻点「删除记录」，不再继续滑
                got = _try_click_delete(q, items)
                if got is not None:
                    return got
                q9 = _clean_q(w)
                if q9 is not None:
                    try:
                        q9.save(r"C:\wxsniff\clean_del_fail.png")
                    except Exception:
                        pass
                    _log("clean del fail items=%r" % (
                        [str(x.get("text"))[:24] for x in (_clean_ocr_wide(q9) or [])],))
                _st("清理：已到底没找到「删除记录」，跳过账号清理")
                return None, []
            if _time.monotonic() - t0 > 20.0:
                break
            try:
                if _cv is not None:
                    _start_wheel(_cv, -120)
            except Exception as e:
                _log("clean enter wheel err %r" % (e,))
            _time.sleep(0.40)
        _st("清理：没找到「删除记录」，跳过账号清理")
        return None, []
    except Exception as e:
        _log("clean enter delete mode err %r" % (e,))
        return None, []


_CLEAN_WIDE = {"obj": None}


def _clean_ocr_wide(qimg):
    """一次 OCR 覆盖整个账号弹窗（x 0.12~0.84 / y 0.14~0.97），替代"裁剪 + 全屏"两遍 OCR，省一半时间。"""
    try:
        import numpy as _np
        from PySide6.QtGui import QImage
        if qimg is None or qimg.isNull():
            return []
        if qimg.format() != QImage.Format_RGB888:
            qimg = qimg.convertToFormat(QImage.Format_RGB888)
        try:
            _ck = int(qimg.cacheKey())
        except Exception:
            _ck = id(qimg)
        if _CLEAN_WIDE.get("key") == _ck and _CLEAN_WIDE.get("val") is not None:
            return _CLEAN_WIDE["val"]
        obj = _CLEAN_WIDE.get("obj")
        if obj is None:
            try:
                obj = _CLEAN_OCR.get("obj")
            except Exception:
                obj = None
            if obj is None:
                try:
                    _clean_ocr_q(qimg)
                except Exception:
                    pass
                obj = _CLEAN_OCR.get("obj")
            _CLEAN_WIDE["obj"] = obj
        if obj is None:
            return []
        W, H = qimg.width(), qimg.height()
        x0 = max(0, int(W * 0.12)); x1 = min(W, int(W * 0.84))
        y0 = max(0, int(H * 0.14)); y1 = min(H, int(H * 0.97))
        sub = qimg.copy(x0, y0, x1 - x0, y1 - y0)
        sw, sh = sub.width(), sub.height()
        bpl = sub.bytesPerLine()
        raw = bytes(sub.constBits())
        arr = _np.frombuffer(raw, dtype=_np.uint8, count=sh * bpl).reshape(sh, bpl)[:, :sw * 3].reshape(sh, sw, 3)
        arr = _np.ascontiguousarray(arr[:, :, ::-1])
        res, _el = obj(arr)
        out = []
        fw, fh = float(W), float(H)
        for it in (res or []):
            try:
                box = it[0]; txt = str(it[1] or "").strip(); sc = float(it[2] or 0)
                xs = [float(p[0]) + x0 for p in box]
                ys = [float(p[1]) + y0 for p in box]
                if not xs or not ys:
                    continue
                out.append({"text": txt, "score": sc,
                            "fx": (min(xs) + max(xs)) / 2.0 / fw, "fy": (min(ys) + max(ys)) / 2.0 / fh,
                            "x0": min(xs) / fw, "x1": max(xs) / fw,
                            "y0": min(ys) / fh, "y1": max(ys) / fh})
            except Exception:
                continue
        _CLEAN_WIDE["key"] = _ck
        _CLEAN_WIDE["val"] = out
        return out
    except Exception as e:
        _log("clean ocr wide err %r" % (e,))
        return []


def _clean_entries_w(items):
    """从宽区 OCR 结果里取账号行（含底部 fy 0.9 的行，旧版 0.84 上限会漏）。"""
    out = []
    seen = set()
    for it in (items or []):
        try:
            if float(it.get("score") or 0) < 0.45:
                continue
            fx = float(it.get("fx") or 0); fy = float(it.get("fy") or 0)
            if not (0.10 <= fx <= 0.86 and 0.10 <= fy <= 0.98):
                continue
            txt = str(it.get("text") or "").replace(" ", "").replace("　", "")
            for em in _EMAIL_ANY_RE.findall(txt):
                el = em.strip().lower()
                if not el or "@" not in el:
                    continue
                key = (el, int(round(fy * 100)))
                if key in seen:
                    continue
                seen.add(key)
                out.append((el, fx, fy, float(it.get("score") or 0)))
        except Exception:
            continue
    out.sort(key=lambda x: x[2])
    return out


def _clean_dmode(qimg, items=None):
    """是否已在「删除记录」模式：官方判定 + 宽松兜底（"完成"的 OCR 分数常只有 0.66，红减号更可靠）。"""
    try:
        if _clean_is_delete_mode(qimg, items):
            return True
    except Exception:
        pass
    try:
        for it in (items or []):
            t = str(it.get("text") or "")
            if ("完成" in t) and 0.55 <= float(it.get("fy") or 0) <= 0.95:
                return True
    except Exception:
        pass
    try:
        if _ocr_find_delete_minus_all(qimg):
            return True
    except Exception:
        pass
    return False


def _clean_account_list(w, stop_fn=None, status_fn=None):
    _CLEAN_DIAG = False
    """清理账号列表：删除不在当前设备后台「换号数据」中的登录记录。
    从当前界面开始（已记账号登录页→点账号右侧箭头展开列表）→ 上滑到列表底部点「删除记录」
    → 上滑逐屏识别，后台换号数据里没有的账号点红色减号→确认删除 → 删完点「完成」→ 点右上角 ✕ 关闭。"""
    try:
        import ctypes as _ct
        _ct.windll.kernel32.SetThreadPriority(_ct.windll.kernel32.GetCurrentThreadId(), -2)
    except Exception:
        pass

    def _st(s):
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    def _stop():
        return stop_fn is not None and stop_fn()

    try:
        targets, err = _clean_get_bind_emails(w)
        if err == "后台换号数据为空":
            targets = set()
            _st("清理账号：后台换号数据为空，清除账号列表全部账号")
        elif err or not targets:
            _st("清理失败：%s" % (err or "后台换号数据为空"))
            return False
        else:
            _st("清理账号：后台换号数据共 %d 个账号" % len(targets))
        q = _clean_nav_to_list(w, stop_fn=stop_fn, status_fn=status_fn, timeout=90.0)
        if q == "__phone_login__":
            _st("账号清理完成：停在手机号登录页，无需清理（已跳过清理流程）")
            return True
        if q == "__device_risk__":
            _st("账号清理中止：当前设备有风险＝设备问题，需换设备处理")
            return False
        if q is None:
            if not _stop():
                _st("清理失败：未进入账号列表")
            return False
        items0 = _clean_ocr_wide(q)
        if (not _clean_entries_w(items0)
                and _clean_find_word(items0, ("添加新账号",), fy0=0.60, fy1=0.97) is not None
                and _clean_find_word(items0, ("删除记录", "除记录"), fy0=0.60, fy1=0.97) is None):
            try:
                if _ocr_login_state_q(q) != "title":
                    _clean_tap_norm(w, 0.702, 0.264, q)
                    _time.sleep(0.55)
            except Exception:
                pass
            if targets:
                _st("账号清理完成：账号列表为空，已对应后台换号数据")
            else:
                _st("账号清理完成：后台换号数据为空，已清除全部账号（0 个）")
            return True
        ent_all = _clean_entries_w(items0)
        if len(ent_all) == 1 and targets and _clean_email_in_targets(ent_all[0][0], targets):
            _st("账号清理完成：账号列表只有 1 个账号（%s），无需清理" % ent_all[0][0])
            return True
        q, items = _clean_enter_delete_mode(w, stop_fn=stop_fn, status_fn=status_fn)
        if q is None:
            if not _stop():
                _st("清理失败：未进入删除记录模式")
            return False

        if _CLEAN_DIAG:
            def _dbg(tag, img):
                if img is None:
                    _log("cdbg %s img=None" % tag)
                    return
                try:
                    img.save(r"C:\wxsniff\clean_dbg_%s.png" % tag)
                except Exception:
                    pass
                try:
                    rows = _aux_ocr_q(img) or []
                    for _d in sorted(rows, key=lambda z: float(z.get("fy") or 0)):
                        _log("cdbg %s txt=%r fx=%.2f fy=%.2f sc=%.2f" % (
                            tag, str(_d.get("text"))[:44], float(_d.get("fx") or 0),
                            float(_d.get("fy") or 0), float(_d.get("score") or 0)))
                except Exception as e:
                    _log("cdbg err %r" % (e,))
            _st("清理诊断：抓取删除模式画面（本轮不删）")
            _dbg("a", q)
            _swipe_screen_frac(w, 0.50, 0.25, 0.50, 0.85, dur=0.10)
            _time.sleep(0.9)
            _dbg("b", _clean_q(w))
            _swipe_screen_frac(w, 0.50, 0.85, 0.50, 0.25, dur=0.10)
            _time.sleep(0.9)
            _dbg("c", _clean_q(w))
            _swipe_screen_frac(w, 0.30, 0.30, 0.30, 0.80, dur=0.90, hold=0.25)
            _time.sleep(0.7)
            _dbg("d", _clean_q(w))
            _swipe_screen_frac(w, 0.42, 0.86, 0.42, 0.26, dur=0.10)
            _time.sleep(0.8)
            _dbg("e", _clean_q(w))
            _st("清理诊断完成，退出")
            q9 = _clean_q(w)
            if q9 is not None:
                try:
                    _clean_tap_norm(w, 0.500, 0.765, q9)
                    _time.sleep(0.9)
                    q8 = _clean_q(w)
                    if q8 is not None and _ocr_login_state_q(q8) != "title":
                        _clean_tap_norm(w, 0.702, 0.264, q8)
                except Exception:
                    pass
            return True

        deleted = [0, []]
        fails = {}

        def _frame():
            qq = _clean_q(w)
            if qq is None:
                return None, None, None
            it = _clean_ocr_wide(qq)
            return qq, it, _clean_entries_w(it)

        def _delete_one(ent):
            """删除一个确认无效的账号：删前重新截屏 OCR 二次确认（同一邮箱仍在原位、仍不在后台数据里）。"""
            qc, ic, ec = _frame()
            if qc is None:
                return False
            hit = None
            for e in (ec or []):
                if e[0] == ent[0] and abs(float(e[2]) - float(ent[2])) <= 0.05:
                    hit = e
                    break
            if hit is None:
                return False
            if _clean_email_in_targets(hit[0], targets):
                return False
            mins = _ocr_find_delete_minus_all(qc)
            if not mins:
                return False
            cands = sorted(mins, key=lambda m: abs(float(m[1]) - float(hit[2])))
            if not cands or abs(float(cands[0][1]) - float(hit[2])) > 0.055:
                return False
            _st("清理：删除 %s" % hit[0])
            _clean_tap_norm(w, cands[0][0], cands[0][1], qc)
            _time.sleep(0.75)
            qm = _clean_q(w)
            if qm is None:
                return False
            c = None
            try:
                res = _ocr_find_modal_red_btn_rgb(qm)
                if res is not None:
                    (cx, cy), _box = res
                    c = (float(cx) / max(1, qm.width()), float(cy) / max(1, qm.height()))
            except Exception:
                c = None
            if c is None:
                c = _clean_find_word(_clean_ocr_q(qm), ("确认删除",))
            if c is None:
                return False
            _clean_tap_norm(w, c[0], c[1], qm)
            _time.sleep(1.0)
            q2 = _clean_q(w)
            if q2 is None:
                return False
            still = any(e[0] == hit[0] for e in _clean_entries_w(_clean_ocr_wide(q2)))
            if still:
                _st("清理：%s 仍在列表，稍后重试" % hit[0])
                return False
            deleted[0] += 1
            deleted[1].append(hit[0])
            _st("清理：已删除 %s（累计 %d）" % (hit[0], deleted[0]))
            return True

        # 点击「删除记录」后当前位置不动，直接从这里往上逐屏对比识别。
        # 一屏只露 2~3 行，步子一大中间行就永远看不到（之前 tujsrfw@163.com 就是这么漏的）：
        # 步长压到约 0.2 屏高，并要求相邻两屏至少有一个共同账号，否则回滑补扫。
        def _grab(full=False):
            qq = _clean_q(w)
            if qq is None:
                return None, [], []
            it = list(_clean_ocr_wide(qq) or [])
            return qq, it, _clean_entries_w(it)

        def _extras_of(entries):
            ex = [e for e in entries if (not _clean_email_in_targets(e[0], targets))
                  and float(e[3] if len(e) > 3 else 0) >= 0.72
                  and 0.12 <= float(e[2]) <= 0.97
                  and int(fails.get(e[0], 0)) < 2]
            ex.sort(key=lambda e: e[2])
            return ex

        def _try_delete(ent, tag=""):
            if _stop():
                return False
            if _delete_one(ent):
                fails.pop(ent[0], None)
                return True
            fails[ent[0]] = int(fails.get(ent[0], 0)) + 1
            if fails[ent[0]] >= 2:
                _st("清理：%s 删除未成功，跳过不动（防误删）" % ent[0])
            return False

        # 设备上「手指往上滑」能滚（进列表时已验证），「手指往下滑」常被弹窗下拉手势吃掉。
        # 这里做几种手势轮换试点，哪种能让画面真的变就用哪种并记住，滑不动才算到顶/到底。
        _SCMODE = {"m": None}

        def _page_sig(items):
            out = []
            for it in (items or []):
                try:
                    out.append((str(it.get("text") or "")[:40], round(float(it.get("fy") or 0), 2)))
                except Exception:
                    continue
            return tuple(out)

        def _scroll_try(up, mode):
            top, bot = 0.25, 0.85
            y0, y1 = (top, bot) if up else (bot, top)
            try:
                if mode == 0:
                    _swipe_screen_frac(w, 0.50, y0, 0.50, y1, dur=0.10)
                elif mode == 1:
                    _swipe_screen_frac(w, 0.50, 0.30 if up else 0.78, 0.50, 0.78 if up else 0.30, dur=0.12)
                elif mode == 2:
                    _swipe_screen_frac(w, 0.66, y0, 0.66, y1, dur=0.12)
                elif mode == 3:
                    # 先反方向轻滑一下把列表"唤醒"，再长距离滑
                    _swipe_screen_frac(w, 0.50, y1 - 0.14, 0.50, y1 - 0.02, dur=0.10)
                    _time.sleep(0.12)
                    _swipe_screen_frac(w, 0.50, y0 + 0.05, 0.50, y1 - 0.03, dur=0.12)
                else:
                    _swipe_screen_frac(w, 0.50, y0 + 0.06, 0.50, y1 - 0.10, dur=0.55, hold=0.15)
            except Exception as e:
                _log("clean scroll try err %r" % (e,))
            return True

        def _esig(qimg):
            """只取弹窗列表区的文字做签名（排除状态栏、版本号、角标），避免 OCR 抖动误判成滚动了。"""
            if qimg is None:
                return ()
            out = []
            try:
                for it in (_aux_ocr_q(qimg) or []):
                    fx = float(it.get("fx") or 0)
                    fy = float(it.get("fy") or 0)
                    if fx < 0.20 or fx > 0.72 or fy < 0.32 or fy > 0.86:
                        continue
                    out.append((str(it.get("text") or "")[:14], round(fy, 2)))
            except Exception:
                return ()
            out.sort()
            return tuple(out)

        def _sdelta(s0, s1, tol=0.03):
            """两屏签名是否真的不同：文字一致且位置抖动在容差内＝没滚（到顶/到底）。"""
            if not s0 and not s1:
                return False
            d0, d1 = {}, {}
            for t, f in s0:
                d0.setdefault(t, []).append(float(f))
            for t, f in s1:
                d1.setdefault(t, []).append(float(f))
            if set(d0) != set(d1):
                return True
            for t in d0:
                a = sorted(d0[t])
                b = sorted(d1[t])
                if len(a) != len(b):
                    return True
                for x, y in zip(a, b):
                    if abs(x - y) > tol:
                        return True
            return False

        def _pix(qimg):
            """缩略灰度像素，用来判断画面是否真的位移（OCR 会漏识/抖动，不可靠）。"""
            try:
                import numpy as _np
                from PySide6.QtGui import QImage
                if qimg is None or qimg.isNull():
                    return None
                im = qimg.convertToFormat(QImage.Format_Grayscale8).scaled(96, 54)
                bpl = im.bytesPerLine()
                raw = bytes(im.constBits())
                arr = _np.frombuffer(raw, dtype=_np.uint8, count=54 * bpl).reshape(54, bpl)[:, :96]
                return arr.astype("float32")
            except Exception:
                return None

        def _pmoved(a, b, thr=2.6):
            try:
                if a is None or b is None or getattr(a, "shape", None) != getattr(b, "shape", None):
                    return False
                import numpy as _np
                d = float(_np.abs(a - b).mean())
                _log("clean pixdiff=%.2f" % d)
                return d > thr
            except Exception:
                return False

        def _ent_moved(e0, e1, tol=0.06):
            """按账号行判断是否真的滚了：账号集合相同且位置抖动在容差内＝没动（到顶/到底）。"""
            if not e0 or not e1:
                return False
            s0 = set(x[0] for x in e0)
            s1 = set(x[0] for x in e1)
            if s0 != s1:
                return True
            d0 = {}
            for x in e0:
                d0[x[0]] = float(x[2])
            d1 = {}
            for x in e1:
                d1[x[0]] = float(x[2])
            for k in d0:
                if k in d1 and abs(d0[k] - d1[k]) > tol:
                    return True
            return False

        def _scroll(up, entries0=None):
            # 滚轮能滚（手势滑动在这个弹窗里被吞）：小步慢滚，一格约半行，避免整行被跳过。
            # 用"账号行是否位移"判断有没有滚，两次没动就到顶/到底，立即返回，不再反复拉。
            cv = getattr(w, "canvas", None)
            e0 = entries0
            if e0 is None:
                e0 = _grab()[2]
            for _try in range(1):
                if cv is None or getattr(cv, "_mh_wheel_busy", False):
                    break
                try:
                    _start_wheel(cv, 55 if up else -55)
                except Exception as _e:
                    _log("clean wheel err %r" % (_e,))
                    break
                _time.sleep(0.50)
                q1, it1, e1 = _grab()
                if not e1 and e0:
                    _time.sleep(0.30)
                    q1, it1, e1 = _grab()
                _moved = _ent_moved(e0, e1)
                _log("clean wheel up=%s try=%d moved=%s e0=[%s] e1=[%s]" % (
                    up, _try, _moved, ",".join(x[0] for x in e0), ",".join(x[0] for x in e1)))
                if _moved:
                    return True
                e0 = e1
            return False

        def _scan(up=True, max_step=140):
            bad_mode = 0
            step_i = 0
            while step_i < max_step:
                if _stop():
                    return
                step_i += 1
                q, items, entries = _grab()
                if q is None:
                    return
                if not _clean_dmode(q, items):
                    bad_mode += 1
                    if bad_mode >= 3:
                        return
                    _time.sleep(0.4)
                    continue
                bad_mode = 0
                ex = _extras_of(entries)
                _st("清理：%s逐屏核对（第%d屏，看到[%s]，待删[%s]，已删%d个）" % (
                    "向上" if up else "向下", step_i,
                    ",".join("%s(%.2f)" % (e[0], float(e[3] if len(e) > 3 else 0)) for e in entries),
                    ",".join(e[0] for e in ex), deleted[0]))
                did = False
                for ent in ex:
                    if _try_delete(ent):
                        did = True
                        break
                if did:
                    continue
                if not _scroll(up, entries):
                    _st("清理：%s滑不动了，认定已到列表%s"
                        % ("向上" if up else "向下", "顶部" if up else "底部"))
                    return

        _st("清理：开始向上逐屏核对")
        _scan(up=True)
        if _stop():
            _st("清理已停止")
            return False
        _mark2 = deleted[0]
        if deleted[0] > 0:
            # 只有这轮真删了账号（列表位移容易漏行）才做第二遍复核，没删就直接收工，省一半时间
            _st("清理：已到列表最上方，再从上往下复核一遍（防漏行）")
            _scan(up=False)
            if _stop():
                _st("清理已停止")
                return False
            if deleted[0] > _mark2:
                _st("清理：复核时又清掉 %d 个，再向上收一遍" % (deleted[0] - _mark2))
                _scan(up=True)
        else:
            _st("清理：列表里没有多余账号，跳过复核")
        # 点「完成」退出删除模式
        q = _clean_q(w)
        c = None
        if q is not None:
            c = _clean_find_word(_clean_ocr_q(q), ("完成",), fy0=0.66, fy1=0.86)
        if c is None:
            c = (0.500, 0.765)
        _st("清理：点「完成」退出删除模式")
        _clean_tap_norm(w, c[0], c[1], q)
        _time.sleep(1.0)
        # 点账号列表右上角 ✕ 关闭弹窗（截图6 箭头处）
        for _i in range(4):
            if _stop():
                break
            q3 = _clean_q(w)
            if q3 is None:
                break
            try:
                if not _clean_list_open_q(q3):
                    break
            except Exception:
                pass
            _st("清理：点 ✕ 关闭账号列表")
            _clean_tap_norm(w, 0.702, 0.264, q3)
            _time.sleep(0.8)
        q4 = _clean_q(w)
        if q4 is not None:
            try:
                if _clean_list_open_q(q4):
                    _send_back(getattr(w, "canvas", None))
                    _time.sleep(0.8)
            except Exception:
                pass
        if targets:
            if deleted[0]:
                _st("账号清理完成：删除 %d 个多余账号" % deleted[0])
            else:
                _st("账号清理完成：账号列表已对应后台换号数据")
        else:
            _st("账号清理完成：后台换号数据为空，已清除全部账号（%d 个）" % deleted[0])
        return True
    except Exception as e:
        _log("clean account list err %r" % (e,))
        try:
            _st("清理异常：%s" % str(e)[:40])
        except Exception:
            pass
        return False




def _mh_shot_arr(w):
    """截当前设备画面，返回 (QImage, numpy RGB 数组)。

    优先走设备 HTTP 实时截图：canvas 是视频流缓存帧，画面会滞后、方向还可能和
    当前窗口不一致，用旧帧算出来的坐标点下去必然偏。拿不到实时图再退回 canvas。
    """
    from PySide6.QtGui import QImage
    import numpy as _np

    def _pack(q):
        if q is None or q.isNull():
            return None, None
        q2 = q.convertToFormat(QImage.Format_RGB888)
        wd, ht, bpl = q2.width(), q2.height(), q2.bytesPerLine()
        a = _np.frombuffer(bytes(q2.constBits()), dtype=_np.uint8)
        if a.size < bpl * ht:
            return q, None
        a = a[:bpl * ht].reshape(ht, bpl)[:, :wd * 3].reshape(ht, wd, 3).astype(_np.int32)
        return q, a

    try:
        import urllib.request as _ur
        pk = str(getattr(w, "_pk", "") or "")
        hp = pk.split(":")[0].strip()
        if hp.count(".") == 3:
            url = "http://%s:4399/api/screenshot?type=2" % hp
            data = _ur.urlopen(url, timeout=3.0).read()
            q1, a1 = _pack(QImage.fromData(data))
            if a1 is not None:
                return q1, a1
    except Exception:
        pass
    try:
        q, a = _pack(_dev_shot_image(w))
        if a is None:
            return q, None
        return q, a
    except Exception as e:
        _log("shot arr err %r" % (e,))
        return None, None


def _mh_find_ball(a):
    """找脚本悬浮窗的安卓机器人方块（青绿底+白机器人）：贴边、半露都算。"""
    import numpy as _np
    if a is None:
        return None
    H, W, _ = a.shape
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    teal = (g > 85) & ((g - r) > 20) & ((g - b) > -5) & (b > 60) & (r < 130)
    if int(teal.sum()) < 40:
        return None
    ii = _np.zeros((H + 1, W + 1), _np.int32)
    ii[1:, 1:] = _np.cumsum(_np.cumsum(teal.astype(_np.int32), 0), 1)
    best = None
    bandL = max(6, int(W * 0.13))
    bandR = max(6, int(W * 0.13))
    for s in (16, 20, 24, 28, 32, 38, 44):
        if s >= H or s >= W:
            continue
        n = ii[s:, s:] - ii[:-s, s:] - ii[s:, :-s] + ii[:-s, :-s]
        if n.size == 0:
            continue
        for side in ("L", "R"):
            nn = n.copy()
            if side == "L":
                nn[:, max(0, bandL - s):] = 0
            else:
                lim = n.shape[1] - max(0, bandR - s)
                if lim > 0:
                    nn[:, :lim] = 0
            if not nn.any():
                continue
            k = int(nn.argmax())
            yy, xx = divmod(k, nn.shape[1])
            cnt = int(nn[yy, xx])
            if cnt < 20:
                continue
            dens = cnt / float(s * s)
            if dens < 0.20:
                continue
            x0, y0 = xx, yy
            # 悬浮球贴左/右边缘，可在上下任意高度（用户会拖到右上角）
            if side == "L" and x0 > W * 0.10:
                continue
            if side == "R" and (x0 + s) < W * 0.90:
                continue
            inner = a[y0:y0 + s, x0:x0 + s]
            white = int(((inner[:, :, 0] > 195) & (inner[:, :, 1] > 195) &
                         (inner[:, :, 2] > 195)).sum())
            R2 = int(s * 1.05)
            ax0, ay0 = max(0, x0 - R2), max(0, y0 - R2)
            ax1, ay1 = min(W, x0 + s + R2), min(H, y0 + s + R2)
            reg = a[ay0:ay1, ax0:ax1]
            mx = reg.max(axis=2); mn = reg.min(axis=2); lum = reg.mean(axis=2)
            grayf = float((((mx - mn) < 34) & (lum > 36) & (lum < 120)).mean())
            score = dens
            edge = 0.0
            if x0 < W * 0.10 or (x0 + s) > W * 0.90 or y0 < H * 0.10 or (y0 + s) > H * 0.90:
                edge = 0.35
            score += edge
            if side == "L":
                score += 0.30
            if 20 <= white <= 500:
                score += 0.22
            elif white > 500:
                score += 0.05
            if grayf > 0.26:
                score += 0.25
            if best is None or score > best[0]:
                best = (round(score, 2), x0 + s / 2.0, y0 + s / 2.0, s, white,
                        round(grayf, 2), round(dens, 2), edge > 0)
    if best is None:
        return None
    return {"fx": best[1] / float(W), "fy": best[2] / float(H),
            "px": best[1], "py": best[2], "size": best[3], "white": best[4],
            "gray": best[5], "dens": best[6], "edge": best[7],
            "score": best[0], "W": W, "H": H}


def _mh_icon_at(a, px, py, rad):
    """判断某处是不是悬浮窗的图标方块（深灰底 + 大片白色图形），返回白色像素数。"""
    try:
        H, W, _ = a.shape
        r = int(max(10, rad))
        x0, y0 = max(0, int(px - r)), max(0, int(py - r))
        x1, y1 = min(W, int(px + r)), min(H, int(py + r))
        if x1 - x0 < 8 or y1 - y0 < 8:
            return 0
        reg = a[y0:y1, x0:x1]
        white = int(((reg[:, :, 0] > 190) & (reg[:, :, 1] > 190) & (reg[:, :, 2] > 190)).sum())
        mx = reg.max(axis=2); mn = reg.min(axis=2); lum = reg.mean(axis=2)
        grayf = float((((mx - mn) < 40) & (lum > 30) & (lum < 125)).mean())
        if grayf < 0.18:
            return 0
        return white
    except Exception:
        return 0


def _mh_tap_px(w, q, px, py, hold=0.06):
    """在设备画面像素坐标处点一下；hold>0.15 时按住那么久（长按）。坐标换算与清理流程一致。"""
    try:
        if q is None:
            return False
        if hold <= 0.15:
            return bool(_tap_screen_xy(w, px, py, q.width(), q.height()))
        canvas = getattr(w, "canvas", None)
        touch = getattr(canvas, "touch", None) if canvas is not None else None
        if canvas is None or touch is None:
            return False
        sw, sh = float(q.width()), float(q.height())
        dx = dy = None
        try:
            ox, oy, dw, dh = _image_rect(canvas)
            if dw >= 20.0 and dh >= 20.0:
                pt = _to_dev(canvas, ox + dw * (px / sw), oy + dh * (py / sh))
                if pt:
                    dx, dy = float(pt[0]), float(pt[1])
        except Exception:
            pass
        if dx is None or dy is None:
            lw, lh = _logical_size(canvas)
            lw = float(lw or sw); lh = float(lh or sh)
            if (sw > sh) != (lw > lh):
                dx = py * lw / max(1.0, sh)
                dy = px * lh / max(1.0, sw)
            else:
                dx = px * lw / max(1.0, sw)
                dy = py * lh / max(1.0, sh)
        lw, lh = _logical_size(canvas)
        dx = max(1.0, min(float(lw) - 2.0, dx))
        dy = max(1.0, min(float(lh) - 2.0, dy))
        with _GEST_LOCK:
            _send_cmd(touch, {"cmd": "touchdown", "id": 1,
                              "x": int(round(dx)), "y": int(round(dy))})
            _time.sleep(hold)
            _send_cmd(touch, {"cmd": "touchup", "id": 1})
        return True
    except Exception as e:
        _log("tap px err %r" % (e,))
        return False


def _mh_icon_blocks(a):
    """在画面底部找出悬浮窗那一排图标方块（深灰底+白图案），返回按 x 排序的列表。"""
    import numpy as _np
    try:
        H, W, _ = a.shape
        y0 = int(H * 0.78)
        band = a[y0:int(H * 0.998)]
        bh = band.shape[0]
        r, g, b = band[:, :, 0], band[:, :, 1], band[:, :, 2]
        mx = band.max(axis=2); mn = band.min(axis=2); lum = band.mean(axis=2)
        gray = (mx - mn < 34) & (lum > 40) & (lum < 132)
        white = (r > 190) & (g > 190) & (b > 190)
        teal = (g > 100) & ((g - r) > 50) & (b > 80) & (r < 105)
        gc = gray.sum(axis=0)
        hi = max(6, int(bh * 0.16))
        lo = max(3, int(bh * 0.07))
        out = []
        x = 0
        while x < W:
            if gc[x] >= hi:
                s = x
                while x < W and gc[x] >= lo:
                    x += 1
                e = x - 1
                if 16 <= (e - s + 1) <= 120:
                    wc = int(white[:, s:e + 1].sum())
                    tc = int(teal[:, s:e + 1].sum())
                    if wc >= 40 or tc >= 150:
                        out.append({"x0": s, "x1": e, "cx": (s + e) / 2.0,
                                    "w": e - s + 1, "white": wc, "teal": tc})
            else:
                x += 1
        return out
    except Exception:
        return []


def _mh_pick_play(blocks):
    """从方块里挑出「启动」那个：机器人（青绿最多）右边第一个白图标块。"""
    if not blocks:
        return None
    b0 = max(blocks, key=lambda d: d["teal"])
    right = [d for d in blocks if d["x0"] > b0["x1"]]
    if right:
        return right[0]
    left = [d for d in blocks if d["x1"] < b0["x0"]]
    if left:
        return left[-1]
    return None
    """在展开后的悬浮窗底部找「启动/暂停/停止」文字，返回图标位置 (px,py) 或 None。"""
    try:
        items = list(_aux_ocr_q(q) or [])
    except Exception:
        items = []
    if dump:
        _log("script btn ocr n=%d %r" % (
            len(items), [(str(it.get("text") or ""), round(float(it.get("fx") or 0), 3),
                          round(float(it.get("fy") or 0), 3)) for it in items][:30]))
    want = {"start": ("启动", "运行", "开始"),
            "pause": ("暂停", "继续"),
            "stop": ("停止", "结束")}.get(action, ())
    lab = None
    for it in items:
        t = str(it.get("text") or "")
        if not t or not any(n in t for n in want):
            continue
        fy = float(it.get("fy") or 0)
        if fy < 0.78:
            continue
        if lab is None or fy > float(lab.get("fy") or 0):
            lab = it
    if lab is None:
        return None
    px = float(lab.get("fx") or 0) * q.width()
    py = max(0.0, float(lab.get("fy") or 0) - 0.042) * q.height()
    _log("script btn %s: 认字 %r -> (%.0f,%.0f)" % (action, lab.get("text"), px, py))
    return px, py


def _mh_runs1d(vec, thr=4):
    """一维投影取连续段（白列/白行），返回 [(s,e), ...]。"""
    runs = []
    s = None
    for i, v in enumerate(vec):
        if v >= thr:
            if s is None:
                s = i
        else:
            if s is not None:
                runs.append((s, i))
                s = None
    if s is not None:
        runs.append((s, len(vec)))
    merged = []
    for s, e in runs:
        if merged and s - merged[-1][1] <= 8:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


def _mh_icons(a, cx, cy):
    """悬浮球旁边那排等间距图标（停止/设置/暂停）：水平向右/左、垂直向下/上都试。
    返回 ([(x,y), ...], 方向)；认不出就返回 ([], None)。"""
    try:
        H, W = a.shape[0], a.shape[1]
        Wf = float(W)
        # 球本身是青绿底，剔除它，别把球当成第 3 个图标
        _rr, _gg, _bb = a[:, :, 0], a[:, :, 1], a[:, :, 2]
        _teal = (_gg > 85) & ((_gg - _rr) > 20) & ((_gg - _bb) > -5) & (_bb > 60) & (_rr < 130)

        def _is_ball_pt(x, y):
            try:
                xx0 = max(0, int(x) - 9); xx1 = min(W, int(x) + 10)
                yy0 = max(0, int(y) - 9); yy1 = min(H, int(y) + 10)
                reg = _teal[yy0:yy1, xx0:xx1]
                return reg.size > 0 and float(reg.mean()) > 0.06
            except Exception:
                return False

        band = 13
        dmin = max(28.0, 0.038 * Wf)
        dmax = max(90.0, 0.125 * Wf)
        best = None
        # 四个方向：(名字, 沿方向起始偏移, 沿方向结束, 优先级加分)
        dirs = (("R", 24, 0.50, 12.0), ("D", 24, 0.55, 8.0),
                ("U", 24, -0.55, 4.0), ("L", 24, -0.50, 2.0))
        for name, off, frac, bonus in dirs:
            try:
                if name in ("R", "L"):
                    y0 = max(0, int(cy - band))
                    y1 = min(H, int(cy + band))
                    if y1 - y0 < 8:
                        continue
                    if name == "R":
                        x0 = max(0, int(cx + off))
                        x1 = min(W, int(cx + frac * Wf))
                        sign = 1.0
                    else:
                        x0 = max(0, int(cx + frac * Wf))
                        x1 = min(W, int(cx - off))
                        sign = -1.0
                    if x1 - x0 < 20:
                        continue
                    sub = a[y0:y1, x0:x1]
                    white = ((sub[:, :, 0] > 195) & (sub[:, :, 1] > 195) & (sub[:, :, 2] > 195))
                    runs = _mh_runs1d(white.sum(axis=0), 4)
                    cands = []
                    for s, e in runs:
                        if 2 <= (e - s) <= 62:
                            x = x0 + (s + e) / 2.0
                            if _is_ball_pt(x, cy):
                                continue
                            cands.append((x, float(cy)))
                    if sign < 0:
                        cands = cands[::-1]
                else:
                    x0 = max(0, int(cx - band))
                    x1 = min(W, int(cx + band))
                    if x1 - x0 < 8:
                        continue
                    if name == "D":
                        y0 = max(0, int(cy + off))
                        y1 = min(H, int(cy + frac * H))
                        sign = 1.0
                    else:
                        y0 = max(0, int(cy + frac * H))
                        y1 = min(H, int(cy - off))
                        sign = -1.0
                    if y1 - y0 < 20:
                        continue
                    sub = a[y0:y1, x0:x1]
                    white = ((sub[:, :, 0] > 195) & (sub[:, :, 1] > 195) & (sub[:, :, 2] > 195))
                    runs = _mh_runs1d(white.sum(axis=1), 4)
                    cands = []
                    for s, e in runs:
                        if 2 <= (e - s) <= 62:
                            y = y0 + (s + e) / 2.0
                            if _is_ball_pt(cx, y):
                                continue
                            cands.append((float(cx), y))
                    if sign < 0:
                        cands = cands[::-1]
                if len(cands) < 2:
                    continue
                # 从紧挨球的那个开始做等间距链（最多 3 个）
                chain = []
                for i in range(len(cands)):
                    d0 = abs(cands[i][0] - cx) + abs(cands[i][1] - cy)
                    if not (dmin <= d0 <= 0.16 * max(Wf, float(H)) + 40):
                        continue
                    one = [cands[i]]
                    for c in cands[i + 1:]:
                        d = abs(c[0] - one[-1][0]) + abs(c[1] - one[-1][1])
                        if len(one) == 1:
                            if dmin <= d <= dmax:
                                one.append(c)
                            elif d > dmax * 1.2:
                                break
                        else:
                            prev = abs(one[-1][0] - one[-2][0]) + abs(one[-1][1] - one[-2][1])
                            # 必须和上一段间距基本一致，否则是旁边的杂块
                            if abs(d - prev) <= 12 and len(one) < 3:
                                one.append(c)
                            elif d > prev * 2:
                                break
                    if len(one) > len(chain):
                        chain = one
                _log("icons %s cx=%d cy=%d cands=%r chain=%r" % (
                    name, cx, cy, [(round(p[0]), round(p[1])) for p in cands],
                    [(round(p[0]), round(p[1])) for p in chain]))
                if len(chain) >= 2:
                    score = len(chain) * 100.0 + bonus
                    if best is None or score > best[0]:
                        best = (score, chain, name)
            except Exception:
                continue
        if best is None:
            return [], None
        chain = list(best[1])
        # 统一按屏幕从左到右（竖排则从上到下）：idx1=停止、idx2=设置、idx3=暂停
        _hx = abs(chain[-1][0] - chain[0][0]) >= abs(chain[-1][1] - chain[0][1])
        chain.sort(key=(lambda p: p[0]) if _hx else (lambda p: p[1]))
        stepx = chain[-1][0] - chain[0][0]
        stepy = chain[-1][1] - chain[0][1]
        n = len(chain) - 1
        stepx /= float(n)
        stepy /= float(n)
        while len(chain) < 3:
            nx = chain[-1][0] + stepx
            ny = chain[-1][1] + stepy
            if not (2 <= nx <= W - 3 and 2 <= ny <= H - 3):
                break
            chain.append((nx, ny))
        _log("icons OK dir=%s chain=%r" % (
            best[2], [(round(p[0]), round(p[1])) for p in chain]))
        return chain, best[2]
    except Exception:
        return [], None


def _mh_play_x(a, cx, cy, idx=1):
    """返回这排图标里第 idx 个的位置 (x,y)；认不出整排返回 None（调用方负责先点球呼出）。"""
    icons, _d = _mh_icons(a, cx, cy)
    if len(icons) >= idx:
        return (icons[idx - 1][0], icons[idx - 1][1])
    return None


def _mh_find_dot(a):
    """找 iPhone 辅助触控那个半透明白点（只在左右边带里：亮的圆 + 细白环）。"""
    try:
        import numpy as _np
        import cv2 as _cv2
        H, W, _ = a.shape
        u8 = _np.clip(a, 0, 255).astype(_np.uint8)
        lum = _cv2.cvtColor(u8, _cv2.COLOR_RGB2GRAY).astype(_np.float32)
        mx = u8.max(axis=2).astype(_np.float32)
        mn = u8.min(axis=2).astype(_np.float32)
        sat = mx - mn
        best = None
        band = int(W * 0.26)
        for r in (26, 29, 32, 35, 38, 41):
            k = 2 * r + 5
            c0 = r + 2
            yy, xx = _np.mgrid[0:k, 0:k]
            d = _np.sqrt((xx - c0) ** 2 + (yy - c0) ** 2)
            ring = _np.zeros((k, k), _np.float32)
            ring[(d > r - 2.6) & (d <= r + 0.6)] = 1.0
            ring /= max(1.0, ring.sum())
            inner = (d <= r - 8).astype(_np.float32)
            inner /= max(1.0, inner.sum())
            ringmap = _cv2.filter2D(lum, -1, ring)
            innermap = _cv2.filter2D(lum, -1, inner)
            satmap = _cv2.filter2D(sat, -1, inner)
            score = _np.where(
                (ringmap >= 196) & (innermap >= 118) & (innermap <= 246) &
                (satmap <= 58) & ((ringmap - innermap) >= 8),
                (ringmap - innermap) + ringmap * 0.05 - satmap * 0.5, -999.0)
            pad = c0 + 4
            score[:pad, :] = -999
            score[-pad:, :] = -999
            score[:, :pad] = -999
            score[:, -pad:] = -999
            score[:, band:W - band] = -999
            idx = int(_np.argmax(score))
            y1, x1 = divmod(idx, W)
            s = float(score[y1, x1])
            if s >= 22 and (best is None or s > best[0]):
                best = (s, x1, y1, r)
        if best is None:
            return None
        return {"px": float(best[1]), "py": float(best[2]), "r": int(best[3])}
    except Exception:
        return None


def _mh_drag_px(w, q, p0, p1):
    """从截图坐标 p0 慢速拖到 p1（拖动小白点用）。"""
    try:
        canvas = getattr(w, "canvas", None)
        touch = getattr(canvas, "touch", None) if canvas is not None else None
        if canvas is None or touch is None or q is None:
            return False
        sw, sh = float(q.width()), float(q.height())
        ox, oy, dw, dh = _image_rect(canvas)
        p_a = _to_dev(canvas, ox + dw * (float(p0[0]) / sw), oy + dh * (float(p0[1]) / sh))
        p_b = _to_dev(canvas, ox + dw * (float(p1[0]) / sw), oy + dh * (float(p1[1]) / sh))
        if not p_a or not p_b:
            return False
        x0, y0 = float(p_a[0]), float(p_a[1])
        x1, y1 = float(p_b[0]), float(p_b[1])
        with _GEST_LOCK:
            _send_cmd(touch, {"cmd": "touchdown", "id": 1,
                              "x": int(round(x0)), "y": int(round(y0))})
            _time.sleep(0.20)
            for i in range(1, 13):
                t = i / 12.0
                _send_cmd(touch, {"cmd": "touchmove", "id": 1,
                                  "x": int(round(x0 + (x1 - x0) * t)),
                                  "y": int(round(y0 + (y1 - y0) * t))})
                _time.sleep(0.03)
            _time.sleep(0.12)
            _send_cmd(touch, {"cmd": "touchup", "id": 1})
        return True
    except Exception as e:
        _log("drag px err %r" % (e,))
        return False


def _mh_dodge_dot(w, q, a, cx, cy):
    """iPhone 小白点盖住悬浮球/图标时，先把它拖到不挡人的角落。"""
    dot = _mh_find_dot(a)
    if dot is None:
        return False
    if abs(dot["px"] - cx) + abs(dot["py"] - cy) > 140:
        _log("dot at (%.0f,%.0f) 不挡球，不动" % (dot["px"], dot["py"]))
        return False
    H, W = a.shape[0], a.shape[1]
    if cx < W * 0.5:
        pts = [(W - 42.0, 50.0), (W - 42.0, H - 50.0), (42.0, H - 160.0)]
    else:
        pts = [(42.0, 50.0), (42.0, H - 50.0), (W - 42.0, H - 160.0)]
    dst = pts[0]
    for p in pts:
        if abs(p[0] - cx) + abs(p[1] - cy) > 200:
            dst = p
            break
    ok = _mh_drag_px(w, q, (dot["px"], dot["py"]), dst)
    _log("dot dodge (%.0f,%.0f)->(%.0f,%.0f) r=%d ok=%r"
         % (dot["px"], dot["py"], dst[0], dst[1], dot["r"], ok))
    return bool(ok)


def _mh_script_btn_click(w, action):
    """点脚本悬浮窗：收起状态先点悬浮球呼出，再点 ▶（停止走长按）。"""
    _log("script btn click %s v=cq" % action)
    idx = 3 if action == "pause" else 1
    try:
        q, a = _mh_shot_arr(w)
        if a is None:
            _log("script btn %s: 截不到画面" % action)
            return False
        try:
            q.save(r"C:\Users\Z\Doubao\chats\2026-12-20\new-chat-46\btn_before.png")
            _log("script btn %s: 分析帧 %dx%d" % (action, a.shape[1], a.shape[0]))
        except Exception:
            pass
        ball = _mh_find_ball(a)
        _log("script btn %s ball=%r" % (action, ball))
        if ball is None or ball.get("score", 0) < 1.0:
            try:
                _H, _W = a.shape[0], a.shape[1]
                ball = {"px": 0.03 * _W, "py": 0.95 * _H, "score": 1.0,
                        "W": _W, "H": _H, "size": 30, "fallback": True}
                _log("script btn %s: 球没认出来，按左下角兜底 (%.0f,%.0f)"
                     % (action, ball["px"], ball["py"]))
            except Exception:
                ball = None
        hit = None
        if ball is not None and ball["score"] >= 1.0:
            cx, cy = ball["px"], ball["py"]
            hit = _mh_play_x(a, cx, cy, idx)
            _c_tried = False
            # 认不出一整排图标就点球呼出（只点一次，第二下会把展开的收起来）
            for _try in range(1):
                if hit is not None:
                    break
                if not _mh_tap_px(w, q, cx, cy, 0.08):
                    _log("script btn %s: 点悬浮球失败" % action)
                    return False
                _log("script btn %s: 点悬浮球呼出 try=%d" % (action, _try + 1))
                _c_tried = True
                _time.sleep(1.20)
                q2, a2 = _mh_shot_arr(w)
                if a2 is None:
                    break
                try:
                    q2.save(r"C:\Users\Z\Doubao\chats\2026-12-20\new-chat-46\script_exp.png")
                except Exception:
                    pass
                b2 = _mh_find_ball(a2)
                # 呼出后球不会动：重识别偏太远就沿用一个球位置（否则会把图标里的白块当球）
                if b2 is None or b2["score"] < 1.0 or (
                        abs(b2["px"] - ball["px"]) + abs(b2["py"] - ball["py"]) > 40):
                    b2 = ball
                cx, cy = b2["px"], b2["py"]
                q = q2
                a = a2
                hit = _mh_play_x(a2, cx, cy, idx)
                _log("script btn %s: 呼出后 play=%r" % (action, hit))
        if hit is None and ball is not None:
            # 认不出图标排时，先看是不是被 iPhone 小白点盖住了：盖住就拖开再认一次
            try:
                _q3, _a3 = _mh_shot_arr(w)
                if _a3 is not None and _mh_dodge_dot(w, _q3, _a3, cx, cy):
                    _time.sleep(0.45)
                    q, a = _mh_shot_arr(w)
                    if a is not None:
                        b3 = _mh_find_ball(a)
                        if b3 is None or b3["score"] < 1.0 or (
                                abs(b3["px"] - ball["px"]) + abs(b3["py"] - ball["py"]) > 40):
                            b3 = ball
                        hit = _mh_play_x(a, b3["px"], b3["py"], idx)
                        _log("script btn %s: 移开小白点后 play=%r" % (action, hit))
            except Exception:
                pass
        if hit is None:
            # 认不出图标排就宁可不动，也不按经验偏移乱点（会把游戏界面点开）
            try:
                q.save(r"C:\Users\Z\Doubao\chats\2026-12-20\new-chat-46\script_last.png")
            except Exception:
                pass
            try:
                if ball is not None and _c_tried:
                    _mh_tap_px(w, q, float(ball["px"]), float(ball["py"]), 0.08)
                    _log("script btn %s: 认不出，点球恢复原状态" % action)
            except Exception:
                pass
            _log("script btn %s: 认不出图标排，不点" % action)
            return False
        hold = 0.08
        ok = _mh_tap_px(w, q, hit[0], hit[1], hold)
        _log("script btn %s tap (%.0f,%.0f) hold=%.2f ok=%r"
             % (action, hit[0], hit[1], hold, ok))
        return bool(ok)
    except Exception as e:
        _log("script btn err %r" % (e,))
        return False


def _mh_style_script_btn(b, txt, tip, c1, c2, c3):
    """统一设置脚本按钮的文字/尺寸/配色；改文字后必须重绘，否则自绘缓存还是旧字。"""
    try:
        from PySide6.QtWidgets import QPushButton
        if not isinstance(b, QPushButton):
            return
        b.setToolTip(tip)
        wd = int(b.width() or 0)
        if wd < 20 or wd > 120:
            wd = 40
        ht = wd if wd <= 44 else max(20, int(round(wd * 0.62)))
        if b.width() != wd or b.height() != ht:
            b.setFixedSize(wd, ht)
        if b.text() != txt:
            b.setText(txt)
        _smooth_paint_btn(b, c1, c2, c3, "#ffffff", 11, None)
        b.update()
    except Exception:
        pass


def _mh_place_script_btns(w):
    """三个脚本按钮放在侧栏容器内、「锁」那一行左侧竖排：不进布局，原生按钮位置一律不动。"""
    try:
        from PySide6.QtWidgets import QPushButton
        from PySide6.QtCore import QPoint
    except Exception:
        return
    ref = getattr(w, "b_lock", None)
    if not isinstance(ref, QPushButton):
        ref = getattr(w, "b_ip", None)
    if not isinstance(ref, QPushButton):
        return
    side = ref.parentWidget() or getattr(w, "_side", None) or w
    if side is None:
        return
    lay = side.layout() if side is not None else None
    try:
        ly = ref.mapTo(side, QPoint(0, 0)).y()
    except Exception:
        ly = 40
    size = 30
    gap = 3
    for i, o in enumerate(("b_script_start", "b_script_pause", "b_script_stop")):
        b = getattr(w, o, None)
        if not isinstance(b, QPushButton):
            continue
        try:
            if lay is not None and lay.indexOf(b) >= 0:
                lay.removeWidget(b)
            if b.parentWidget() is not side:
                b.setParent(side)
            if b.width() != size or b.height() != size:
                b.setFixedSize(size, size)
            b.move(1, ly + i * (size + gap))
            b.raise_()
            b.show()
        except Exception:
            pass
    try:
        if not globals().get("_MH_PLACE_LOGGED"):
            globals()["_MH_PLACE_LOGGED"] = True
            _b0 = getattr(w, "b_script_start", None)
            _log("place dbg w=%r side=%r sideGeo=%r btn0=%r p=%r vis=%r en=%r" % (
                type(w).__name__, type(side).__name__,
                side.geometry() if side is not None else None,
                _b0.geometry() if _b0 is not None else None,
                type(_b0.parentWidget()).__name__ if _b0 is not None else None,
                _b0.isVisible() if _b0 is not None else None,
                _b0.isEnabled() if _b0 is not None else None))
    except Exception:
        pass


def _mh_ensure_script_btns():
    """给每个大屏侧栏补「启动/暂停/停止」三个按钮：只新增，不动原有按钮位置。"""
    try:
        from PySide6.QtWidgets import QApplication, QPushButton
        from PySide6.QtCore import Qt
    except Exception:
        return
    app = QApplication.instance()
    if app is None:
        return
    for w in app.topLevelWidgets():
        try:
            btn = getattr(w, "b_home", None)
            if btn is None or not isinstance(btn, QPushButton):
                continue
            if isinstance(getattr(w, "b_script_stop", None), QPushButton):
                for _o, _t, _tip, _act, _a1, _a2, _a3 in (
                        ("b_script_start", "启", "点手机里脚本悬浮窗的「启动」", "start",
                         "#2ecc40", "#41d857", "#25b337"),
                        ("b_script_pause", "暂", "点手机里脚本悬浮窗的「暂停」", "pause",
                         "#ff9500", "#ffa726", "#e08600"),
                        ("b_script_stop", "停", "点手机里脚本悬浮窗的「停止」", "stop",
                         "#ff3b30", "#ff5b52", "#e0342a")):
                    _b = getattr(w, _o, None)
                    _mh_style_script_btn(_b, _t, _tip, _a1, _a2, _a3)
                    if isinstance(_b, QPushButton):
                        # 只在第一次挂事件：每 tick 断开重连会让按下与抬起跨 tick 时丢掉 clicked
                        if not getattr(_b, "_mh_script_hooked", False):
                            try:
                                _b.clicked.connect(
                                    lambda _=False, ww=w, aa=_act: _mh_script_btn_click(ww, aa))
                                _b._mh_script_hooked = True
                            except Exception:
                                pass
                        try:
                            _b.setEnabled(True)
                        except Exception:
                            pass
                _mh_place_script_btns(w)
                continue
            side = getattr(w, "_side", None) or btn.parentWidget() or w
            if side is None:
                continue
            size = int(btn.width() or 40)
            if size < 20 or size > 120:
                size = 40
            lay = side.layout() if side is not None else None
            prev = getattr(w, "b_ip", None)
            if not isinstance(prev, QPushButton):
                prev = btn
            for obj, txt, tip, act, c1, c2, c3 in (
                    ("b_script_start", "启", "点手机里脚本悬浮窗的「启动」", "start",
                     "#2ecc40", "#41d857", "#25b337"),
                    ("b_script_pause", "暂", "点手机里脚本悬浮窗的「暂停」", "pause",
                     "#ff9500", "#ffa726", "#e08600"),
                    ("b_script_stop", "停", "点手机里脚本悬浮窗的「停止」", "stop",
                     "#ff3b30", "#ff5b52", "#e0342a")):
                sb = QPushButton(w)
                sb.setObjectName(obj)
                sb.setCursor(Qt.PointingHandCursor)
                _mh_style_script_btn(sb, txt, tip, c1, c2, c3)
                sb.clicked.connect(lambda _=False, ww=w, aa=act: _mh_script_btn_click(ww, aa))
                setattr(w, obj, sb)
                sb.show()
                prev = sb
            _mh_place_script_btns(w)
            _log("script btns added dev=%s" % _live_dev_no(w))
        except Exception as e:
            _log("script btns err %r" % (e,))


def _mh_script_tick():
    """定时刷新用：每次热载入都重新定义，保证绑定的是最新实现。"""
    try:
        _mh_ensure_script_btns()
    except Exception:
        pass
    try:
        # 调试通道：C:\wxsniff\tap_req.json 写 [[x,y],...]，tick 里依次点一次后删掉该文件
        import os as _os9
        import json as _js9
        _rq9 = r"C:\Users\Z\Doubao\chats\2026-12-20\new-chat-46\tap_req.json"
        if _os9.path.exists(_rq9):
            _pts9 = None
            try:
                with open(_rq9, "r", encoding="utf-8") as _f9:
                    _pts9 = _js9.load(_f9)
            finally:
                try:
                    _os9.remove(_rq9)
                except Exception:
                    pass
            if _pts9:
                from PySide6.QtWidgets import QApplication as _QA9
                _ap9 = _QA9.instance()
                _tg9 = None
                for _w9 in (_ap9.topLevelWidgets() if _ap9 is not None else []):
                    if getattr(_w9, "canvas", None) is not None and _w9.isVisible():
                        _tg9 = _w9
                        break
                if _tg9 is not None:
                    _q9, _a9 = _mh_shot_arr(_tg9)
                    if _q9 is not None:
                        for _p9 in _pts9:
                            _mh_tap_px(_tg9, _q9, float(_p9[0]), float(_p9[1]), 0.08)
                            _time.sleep(0.7)
                        _log("dbg req tap %r" % (_pts9,))
    except Exception as _e9:
        _log("dbg req err %r" % (_e9,))
    try:
        # 热载入换了实现后，按钮的 clicked 必须重连一次，否则还指向旧命名空间里的老函数
        from PySide6.QtWidgets import QApplication, QPushButton
        app = QApplication.instance()
        ver = globals().get("FLOW_VER")
        if app is not None and globals().get("_MH_BTN_VER") != ver:
            globals()["_MH_BTN_VER"] = ver
            try:
                for _w in app.topLevelWidgets():
                    if _w.__class__.__name__ != "LiveWindow":
                        continue
                    _ks = {}
                    for _k, _v in list(getattr(_w, "__dict__", {}).items()):
                        if isinstance(_v, (str, int, float)) and len(str(_v)) < 40:
                            _ks[_k] = _v
                    _cv = getattr(_w, "canvas", None)
                    _ck = {}
                    for _k, _v in list(getattr(_cv, "__dict__", {}).items()):
                        if isinstance(_v, (str, int, float)) and len(str(_v)) < 40:
                            _ck[_k] = _v
                    _log("dbg lw title=%r keys=%r canvasKeys=%r"
                         % (_w.windowTitle(), _ks, _ck))
            except Exception as _e8:
                _log("dbg lw err %r" % (_e8,))
            n = 0
            for _w in app.topLevelWidgets():
                for _o, _act in (("b_script_start", "start"),
                                 ("b_script_pause", "pause"),
                                 ("b_script_stop", "stop")):
                    _bb = getattr(_w, _o, None)
                    if not isinstance(_bb, QPushButton):
                        continue
                    try:
                        _bb.clicked.disconnect()
                    except Exception:
                        pass
                    try:
                        _bb.clicked.connect(
                            lambda _=False, ww=_w, aa=_act: _mh_script_btn_click(ww, aa))
                        n += 1
                    except Exception:
                        pass
            if n:
                _log("script btns: rebound ver=%s n=%d" % (ver, n))
    except Exception as _e1:
        _log("script btns rebind err %r" % (_e1,))


try:
    _sc0 = globals().get("_scan")
    if getattr(_sc0, "_mh_script_wrapped", False):
        _org = None
        try:
            _org = (getattr(_sc0, "__globals__", None) or {}).get("_mh_orig_scan")
        except Exception:
            _org = None
        if _org is not None and not getattr(_org, "_mh_script_wrapped", False):
            _scan = _org
            _sc0 = _org
    _T0 = globals().get("_T")
    _tm = _T0.get("timer") if isinstance(_T0, dict) else None
    if _tm is not None and _sc0 is not None:
        try:
            _tm.timeout.disconnect()
        except Exception:
            pass
        _tm.timeout.connect(_sc0)
        _tm.timeout.connect(_mh_script_tick)
        _log("script btns: timer bound tick")
except Exception as _e0:
    _log("script btns wrap err %r" % (_e0,))



# ==================== 安全验证识别：含「账号存在被盗风险」页 ====================

_RISK_TXT_WORDS = ("存在被盗风险", "通过修改密码", "反馈登录问题", "需要进行安全验证",
                   "为保障您的账号安全")
_SV_TXT_CACHE = {"key": None, "t": 0.0, "txt": ""}


def _is_safe_verify_risk_page(q):
    """「安全验证：经检测您的账号xxx存在被盗风险…通过修改密码[推荐] / 反馈登录问题」这一页，
    没有大蓝「下一步」，老判据认不出来，这里按正文文字认成安全验证页。"""
    try:
        if q is None:
            return False
        txt = _sv_ocr_union(q)
        if not txt:
            return False
        if ("安全验证" in txt) and any(wd in txt for wd in _RISK_TXT_WORDS):
            return True
        return any(wd in txt for wd in ("存在被盗风险", "通过修改密码", "反馈登录问题"))
    except Exception:
        return False


def _sv_ocr_union(q):
    """安全验证判据用的整块 OCR：按截图缓存 4 秒，避免每次界面判断都重跑 OCR（多开会卡）。"""
    try:
        try:
            k = int(q.cacheKey())
        except Exception:
            k = id(q)
        now = _time.monotonic()
        if _SV_TXT_CACHE.get("key") == k and now - float(_SV_TXT_CACHE.get("t") or 0) < 4.0:
            return str(_SV_TXT_CACHE.get("txt") or "")
        items = []
        try:
            items = _ocr_region_q(q, 0.02, 0.22, 0.80, 0.66)
        except Exception:
            items = []
        txt = "".join(str(it.get("text") or "") for it in (items or []))
        txt = txt.replace(" ", "").replace("　", "")
        _SV_TXT_CACHE.update({"key": k, "t": now, "txt": txt})
        return txt
    except Exception:
        return ""


def _sv_blue_btn(q):
    """这一页下部有没有大蓝按钮（「下一步」）：便宜门槛，先挡住绝大多数正常页。"""
    try:
        return _screen_kind_count(q, 0.26, 0.76, 0.55, 0.69, "blue", 2) >= 900
    except Exception:
        return False


def _is_safe_verify_phone_page(q):
    """「安全验证：请输入任意手机进行安全验证 + 输入框 + 下一步」这一页：
    长得跟手机号登录页很像（+86 + 下一步），会被判成 phone_login 于是傻点「网易邮箱」，
    这里按正文「任意手机 / 进行安全验证」认成安全验证页。"""
    try:
        if q is None:
            return False
        txt = _sv_ocr_union(q)
        if not txt:
            return False
        if ("任意手机" in txt) or ("进行安全验证" in txt):
            return True
        return ("安全验证" in txt) and ("手机" in txt) and ("+86" not in txt)
    except Exception:
        return False


try:
    _is_safe_verify_page_orig
except NameError:
    _is_safe_verify_page_orig = _is_safe_verify_page


def _is_safe_verify_page(img):
    """安全验证页识别（含：请输入任意手机验证 / 账号存在被盗风险·通过修改密码）。"""
    try:
        if _is_safe_verify_phone_page(img) or _is_safe_verify_risk_page(img):
            return True
    except Exception:
        pass
    try:
        return _is_safe_verify_page_orig(img)
    except Exception:
        return False


try:
    _ocr_login_state_q_orig
except NameError:
    _ocr_login_state_q_orig = _ocr_login_state_q


def _ocr_login_state_q(img):
    """界面识别：安全验证（任意手机验证页 / 被盗风险页 / 账号风险页）优先判成 safe_verify，
    避免被手机号登录页/其他登录页抢走，从而傻乎乎继续点「网易邮箱」登录。
    正常页面不加跑 OCR（多开时省时间，不然助手像卡死）。"""
    try:
        st0 = _ocr_login_state_q_orig(img)
    except Exception:
        st0 = "unknown"
    # 邮箱密码页/标题页/用户中心/游戏内这些不会再被安全验证页冒充，直接返回
    if st0 in ("email_pw", "title", "user_center", "settings", "logout_confirm", "in_game", "menu"):
        return st0
    try:
        if _sv_blue_btn(img) or st0 in ("unknown", "tips", "quick_login", "other_login", "phone_login"):
            if _is_safe_verify_page(img) or _is_account_risk_page(img):
                return "safe_verify"
    except Exception:
        pass
    return st0



# ==================== 一键连：账号清理执行不了就跳过 ====================
def _lian_worker(w, btn, count):
    def set_status(s):
        try:
            w._mh_lian_status = str(s)
        except Exception:
            pass
        _log("lian %s" % s)
        _lian_append_log(w, s)

    def _take_uc_moved(acct_):
        """用户中心那一步是否已把这个账号移入「盒子无效」：是则消费掉标记并返回 True（调用方不再重复移 WPS）。"""
        try:
            if _uc_invalid_already(w, acct_):
                _uc_invalid_clear(w)
                return True
        except Exception:
            pass
        return False

    original_clip = _win_clip_get()
    cdp = None
    ok_count = 0
    invalid_count = 0
    try:
        _LIAN_SPEED_TLS.active = True
        _LIAN_SPEED_TLS.pause_w = w
        _LIAN_SPEED_TLS.paused_total = 0.0
        _LIAN_SPEED_TLS.pause_start = 0.0
    except Exception:
        pass
    try:
        set_status("连接 WPS 表格…")
        cdp, err = _wps_connect()
        if cdp is None:
            set_status(err)
            return
        # ① 开工先认界面：停在哪就从哪续做；停在人脸/温馨提示/安全验证＝当前号是异常账号，先处理掉它
        _st0 = _lian_detect_state(w)
        if _st0 == "device_risk":
            set_status("当前停在「当前设备有风险」页面＝设备问题，已停止（不清理、不移入盒子无效）")
            return
        if _st0 in ("face", "tips", "safe_verify"):
            _st0_name = {"face": "人脸识别", "tips": "温馨提示", "safe_verify": "安全验证"}.get(_st0, _st0)
            set_status("当前停在%s界面，先按异常账号处理…" % _st0_name)
            _acct0, _line0 = "", ""
            try:
                _wps_open_sheet(cdp, "盒子（全新")
                _rows0 = _wps_read_rows(cdp)
                if _rows0:
                    _line0 = _rows0[0]
                    _acct0, _pwd0 = _wps_parse_login_row(_line0)
            except Exception as _e0:
                _log("lian pre-invalid read row err %r" % (_e0,))
            _inv_ok0 = False
            if _st0 == "safe_verify":
                _inv_ok0 = _safe_verify_invalid_flow(
                    w, stop_fn=lambda ww=w: _lian_stopped(ww),
                    status_fn=lambda s_: set_status("异常处理：%s" % s_), acct=_acct0)
            else:
                _inv_ok0 = _invalid_account_flow(
                    w, stop_fn=lambda ww=w: _lian_stopped(ww),
                    status_fn=lambda s_: set_status("异常处理：%s" % s_), acct=_acct0)
            if _lian_stopped(w):
                set_status("已停止")
                return
            if _inv_ok0:
                invalid_count += 1
                if _acct0 and _line0:
                    if _take_uc_moved(_acct0):
                        set_status("当前异常账号 %s 已在用户中心识别并移入「盒子无效」，跳过重复移动，继续后面流程…" % _acct0)
                    else:
                        _mv0, _mm0 = _wps_move_sync(_acct0, _line0, "invalid", reason=_st0_name)
                        if _mv0:
                            set_status("当前异常账号 %s 已处理并移入「盒子无效」，继续后面流程…" % _acct0)
                        else:
                            set_status("异常账号已切号，但移入「盒子无效」失败：%s" % _mm0)
                else:
                    set_status("当前异常账号已切号（未读到对应账号行，未移动 WPS）")
            else:
                set_status("当前%s界面处理失败，按原流程继续…" % _st0_name)
        if not _lian_stopped(w):
            # 当前停在哪就从哪继续：停在登录流程中间的界面（邮箱账号密码页/其他账号登录页/手机号登录页）
            # 就直接从该界面往下登录，不回退去跑前面的「清理账号列表」流程
            set_status("一键连前清理账号列表（后台换号数据）…")
            _clean_ok = _clean_account_list(
                w,
                stop_fn=lambda ww=w: _lian_stopped(ww),
                status_fn=lambda s_: set_status(s_))
            if _lian_stopped(w):
                set_status("已停止")
                return
            if not _clean_ok:
                set_status("账号清理执行不了，跳过清理，继续登录流程")
                _log("lian clean skip dev=%s" % _live_dev_no(w))
            set_status("账号清理完成，继续登录流程…")
        attempt = 0
        while ok_count < count:
            if _lian_stopped(w):
                set_status("已停止")
                break
            attempt += 1
            if attempt > 2000:
                set_status("尝试次数过多，已停止")
                break
            step = min(count, ok_count + 1)
            set_status("第%d/%d号：读取「盒子（全新）」…" % (step, count))
            _wlk = _wps_lock()
            if _wlk is not None:
                _wlk.acquire()
            try:
                _wps_ok = bool(_wps_open_sheet(cdp, "盒子（全新"))
                rows = _wps_read_rows(cdp) if _wps_ok else []
            finally:
                try:
                    if _wlk is not None:
                        _wlk.release()
                except Exception:
                    pass
            if not _wps_ok:
                set_status("WPS 未找到「盒子（全新）」")
                break
            _fama_apply_acc_counts(unused=_wps_count_unused_rows(rows))
            if not rows:
                set_status("「盒子（全新）」没有数据")
                break
            row_line, _pick_err = _lian_pick_row(w, rows)
            if not row_line:
                set_status(_pick_err or "「盒子（全新）」没有数据")
                break
            acct, pwd = _wps_parse_login_row(row_line)
            if not acct or not pwd:
                set_status("数据无法解析：%s" % str(row_line)[:24])
                break
            set_status("第%d/%d号：识别当前界面并进入登录…" % (step, count))

            def _prep_st(s_, _idx=step):
                set_status("第%d/%d号：%s" % (_idx, count, s_))

            def _handle_invalid(_kind):
                """异常账号处理：按当前界面走安全验证/人脸温馨提示清理流程 → 移入 WPS「盒子无效」。"""
                nonlocal invalid_count
                if _lian_stopped(w):
                    set_status("已停止")
                    return False
                if _kind == "safe_verify":
                    set_status("第%d/%d号：检测到安全验证，按异常账号处理…" % (step, count))
                    _sv_ok = _safe_verify_invalid_flow(
                        w, stop_fn=lambda ww=w: _lian_stopped(ww),
                        status_fn=lambda s_: set_status("第%d/%d号：%s" % (step, count, s_)),
                        acct=acct)
                    if _lian_stopped(w):
                        set_status("已停止")
                        return False
                    if not _sv_ok:
                        set_status("第%d/%d号：安全验证关闭/切换账号失败，跳过清理，继续下一号" % (step, count))
                        _log("lian safe skip-clean dev=%s" % _live_dev_no(w))
                    _tag = "安全验证"
                else:
                    set_status("第%d/%d号：未进入游戏，开始异常账号清理…" % (step, count))
                    _inv_ok = _invalid_account_flow(
                        w, stop_fn=lambda ww=w: _lian_stopped(ww),
                        status_fn=lambda s_: set_status("第%d/%d号：%s" % (step, count, s_)),
                        acct=acct)
                    if _lian_stopped(w):
                        set_status("已停止")
                        return False
                    if not _inv_ok:
                        set_status("第%d/%d号：异常账号清理/切换账号失败，跳过清理，继续下一号" % (step, count))
                        _log("lian invalid skip-clean dev=%s" % _live_dev_no(w))
                    _tag = ""
                if _take_uc_moved(acct):
                    moved, mmsg = True, ""
                    set_status("第%d/%d号：账号 %s 已在用户中心识别并移入「盒子无效」，跳过重复移动" % (step, count, acct))
                else:
                    set_status("第%d/%d号：记入 WPS「盒子无效」…" % (step, count))
                    moved, mmsg = _wps_move_sync(acct, row_line, "invalid", reason=(_tag or _flow_inv_reason_get() or "异常账号"))
                if not moved:
                    set_status("WPS 写入「盒子无效」失败：%s" % mmsg)
                    return False
                invalid_count += 1
                if _tag:
                    set_status("第%d/%d号为异常账号（%s）：已关闭验证并记入「盒子无效」" % (step, count, _tag))
                else:
                    set_status("第%d/%d号为异常账号：已切换账号并记入「盒子无效」，准备下一号" % (step, count))
                return True

            if not _ensure_login_email_page(w, stop_fn=lambda ww=w: _lian_stopped(ww),
                                            status_fn=_prep_st, timeout=60.0, acct=acct):
                if _lian_stopped(w):
                    set_status("已停止")
                    break
                # 识别当前停在哪个界面：异常界面就直接按异常账号处理（切号+移入盒子无效）后继续下一号
                _stf = _lian_detect_state(w)
                if _stf == "device_risk":
                    set_status("第%d/%d号：出现「当前设备有风险」页面＝设备问题，已停止（不算账号异常、不移入盒子无效）"
                               % (step, count))
                    break
                if _stf in ("safe_verify", "face", "tips"):
                    set_status("第%d/%d号：当前停在%s，按异常账号处理…" % (step, count, _login_state_cn(_stf)))
                    if not _handle_invalid("safe_verify" if _stf == "safe_verify" else "general"):
                        break
                    if ok_count < count:
                        if _lian_stopped(w):
                            set_status("已停止")
                            break
                        set_status("自动继续第%d号（识别当前界面继续）…" % min(count, ok_count + 1))
                    continue
                set_status("第%d/%d号：未进入邮箱账号密码登录页，已停止（当前界面：%s）"
                           % (step, count, _login_state_cn(_stf)))
                break
            set_status("第%d/%d号：登录 %s …" % (step, count, acct))
            try:
                w._mh_pasting = True
            except Exception:
                pass
            try:
                ok, msg = _login_with_credentials(w, acct, pwd)
            finally:
                try:
                    w._mh_pasting = False
                except Exception:
                    pass
            entered = False
            if not ok:
                set_status("第%d/%d号：登录操作失败（%s），按账号异常处理…" % (step, count, msg))
            else:
                set_status("第%d/%d号：等待标题页（登录游戏上方显示区服名）…" % (step, count))
                entered = _wait_entered_game(w, lambda ww=w: _lian_stopped(ww),
                                             status_fn=lambda s_=None: set_status(s_))
            if entered == "device_risk":
                set_status("第%d/%d号：出现「当前设备有风险」页面＝设备问题，已停止（不算账号异常、不移入盒子无效）"
                           % (step, count))
                break
            if entered == "safe_verify":
                if not _handle_invalid("safe_verify"):
                    break
                if ok_count < count:
                    if _lian_stopped(w):
                        set_status("已停止")
                        break
                    set_status("自动继续第%d号（识别当前界面继续）…" % min(count, ok_count + 1))
                continue
            if not entered:
                if not _handle_invalid("general"):
                    break
                if ok_count < count:
                    if _lian_stopped(w):
                        set_status("已停止")
                        break
                    set_status("自动继续第%d号（识别当前界面继续）…" % min(count, ok_count + 1))
                continue

            # 登录成功：标题页显示「登录游戏」按钮且上方已显示区服名 → 执行绑定按钮功能，填换号数据并移入已用
            set_status("第%d/%d号：登录成功（标题页已显示区服），执行绑定…" % (step, count))
            matched_line = _wps_find_account_row(cdp, acct) or row_line
            if not matched_line:
                set_status("WPS「盒子（全新）」未找到刚登录账号 %s，已停止" % acct)
                break
            set_status("第%d/%d号：把刚登录账号 %s 填入绑定数据换号数据…" % (step, count, acct))
            line = _clean_clip_raw(matched_line)
            fbtn = getattr(w, "b_fill", None) or btn
            res = _fill_bind_line_blocking(w, line, fbtn)
            try:
                # 连登由本线程统一移动 WPS 行，禁止主线程轮询再起异步移动造成并发抢行
                res["lian_auto"] = True
                res["login_auto"] = True
                w._mh_fill_result = res
            except Exception:
                pass
            for _ in range(60):
                if getattr(w, "_mh_fill_result", None) is None:
                    break
                _time.sleep(0.05)
            if not res.get("ok"):
                set_status("后台填入失败：%s" % (res.get("msg") or ""))
                break
            if not _bind_data_has_account(res.get("new"), acct):
                set_status("后台账号与当前账号 %s 不匹配，已停止" % acct)
                break
            set_status("第%d/%d号：后台账号与当前账号 %s 匹配，账号数据移入「盒子库存（已用）」…" % (step, count, acct))
            moved, mmsg = _wps_move_sync(acct, matched_line, "used")
            if not moved:
                set_status("WPS 移动失败：%s" % mmsg)
                break
            try:
                pend = getattr(w, "_mh_wps_pending", None)
                if isinstance(pend, dict) and str(pend.get("acct") or "").strip().lower() == str(acct).strip().lower():
                    w._mh_wps_pending = None
                _pending_clear(w, acct)
            except Exception:
                pass
            ok_count += 1
            set_status("第%d/%d号完成：登录成功→绑定填入换号数据→移入「盒子库存（已用）」" % (step, count))
        else:
            if invalid_count:
                set_status("连登完成：成功%d 异常%d / %d 号" % (ok_count, invalid_count, count))
            else:
                set_status("连登完成：%d/%d 号" % (ok_count, count))
    except Exception as e:
        _log("lian worker err %r" % (e,))
        set_status("连登异常：%s" % str(e)[:50])
    finally:
        try:
            _LIAN_SPEED_TLS.active = False
            _LIAN_SPEED_TLS.pause_w = None
            _LIAN_SPEED_TLS.paused_total = 0.0
            _LIAN_SPEED_TLS.pause_start = 0.0
            w._mh_lian_paused = False
        except Exception:
            pass
        try:
            _win_clip_set(original_clip)
        except Exception:
            pass
        try:
            if cdp is not None:
                cdp.close()
        except Exception:
            pass
        try:
            w._mh_lian_running = False
            w._mh_lian_done = ok_count
        except Exception:
            pass


# ==================== 可见模态框解模态 + 5 秒自动关（多开不卡助手） ====================

_MH_MODAL_SEEN = {}


def _mh_unstick_modal(tag=""):
    """兜底解模态：模态框（登录/绑定自动呼出的「换号数据」「绑定数据」等）露满 5 秒就 reject 掉，
    让 Qt 自己把窗口重新启用（不能手动改 NonModal，会把 Qt 的启用簿记弄乱，整程序永久点不动）。"""
    try:
        from PySide6.QtCore import Qt as _QtM
        from PySide6.QtWidgets import QApplication as _QAm
        app = _QAm.instance()
        if app is None:
            return 0
        now = _time.monotonic()
        fixed = 0
        closed = 0
        for tl in list(app.topLevelWidgets()):
            try:
                if tl is None or not hasattr(tl, "windowModality"):
                    continue
                if not (tl.isModal() or tl.windowModality() != _QtM.NonModal):
                    continue
                key = id(tl)
                if tl.isVisible():
                    t0 = _MH_MODAL_SEEN.get(key)
                    if t0 is None:
                        _MH_MODAL_SEEN[key] = now
                        fixed += 1
                        continue
                    if now - t0 < 5.0:
                        continue
                    try:
                        if hasattr(tl, "reject"):
                            tl.reject()
                        else:
                            tl.close()
                        closed += 1
                    except Exception:
                        pass
                    _MH_MODAL_SEEN.pop(key, None)
                    _log("modal auto close %s" % tag)
                else:
                    try:
                        if hasattr(tl, "reject"):
                            tl.reject()
                        else:
                            tl.close()
                    except Exception:
                        pass
                    _MH_MODAL_SEEN.pop(key, None)
                    fixed += 1
            except Exception:
                continue
        if fixed or closed:
            _log("unstick modal fixed=%d closed=%d %s" % (fixed, closed, tag))
            try:
                app.processEvents()
            except Exception:
                pass
        return fixed
    except Exception:
        return 0



# ==================== 卡死看门狗 ====================

_FLOW_BEAT = {"started": False}

def _dev_shot_image_real(w):
    """取设备实时截图并解码成 QImage，失败返回 None。"""
    try:
        from PySide6.QtGui import QImage
        data = _dev_screenshot_bytes(w)
        if not data:
            return None
        img = QImage.fromData(data)
        if img.isNull() or img.width() < 100 or img.height() < 100:
            return None
        return img
    except Exception as e:
        _log("dev shot image err %r" % (e,))
        return None


def _dev_shot_image(w):
    """取设备截图（调真实实现），顺手打心跳给看门狗用。"""
    try:
        w._flow_beat = _time.time()
    except Exception:
        pass
    return _dev_shot_image_real(w)


def _flow_watchdog_start():
    """后台看门狗：某个窗口标着「连登/登录中」但 75 秒毫无动作（线程卡死），
    就清掉运行标记，让窗口能关、按钮能点；只清标记，不碰界面控件。"""
    if _FLOW_BEAT.get("started"):
        return
    _FLOW_BEAT["started"] = True

    def _loop():
        while True:
            try:
                _time.sleep(8.0)
                from PySide6.QtWidgets import QApplication as _QApp
                app = _QApp.instance()
                if app is None:
                    continue
                now = _time.time()
                for w in list(app.topLevelWidgets()):
                    try:
                        busy = bool(getattr(w, "_mh_lian_running", False) or getattr(w, "_mh_pasting", False))
                        if not busy:
                            continue
                        beat = float(getattr(w, "_flow_beat", 0.0) or 0.0)
                        if not beat:
                            w._flow_beat = now
                            continue
                        if now - beat < 75.0:
                            continue
                        w._mh_lian_running = False
                        w._mh_pasting = False
                        w._mh_lian_paused = False
                        _log("flow watchdog unlock dev=%s idle=%.0fs" % (_live_dev_no(w), now - beat))
                    except Exception:
                        continue
            except Exception as e:
                _log("flow watchdog err %r" % (e,))

    try:
        _th.Thread(target=_loop, daemon=True, name="flow_wd").start()
        _log("flow watchdog started")
    except Exception as e:
        _log("flow watchdog start err %r" % (e,))


_existing_wd = _FLOW_BEAT.get("started") or False
if not _existing_wd:
    _flow_watchdog_start()



# ==================== 验证码防错发/重发 ====================
# ===== 验证码防错发/重发 =====
def _ocr_verify_screen_once(w, shot_bytes=None):
    """识别投屏上的登录安全验证页：返回 {'code':'482579','btn':(x,y),'w':736,'h':414} 或 None。"""
    try:
        from PySide6.QtGui import QImage
        data = shot_bytes if shot_bytes is not None else _dev_screenshot_bytes(w)
        if not data:
            return None
        img_rgb = QImage.fromData(data)
        if img_rgb.isNull() or img_rgb.width() < 100 or img_rgb.height() < 100:
            return None
        wpx, hpx = img_rgb.width(), img_rgb.height()
        img = img_rgb.convertToFormat(QImage.Format_Grayscale8)
        bpl = img.bytesPerLine()
        buf = bytes(img.constBits())
        # 白底校验（游戏主画面整体偏暗，直接跳过）
        white = 0; tot = 0
        sy = max(1, hpx // 20); sx = max(1, wpx // 20)
        for y in range(0, hpx, sy):
            row = y * bpl
            for x in range(0, wpx, sx):
                if buf[row + x] > 235:
                    white += 1
                tot += 1
        if float(white) / max(1, tot) < 0.55:
            return None
        # 找白色页面主体的横向范围，排除右侧投屏工具栏（红按钮/文字会让整屏连成一个文本带）
        x0, x1 = 0, wpx - 1
        try:
            stepy = max(1, hpx // 24)
            fr = []
            for x in range(wpx):
                c = 0; tt = 0
                for y in range(0, hpx, stepy):
                    tt += 1
                    if buf[y * bpl + x] > 228:
                        c += 1
                fr.append(float(c) / max(1, tt))
            bs = be = -1; cur = -1
            for x, v in enumerate(fr):
                if v > 0.42:
                    if cur < 0:
                        cur = x
                else:
                    if cur >= 0 and x - cur > be - bs:
                        bs, be = cur, x - 1
                    cur = -1
            if cur >= 0 and wpx - cur > be - bs:
                bs, be = cur, wpx - 1
            if bs >= 0 and (be - bs + 1) >= wpx * 0.5:
                x0, x1 = bs, be
        except Exception:
            x0, x1 = 0, wpx - 1
        mask = bytearray(wpx * hpx)
        for y in range(hpx):
            row = y * bpl; base = y * wpx
            for x in range(x0, x1 + 1):
                if buf[row + x] < 200:
                    mask[base + x] = 1
        # 文本行（连续暗像素行）
        bands = []
        inb = False; st = 0; zero = 0
        for y in range(hpx):
            base = y * wpx
            cnt = 0
            for x in range(x0, x1 + 1):
                if mask[base + x]:
                    cnt += 1
            if cnt >= 2:
                if not inb:
                    inb = True; st = y
                zero = 0
            elif inb:
                zero += 1
                if zero >= 2:
                    bands.append((st, y - zero))
                    inb = False
        if inb:
            bands.append((st, hpx - 1))
        tpl = _ocr_templates()
        # 新版登录安全验证页：六位数字直接印在句子里（“发送 482579 至 1069…”）。
        # 用列投影把每个字符切开，找连续 6 个窄数字（手机号是 13 位长串，会被排除）。
        try:
            # 不同清晰度/抗锯齿下相邻数字可能粘连或断裂，多阈值尝试列切分
            for th in (210, 180, 170, 160, 150, 140):
                for (by0, by1) in bands:
                    bh = by1 - by0 + 1
                    if bh < 10 or bh > 40:
                        continue
                    runs = []
                    rs = -1
                    for x in range(x0, x1 + 1):
                        ink = False
                        for y in range(by0, by1 + 1):
                            if buf[y * bpl + x] < th:
                                ink = True
                                break
                        if ink:
                            if rs < 0:
                                rs = x
                        elif rs >= 0:
                            runs.append((rs, x - 1))
                            rs = -1
                    if rs >= 0:
                        runs.append((rs, x1))
                    groups = []
                    cur = []
                    for a, b in runs:
                        rw = b - a + 1
                        if rw < 2:
                            # 细小标点不打断同一串数字（数字 1 很窄，宽度 3~4 像素，不能跳过）
                            continue
                        if rw > 12:
                            if len(cur) == 6:
                                groups.append(cur)
                            cur = []
                            continue
                        ys = [y for y in range(by0, by1 + 1)
                              if any(buf[y * bpl + x] < th for x in range(a, b + 1))]
                        if not ys:
                            continue
                        ya, yb = min(ys), max(ys)
                        ch = yb - ya + 1
                        if ch < 10 or ch > 26:
                            if len(cur) == 6:
                                groups.append(cur)
                            cur = []
                            continue
                        dg, sc, sc2 = _ocr_cell_digit(buf, bpl, a, b, ya, yb, tpl)
                        if sc < 0.68:
                            if len(cur) == 6:
                                groups.append(cur)
                            cur = []
                            continue
                        it = (a, b, ya, yb, dg, sc)
                        if cur:
                            p = cur[-1]
                            gap = a - p[1]
                            if gap <= max(5, int(ch * 0.45)) and abs((ya + yb) // 2 - (p[2] + p[3]) // 2) <= 4:
                                cur.append(it)
                                continue
                            if len(cur) == 6:
                                groups.append(cur)
                            cur = []
                        cur = [it]
                    if len(cur) == 6:
                        groups.append(cur)
                    for g in groups:
                        if len(g) == 6 and sum(c[5] for c in g) / 6.0 >= 0.72:
                            code = "".join(c[4] for c in g)
                            box = (g[0][0], min(c[2] for c in g), g[-1][1], max(c[3] for c in g))
                            btn = _ocr_find_send_btn_rgb(img_rgb.convertToFormat(QImage.Format_RGB888))
                            _log("ocr inline code=%s box=%r btn=%r th=%s" % (code, box, btn[0] if btn else None, th))
                            return {"code": code, "box": box, "btn": btn[0] if btn else None,
                                    "btn_box": btn[1] if btn else None, "w": wpx, "h": hpx}
        except Exception as _ie:
            _log("ocr inline err %r" % (_ie,))
        found = []
        for (by0, by1) in bands:
            bh = by1 - by0 + 1
            if bh < 7 or bh > 60:
                continue
            H = bh
            seen = bytearray(wpx * H)
            comps = []
            for y in range(H):
                gy = by0 + y; row = gy * wpx
                for x in range(wpx):
                    idx = y * wpx + x
                    if mask[row + x] and not seen[idx]:
                        stk = [(y, x)]; seen[idx] = 1
                        minx = maxx = x; miny = maxy = y
                        while stk:
                            cy, cx = stk.pop()
                            if cx < minx: minx = cx
                            if cx > maxx: maxx = cx
                            if cy < miny: miny = cy
                            if cy > maxy: maxy = cy
                            for dy in (-1, 0, 1):
                                ny = cy + dy
                                if ny < 0 or ny >= H:
                                    continue
                                grow = ny * wpx; mrow = (by0 + ny) * wpx
                                for dx in (-1, 0, 1):
                                    nx = cx + dx
                                    if nx < 0 or nx >= wpx:
                                        continue
                                    nidx = grow + nx
                                    if mask[mrow + nx] and not seen[nidx]:
                                        seen[nidx] = 1
                                        stk.append((ny, nx))
                        comps.append((minx, maxx, miny + by0, maxy + by0))
            comps.sort()
            cands = []
            for (x0, x1, cy0, cy1) in comps:
                cw = x1 - x0 + 1; ch = cy1 - cy0 + 1
                if ch < 6 or cw < 2 or cw > ch * 0.95:
                    continue
                if ch < bh * 0.45:
                    continue
                outv = []
                for ty in range(18):
                    syy = cy0 + min(ch - 1, int((ty + 0.5) * ch / 18))
                    srow = syy * bpl
                    for tx in range(12):
                        sxx = x0 + min(cw - 1, int((tx + 0.5) * cw / 12))
                        g = buf[srow + sxx]
                        d = (240.0 - g) / 200.0
                        if d < 0.0: d = 0.0
                        elif d > 1.0: d = 1.0
                        outv.append(d)
                nv = sum(v * v for v in outv) ** 0.5 or 1.0
                vv = [a / nv for a in outv]
                best = (-1.0, '')
                second = -1.0
                for di, t in enumerate(tpl):
                    s = 0.0
                    for a, b in zip(vv, t):
                        s += a * b
                    if s > best[0]:
                        second = best[0]; best = (s, str(di))
                    elif s > second:
                        second = s
                if _OCR.get("debug"):
                    _log("ocr cand %s w%d h%d -> %s %.2f second %.2f" % ((x0, cy0), cw, ch, best[1], best[0], second))
                if best[0] >= 0.76 and best[0] - second >= 0.035:
                    cands.append((x0, x1, cy0, cy1, ch, best[1], best[0]))
            run = []
            for c in cands:
                if run:
                    p = run[-1]
                    gap = c[0] - p[1]
                    if gap <= max(3, int(max(p[4], c[4]) * 0.9)) and abs(c[2] - p[2]) <= 3 and abs(c[4] - p[4]) <= 2:
                        run.append(c)
                        continue
                    if len(run) == 6:
                        found.append(run)
                    run = []
                run = [c]
            if len(run) == 6:
                found.append(run)
        if not found:
            if _OCR.get("debug"):
                _log("ocr no 6-digit run")
            return None
        found.sort(key=lambda rn: min(c[2] for c in rn))
        rn = found[0]
        code = "".join(c[5] for c in rn)
        box = (min(c[0] for c in rn), min(c[2] for c in rn), max(c[1] for c in rn), max(c[3] for c in rn))
        btn = _ocr_find_send_btn_rgb(img_rgb.convertToFormat(QImage.Format_RGB888))
        return {"code": code, "box": box, "btn": btn[0] if btn else None,
                "btn_box": btn[1] if btn else None, "w": wpx, "h": hpx}
    except Exception as e:
        _log("ocr verify err %r" % (e,))
        return None


def _ocr_verify_screen(w, shot_bytes=None):
    '''验证码页会自动刷新：连续两次 OCR 读到同一个 6 位码才采信，避免把旧码发出去/发错。'''
    if shot_bytes is not None:
        return _ocr_verify_screen_once(w, shot_bytes)
    last = None
    info = None
    for _i in range(5):
        try:
            info = _ocr_verify_screen_once(w)
        except Exception as _e:
            _log("ocr verify once err %r" % (_e,))
            return None
        if not info or not info.get("code"):
            return info
        code = str(info.get("code") or "")
        if last == code:
            return info
        last = code
        _time.sleep(0.45)
    return info


def _fama_send_worker_once(w, code, cfg):
    ok = False
    msg = ""
    clicked = False
    try:
        with _FAMA_ACTION_LOCK:
            port = int(cfg.get("port") or 0)
            url = str(cfg.get("url") or "").strip()
            saved = str(cfg.get("key") or "").strip()
            st = None
            page_open = cfg.get("open")
            if port and page_open is not False:
                # 发码页开着时等页面就绪；没开就直接走接口，不空等
                dl = _time.monotonic() + (2.0 if page_open is not False else 0)
                while _time.monotonic() < dl:
                    st = _fama_get_state(port)
                    if st and st.get("has"):
                        break
                    st = None
                    _time.sleep(0.2)
            if st and st.get("has"):
                _fama_cdp_login(port, saved)
                st2 = _fama_get_state(port) or st
                key_now = str(st2.get("key") or "").strip()
                if not key_now:
                    ok = False
                    msg = "未填卡密"
                else:
                    clicked, ok, msg = _fama_click_send_cdp(port, code)
                    if not clicked:
                        # 网页按钮没点到（不是已发送），才走接口兜底，绝不重复发
                        if not url:
                            ok = False
                            msg = "未设网址"
                        else:
                            try:
                                ok, msg = _fama_http_send(url, key_now, code)
                            except Exception as e:
                                ok = False
                                msg = "请求失败:" + str(e)
            else:
                key_now = saved
                if port and page_open is not False:
                    st3 = _fama_get_state(port)
                    if st3 and str(st3.get("key") or "").strip():
                        key_now = str(st3.get("key") or "").strip()
                if not url:
                    ok = False
                    msg = "未设网址"
                elif not key_now:
                    ok = False
                    msg = "未填卡密"
                else:
                    try:
                        ok, msg = _fama_http_send(url, key_now, code)
                    except Exception as e:
                        ok = False
                        msg = "请求失败:" + str(e)
    except Exception as e:
        ok = False
        msg = "异常:" + str(e)
    _log("fama send code=%s ok=%s clicked=%s msg=%r" % (code, ok, clicked, str(msg)[:160]))
    try:
        w._mh_fama_sending = False
        if ok:
            w._mh_fama_status = "发送成功"
        else:
            s = str(msg or "")
            if s in ("未填卡密", "未设网址"):
                w._mh_fama_status = s
            else:
                w._mh_fama_status = "发送失败"
    except Exception:
        pass
    if ok:
        try:
            _th.Thread(target=_fama_open_worker, daemon=True).start()
        except Exception:
            pass


def _fama_send_worker(w, code, cfg):
    '''同一个验证码 25 秒内已经发送成功过就不再重复发（避免把同一个码发两次）。'''
    try:
        prev = getattr(w, "_mh_vsent", None) or {}
        if (str(prev.get("code") or "") == str(code)
                and (_time.monotonic() - float(prev.get("t") or 0.0)) < 25.0):
            _log("fama skip dup code=%s dev=%s" % (code, _live_dev_no(w)))
            try:
                w._mh_fama_sending = False
                w._mh_fama_status = "发送成功"
            except Exception:
                pass
            return
    except Exception:
        pass
    # 直走 HTTP 接口发送（网页 CDP 点击每次都失败，白耗 10 多秒）
    _ok = False
    _msg = ""
    try:
        _url = str(cfg.get("url") or "").strip()
        _key = str(cfg.get("key") or "").strip()
        if not _url:
            _ok, _msg = False, "未设网址"
        elif not _key:
            _ok, _msg = False, "未填卡密"
        else:
            try:
                _ok, _msg = _fama_http_send(_url, _key, code)
            except Exception as _e:
                _ok, _msg = False, "请求失败:" + str(_e)
    except Exception as _e:
        _ok, _msg = False, "异常:" + str(_e)
    if _ok:
        _log("fama send code=%s ok=True clicked=False msg=%r" % (code, str(_msg)[:160]))
        try:
            w._mh_fama_sending = False
            w._mh_fama_status = "发送成功"
            w._mh_vsent = {"code": str(code), "t": _time.monotonic()}
        except Exception:
            pass
        try:
            _th.Thread(target=_fama_open_worker, daemon=True).start()
        except Exception:
            pass
        return
    _log("fama http fail code=%s msg=%r，改走网页点击" % (code, str(_msg)[:120]))
    _fama_send_worker_once(w, code, cfg)
    try:
        if str(getattr(w, "_mh_fama_status", "") or "") == "发送成功":
            w._mh_vsent = {"code": str(code), "t": _time.monotonic()}
    except Exception:
        pass


# ===== 异常账号移入盒子无效写异常原因（J 列备注） =====
_FLOW_INV_TLS = _th.local()


def _flow_inv_reason_get():
    try:
        return str(getattr(_FLOW_INV_TLS, "r", "") or "")
    except Exception:
        return ""


def _flow_inv_reason_set(r):
    try:
        _FLOW_INV_TLS.r = str(r or "")
    except Exception:
        pass


def _invalid_account_flow_orig(w, stop_fn=None, status_fn=None, acct=""):
    """账号未成功进入游戏（人脸识别/温馨提示/超时等）后的异常清理流程（放慢节奏，每步先确认画面）：
    人脸弹窗点「暂不」→ 耐心等温馨提示出现并点「我知道了」→ 回标题页点右上角「用户」→
    点「切换账号」到账号登录界面后立即结束。
    注意：这里只切换到账号登录界面，禁止继续执行登录下一账号的流程；
    由调用方先把当前账号移入 WPS「盒子无效」，再开始下一账号的登录。"""
    def _st(s):
        _log("invalid[%s] %s" % (acct, s))
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    _stop_logged = [False]

    def _stop():
        if stop_fn is not None and stop_fn():
            if not _stop_logged[0]:
                _stop_logged[0] = True
                _st("已停止")
            return True
        return False

    def _shot():
        return _dev_shot_image(w)

    def _q(img):
        from PySide6.QtGui import QImage
        if img.format() != QImage.Format_RGB888:
            img = img.convertToFormat(QImage.Format_RGB888)
        return img

    def _tapf(fx, fy):
        img = _shot()
        if img is not None:
            sw, sh = img.width(), img.height()
        else:
            sw, sh = 736, 414
        _tap_screen_xy(w, fx * sw, fy * sh, sw, sh)
        _time.sleep(0.15)

    def _wait_state(pred, timeout=3.0):
        t0 = _time.monotonic()
        while _time.monotonic() - t0 < timeout:
            if _stop():
                return None
            img = _shot()
            if img is not None:
                q = _q(img)
                try:
                    if pred(q):
                        return q
                except Exception:
                    pass
            _time.sleep(0.3)
        return None

    def _is_title(q):
        return _ocr_find_login_game_btn_rgb(q) is not None

    def _is_tips(q):
        return _ocr_is_tips_q(q)

    def _tips_btn(q):
        img = None
        res = _ocr_find_modal_red_btn_rgb(q)
        if res is None:
            res = _ocr_wide_red_btn(_ocr_find_send_btn_rgb(q))
        if res is None:
            return None
        (cx, cy), _box = res
        return (float(cx) / max(1, q.width()), float(cy) / max(1, q.height()))

    try:
        # 1) 耐心等人脸识别验证弹窗 / 温馨提示 / 标题页出现（最多 10 秒）
        first_kind = None
        t0 = _time.monotonic()
        while _time.monotonic() - t0 < 10.0:
            if _stop():
                return False
            img = _shot()
            if img is not None:
                q = _q(img)
                # 「当前设备有风险」：设备问题，第一步就停，别进后续清理
                if _is_device_risk_page(q):
                    _st("出现「当前设备有风险」页面＝设备问题，已停止（不清理、不移入盒子无效）")
                    return False
                if _ocr_find_green_btn_rgb(q) is not None:
                    first_kind = "face"
                    break
                if _is_tips(q):
                    first_kind = "tips"
                    break
                if _is_title(q):
                    first_kind = "title"
                    break
                # 识别到已在账号登录页/用户中心：前面的步骤已做过，直接从当前界面往下续做
                if _ocr_is_switched_login(q) or _ocr_is_user_center_q(q):
                    first_kind = "login"
                    break
            _time.sleep(0.3)
        if first_kind is None:
            _st("未识别人脸验证弹窗或温馨提示画面，已停止")
            return False

        # 2) 人脸识别验证弹窗：慢一点，先等弹窗稳定，再点右侧灰色「暂不」
        if first_kind == "face":
            _st("人脸验证：等待弹窗稳定…")
            _time.sleep(0.9)
            if _stop():
                return False
            for attempt in range(3):
                if _stop():
                    return False
                img = _shot()
                if img is None:
                    _time.sleep(0.5)
                    continue
                q = _q(img)
                gi = _ocr_find_green_btn_rgb(q)
                if gi is None:
                    break
                gx, gy = gi[0]
                fy = max(0.50, min(0.90, float(gy) / max(1, img.height())))
                _st("人脸验证：点暂不" if attempt == 0 else "人脸验证：暂不未点中，重试")
                _time.sleep(0.6)
                _tapf(0.674, fy)
                _st("人脸验证：已点暂不，慢慢等待温馨提示出现…")
                # 温馨提示可能延迟几秒才弹出：这里给足 12 秒，绝不急着判失败
                q2 = _wait_state(lambda qq: _is_tips(qq) or _is_title(qq) or _ocr_is_user_center_q(qq),
                                 12.0)
                if q2 is not None:
                    break
                img2 = _shot()
                if img2 is not None and _ocr_find_green_btn_rgb(_q(img2)) is not None:
                    _st("人脸验证：暂不未生效，等 1.5 秒后重试")
                    _time.sleep(1.5)
                    continue
                break
            # 点完暂不后若人脸弹窗还在，先给一次额外慢等，仍不消失才停止
            img = _shot()
            if img is not None:
                q = _q(img)
                if _ocr_find_green_btn_rgb(q) is not None:
                    _st("人脸验证：弹窗仍在，继续慢等温馨提示…")
                    q2 = _wait_state(lambda qq: _is_tips(qq) or _is_title(qq)
                                     or _ocr_is_user_center_q(qq), 6.0)
                    if q2 is None:
                        _st("人脸验证弹窗未关闭，已停止")
                        return False
        if _stop():
            return False

        # 3) 温馨提示弹窗：可能连续弹多个（普通温馨提示 + 防沉迷温馨提示），逐个点「我知道了」，
        #    每次点完重新识别，直到真正稳定停在标题页/用户中心/账号登录页
        if first_kind == "face":
            _st("等待温馨提示弹窗…")
        tips_clicked = 0
        arrived_title = False
        t0 = _time.monotonic()
        while _time.monotonic() - t0 < 60.0:
            if _stop():
                return False
            img = _shot()
            if img is None:
                _time.sleep(0.35)
                continue
            q = _q(img)
            # 先认「当前设备有风险」：这是设备问题，直接停，绝不走温馨提示/异常账号那套
            if _is_device_risk_page(q):
                _st("出现「当前设备有风险」页面＝设备问题，已停止（不清理、不移入盒子无效）")
                return False
            if _is_tips(q):
                tips_btn = _tips_btn(q)
                if tips_btn is not None:
                    tips_clicked += 1
                    _st("温馨提示：点我知道了" if tips_clicked == 1
                        else "又弹出一个温馨提示（第%d个）：点我知道了" % tips_clicked)
                    _time.sleep(0.8 if tips_clicked == 1 else 0.5)  # 放慢：看清弹窗再点
                    _tapf(tips_btn[0], tips_btn[1])
                    _st("温馨提示：已点我知道了，等待弹窗关闭/下一个提示…")
                    _time.sleep(1.0)
                    continue
            if _ocr_is_user_center_q(q) or _ocr_is_switched_login(q):
                arrived_title = True
                break
            if _is_title(q):
                # 标题页要稳定：刚点完温馨提示，等 0.9 秒看会不会又弹一个提示
                _time.sleep(0.9)
                img2 = _shot()
                q2 = _q(img2) if img2 is not None else None
                if q2 is not None and (_is_tips(q2) or _is_device_risk_page(q2)):
                    continue
                arrived_title = True
                break
            _time.sleep(0.3)
        if not arrived_title:
            _st("温馨提示未关闭，已停止" if tips_clicked else "未识别到温馨提示，已停止")
            return False
        if tips_clicked:
            _st("温馨提示已关闭（共点了%d个）" % tips_clicked)
        if _stop():
            return False

        # 4) 回标题页后，慢一点：点右上角「用户」→ 打开用户中心（或直接弹出账号登录框）
        _time.sleep(0.9)
        img = _shot()
        q = _q(img) if img is not None else None
        if q is None:
            _st("读取画面失败，已停止")
            return False
        if (not _ocr_is_user_center_q(q)) and (not _ocr_is_switched_login(q)):
            if not _is_title(q):
                q = _wait_state(lambda qq: _is_title(qq) or _ocr_is_user_center_q(qq)
                                or _ocr_is_switched_login(qq), 5.0)
                if q is None:
                    _st("未回到标题页，无法打开用户中心，已停止")
                    return False
            if (not _ocr_is_user_center_q(q)) and (not _ocr_is_switched_login(q)):
                opened = None
                for attempt in range(3):
                    if _stop():
                        return False
                    _st("标题页：点右上角用户" if attempt == 0 else "用户中心/登录框：未打开，重试点用户")
                    _time.sleep(0.6)
                    _tapf(0.943, 0.082)
                    opened = _wait_state(lambda qq: _ocr_is_user_center_q(qq)
                                         or _ocr_is_switched_login(qq), 4.0)
                    if opened is not None:
                        break
                if opened is None:
                    _st("未打开用户中心或账号登录框，已停止")
                    return False
                q = opened
        if _stop():
            return False

        # 4.5) 用户中心页：先识别红色「易」图标后面显示的账号，识别完直接移入 WPS「盒子无效」，再继续后面的切换账号流程
        try:
            if _ocr_is_user_center_q(q):
                _uc_acct = _user_center_ocr_account(q)
                if _uc_acct:
                    _st("用户中心：识别到账号 %s，直接移入「盒子无效」…" % _uc_acct)
                    _uc_ok, _uc_msg = _wps_move_account_invalid(_uc_acct)
                    if _uc_ok:
                        _uc_invalid_remember(w, _uc_acct)
                        _st("用户中心：账号 %s 已直接移入「盒子无效」%s" % (
                            _uc_acct, ("（%s）" % _uc_msg) if _uc_msg else ""))
                    else:
                        _st("用户中心：账号 %s 移入「盒子无效」失败：%s，继续后面流程" % (_uc_acct, _uc_msg))
                else:
                    _st("用户中心：未识别到「易」图标后的账号，继续后面流程")
        except Exception as _e_uc:
            _log("invalid flow user center step err %r" % (_e_uc,))
        if _stop():
            return False

        # 5) 用户中心：慢一点，点「切换账号」，确认进入账号登录界面后立即停止本流程
        if not _ocr_is_switched_login(q):
            _st("用户中心：点切换账号")
            _time.sleep(0.7)
            switched = None
            for attempt in range(3):
                if _stop():
                    return False
                if attempt > 0:
                    _st("用户中心：切换账号未进入登录界面，重试")
                    _time.sleep(0.9)
                _tapf(0.764, 0.316)
                switched = _wait_state(_ocr_is_switched_login, 5.0)
                if switched is not None:
                    break
            if switched is None:
                _st("未进入账号登录界面，已停止")
                return False
        _st("已切换到账号登录界面（等待移入盒子无效，再登录下一账号）")
        _time.sleep(0.5)
        return not _stop()
    except Exception as e:
        _log("invalid flow err %r" % (e,))
        _st("异常清号流程出错：%s" % str(e)[:40])
        return False


def _invalid_account_flow(w, stop_fn=None, status_fn=None, acct=""):
    '''包一层：从状态文字里抓异常原因（人脸识别/温馨提示），供移入「盒子无效」时备注。'''
    def _stf_(s_):
        t = str(s_ or "")
        r = ""
        if "人脸" in t:
            r = "人脸识别"
        elif "温馨提示" in t:
            r = "温馨提示"
        elif "安全验证" in t:
            r = "安全验证"
        if r:
            _flow_inv_reason_set(r)
        if status_fn is not None:
            try:
                status_fn(s_)
            except Exception:
                pass
    return _invalid_account_flow_orig(w, stop_fn=stop_fn, status_fn=_stf_, acct=acct)


def _wps_move_to_sheet_orig(cdp, row_line, email, dest_prefix, dest_label):
    """把「盒子（全新）」一行规范化后移到目标表末尾，再从源表清掉。"""
    try:
        _t_mv0 = _time.monotonic()
        _WPS_ANN["last_op"] = _time.monotonic()
        if not _wps_open_sheet(cdp, "盒子（全新"):
            return False, "WPS 未找到「盒子（全新）」标签"
        rows = _wps_read_rows(cdp)
        want_norm = _wps_norm_row(row_line)
        el = str(email or "").strip().lower()

        def _find_idx(rs):
            for i, r in enumerate(rs):
                if r == row_line or _wps_norm_row(r) == want_norm:
                    return i
            if el:
                for i, r in enumerate(rs):
                    for c in r.split("\t"):
                        if c.strip().lower() == el:
                            return i
            return -1

        idx = _find_idx(rows)
        if idx < 0:
            # 复制/切表偶发延迟：稍等后重读一次源表
            _time.sleep(0.45)
            rows = _wps_read_rows(cdp)
            idx = _find_idx(rows)
        if idx < 0 and el:
            # 若源表确实没有该账号，但目标表已存在同一账号，说明已移动成功，按成功处理
            if _wps_open_sheet(cdp, dest_prefix):
                dest_chk = _wps_read_region_rows(cdp, 400)
                found_dest = any(el == str(c).strip().lower()
                                 for rr in dest_chk for c in rr.split("\t"))
                if found_dest:
                    _wps_open_sheet(cdp, "盒子（全新")
                    _time.sleep(0.25)
                    rows2 = _wps_read_rows(cdp)
                    idx2 = _find_idx(rows2)
                    if idx2 >= 0:
                        rows = rows2
                        idx = idx2
                    else:
                        _log("wps move already in dest acct=%s dest=%s" % (el, dest_label))
                        try:
                            _fama_apply_acc_counts(unused=_wps_count_unused_rows(rows2))
                        except Exception:
                            pass
                        try:
                            _wps_update_total_box(cdp, dest_prefix)
                        except Exception:
                            pass
                        try:
                            _wps_update_total_box(cdp, "盒子（全新", count=len(rows2))
                        except Exception:
                            pass
                        return True, ""
                else:
                    _wps_open_sheet(cdp, "盒子（全新")
                    _time.sleep(0.2)
        if idx < 0:
            return False, "源表未找到该行"
        target = _wps_row_to_nine(rows[idx])

        # 1) 追加到目标表最后一个非空行后面（按整段读取，避免中间空行/旧数据导致覆盖或重复）
        if not _wps_open_sheet(cdp, dest_prefix):
            return False, "WPS 未找到「%s」标签" % dest_label
        phys = _wps_read_region_rows(cdp, 400)
        dest_rows = []
        seen = set()
        for x in phys:
            nx = _wps_norm_row(x)
            if nx and nx.lower() not in seen:
                seen.add(nx.lower())
                dest_rows.append(nx)
        next_row = len(phys) + 1
        _wps_escape_copy(cdp)
        _saved_clip = _win_clip_get()
        try:
            _win_clip_set(target)
            if next_row <= 1:
                _wps_click_blank(cdp)
                _time.sleep(0.12)
                cdp.key("Home", "Home", 36, 2)
                _time.sleep(0.08)
            else:
                _wps_select_range(cdp, "A%d" % next_row)
            cdp.key("v", "KeyV", 86, 2)
            _time.sleep(0.90)
        finally:
            _win_clip_set(_saved_clip)
        # 只回读刚粘贴的那一小段（前后各留一行），别整表 400 行再读一遍
        after_rows = [_wps_norm_row(x) for x in _wps_read_region_rows(cdp, next_row + 2, max(1, next_row - 1))]
        after_rows = [x for x in after_rows if x]
        ok_dest = any(x == target for x in after_rows)
        if not ok_dest and email:
            ok_dest = any(str(email).lower() in x.lower() for x in after_rows)
        dest_count = sum(1 for x in phys if _wps_norm_row(x)) + 1
        if not ok_dest:
            _wps_replace_open_sheet(cdp, dest_rows, dest_rows + [target],
                                    clear_rows=max(len(phys) + 5, 60))
            after_rows = [_wps_norm_row(x) for x in _wps_read_region_rows(cdp, 400)]
            after_rows = [x for x in after_rows if x]
            ok_dest = any(x == target for x in after_rows)
            if not ok_dest and email:
                ok_dest = any(str(email).lower() in x.lower() for x in after_rows)
            if not ok_dest:
                return False, "写入「%s」失败" % dest_label
            dest_count = len(after_rows)
        if dest_label == "盒子无效":
            _fama_apply_acc_counts(invalid=dest_count)
        try:
            # 「数据总量」K1 由后台守护线程每 2.5 秒直接刷新，这里不再反复读/写 K1（每次省 1~3 秒）
            if not _WPS_TOTAL_WATCH.get("thread"):
                _wps_update_total_box(cdp, dest_prefix, count=dest_count)
        except Exception as _e_tb:
            _log("wps dest total box err %r" % (_e_tb,))

        # 2) 从「盒子（全新）」清掉该行
        if not _wps_open_sheet(cdp, "盒子（全新"):
            return False, "切回「盒子（全新）」失败"
        remaining = rows[:idx] + rows[idx + 1:]
        # _wps_replace_open_sheet 内部已回读整表比对（不一致会重试并回滚），不再重复整表读取校验
        if not _wps_replace_open_sheet(cdp, rows, remaining, clear_rows=len(rows) + 5):
            return False, "清空源表后校验失败"
        _fama_apply_acc_counts(unused=_wps_count_unused_rows(remaining))
        try:
            if not _WPS_TOTAL_WATCH.get("thread"):
                _wps_update_total_box(cdp, "盒子（全新", count=len(remaining))
        except Exception as _e_tb2:
            _log("wps src total box err %r" % (_e_tb2,))
        try:
            if "盒子库存" in dest_label:
                import sys as _sys
                gp_mod = _sys.modules.get("gold_panel")
                if gp_mod is not None and hasattr(gp_mod, "buhao_record_used"):
                    acct_h = email or (_wps_parse_login_row(target)[0] or "")
                    gp_mod.buhao_record_used(acct_h)
        except Exception as _e_h:
            _log("buhao record err %r" % (_e_h,))
        try:
            _wps_open_sheet(cdp, "盒子（全新")
        except Exception:
            pass
        _log("wps move ok acct=%s dest=%s left=%d took=%.1fs" % (
            email, dest_label, len(remaining), _time.monotonic() - _t_mv0))
        return True, ""
    except Exception as e:
        _log("wps move err %r" % (e,))
        return False, str(e)[:50]


def _wps_note_invalid_reason(cdp, email, reason):
    '''在「盒子无效」最后一行 J 列（备注）写异常原因。'''
    t = str(reason or "").strip()
    el = str(email or "").strip().lower()
    if not t:
        return False
    if not _wps_open_sheet(cdp, "盒子无效"):
        return False
    phys = []
    for _try in range(2):
        phys = _wps_read_region_rows(cdp, 400)
        if phys:
            break
        _time.sleep(0.35)
    row_no = 0
    if el:
        for i, x in enumerate(phys):
            if el in str(x).lower():
                row_no = i + 1
    if not row_no:
        row_no = len(phys)
    if row_no < 1:
        return False
    _wps_escape_copy(cdp)
    _saved = _win_clip_get()
    try:
        _win_clip_set("异常原因：" + t)
        _wps_select_range(cdp, "J%d" % row_no)
        cdp.key("v", "KeyV", 86, 2)
        _time.sleep(0.7)
    finally:
        _win_clip_set(_saved)
    _log("wps note invalid row=%d acct=%s reason=%s" % (row_no, el, t))
    try:
        _wps_open_sheet(cdp, "盒子（全新")
    except Exception:
        pass
    return True


def _wps_used_date_write(cdp, email):
    '''在「盒子库存（已用）」该账号所在行的 J 列写放入日期（YYYY-MM-DD）。'''
    try:
        import json as _json
        em = str(email or "").strip().lower()
        if not em:
            return ""
        d = _time.strftime("%Y-%m-%d")
        js = ("(async()=>{try{const wb=await WPSOpenApi.Application.ActiveWorkbook;"
              "const sh=await wb.Worksheets;let s=null;"
              "for(let i=1;i<=await sh.Count;i++){const x=await sh.Item(i);const nm=String(await x.Name);"
              "if(nm.indexOf('盒子库存')>=0&&nm.indexOf('已用')>=0){s=x;break;}}"
              "if(!s)return 'nosheet';"
              "const v=await (await s.Range('A1:I500')).Value;let hit=0;"
              "for(let r=0;r<(v||[]).length;r++){const row=v[r]||[];for(let c=0;c<row.length;c++){"
              "if(String(row[c]||'').trim().toLowerCase()===" + _json.dumps(em) + "){hit=r+1;break;}}if(hit)break;}"
              "if(!hit)return 'norow';"
              "try{const h=await (await s.Range('J1')).Value;if(!String(h||'').trim()){await ((await s.Range('J1')).Value='放入日期');}}catch(e){}"
              "const rg=await s.Range('J'+hit);"
              "await (rg.Value=" + _json.dumps([[d]]) + ");"
              "try{await (rg.Font.Color=255);}catch(e){}\n"
              "return 'ok '+hit;}catch(e){return 'err '+String(e&&e.message||e)}})()")
        r = cdp.ev(js)
        _log("wps used date acct=%s res=%s date=%s" % (email, r, d))
        return str(r or "")
    except Exception as _e:
        _log("wps used date err %r" % (_e,))
        return ""


def _wps_move_to_sheet(cdp, row_line, email, dest_prefix, dest_label, note=None):
    ok, msg = _wps_move_to_sheet_orig(cdp, row_line, email, dest_prefix, dest_label)
    if ok and "盒子无效" in str(dest_label or ""):
        try:
            _wps_note_invalid_reason(cdp, email, note or _flow_inv_reason_get())
        except Exception as _e:
            _log("wps note invalid err %r" % (_e,))
    if ok and "盒子库存" in str(dest_label or ""):
        try:
            _wps_used_date_write(cdp, email)
        except Exception as _e:
            _log("wps used date wrap err %r" % (_e,))
    return ok, msg


def _wps_move_invalid_row(cdp, row_line, email, reason=""):
    return _wps_move_to_sheet(cdp, row_line, email, "盒子无效", "盒子无效",
                              note=(reason or _flow_inv_reason_get()))


def _wps_move_sync_orig(acct, raw, dst):
    """把一行从盒子（全新）移到 used=盒子库存（已用） / invalid=盒子无效；返回 (ok, msg)。"""
    lk = _wps_lock()
    if lk is not None:
        lk.acquire()
    cdp = None
    try:
        cdp, err = _wps_connect()
        if cdp is None:
            return False, err or "未连接 WPS 表格"
        if dst == "invalid":
            return _wps_move_invalid_row(cdp, raw, acct)
        return _wps_move_row(cdp, raw, acct)
    except Exception as e:
        _log("wps move sync err %r" % (e,))
        return False, str(e)[:60]
    finally:
        try:
            if cdp is not None:
                cdp.close()
        except Exception:
            pass
        if lk is not None:
            lk.release()


def _wps_move_sync(acct, raw, dst, reason=""):
    if dst == "invalid":
        _rk = reason or _flow_inv_reason_get()
        lk = _wps_lock()
        if lk is not None:
            lk.acquire()
        cdp = None
        try:
            cdp, err = _wps_connect()
            if cdp is None:
                return False, err or "未连接 WPS 表格"
            return _wps_move_invalid_row(cdp, raw, acct, reason=_rk)
        except Exception as e:
            _log("wps move sync err %r" % (e,))
            return False, str(e)[:60]
        finally:
            try:
                if cdp is not None:
                    cdp.close()
            except Exception:
                pass
            if lk is not None:
                lk.release()
            _flow_inv_reason_set("")
    return _wps_move_sync_orig(acct, raw, dst)


# ==================== 异常账号移入盒子无效写异常原因（J列备注） ====================


try:
    from PySide6.QtCore import QMetaObject as _QMO
    from PySide6.QtCore import Qt as _QtZ
    from PySide6.QtWidgets import QApplication as _QAZ
    from PySide6.QtWidgets import QDialog as _QDZ
    _apZ = _QAZ.instance()
    if _apZ is not None:
        for _tZ in list(_apZ.topLevelWidgets()):
            try:
                if not hasattr(_tZ, "windowModality"):
                    continue
                _nm = str(_tZ.windowTitle() or "")
                _mm = bool(_tZ.isModal() or int(_tZ.windowModality()) != 0)
                _dd = isinstance(_tZ, _QDZ)
                if _dd and _mm:
                    _QMO.invokeMethod(_tZ, "reject", _QtZ.ConnectionType.QueuedConnection)
                    _log("uifixz reject dlg %s vis=%s" % (_nm, _tZ.isVisible()))
            except Exception:
                pass
except Exception as _eZ:
    _log("uifixz err %r" % (_eZ,))


# ==================== 绑定数据/换号数据对话框：标题栏实时显示角色数量 ====================
def _role_dlg_patch():
    try:
        import sys as _sys
        gp = _sys.modules.get("gold_panel")
        if gp is None:
            return
        cls = getattr(gp, "BatchEditDialog", None)
        if cls is None or getattr(cls, "_mh_role_cnt_patched", False):
            return
        _orig_init = cls.__init__

        def _init(self, cols, data, types, title="批量编辑数据", parent=None):
            _orig_init(self, cols, data, types, title=title, parent=parent)
            try:
                ed = (getattr(self, "editors", None) or {}).get("换号数据")
                if ed is None:
                    return
                from PySide6.QtWidgets import QLabel as _QLD
                from PySide6.QtCore import Qt as _QtD
                lbl = _QLD(self)
                lbl.setStyleSheet("font-size:13px;font-weight:700;color:#ffd166;background:transparent;")
                lbl.setAttribute(_QtD.WA_TransparentForMouseEvents, True)
                tb = getattr(self, "_title_bar", None)
                if tb is not None and tb.layout() is not None:
                    lay = tb.layout()
                    lay.insertWidget(max(0, lay.count() - 1), lbl)
                self._role_cnt_lbl = lbl

                def _upd():
                    try:
                        n = int(_role_total_rows_text(ed.toPlainText()))
                        lbl.setText("角色数量：%d" % n)
                    except Exception:
                        pass
                ed.textChanged.connect(_upd)
                _upd()
            except Exception as _e:
                _log("role dlg patch err %r" % (_e,))
        cls.__init__ = _init
        cls._mh_role_cnt_patched = True
        _log("role dlg counter patched")
    except Exception as _e:
        _log("role dlg patch err0 %r" % (_e,))


_role_dlg_patch()


# ==================== 标题栏「角色数量」标签加红框 ====================
def _role_dlg_frame_patch():
    try:
        import sys as _sys
        gp = _sys.modules.get("gold_panel")
        if gp is None:
            return
        cls = getattr(gp, "BatchEditDialog", None)
        if cls is None or getattr(cls, "_mh_role_frame_patched", False):
            return
        _prev = cls.__init__

        def _init2(self, *a, **kw):
            _prev(self, *a, **kw)
            try:
                lbl = getattr(self, "_role_cnt_lbl", None)
                if lbl is not None:
                    lbl.setStyleSheet(
                        "font-size:12.5px;font-weight:700;color:#e51c23;"
                        "border:1px solid #e51c23;border-radius:4px;"
                        "padding:1px 5px;background:transparent;")
            except Exception:
                pass
        cls.__init__ = _init2
        cls._mh_role_frame_patched = True
        _log("role dlg frame patched")
    except Exception as _e:
        _log("role dlg frame err %r" % (_e,))


_role_dlg_frame_patch()


# ==================== 绑定按钮：用户中心界面识别邮箱 → 按后台换号数据格式换邮箱追加一行 ====================
try:
    _orig_fill_bind_data_uc
except NameError:
    _orig_fill_bind_data_uc = _fill_bind_data

try:
    _orig_poll_pending_bind_uc
except NameError:
    _orig_poll_pending_bind_uc = _poll_pending_bind

_UC_PENDING_SKIP = {"n": 0}


def _poll_pending_bind(w):
    """用户中心识别绑定（不是从 WPS 盒子登录的）不移动 WPS 盒子（全新）行。"""
    if _UC_PENDING_SKIP.get("n", 0) > 0:
        _UC_PENDING_SKIP["n"] -= 1
        try:
            _log("uc bind: 用户中心绑定，不移动 WPS 盒子行 dev=%s" % _live_dev_no(w))
        except Exception:
            pass
        return
    return _orig_poll_pending_bind_uc(w)


def _uc_flat(t):
    s = str(t or "")
    for ch in (" ", "\u3000", "\t", "\n", "\r"):
        s = s.replace(ch, "")
    return s


def _uc_find_emails(items):
    """从 OCR 结果里提取邮箱候选（小写）。"""
    out = []
    joined = "".join(_uc_flat(it.get("text")) for it in (items or []))
    srcs = [joined] + [_uc_flat(it.get("text")) for it in (items or [])]
    pat = r"[A-Za-z0-9][A-Za-z0-9._%+\-]{2,40}@[A-Za-z0-9\-]{2,24}(?:\.[A-Za-z]{2,6})+"
    for s in srcs:
        for m in _re.finditer(pat, s):
            e = m.group(0).strip(".").lower()
            if e and e not in out:
                out.append(e)
    return out


def _uc_extract_account(items):
    """用户中心账号行（图标后面那一行）任意文字都是账号：邮箱 / 175****7802 / 其他都行。"""
    if not items:
        return ""
    right = 0.68
    for it in items:
        t = _uc_flat(it.get("text"))
        if ("切换账号" in t) or ("切换帐号" in t):
            try:
                right = min(right, float(it.get("x0") or 0.68) - 0.03)
            except Exception:
                right = 0.60
    band = []
    for it in items:
        try:
            fx = float(it.get("fx") or 0)
            fy = float(it.get("fy") or 0)
        except Exception:
            continue
        t = _uc_flat(it.get("text"))
        if not t:
            continue
        if fy < 0.22 or fy > 0.44:
            continue
        if fx < 0.215 or fx > right:
            continue
        if ("切换" in t) or ("用户中心" in t) or t in ("账号", "复制", "易", "×", "X"):
            continue
        band.append((fx, t))
    band.sort(key=lambda x: x[0])
    return "".join(t for _, t in band)


def _uc_detect_user_center(w):
    """当前设备画面是不是「用户中心」界面；是则返回 (True, 图标后面那一行的账号文字)。"""
    try:
        q = _clean_q(w)
        if q is None:
            return False, ""
        items = []
        try:
            items = _aux_ocr_q(q) or []
        except Exception:
            items = []
        if not items:
            try:
                items = _ocr_region_q(q, 0.0, 0.0, 1.0, 1.0) or []
            except Exception:
                items = []
        alltxt = "".join(_uc_flat(it.get("text")) for it in items)
        is_uc = (("用户中心" in alltxt)
                 or ((("切换账号" in alltxt) or ("切换帐号" in alltxt))
                     and ("账号管理" in alltxt) and ("修改密码" in alltxt)))
        if not is_uc:
            return False, ""
        acc = _uc_extract_account(items)
        # 账号行再放大 3 倍 OCR 复核一次（掩码手机号/小字号更稳），取非空结果
        if not acc or "***" in acc or "@" in acc:
            try:
                from PySide6.QtCore import Qt as _QtUC
                W, H = q.width(), q.height()
                cx0 = max(0, int(W * 0.15)); cy0 = max(0, int(H * 0.22))
                cx1 = min(W, int(W * 0.80)); cy1 = min(H, int(H * 0.44))
                if cx1 - cx0 > 20 and cy1 - cy0 > 12:
                    crop = q.copy(cx0, cy0, cx1 - cx0, cy1 - cy0)
                    big = crop.scaled(crop.width() * 3, crop.height() * 3,
                                      _QtUC.KeepAspectRatio, _QtUC.SmoothTransformation)
                    acc2 = _uc_extract_account(_ocr_region_q(big, 0.0, 0.0, 1.0, 1.0))
                    if acc2 and (not acc or len(acc2) > len(acc)):
                        acc = acc2
            except Exception as e:
                _log("uc big ocr err %r" % (e,))
        return True, acc
    except Exception as e:
        _log("uc detect err %r" % (e,))
        return False, ""


def _uc_role_custom_val(w):
    """登录助手「角色」框里的数字（框里改了就按框里的写，默认 1）。"""
    try:
        v = ""
        try:
            v = _role_count_value(w)
        except Exception:
            ed = getattr(w, "b_role_count_ed", None)
            v = _re.sub(r"\D", "", str(ed.text() or "")) if ed is not None else ""
        v = _re.sub(r"\D", "", str(v or ""))
        return v or "1"
    except Exception:
        return "1"


def _uc_region_val(w):
    """读登录助手「区：」框里用户当前填的字（如 暖阳）；没填返回空串。"""
    try:
        ed = getattr(w, "b_region_ed", None)
        v = str(ed.text() or "").strip() if ed is not None else ""
        if v:
            return v
        try:
            return str(_REGION_LABEL_CACHE.get("text") or "").strip()
        except Exception:
            return ""
    except Exception:
        return ""


def _uc_build_bind_line(old, email, role_val="", region_val=""):
    """按现有换号数据行的格式：账号段换成识别到的账号，区段（第4段）换成「区」框里的字，
    角色数量段换成「角色」框里的数；其余字段原样不变。"""
    tpl = ""
    for ln in _re.split(r"[\r\n]+", str(old or "")):
        ln = ln.strip()
        if ln and ln.count("=") >= 3:
            tpl = ln
    if not tpl:
        for ln in _re.split(r"[\r\n]+", str(old or "")):
            ln = ln.strip()
            if ln and "=" in ln and len(ln.split("=")) >= 2:
                tpl = ln
    rv = _re.sub(r"\D", "", str(role_val or ""))
    reg = str(region_val or "").strip()
    if tpl:
        parts = [p for p in tpl.split("=")]
        if len(parts) >= 2:
            parts[1] = email
        if reg and len(parts) >= 4:
            parts[3] = reg
        if rv:
            if len(parts) >= 5:
                parts[-1] = rv
            else:
                parts.append(rv)
        return "=".join(parts)
    return "历史=%s=1=%s=%s" % (email, reg or "已有角色", rv or "1")


def _uc_email_in_old(old, email):
    e = str(email or "").strip().lower()
    if not e:
        return False
    for ln in _re.split(r"[\r\n]+", str(old or "")):
        if e in ln.lower():
            return True
    return False


def _fill_bind_data(w, btn):
    """绑定：停在「用户中心」界面时识别页面邮箱，按后台换号数据格式换邮箱追加一行；
    其他界面走原来的剪贴板/WPS 盒子（全新）流程。一键连运行中不启用此识别。"""
    try:
        if getattr(w, "_mh_lian_running", False) or getattr(w, "_mh_pasting", False):
            return _orig_fill_bind_data_uc(w, btn)
    except Exception:
        pass
    try:
        ok_uc, em_uc = _uc_detect_user_center(w)
    except Exception:
        ok_uc, em_uc = False, ""
    if not ok_uc:
        return _orig_fill_bind_data_uc(w, btn)
    dev = _live_dev_no(w)
    if not em_uc:
        _log("fill uc: 用户中心界面但没识别到邮箱 dev=%s" % dev)
        _show_btn_tip(btn, "用户中心没识别到账号")
        return
    try:
        if getattr(w, "_mh_fill_busy", False):
            _show_btn_tip(btn, "正在填入…")
            return
        panel = _find_gold_panel()
        if panel is None:
            _show_btn_tip(btn, "未找到金币板块")
            return
        api = getattr(panel, "api", None)
        if api is None or not str(getattr(api, "token", "") or "").strip():
            _show_btn_tip(btn, "金币板块未登录")
            return
        key = _bind_match_key(dev)
        if not key:
            _show_btn_tip(btn, "取不到当前设备号")
            return
        role_val = _uc_role_custom_val(w)
        region_val = _uc_region_val(w)
        rows0 = list(getattr(panel, "bind_rows", None) or [])

        def _find_row(seq):
            for r in seq or []:
                d = r.get("d") if isinstance(r, dict) else None
                if not isinstance(d, dict):
                    continue
                val = d.get("设备名", d.get("设备", ""))
                if _bind_match_key(val) == key:
                    return r
            return None

        w._mh_fill_busy = True
        w._mh_fill_result = None
        _show_btn_tip(btn, "识别到 %s，正在写入…" % em_uc)
        _log("fill uc start dev=%s key=%s email=%s role=%r region=%r"
             % (dev, key, em_uc, role_val, region_val))

        def _worker():
            res = {"ok": False, "btn": btn, "panel": panel, "dev": dev, "key": key, "uc": True}
            try:
                row = _find_row(rows0)
                fetched = None
                if row is None:
                    try:
                        rows2, _tot = api.rows("绑定数据")
                    except Exception as e:
                        _log("fill uc rows err %r" % (e,))
                        res["msg"] = "读取绑定数据失败"
                        w._mh_fill_result = res
                        return
                    fetched = rows2
                    row = _find_row(rows2)
                if row is None:
                    res["msg"] = "绑定数据未找到设备%s" % key
                    w._mh_fill_result = res
                    return
                rid = row.get("_id") if isinstance(row, dict) else None
                if not rid:
                    res["msg"] = "绑定数据缺少记录ID"
                    w._mh_fill_result = res
                    return
                d = row.get("d") if isinstance(row, dict) else None
                if not isinstance(d, dict):
                    d = {}
                old = "" if d.get("换号数据") is None else str(d.get("换号数据"))
                if _uc_email_in_old(old, em_uc):
                    _log("fill uc dup skip dev=%s email=%s" % (dev, em_uc))
                    res.update({"ok": True, "row": row, "rows": fetched, "new": old,
                                "len": 0, "dup": True})
                    w._mh_fill_result = res
                    return
                line = _uc_build_bind_line(old, em_uc, role_val)
                # 「区」框里填的字（如 暖阳/破风）替换换号数据里的区段；框里为空则不换
                if region_val:
                    try:
                        _pp = line.split("=")
                        if len(_pp) >= 4:
                            _pp[3] = region_val
                            line = "=".join(_pp)
                    except Exception as e:
                        _log("fill uc region err %r" % (e,))
                try:
                    line = _apply_bind_region(w, line)
                except Exception:
                    pass
                _log("fill uc line=%s" % line)
                if old.strip():
                    new = old.rstrip("\r\n") + "\n" + line
                else:
                    new = line
                try:
                    r = api.edit_data("绑定数据", [rid], {"换号数据": {"value": new, "valueType": "字符串"}})
                except Exception as e:
                    _log("fill uc edit err %r" % (e,))
                    res["msg"] = "写入绑定数据失败"
                    w._mh_fill_result = res
                    return
                try:
                    code = int((r or {}).get("code", 0))
                except Exception:
                    code = 0
                if code != 200:
                    msg = ""
                    if isinstance(r, dict):
                        msg = str(r.get("msg") or r.get("message") or "")
                    _log("fill uc bad res=%r" % (r,))
                    res["msg"] = "写入失败" + (("：" + msg) if msg else "")
                    w._mh_fill_result = res
                    return
                _log("fill uc ok dev=%s email=%s line=%s" % (dev, em_uc, line))
                _UC_PENDING_SKIP["n"] = 1
                res.update({"ok": True, "row": row, "rows": fetched, "new": new, "len": len(line)})
            except Exception as e:
                _log("fill uc err %r" % (e,))
                res["msg"] = "填入失败"
            w._mh_fill_result = res

        _th.Thread(target=_worker, daemon=True).start()
    except Exception as e:
        _log("fill uc outer err %r" % (e,))
        _show_btn_tip(btn, "填入失败")


# ==================== 步骤日志实时刷新 ====================
try:
    _lian_sync_window_orig
except NameError:
    _lian_sync_window_orig = _lian_sync_window


def _lian_sync_window(w):
    try:
        _lian_sync_window_orig(w)
    except Exception:
        pass
    try:
        box = getattr(w, "b_lian_log", None)
        panel = getattr(w, "b_lian_panel", None)
        if box is None:
            return
        if panel is not None and panel.isVisible():
            try:
                avail = int(panel.height()) - int(box.y()) - 4
                if avail > 70 and abs(int(box.height()) - avail) > 2:
                    box.setFixedHeight(avail)
            except Exception:
                pass
        if box.isVisible():
            sb = box.verticalScrollBar()
            if int(sb.value()) != int(sb.maximum()):
                sb.setValue(sb.maximum())
    except Exception:
        pass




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
