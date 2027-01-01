# -*- coding: utf-8 -*-
"""梦幻投屏金币版 · 一键连流程远程脚本（云端热载入，改完推送几秒内生效，不用打包）

机制：本文件在 ui_tweak 模块命名空间里 exec。定义/覆盖同名函数即可接管一键连流程的识别与操作。
推送：把本文件更新到 github qq850900981-hash/mhgold-ios main 分支的 pc_flow.py
（或大屏面板日志框上方点「流程同步」立刻拉取）。
必须保留 FLOW_VER；载入只覆盖变化的函数，脚本出错自动保留旧版。
"""
import re as _flow_re

FLOW_VER = "2027-01-01ts1732"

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

        # 1) 「登录安全验证」/账号风险页：左上角「‹ 关闭」点一次就够，点完立即往下走
        #    （原来多候选反复点 + 补点，一次要磨十几秒还被判“关不掉”）
        q0 = _shot_q()
        _q0_is_vc = False
        try:
            _q0_is_vc = (_ocr_login_state_q(q0) == "verify_code") if q0 is not None else False
        except Exception:
            _q0_is_vc = False
        if q0 is not None and (_is_on_verify(q0) or _q0_is_vc):
            _cpos = None
            try:
                _cpos = _topleft_close_pos(q0)
            except Exception:
                _cpos = None
            if _cpos is None:
                try:
                    for _itc in (_clean_ocr_q(q0) or []):
                        if "关闭" in str(_itc.get("text") or ""):
                            _cpos = (float(_itc.get("fx") or 0.041), float(_itc.get("fy") or 0.066))
                            break
                except Exception:
                    _cpos = None
            if _cpos is None:
                _cpos = (0.041, 0.066)
            _st("安全验证：点左上角「关闭」（%.3f,%.3f）" % (_cpos[0], _cpos[1]))
            _tapf(_cpos[0], _cpos[1])
            _time.sleep(1.0)
            _q_chk = _shot_q()
            _q_chk_vc = False
            try:
                _q_chk_vc = (_ocr_login_state_q(_q_chk) == "verify_code") if _q_chk is not None else False
            except Exception:
                _q_chk_vc = False
            if _q_chk is not None and (_is_on_verify(_q_chk) or _q_chk_vc):
                _st("安全验证：补点一次关闭")
                _tapf(0.041, 0.066)
                _time.sleep(1.0)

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
            if state == "role_list":
                if _can_tap("prep_role_close", 2.2):
                    _st("角色/选服页：点右上角 ✕ 关闭")
                    for _rx, _ry in ((0.910, 0.065), (0.935, 0.062), (0.948, 0.032)):
                        try:
                            _tapf(_rx, _ry)
                        except Exception:
                            pass
                        _time.sleep(0.45)
                _time.sleep(0.5)
                continue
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
            # 安全验证/滑块拼图弹窗：屏幕上有它就不是标题页。原来会被当成标题页，
            # 一直点右上角「用户」空转（点的是弹窗外，永远不动），这里先按验证流程关掉。
            try:
                _vw = "".join(str(_x.get("text") or "") for _x in (_ocr_region_q(qimg, 0.0, 0.0, 1.0, 1.0) or []))
                _vw = _vw.replace(" ", "").replace("\u3000", "")
            except Exception:
                _vw = ""
            if ("请完成安全验证" in _vw) or ("拖动滑块" in _vw) or ("填充拼图" in _vw) \
                    or ("请求失败" in _vw) or ("网易账号安全中心" in _vw) or _is_safe_verify_page(qimg):
                _vn = int(last_tap.get("_verify_n", 0) or 0) + 1
                last_tap["_verify_n"] = _vn
                if _vn >= 3:
                    _st("安全验证连续 3 次关不掉，按异常账号处理")
                    return False
                if _can_tap("verify_puzzle_close", 2.6):
                    _st("识别到安全验证滑块弹窗，按验证流程关掉（第%d次）" % _vn)
                    try:
                        _safe_verify_invalid_flow(w, stop_fn=stop_fn, status_fn=_st, acct="")
                    except Exception as _ev:
                        _log("verify close err %r" % (_ev,))
                _time.sleep(0.8)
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
            if tries[key] >= 3:
                # 用户中心点「切换账号」又退回标题页＝这台机的账号列表不在用户中心这条路径上，
                # 一直点「用户」只在标题页↔用户中心空转，改点「登录游戏」把快速登录页拉出来。
                _st("清理：来回进不去账号列表，改点「登录游戏」")
                _tapf(0.500, 0.856, q)
            elif _title_page_action(w, q) != "user":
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

        # 4.5) 用户中心页：识别红色「易」图标后的账号，移入 WPS「盒子无效」。
        #      人脸异常账号：只保留用户中心这一次移入，已移过的不再二次处理；
        #      其他异常（温馨提示/安全验证等）保持原有行为不变。
        try:
            if _ocr_is_user_center_q(q):
                _uc_acct = _user_center_ocr_account(q)
                _uc_reason = ""
                try:
                    _uc_reason = _flow_inv_reason_get()
                except Exception:
                    _uc_reason = ""
                _uc_done = False
                if _uc_acct and "人脸" in _uc_reason:
                    try:
                        _uc_done = bool(_uc_invalid_already(w, _uc_acct))
                    except Exception:
                        _uc_done = False
                if not _uc_acct:
                    _st("用户中心：未识别到「易」图标后的账号，继续后面流程")
                elif "人脸" not in _uc_reason:
                    _st("用户中心：异常原因是「%s」不是人脸，不做移入无效" % (_uc_reason or "未知"))
                elif _uc_done:
                    _st("用户中心：人脸账号 %s 已在用户中心移入过「盒子无效」，不再二次处理" % _uc_acct)
                else:
                    _st("用户中心：识别到账号 %s，直接移入「盒子无效」…" % _uc_acct)
                    _uc_ok, _uc_msg = _wps_move_account_invalid(_uc_acct)
                    if _uc_ok:
                        _uc_invalid_remember(w, _uc_acct)
                        _st("用户中心：账号 %s 已直接移入「盒子无效」%s" % (
                            _uc_acct, ("（%s）" % _uc_msg) if _uc_msg else ""))
                    else:
                        _st("用户中心：账号 %s 移入「盒子无效」失败：%s，继续后面流程" % (_uc_acct, _uc_msg))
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
            # OCR 截断兜底：同域名且识别出的本地部分是后台账号本地部分的片段
            # （如后台 757578882@qq.com 在列表里被读成 8882@qq.com）→ 当同一账号保留，不删
            if _d1 and _d2 and _d1 == _d2 and len(a1) >= 4 and a2 and (
                    a2.startswith(a1) or a2.endswith(a1) or a1 in a2):
                return True
    except Exception:
        pass
    return False


def _clean_img_sig(q):
    """轻量画面指纹：不 OCR，只采样账号弹窗列表区域，避免背景动画/时间变化干扰。"""
    try:
        w_, h_ = q.width(), q.height()
        pts = []
        for gy in range(12):
            for gx in range(10):
                x = int(w_ * (0.33 + 0.35 * gx / 9.0))
                y = int(h_ * (0.34 + 0.50 * gy / 11.0))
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
            if _time.monotonic() - t0 > 8.0:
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


def _clean_used_emails():
    """读 WPS「盒子库存（已用）」+「盒子无效」里已经用过的账号，清理只删这些，别的一律不动。"""
    out = set()
    try:
        port = _wps_find_port()
        if not port:
            return out
        cdp = _WpsCDP(port)
    except Exception:
        return out
    try:
        import json as _json
        js = ("(async()=>{const wb=await WPSOpenApi.Application.ActiveWorkbook;const sh=await wb.Worksheets;"
              "const cnt=await sh.Count;const out=[];"
              "for(let i=1;i<=cnt;i++){const it=await sh.Item(i);const nm=String(await it.Name);"
              "if(nm.indexOf('盒子库存')<0&&nm.indexOf('盒子无效')<0)continue;"
              "const v=[];{let stop=false;for(let st=1;st<=8000&&!stop;st+=800){"
              "const part=await (await it.Range('A'+st+':I'+(st+799))).Value;"
              "if(!part||!part.length)break;"
              "for(let k=0;k<part.length;k++){v.push(part[k]);}"
              "const lr=part[part.length-1]||[];let la=false;"
              "for(let c=0;c<9;c++){if(String(lr[c]==null?'':lr[c]).trim()!==''){la=true;break}}"
              "if(!la)stop=true;}}"
              "for(const r of (v||[])){const row=r||[];for(let c=0;c<9;c++){"
              "const t=String(row[c]==null?'':row[c]).trim().toLowerCase();"
              "if(t.indexOf('@163.com')>0)out.push(t);}}}"
              "return JSON.stringify(out)})()")
        arr = _json.loads(cdp.ev(js) or "[]")
        for x in (arr or []):
            x = str(x or "").strip().lower()
            if "@" in x:
                out.add(x)
    except Exception as e:
        _log("clean used emails err %r" % (e,))
    finally:
        try:
            cdp.close()
        except Exception:
            pass
    return out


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
            _st("清理跳过：后台换号数据为空（WPS 未连上/未读取），一个账号都不删")
            return True
        elif err or not targets:
            _st("清理失败：%s" % (err or "后台换号数据为空"))
            return False
        elif len(targets) < 10:
            # 注意：换号数据来自金币面板内存里的绑定数据（不是 WPS 表格），个位数是真实值，
            # 以前在这里直接跳过会让「清理」永远不执行、点上去像没反应。只记录，不拦。
            _log("clean small targets=%d（按实测数据执行）" % len(targets))
            _st("清理账号：后台换号数据共 %d 个账号（保留这些）" % len(targets))
        else:
            _st("清理账号：后台换号数据共 %d 个账号" % len(targets))
        # 清理规则（用户定稿）：只对比本机后台「换号数据」——在里面的一律保留，不在的全部删掉。
        # 不再读 WPS「已用/无效」表：那条规则会把本机换号数据里的号也当多余删掉，且 CDP 读表会拖慢投屏。
        kill = set()
        _st("清理账号：只按本机换号数据清理（保留 %d 个，其余删除）" % len(targets))

        def _lev(a, b):
            if a == b:
                return 0
            la, lb = len(a), len(b)
            if not la:
                return lb
            if not lb:
                return la
            prev = list(range(lb + 1))
            for i in range(1, la + 1):
                cur = [i] + [0] * lb
                ca = a[i - 1]
                for j in range(1, lb + 1):
                    cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != b[j - 1]))
                prev = cur
            return prev[lb]

        def _in_tg(x):
            """是不是本机换号数据里的账号。读不出来/太模糊一律当成「在」，宁可留着绝不误删。"""
            s = str(x or "").strip().lower()
            if not s or "@" not in s:
                return True
            if s in targets:
                return True
            for t in targets:
                if t and abs(len(t) - len(s)) <= 2 and _lev(s, t) <= 2:
                    return True
            return False
        # 90 秒太长：机器停在「标题页↔用户中心」来回时，界面一直闪但进不了账号列表，
        # 看起来就是卡死。25 秒进不去就按「清理执行不了」跳过，继续登录。
        q = _clean_nav_to_list(w, stop_fn=stop_fn, status_fn=status_fn, timeout=25.0)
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
            # 清理规则：只对比本机后台「换号数据」，在里面的不删
            if _in_tg(hit[0]):
                _st("清理：%s 在本机换号数据里，跳过不删" % hit[0])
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
            ex = [e for e in entries if (not _in_tg(e[0]))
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

        def _ent_moved(e0, e1, tol=0.08):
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
            # 单次没动不许判到顶：逐步加大幅度再试，三次账号行都没位移、画面指纹也没变，才算到顶/到底。
            cv = getattr(w, "canvas", None)
            e0 = entries0
            if e0 is None:
                e0 = _grab()[2]
            try:
                q0, _it0, _e0b = _grab()
            except Exception:
                q0 = None
            if cv is None or getattr(cv, "_mh_wheel_busy", False):
                return False
            _sig0 = None
            try:
                _sig0 = _clean_img_sig(q0) if q0 is not None else None
            except Exception:
                _sig0 = None
            for _try, _mag, _wait in ((0, 55, 0.55), (1, 110, 0.65), (2, 170, 0.75)):
                try:
                    _start_wheel(cv, _mag if up else -_mag)
                except Exception as _e:
                    _log("clean wheel err %r" % (_e,))
                    return False
                _time.sleep(_wait)
                q1, it1, e1 = _grab()
                if not e1 and e0:
                    _time.sleep(0.30)
                    q1, it1, e1 = _grab()
                _moved = _ent_moved(e0, e1)
                # 账号行都识别出来时只认账号行是否真的位移；OCR 对同一屏的文字/坐标抖动
                # 不能当“滚动了”，否则到顶后相同两行会被判成一直在动，循环 140 屏卡死。
                if (not _moved) and (not e0 or not e1) and q1 is not None:
                    try:
                        _sig1 = _clean_img_sig(q1)
                        if _sig0 and _sig1:
                            _moved = _sig0 != _sig1
                    except Exception:
                        pass
                _log("clean wheel up=%s try=%d mag=%d moved=%s e0=[%s] e1=[%s]" % (
                    up, _try, _mag, _moved, ",".join(x[0] for x in e0), ",".join(x[0] for x in e1)))
                if _moved:
                    return True
                e0 = e1 or e0
                if q1 is not None:
                    try:
                        _sig0 = _clean_img_sig(q1)
                    except Exception:
                        pass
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




# ==================== 侧栏脚本按钮已下线（启动/暂停/停止 全部移除） ====================
try:
    def _mh_drop_script_btns():
        """把运行中窗口上残留的三个脚本按钮删掉。"""
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        n = 0
        for _w in app.topLevelWidgets():
            for _o in ("b_script_start", "b_script_pause", "b_script_stop"):
                _b = getattr(_w, _o, None)
                if _b is None:
                    continue
                try:
                    _b.hide()
                    _b.setParent(None)
                    _b.deleteLater()
                except Exception:
                    pass
                try:
                    delattr(_w, _o)
                except Exception:
                    pass
                n += 1
        if n:
            global _MH_DROP_LOGGED
            if not globals().get("_MH_DROP_LOGGED"):
                globals()["_MH_DROP_LOGGED"] = True
                _log("script btns removed n=%d" % n)

    _mh_drop_script_btns()
    # 旧版 scan 每轮还会把按钮加回来，挂到定时器上每轮清一次（没按钮时零开销）
    _T1 = globals().get("_T")
    _tm1 = _T1.get("timer") if isinstance(_T1, dict) else None
    if _tm1 is not None:
        try:
            _tm1.timeout.connect(_mh_drop_script_btns)
        except Exception:
            pass
except Exception as _e6:
    _log("script btns drop err %r" % (_e6,))

# 侧栏控件几何自检：打印布局 spacing 和每个子控件的 geometry
try:
    def _mh_dbg_side():
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        for _w in app.topLevelWidgets():
            if _w.__class__.__name__ != "LiveWindow":
                continue
            _side = getattr(_w, "_side", None)
            if _side is None:
                _lk = getattr(_w, "b_lock", None)
                try:
                    _side = _lk.parentWidget() if _lk is not None else None
                except Exception:
                    _side = None
            if _side is None:
                _log("side dbg %s | no side widget" % (_w.windowTitle(),))
                continue
            _lay = _side.layout()
            _parts = ["side=%dx%d" % (_side.width(), _side.height())]
            if _lay is None:
                _parts.append("no-layout")
            else:
                _parts.append("spacing=%s" % (_lay.spacing(),))
                for _i in range(_lay.count()):
                    _it = _lay.itemAt(_i)
                    _cw = _it.widget() if _it is not None else None
                    if _cw is None:
                        _parts.append("#%d spacer" % _i)
                        continue
                    _g = _cw.geometry()
                    _nm = ""
                    try:
                        _nm = _cw.objectName() or ""
                    except Exception:
                        _nm = ""
                    _parts.append("#%d %s %dx%d@(%d,%d)" % (
                        _i, _nm or _cw.__class__.__name__,
                        _g.width(), _g.height(), _g.x(), _g.y()))
                for _o in ("b_home", "b_gold", "b_ip", "b_lock"):
                    _b2 = getattr(_w, _o, None)
                    if _b2 is not None:
                        _g2 = _b2.geometry()
                        _parts.append("attr %s %dx%d@(%d,%d)" % (
                            _o, _g2.width(), _g2.height(), _g2.x(), _g2.y()))
            _log("side dbg %s | %s" % (_w.windowTitle(), " ; ".join(_parts)))
            try:
                with open(r"C:\Users\Z\Doubao\chats\2026-12-20\new-chat-46\side_dbg.txt", "a", encoding="utf-8") as _f:
                    _f.write("%s | %s\n" % (_w.windowTitle(), " ; ".join(_parts)))
            except Exception:
                pass
    _mh_dbg_side()
except Exception as _e5:
    _log("side dbg err %r" % (_e5,))
# 侧栏底部「🏠 / 号 / IP」三个 34x34 按钮原先互相压叠 2px（布局还按旧的 30 高排位置），这里修正
try:
    def _mh_fix_side_stack():
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        for _w in app.topLevelWidgets():
            if getattr(_w, "b_gold", None) is None:
                continue
            _lk = getattr(_w, "b_lock", None)
            _side = getattr(_w, "_side", None)
            if _side is None and _lk is not None:
                try:
                    _side = _lk.parentWidget()
                except Exception:
                    _side = None
            if _side is None:
                continue
            _home = getattr(_w, "b_home", None)
            _gold = getattr(_w, "b_gold", None)
            _ip = getattr(_w, "b_ip", None)
            _lay = _side.layout()
            # 侧栏布局只肯给这三个圆按钮 30 的高度，按 34 画就会上下各压 2px 粘在一起。
            # 所以统一画成 30（比其它按钮小 4px），正好留 2px 间距，且不改动布局本身。
            for _b in (_home, _gold, _ip):
                if _b is None:
                    continue
                try:
                    if _b.minimumWidth() != 30 or _b.minimumHeight() != 30:
                        _b.setFixedSize(30, 30)
                except Exception:
                    pass
            if _lay is not None:
                try:
                    _lay.invalidate()
                except Exception:
                    pass
    _mh_fix_side_stack()
    _T2 = globals().get("_T")
    _tm2 = _T2.get("timer") if isinstance(_T2, dict) else None
    if _tm2 is not None:
        try:
            _tm2.timeout.connect(_mh_fix_side_stack)
        except Exception:
            pass
except Exception as _e4:
    _log("side stack fix err %r" % (_e4,))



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


def _is_safe_verify_fail_page(img):
    """安全验证网页的失败页（标题「安全验证」+「请求失败，请返回重试」/「网易账号安全中心」）也算安全验证页，
    否则会被判成 unknown 卡死不动。复用 _sv_ocr_union 的区域 OCR 文案，不再每轮跑整图 OCR。"""
    try:
        t = _sv_ocr_union(img)
    except Exception:
        return False
    if not t:
        return False
    t = t.replace(" ", "").replace("\u3000", "")
    if ("请求失败" in t) and (("返回重试" in t) or ("安全验证" in t) or ("网易账号安全中心" in t)):
        return True
    if ("安全验证" in t) and ("网易账号安全中心" in t):
        return True
    return False


def _is_safe_verify_page(img):
    """安全验证页识别（含：请输入任意手机验证 / 账号存在被盗风险·通过修改密码 / 网页失败页）。"""
    try:
        if _is_safe_verify_fail_page(img):
            return True
    except Exception:
        pass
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



# ==================== 一键连：按侧栏盒子/起号取号、不清理账号列表 ====================
def _wps_find_account_row(cdp, email, src_prefix="盒子（全新"):
    """在当前选择的源表（盒子/起号 全新）里按账号精确找出刚用掉的那一行。"""
    lk = _wps_lock()
    if lk is not None:
        lk.acquire()
    try:
        if not _wps_open_sheet(cdp, str(src_prefix or "盒子（全新")):
            return None
        rows = _wps_read_rows(cdp)
        el = str(email or "").strip().lower()
        if not el:
            return None
        for r in rows:
            for c in str(r).split("\t"):
                if c.strip().lower() == el:
                    return r
    except Exception as e:
        _log("wps find acct row err %r" % (e,))
    finally:
        try:
            if lk is not None:
                lk.release()
        except Exception:
            pass
    return None


def _lian_worker(w, btn, count):
    try:
        if getattr(w, "_mh_worker_on", False):
            _log("lian worker dup blocked dev=%s" % _live_dev_no(w))
            return
        w._mh_worker_on = True
    except Exception:
        pass
    try:
        _tok1224 = int(getattr(w, "_mh_lian_run_id", 0) or 0) + 1
        w._mh_lian_run_id = _tok1224
        _LIAN_RUN_TLS.w = w
        _LIAN_RUN_TLS.token = _tok1224
    except Exception:
        pass

    def set_status(s):
        try:
            w._mh_lian_status = str(s)
            w._flow_beat = _time.time()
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

    def _cur_src():
        """按侧边栏「盒子/起号」当前切换状态返回数据源：切哪个就取哪个。"""
        if str(getattr(w, "_mh_login_mode", "box") or "box") == "start":
            return "起号（全新", "起号（全新）"
        return "盒子（全新", "盒子（全新）"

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
            _src0, _lab0 = _cur_src()
            try:
                _wps_open_sheet(cdp, _src0)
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
                        _mv0, _mm0 = _wps_move_sync(_acct0, _line0, "invalid", reason=_st0_name, src_prefix=_src0)
                        if _mv0:
                            set_status("当前异常账号 %s 已处理并移入「盒子无效」，继续后面流程…" % _acct0)
                        else:
                            set_status("异常账号已切号，但移入「盒子无效」失败：%s" % _mm0)
                else:
                    set_status("当前异常账号已切号（未读到对应账号行，未移动 WPS）")
            else:
                set_status("当前%s界面处理失败，按原流程继续…" % _st0_name)
        # 一键连登录前不再做账号列表清理，直接从当前界面往下取号登录。
        _cur_ref = {"acct": "", "pwd": "", "line": "", "slot": 0, "src": ""}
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
            _src_prefix, _src_label = _cur_src()
            _reuse_row = bool(_cur_ref["acct"]) and _cur_ref["slot"] == step and not _lian_stopped(w)
            if _reuse_row:
                row_line, acct, pwd = _cur_ref["line"], _cur_ref["acct"], _cur_ref["pwd"]
                _src_prefix = _cur_ref.get("src") or _src_prefix
                _src_label = "起号（全新）" if "起号" in _src_prefix else "盒子（全新）"
                set_status("第%d/%d号：继续本号 %s（不重新取号，一个界面只归本号）…" % (step, count, acct))
            else:
                set_status("第%d/%d号：读取「%s」…" % (step, count, _src_label))
                _wlk = _wps_lock()
                _wgot = False
                _wtout = False
                if _wlk is not None:
                    _tw0 = _time.time()
                    _warned = False
                    while True:
                        try:
                            _wgot = bool(_wlk.acquire(timeout=0.3))
                        except TypeError:
                            _wlk.acquire()
                            _wgot = True
                        except Exception:
                            _wgot = False
                        if _wgot:
                            break
                        if _lian_stopped(w):
                            break
                        try:
                            w._flow_beat = _time.time()
                        except Exception:
                            pass
                        if (not _warned) and _time.time() - _tw0 > 3.0:
                            _warned = True
                            set_status("第%d/%d号：WPS 正被其它窗口占用，排队等待…" % (step, count))
                        # 总等待上限：不能让一个窗口的 WPS 卡死把这里无限挂住（表现为助手卡死不动）
                        if _time.time() - _tw0 > 45.0:
                            _wtout = True
                            break
                else:
                    _wgot = True
                if _wlk is not None and not _wgot:
                    if _lian_stopped(w):
                        set_status("已停止")
                        break
                    if _wtout:
                        try:
                            _wto_n = int(getattr(w, "_mh_wps_wait_timeout_n", 0) or 0) + 1
                            w._mh_wps_wait_timeout_n = _wto_n
                        except Exception:
                            _wto_n = 1
                        if _wto_n >= 3:
                            set_status("第%d/%d号：WPS 连续 %d 次占用超时，本号跳过" % (step, count, _wto_n))
                            try:
                                w._mh_wps_wait_timeout_n = 0
                            except Exception:
                                pass
                            break
                        set_status("第%d/%d号：WPS 被其它窗口占用超过 45 秒，稍后重试（第%d次）" % (step, count, _wto_n))
                        _time.sleep(1.5)
                        continue
                    break
                try:
                    w._mh_wps_wait_timeout_n = 0
                except Exception:
                    pass
                try:
                    _wps_ok = bool(_wps_open_sheet(cdp, _src_prefix))
                    rows = _wps_read_rows(cdp) if _wps_ok else []
                finally:
                    try:
                        if _wlk is not None:
                            _wlk.release()
                    except Exception:
                        pass
                if not _wps_ok:
                    set_status("WPS 未找到「%s」" % _src_label)
                    break
                if "起号" in _src_prefix:
                    _fama_apply_acc_counts(unused_start=_wps_count_unused_rows(rows))
                else:
                    _fama_apply_acc_counts(unused=_wps_count_unused_rows(rows))
                if not rows:
                    set_status("「%s」没有数据" % _src_label)
                    break
                row_line, _pick_err = _lian_pick_row(w, rows, label=_src_label)
                if not row_line:
                    set_status(_pick_err or "「%s」没有数据" % _src_label)
                    break
                acct, pwd = _wps_parse_login_row(row_line)
                _cur_ref.update({"acct": acct, "pwd": pwd, "line": row_line, "slot": step, "src": _src_prefix})
                _cur_acct, _cur_pwd, _cur_line, _cur_slot = acct, pwd, row_line, step
                if not acct or not pwd:
                    set_status("数据无法解析：%s" % str(row_line)[:24])
                break
            set_status("第%d/%d号：识别当前界面并进入登录…" % (step, count))

            def _prep_st(s_, _idx=step):
                set_status("第%d/%d号：%s" % (_idx, count, s_))

            def _handle_invalid(_kind):
                """异常账号处理：按当前界面走安全验证/人脸温馨提示清理流程 → 移入 WPS「盒子无效」。"""
                nonlocal invalid_count
                _t_inv0 = _time.time()
                if _lian_stopped(w):
                    set_status("已停止")
                    return False
                if _kind == "safe_verify":
                    # 安全验证只是登录风控，不是账号异常：点关闭后继续登录本号，绝不写进「盒子无效」
                    set_status("第%d/%d号：检测到安全验证，点关闭后继续登录（不移入盒子无效）…" % (step, count))
                    _sv_ok = _safe_verify_invalid_flow(
                        w, stop_fn=lambda ww=w: _lian_stopped(ww),
                        status_fn=lambda s_: set_status("第%d/%d号：%s" % (step, count, s_)),
                        acct=acct)
                    if _lian_stopped(w):
                        set_status("已停止")
                        return False
                    _log("lian safe close ok=%s retry-same-acct dev=%s" % (_sv_ok, _live_dev_no(w)))
                    set_status("第%d/%d号：安全验证已关闭，继续登录本号" % (step, count))
                    return True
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
                _uc_face_moved = False
                try:
                    if "人脸" in str(_flow_inv_reason_get() or ""):
                        _d_uc = getattr(w, "_mh_uc_invalid_done", None)
                        if isinstance(_d_uc, dict) and float(_d_uc.get("ts") or 0) >= (_t_inv0 - 2):
                            _uc_face_moved = True
                except Exception:
                    _uc_face_moved = False
                _is_face_now = False
                try:
                    _is_face_now = "人脸" in str(_flow_inv_reason_get() or "")
                except Exception:
                    _is_face_now = False
                if _uc_face_moved or _take_uc_moved(acct):
                    moved, mmsg = True, ""
                    set_status("第%d/%d号：账号 %s 已在用户中心识别并移入「盒子无效」，跳过重复移动" % (step, count, acct))
                elif not _is_face_now:
                    _mv_acct = ""
                    try:
                        _mv_acct = _ocr_login_box_email(w) or ""
                    except Exception:
                        _mv_acct = ""
                    if not _mv_acct:
                        _mv_acct = acct
                    if _mv_acct and _mv_acct != acct:
                        set_status("第%d/%d号：图上邮箱 %s 与当前账号 %s 不一致，不动 WPS，跳过本号（防串号）" % (step, count, _mv_acct, acct))
                        _log("lian acct mismatch no-move dev=%s img=%s cur=%s" % (_live_dev_no(w), _mv_acct, acct))
                        _cur_ref.update({"acct": "", "pwd": "", "line": "", "slot": 0, "src": ""})
                        invalid_count += 1
                        return True
                    _raw_use = row_line
                    set_status("第%d/%d号：异常账号，识别图中邮箱 %s，直接移入「盒子无效」…" % (step, count, _mv_acct))
                    moved, mmsg = _wps_move_sync(_mv_acct, _raw_use, "invalid",
                                                 reason=(_tag or _flow_inv_reason_get() or "异常账号"),
                                                 src_prefix=_src_prefix)
                else:
                    if _lian_stopped(w):
                        set_status("已停止")
                        return False
                    set_status("第%d/%d号：记入 WPS「盒子无效」…" % (step, count))
                    moved, mmsg = _wps_move_sync(acct, row_line, "invalid",
                                                 reason=(_tag or _flow_inv_reason_get() or "异常账号"),
                                                 src_prefix=_src_prefix)
                if not moved:
                    set_status("WPS 写入「盒子无效」失败：%s" % mmsg)
                    return False
                invalid_count += 1
                _cur_ref.update({"acct": "", "pwd": "", "line": "", "slot": 0, "src": ""})
                if not _is_face_now and not _uc_face_moved:
                    set_status("第%d/%d号为异常账号（非人脸）：已识别邮箱并记入「盒子无效」，准备下一号" % (step, count))
                elif _tag:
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
            # ★ 成功识别后的账号：点区服条→已有角色→识别≥55级角色数量→角色框填 1/12/123…→点红X关闭→继续绑定
            _role_str = ""
            try:
                _role_str = _role_scan_flow(
                    w,
                    stop_fn=lambda ww=w: _lian_stopped(ww),
                    status_fn=lambda s_: set_status("第%d/%d号：%s" % (step, count, s_)))
            except Exception as _e_rs:
                _log("role scan err %r" % (_e_rs,))
                _role_str = ""
            if _role_str:
                set_status("第%d/%d号：识别到55级及以上角色，角色框填 %s" % (step, count, _role_str))
                _role_box_set_sync(w, _role_str)
            else:
                set_status("第%d/%d号：未识别到55级及以上角色（或未进入角色页），角色框保持默认不变" % (step, count))
            matched_line = _wps_find_account_row(cdp, acct, src_prefix=_src_prefix) or row_line
            if not matched_line:
                if _role_str:
                    _role_box_reset_default(w)
                set_status("WPS「%s」未找到刚登录账号 %s，已停止" % (_src_label, acct))
                break
            set_status("第%d/%d号：把刚登录账号 %s 填入绑定数据换号数据…" % (step, count, acct))
            line = _clean_clip_raw(matched_line)
            fbtn = getattr(w, "b_fill", None) or btn
            try:
                res = _fill_bind_line_blocking(w, line, fbtn)
            finally:
                # 角色框数据仅本次登录账号生效：绑定完数据后恢复默认 1
                if _role_str:
                    try:
                        _role_box_reset_default(w)
                    except Exception as _e_rr:
                        _log("role box reset err %r" % (_e_rr,))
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
            moved, mmsg = _wps_move_sync(acct, matched_line, "used", src_prefix=_src_prefix)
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
            _cur_ref.update({"acct": "", "pwd": "", "line": "", "slot": 0, "src": ""})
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
            _curtok = 0
            try:
                _curtok = int(getattr(_LIAN_RUN_TLS, "token", 0) or 0)
            except Exception:
                _curtok = 0
            w._mh_lian_running = False
            w._mh_worker_on = False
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
_VERIFY_TXT_PATS = (
    r"发送\s*[：:，,。\.]?\s*([0-9]{4,8})(?![0-9])",
    r"(?<![0-9])([0-9]{5,8})(?![0-9])\s*至",
)


def _ocr_verify_text_code(img_rgb, wpx=None, hpx=None):
    """从「登录安全验证」页正文里按「发送 X 至 Y」结构取验证码，返回 (code, box, txt)。

    手机号/收信号码是 10 位以上的长串，正则用前后非数字边界后不会再被截成 6 位。"""
    try:
        from PySide6.QtGui import QImage
        import re as _re3
        if wpx is None:
            wpx = img_rgb.width()
        if hpx is None:
            hpx = img_rgb.height()
        _rgb = (img_rgb if img_rgb.format() == QImage.Format_RGB888
                else img_rgb.convertToFormat(QImage.Format_RGB888))
        for _rr in ((0.0, 0.16, 1.0, 0.80), (0.0, 0.0, 1.0, 1.0)):
            _its = _ocr_region_q(_rgb, _rr[0], _rr[1], _rr[2], _rr[3]) or []
            _txt = "".join(str(x.get("text") or "") for x in _its)
            if not _txt:
                continue
            for _p in _VERIFY_TXT_PATS:
                for _m in _re3.finditer(_p, _txt):
                    _cd = _m.group(1)
                    if not _cd or len(_cd) < 4 or len(_cd) >= 10:
                        continue
                    _bx = None
                    for _x in _its:
                        if _cd and _cd in str(_x.get("text") or ""):
                            _bx = (int(_x["x0"] * wpx), int(_x["y0"] * hpx),
                                   int(_x["x1"] * wpx), int(_x["y1"] * hpx))
                            break
                    if _bx is None:
                        _bx = (int(wpx * 0.25), int(hpx * 0.42),
                               int(wpx * 0.75), int(hpx * 0.52))
                    return _cd, _bx, _txt
    except Exception as _e:
        _log("ocr text code err %r" % (_e,))
    return None, None, None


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
        # 正文「发送 X 至 Y」结构优先：印刷体整行文本 OCR 比逐字模板稳，命中即返回，
        # 避免图形切分把 13 位手机号或页面右侧数字误当成 6 位验证码
        try:
            _tcd, _tbx, _ttx = _ocr_verify_text_code(img_rgb, wpx, hpx)
        except Exception:
            _tcd, _tbx, _ttx = None, None, ""
        if _tcd:
            try:
                _rgb_t = img_rgb.convertToFormat(QImage.Format_RGB888)
                _btn_t = _ocr_find_send_btn_rgb(_rgb_t)
            except Exception:
                _btn_t = None
            _log("ocr text first code=%s box=%r btn=%r txt=%.60s"
                 % (_tcd, _tbx, _btn_t[0] if _btn_t else None, _ttx or ""))
            return {"code": _tcd, "box": _tbx,
                    "btn": _btn_t[0] if _btn_t else None,
                    "btn_box": _btn_t[1] if _btn_t else None,
                    "w": wpx, "h": hpx}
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
            _cand = []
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
                        ys = [y for y in range(by0, by1 + 1)
                              if any(buf[y * bpl + x] < th for x in range(a, b + 1))]
                        if not ys:
                            continue
                        ya, yb = min(ys), max(ys)
                        ch = yb - ya + 1
                        # 字宽上限必须按字高动态给：736x414 的高清投屏一个数字宽 15~16px，
                        # 写死 >12 就当成「长串」整行断开，验证码一个都切不出来（表现为 no code）
                        if rw > max(16, int(round(ch * 1.15))):
                            if len(cur) == 6:
                                groups.append(cur)
                            cur = []
                            continue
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
                            _cand.append((sum(c[5] for c in g) / 6.0,
                                          "".join(c[4] for c in g),
                                          (g[0][0], min(c[2] for c in g), g[-1][1], max(c[3] for c in g)),
                                          th))
            # 多阈值逐位投票：某一档把 3 看成 2 也带不偏整串
            if _cand:
                _slot = []
                for _k in range(6):
                    _vd = {}
                    for _s2, _cd, _bx, _t2 in _cand:
                        _vd[_cd[_k]] = _vd.get(_cd[_k], 0.0) + _s2
                    _slot.append(max(_vd.items(), key=lambda kv: kv[1])[0])
                _code = "".join(_slot)
                _best = max(_cand, key=lambda t: t[0])
                _box = _best[2]
                # 文本交叉校验：正文「发送 X 至 Y」结构最可靠，图形切分容易把
                # 13 位手机号/收信号码切成 6 位错码，两者不一致时以文本为准
                try:
                    _tcode, _tbox, _ttxt = _ocr_verify_text_code(img_rgb, wpx, hpx)
                except Exception:
                    _tcode, _tbox, _ttxt = None, None, ""
                if _tcode and _tcode != _code:
                    _log("ocr code fix inline=%s text=%s txt=%.60s"
                         % (_code, _tcode, _ttxt or ""))
                    _code = _tcode
                    _box = _tbox or _box
                btn = _ocr_find_send_btn_rgb(img_rgb.convertToFormat(QImage.Format_RGB888))
                _log("ocr inline code=%s cand=%s box=%r btn=%r th=%s n=%d"
                     % (_code, ",".join("%s@%s" % (t[1], t[3]) for t in _cand), _box,
                        btn[0] if btn else None, _best[3], len(_cand)))
                return {"code": _code, "box": _box, "btn": btn[0] if btn else None,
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
            # 文本兜底：验证码直接印在正文句子里（“请使用任意手机号发送 931571 至 1069…”），
            # 小字逐字模板切分经常整串丢弃，这里用整行文本 OCR + 「发送 X 至 Y」结构兜住
            _cd, _bx, _txt = None, None, ""
            try:
                _cd, _bx, _txt = _ocr_verify_text_code(img_rgb, wpx, hpx)
            except Exception as _te:
                _log("ocr text err %r" % (_te,))
            if _cd:
                _rgb2 = img_rgb.convertToFormat(QImage.Format_RGB888)
                _btn = _ocr_find_send_btn_rgb(_rgb2)
                _log("ocr text code=%s box=%r btn=%r txt=%.60s"
                     % (_cd, _bx, _btn[0] if _btn else None, _txt or ""))
                return {"code": _cd, "box": _bx,
                        "btn": _btn[0] if _btn else None,
                        "btn_box": _btn[1] if _btn else None,
                        "w": wpx, "h": hpx}
            if _OCR.get("debug"):
                _log("ocr no 6-digit run")
            return None
        found.sort(key=lambda rn: min(c[2] for c in rn))
        rn = found[0]
        code = "".join(c[5] for c in rn)
        box = (min(c[0] for c in rn), min(c[2] for c in rn), max(c[1] for c in rn), max(c[3] for c in rn))
        # 同样以正文「发送 X 至 Y」结构复核一次，图形切分把长串数字切碎时靠它纠正
        try:
            _tcd, _tbx, _ttx = _ocr_verify_text_code(img_rgb, wpx, hpx)
        except Exception:
            _tcd, _tbx, _ttx = None, None, ""
        if _tcd and _tcd != code:
            _log("ocr code fix img=%s text=%s txt=%.60s" % (code, _tcd, _ttx or ""))
            code = _tcd
            box = _tbx or box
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

        # 4.5) 用户中心页：识别红色「易」图标后的账号，移入 WPS「盒子无效」。
        #      人脸异常账号：只保留用户中心这一次移入，已移过的不再二次处理；
        #      其他异常（温馨提示/安全验证等）保持原有行为不变。
        try:
            if _ocr_is_user_center_q(q):
                _uc_acct = _user_center_ocr_account(q)
                _uc_reason = ""
                try:
                    _uc_reason = _flow_inv_reason_get()
                except Exception:
                    _uc_reason = ""
                _uc_done = False
                if _uc_acct and "人脸" in _uc_reason:
                    try:
                        _uc_done = bool(_uc_invalid_already(w, _uc_acct))
                    except Exception:
                        _uc_done = False
                if not _uc_acct:
                    _st("用户中心：未识别到「易」图标后的账号，继续后面流程")
                elif "人脸" not in _uc_reason:
                    _st("用户中心：异常原因是「%s」不是人脸，不做移入无效" % (_uc_reason or "未知"))
                elif _uc_done:
                    _st("用户中心：人脸账号 %s 已在用户中心移入过「盒子无效」，不再二次处理" % _uc_acct)
                else:
                    _st("用户中心：识别到账号 %s，直接移入「盒子无效」…" % _uc_acct)
                    _uc_ok, _uc_msg = _wps_move_account_invalid(_uc_acct)
                    if _uc_ok:
                        _uc_invalid_remember(w, _uc_acct)
                        _st("用户中心：账号 %s 已直接移入「盒子无效」%s" % (
                            _uc_acct, ("（%s）" % _uc_msg) if _uc_msg else ""))
                    else:
                        _st("用户中心：账号 %s 移入「盒子无效」失败：%s，继续后面流程" % (_uc_acct, _uc_msg))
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


def _wps_delete_row_at(cdp, row_no, expect_next=None, max_row=900, sheet_prefix="盒子（全新"):
    """只删这一行：走 WPS JSAPI 把 A{row}:I{row} 下方上移，不动其它列、不重写整表。
    成功返回 True；失败返回 False，由调用方回退（整表重写）。"""
    try:
        rn = int(row_no)
        if rn < 1:
            return False
        import json as _json_d
        js = ("(async()=>{try{const wb=await WPSOpenApi.Application.ActiveWorkbook;"
              "const sh=await wb.Worksheets;let s=null;"
              "for(let i=1;i<=await sh.Count;i++){const x=await sh.Item(i);const nm=String(await x.Name);"
              "if(nm.indexOf(" + _json_d.dumps(str(sheet_prefix)) + ")>=0){s=x;break;}}"
              "if(!s)return 'nosheet';"
              "const rg=await s.Range('A" + str(rn) + ":I" + str(rn) + "');"
              "await rg.Delete(-4162);"
              "return 'ok';}catch(e){return 'err '+String(e&&e.message||e)}})()")
        r = str(cdp.ev(js) or "")
        _log("wps del row api row=%s res=%s" % (rn, r[:60]))
        if r.startswith("ok"):
            return True
        return False
    except Exception as e:
        _log("wps del row api err row=%s %r" % (row_no, e))
        return False


def _wps_purge_blank(cdp, sheet_prefix):
    """把指定盒子表内部（数据区中间）的整行空行删掉，按 A:L 整行上移，时间列跟着走。
    只删「最后一个数据行之前」的空行，表尾大片空白不动。返回删除行数。"""
    try:
        import json as _json
        # 2026-12-27：「盒子无效」以前被 skip，导致表内越攒越多的隔行空行；现在一并清理，阈值放宽
        _lim = 60 if "无效" in str(sheet_prefix) else 8
        js = ("(async()=>{try{const wb=await WPSOpenApi.Application.ActiveWorkbook;"
              "const sh=await wb.Worksheets;const cnt=await sh.Count;let s=null;"
              "for(let i=1;i<=cnt;i++){const it=await sh.Item(i);const np=await it.Name;const nm=String(np);"
              "if(nm.indexOf(" + _json.dumps(str(sheet_prefix)) + ")>=0){s=it;break;}}"
              "if(!s)return 'nosheet';"
              "const v=[];{let stop=false;for(let st=1;st<=8000&&!stop;st+=800){"
              "const part=await (await s.Range('A'+st+':L'+(st+799))).Value;"
              "if(!part||!part.length)break;"
              "for(let k=0;k<part.length;k++){v.push(part[k]);}"
              "const lr=part[part.length-1]||[];let la=false;"
              "for(let c=0;c<12;c++){if(String(lr[c]==null?'':lr[c]).trim()!==''){la=true;break}}"
              "if(!la)stop=true;}}"
              "let last=0;const blank=[];"
              "for(let r=0;r<(v||[]).length;r++){const row=v[r]||[];let any=false;"
              "for(let c=0;c<12;c++){const t=row[c];if(String(t==null?'':t).trim()!==''){any=true;break}}"
              "if(any)last=r+1;else blank.push(r+1);}"
              "const inB=blank.filter(function(r){return r<last});"
              "if(inB.length>" + str(_lim) + ")return 'tooMany '+inB.length;"
              "let del=0;"
              "for(let k=inB.length-1;k>=0;k--){const r=inB[k];"
              "try{const rg=await s.Range('A'+r+':L'+r);await rg.Delete(-4162);del++;}catch(e){}}"
              "return 'del '+del;}catch(e){return 'err '+String(e&&e.message||e)}})()")
        r = str(cdp.ev(js) or "")
        if r.startswith("del") and not r.endswith(" 0"):
            _log("wps purge blank %s -> %s" % (sheet_prefix, r[:24]))
        return r
    except Exception as e:
        _log("wps purge blank err %r" % (e,))
        return ""


def _wps_move_to_sheet_orig(cdp, row_line, email, dest_prefix, dest_label, src_prefix=None):
    """把「盒子（全新）」/「起号（全新）」一行规范化后移到目标表末尾，再从源表清掉。"""
    _src = str(src_prefix or "盒子（全新")
    _src_is_start = "起号" in _src
    _src_label = "起号（全新）" if _src_is_start else "盒子（全新）"
    try:
        _t_mv0 = _time.monotonic()
        _WPS_ANN["last_op"] = _time.monotonic()
        if not _wps_open_sheet(cdp, _src):
            return False, "WPS 未找到「%s」标签" % _src_label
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
                dest_chk = _wps_read_all_rows_dyn(cdp)
                found_dest = any(el == str(c).strip().lower()
                                 for rr in dest_chk for c in rr.split("\t"))
                if found_dest:
                    _wps_open_sheet(cdp, _src)
                    _time.sleep(0.25)
                    rows2 = _wps_read_rows(cdp)
                    idx2 = _find_idx(rows2)
                    if idx2 >= 0:
                        rows = rows2
                        idx = idx2
                    else:
                        _log("wps move already in dest acct=%s dest=%s src=%s" % (el, dest_label, _src_label))
                        try:
                            if _src_is_start:
                                _fama_apply_acc_counts(unused_start=_wps_count_unused_rows(rows2))
                            else:
                                _fama_apply_acc_counts(unused=_wps_count_unused_rows(rows2))
                        except Exception:
                            pass
                        try:
                            _wps_update_total_box(cdp, dest_prefix)
                        except Exception:
                            pass
                        try:
                            _wps_update_total_box(cdp, _src, count=len(rows2))
                        except Exception:
                            pass
                        return True, ""
                else:
                    _wps_open_sheet(cdp, _src)
                    _time.sleep(0.2)
        if idx < 0:
            return False, "源表未找到该行"
        target = _wps_row_to_nine(rows[idx])

        # 1) 追加到目标表最后一个非空行后面（按整段读取，避免中间空行/旧数据导致覆盖或重复）
        if not _wps_open_sheet(cdp, dest_prefix):
            return False, "WPS 未找到「%s」标签" % dest_label
        phys = _wps_read_all_rows_dyn(cdp)
        dest_rows = []
        seen = set()
        _last_nz = 0
        for _pi, x in enumerate(phys):
            nx = _wps_norm_row(x)
            if not nx:
                continue
            _last_nz = _pi + 1
            if nx.lower() not in seen:
                seen.add(nx.lower())
                dest_rows.append(nx)
        next_row = _last_nz + 1
        _nr_js = _wps_append_row_js(cdp, target, dest_prefix)
        if _nr_js > 0:
            next_row = _nr_js
        # 只回读刚粘贴的那一小段（前后各留一行）；WPS 大表粘贴偶尔要 1~3 秒才落地，多次轮询避免误判失败
        after_rows = []
        ok_dest = False
        for _try in range(8):
            try:
                after_rows = [_wps_norm_row(x) for x in _wps_read_region_rows(cdp, next_row + 2, max(1, next_row - 1))]
            except Exception:
                after_rows = []
            after_rows = [x for x in after_rows if x]
            ok_dest = any(x == target for x in after_rows)
            if not ok_dest and email:
                ok_dest = any(str(email).lower() in x.lower() for x in after_rows)
            if ok_dest:
                break
            _time.sleep(0.5)
        dest_count = sum(1 for x in phys if _wps_norm_row(x)) + 1
        if not ok_dest:
            # 单行重试：重新定位末尾行再粘一次。绝不整表重写，避免动到未使用的账号行
            try:
                _wps_escape_copy(cdp)
                _physA = _wps_read_all_rows_dyn(cdp)
                _nextA = 1
                for _pi2, _x2 in enumerate(_physA):
                    if _wps_norm_row(_x2):
                        _nextA = _pi2 + 2
                _svA = _win_clip_get()
                try:
                    _win_clip_set(target)
                    _wps_select_range(cdp, "A%d" % _nextA)
                    cdp.key("v", "KeyV", 86, 2)
                    _time.sleep(0.85)
                finally:
                    _win_clip_set(_svA)
                after_rows = [_wps_norm_row(x) for x in _wps_read_region_rows(cdp, _nextA + 2, max(1, _nextA - 1))]
                after_rows = [x for x in after_rows if x]
                ok_dest = any(x == target for x in after_rows)
                if not ok_dest and email:
                    ok_dest = any(str(email).lower() in x.lower() for x in after_rows)
                if ok_dest:
                    dest_count = sum(1 for x in _physA if _wps_norm_row(x)) + 1
            except Exception as _e_rp:
                _log("wps dest repaste err %r" % (_e_rp,))
            if not ok_dest:
                _log("wps dest write failed acct=%s dest=%s（未整表重写，源表保持原样）" % (email, dest_label))
                return False, "写入「%s」失败" % dest_label
        if dest_label == "盒子无效":
            _fama_apply_acc_counts(invalid=dest_count)
        try:
            # 每次写入后顺手清掉目标表内部空行，避免越攒越多
            if (dest_count or 0) <= 1200:
                _wps_purge_blank(cdp, dest_prefix)
        except Exception as _e_pb:
            _log("wps purge dest err %r" % (_e_pb,))
        try:
            # 「数据总量」K1 由后台守护线程每 2.5 秒直接刷新，这里不再反复读/写 K1（每次省 1~3 秒）
            if not _WPS_TOTAL_WATCH.get("thread"):
                _wps_update_total_box(cdp, dest_prefix, count=dest_count)
        except Exception as _e_tb:
            _log("wps dest total box err %r" % (_e_tb,))

        # 2) 从源表（盒子/起号 全新）清掉该行：只删这一行（选中整行 + Ctrl+-），不整表清空重写
        if not _wps_open_sheet(cdp, _src):
            return False, "切回「%s」失败" % _src_label
        _deleted = False
        try:
            _phys2 = _wps_read_region_rows(cdp, 900)
            _ip = -1
            for _i2, _r2 in enumerate(_phys2):
                if _wps_norm_row(_r2) == _wps_norm_row(target):
                    _ip = _i2
                    break
            if _ip < 0 and el:
                for _i2, _r2 in enumerate(_phys2):
                    if any(c.strip().lower() == el for c in str(_r2).split("\t")):
                        _ip = _i2
                        break
            if _ip >= 0:
                _next_line = ""
                for _r3 in _phys2[_ip + 1:]:
                    if _wps_norm_row(_r3):
                        _next_line = _r3
                        break
                _deleted = bool(_wps_delete_row_at(cdp, _ip + 1, expect_next=_next_line, sheet_prefix=_src))
        except Exception as _e_del:
            _log("wps del src row err %r" % (_e_del,))
            _deleted = False
        if _deleted:
            _ph3 = _wps_read_region_rows(cdp, 900)
            remaining = [_wps_norm_row(x) for x in _ph3 if _wps_norm_row(x)]
            if any(_wps_norm_row(x) == _wps_norm_row(target) for x in _ph3):
                _log("wps del row verify fail, retry single row (no rewrite)")
                _deleted = False
        if not _deleted:
            # 再试一次：重读定位后按行号删（只动这一行，绝不整表重写）
            try:
                _ph4 = _wps_read_region_rows(cdp, 900)
                for _i4, _r4 in enumerate(_ph4):
                    if _wps_norm_row(_r4) == _wps_norm_row(target):
                        _wps_delete_row_at(cdp, _i4 + 1, sheet_prefix=_src)
                        break
                _ph5 = _wps_read_region_rows(cdp, 900)
                _deleted = not any(_wps_norm_row(x) == _wps_norm_row(target) for x in _ph5)
                if _deleted:
                    remaining = [_wps_norm_row(x) for x in _ph5 if _wps_norm_row(x)]
            except Exception as _e_d2:
                _log("wps del src row retry err %r" % (_e_d2,))
        if not _deleted:
            _log("wps del src row failed acct=%s（不整表重写，未使用账号一行未动）" % (email,))
            return False, "源表删除该行失败"
        if _src_is_start:
            _fama_apply_acc_counts(unused_start=_wps_count_unused_rows(remaining))
        else:
            _fama_apply_acc_counts(unused=_wps_count_unused_rows(remaining))
        try:
            if not _WPS_TOTAL_WATCH.get("thread"):
                _wps_update_total_box(cdp, _src, count=len(remaining))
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
            _wps_open_sheet(cdp, _src)
            _wps_purge_blank(cdp, _src)
        except Exception:
            pass
        _log("wps move ok acct=%s src=%s dest=%s left=%d took=%.1fs" % (
            email, _src_label, dest_label, len(remaining), _time.monotonic() - _t_mv0))
        return True, ""
    except Exception as e:
        _log("wps move err %r" % (e,))
        return False, str(e)[:50]


def _wps_note_invalid_reason(cdp, email, reason):
    '''「盒子无效」该账号所在行：J 列写异常原因，右侧列写精确到秒的时间（文本、红字）。'''
    import json as _json
    t = str(reason or "").strip() or "未知"
    em = str(email or "").strip().lower()
    if not em:
        return False
    ts = _time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        js = ("(async()=>{try{const wb=await WPSOpenApi.Application.ActiveWorkbook;"
              "const sh=await wb.Worksheets;let s=null;"
              "for(let i=1;i<=await sh.Count;i++){const x=await sh.Item(i);const nm=String(await x.Name);"
              "if(nm.indexOf('盒子无效')>=0){s=x;break;}}"
              "if(!s)return 'nosheet';"
              "const v=[];{let stop=false;for(let st=1;st<=8000&&!stop;st+=800){"
              "const part=await (await s.Range('A'+st+':I'+(st+799))).Value;"
              "if(!part||!part.length)break;"
              "for(let k=0;k<part.length;k++){v.push(part[k]);}"
              "const lr=part[part.length-1]||[];let la=false;"
              "for(let c=0;c<9;c++){if(String(lr[c]==null?'':lr[c]).trim()!==''){la=true;break}}"
              "if(!la)stop=true;}}"
              "let hit=0;"
              "const em=" + _json.dumps(em) + ";"
              "for(let r=0;r<(v||[]).length;r++){const row=v[r]||[];for(let c=0;c<row.length;c++){"
              "const tt=String(row[c]||'').trim().toLowerCase();"
              "if(tt&&tt.indexOf(em)>=0){hit=r+1;break;}}if(hit)break;}"
              "if(!hit)return 'norow';"
              "let tcol='L';"
              "try{const k1=String((await (await s.Range('K1')).Value)||'');"
              "if(k1.indexOf('数据总量')>=0)tcol='L';}catch(e){}"
              "try{const j1=await s.Range('J1');"
              "if(!String((await j1.Value)||'').trim()){await (j1.Value=[['异常原因']]);}}catch(e){}"
              "const cj=await s.Range('J'+hit);"
              "try{await (cj.NumberFormat='@');}catch(e){}"
              "await (cj.Value=" + _json.dumps([["异常原因：" + t]]) + ");"
              "try{await (cj.Font.Color=255);}catch(e){}"
              "try{const jw=await s.Range('J2');await (jw.ColumnWidth=22);}catch(e){}"
              "const ct=await s.Range(tcol+hit);"
              "try{await (ct.NumberFormat='@');}catch(e){}"
              "await (ct.Value=" + _json.dumps([[ts]]) + ");"
              "try{await (ct.Font.Color=255);}catch(e){}"
              "try{const tw=await s.Range(tcol+'2');await (tw.ColumnWidth=20);}catch(e){}"
              "return 'ok row='+hit+' col='+tcol+' ts='+" + _json.dumps(ts) + ";"
              "}catch(e){return 'err '+String(e&&e.message||e)}})()")
        r = cdp.ev(js)
        _log("wps note invalid acct=%s reason=%s res=%s" % (em, t, r))
        return "ok" in str(r or "")
    except Exception as _e:
        _log("wps note invalid err %r" % (_e,))
        return False


def _wps_note_invalid_time(cdp, email, row_no):
    '''兼容旧调用：原因与时间已由 _wps_note_invalid_reason 一次写入。'''
    return ""


def _wps_used_date_write(cdp, email):
    '''在「盒子库存（已用）」该账号所在行的 J 列写放入时间（YYYY-MM-DD HH:MM:SS，含分秒）。'''
    try:
        import json as _json
        em = str(email or "").strip().lower()
        if not em:
            return ""
        d = _time.strftime("%Y-%m-%d %H:%M:%S")
        js = ("(async()=>{try{const wb=await WPSOpenApi.Application.ActiveWorkbook;"
              "const sh=await wb.Worksheets;let s=null;"
              "for(let i=1;i<=await sh.Count;i++){const x=await sh.Item(i);const nm=String(await x.Name);"
              "if(nm.indexOf('盒子库存')>=0&&nm.indexOf('已用')>=0){s=x;break;}}"
              "if(!s)return 'nosheet';"
              "const v=[];{let stop=false;for(let st=1;st<=8000&&!stop;st+=800){"
              "const part=await (await s.Range('A'+st+':I'+(st+799))).Value;"
              "if(!part||!part.length)break;"
              "for(let k=0;k<part.length;k++){v.push(part[k]);}"
              "const lr=part[part.length-1]||[];let la=false;"
              "for(let c=0;c<9;c++){if(String(lr[c]==null?'':lr[c]).trim()!==''){la=true;break}}"
              "if(!la)stop=true;}}"
              "let hit=0;"
              "for(let r=0;r<(v||[]).length;r++){const row=v[r]||[];for(let c=0;c<row.length;c++){"
              "if(String(row[c]||'').trim().toLowerCase()===" + _json.dumps(em) + "){hit=r+1;break;}}if(hit)break;}"
              "if(!hit)return 'norow';"
              "try{const h=await (await s.Range('J1')).Value;if(!String(h||'').trim()){await ((await s.Range('J1')).Value='放入时间');}}catch(e){}"
              "const rg=await s.Range('J'+hit);"
              "await (rg.Value=" + _json.dumps([[d]]) + ");"
              "try{await (rg.NumberFormat='@');}catch(e){}"
              "try{await (rg.Font.Color=255);}catch(e){}\n"
              "return 'ok '+hit;}catch(e){return 'err '+String(e&&e.message||e)}})()")
        r = cdp.ev(js)
        _log("wps used date acct=%s res=%s date=%s" % (email, r, d))
        return str(r or "")
    except Exception as _e:
        _log("wps used date err %r" % (_e,))
        return ""


def _wps_move_to_sheet(cdp, row_line, email, dest_prefix, dest_label, note=None, src_prefix=None):
    ok, msg = _wps_move_to_sheet_orig(cdp, row_line, email, dest_prefix, dest_label, src_prefix=src_prefix)
    if ok and "盒子无效" in str(dest_label or ""):
        try:
            _wps_note_invalid_reason(cdp, email, note or _flow_inv_reason_get() or "安全验证")
        except Exception as _e:
            _log("wps note invalid err %r" % (_e,))
    if ok and "盒子库存" in str(dest_label or ""):
        try:
            _wps_used_date_write(cdp, email)
        except Exception as _e:
            _log("wps used date wrap err %r" % (_e,))
    return ok, msg


def _ocr_login_box_email(w=None):
    """邮箱账号密码登录页：识别输入框里的邮箱（异常账号直接移入「盒子无效」用）。"""
    import re as _re_e
    try:
        q = None
        try:
            q = _shot_q()
        except Exception:
            q = None
        if q is None and w is not None:
            try:
                from PySide6.QtGui import QImage as _QIm
                _im = _dev_shot_image(w)
                q = _im.convertToFormat(_QIm.Format_RGB888) if _im is not None else None
            except Exception:
                q = None
        if q is not None:
            for _rg in ((0.26, 0.32, 0.66, 0.44), (0.20, 0.26, 0.72, 0.50), (0.0, 0.0, 1.0, 1.0)):
                try:
                    items = _ocr_region_q(q, _rg[0], _rg[1], _rg[2], _rg[3]) or []
                except Exception:
                    items = []
                txt = "".join(str(x.get("text") or "") for x in items)
                m = _re_e.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,6}", txt)
                if m:
                    _log("ocr login email hit=%s rg=%s" % (m.group(0).lower(), _rg,))
                    return m.group(0).lower()
    except Exception as e:
        _log("ocr login email err %r" % (e,))
    return ""

def _wps_move_invalid_row(cdp, row_line, email, reason="", src_prefix=None):
    return _wps_move_to_sheet(cdp, row_line, email, "盒子无效", "盒子无效",
                              note=(reason or _flow_inv_reason_get()),
                              src_prefix=src_prefix)


def _wps_move_sync_orig(acct, raw, dst, src_prefix=None):
    """把一行从盒子/起号（全新）移到 used=盒子库存（已用） / invalid=盒子无效；返回 (ok, msg)。"""
    lk = _wps_lock()
    if lk is not None:
        lk.acquire()
    cdp = None
    try:
        cdp, err = _wps_connect()
        if cdp is None:
            return False, err or "未连接 WPS 表格"
        if dst == "invalid":
            return _wps_move_invalid_row(cdp, raw, acct, src_prefix=src_prefix)
        return _wps_move_row(cdp, raw, acct, src_prefix=src_prefix)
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


def _wps_move_sync(acct, raw, dst, reason="", src_prefix=None):
    if dst == "invalid":
        _rk = reason or _flow_inv_reason_get() or "安全验证"
        lk = _wps_lock()
        if lk is not None:
            lk.acquire()
        cdp = None
        try:
            cdp, err = _wps_connect()
            if cdp is None:
                return False, err or "未连接 WPS 表格"
            return _wps_move_invalid_row(cdp, raw, acct, reason=_rk, src_prefix=src_prefix)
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
    return _wps_move_sync_orig(acct, raw, dst, src_prefix=src_prefix)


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


# ---------- 后台线程把活交回主线程（Qt 对象只能在主线程动） ----------
_UIQ_PC = []
_UIQ_PC_LOCK = _th.Lock()
_UIQ_PC_TIMER = {"t": None}


def _uiq_pc_pump():
    try:
        with _UIQ_PC_LOCK:
            items = list(_UIQ_PC)
            del _UIQ_PC[:]
    except Exception:
        return
    for fn in items:
        try:
            fn()
        except Exception as e:
            _log("uiq pc err %r" % (e,))


def _uiq_pc_start():
    try:
        if _th.current_thread() is not _th.main_thread():
            return
        _cur = _UIQ_PC_TIMER.get("t")
        if _cur is not None:
            try:
                if _cur.isActive():
                    return
            except Exception:
                return
        from PySide6.QtCore import QTimer as _QTq
        t = _QTq()
        t.setInterval(60)
        t.timeout.connect(_uiq_pc_pump)
        t.start()
        _UIQ_PC_TIMER["t"] = t
        _log("uiq pc pump started")
    except Exception as e:
        _log("uiq pc start err %r" % (e,))


def _ui_post_pc(fn):
    if fn is None:
        return
    try:
        if _th.current_thread() is _th.main_thread():
            fn()
            return
    except Exception:
        pass
    try:
        with _UIQ_PC_LOCK:
            _UIQ_PC.append(fn)
    except Exception:
        return


def _fill_bind_data(w, btn):
    """绑定：停在「用户中心」界面时识别页面邮箱，按后台换号数据格式换邮箱追加一行；
    其他界面走原来的剪贴板/WPS 盒子（全新）流程。一键连运行中不启用此识别。"""
    try:
        if getattr(w, "_mh_lian_running", False) or getattr(w, "_mh_pasting", False):
            return _orig_fill_bind_data_uc(w, btn)
    except Exception:
        pass
    try:
        if getattr(w, "_mh_fill_probing", False):
            _show_btn_tip(btn, "正在识别…")
            return
        w._mh_fill_probing = True
        _uiq_pc_start()
    except Exception:
        return

    def _probe():
        ok_uc, em_uc = False, ""
        try:
            ok_uc, em_uc = _uc_detect_user_center(w)
        except Exception:
            ok_uc, em_uc = False, ""
        if not ok_uc:
            # 兜底：绑定填的必须是当前设备画面上正在登录的账号，
            # 不能因为没识别成「用户中心」就回退去 WPS 盒子（全新）第一条（会填错号）。
            try:
                import re as _re_fb
                _qf = _dev_shot_image(w)
                _emf = ""
                if _qf is not None:
                    try:
                        _itf = _ocr_region_q(_qf, 0.0, 0.0, 1.0, 1.0) or []
                    except Exception:
                        _itf = []
                    _txf = "".join(str(x.get("text") or "") for x in _itf)
                    _mf = _re_fb.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,6}", _txf)
                    if _mf:
                        _emf = _mf.group(0).lower()
                if _emf:
                    ok_uc, em_uc = True, _emf
                    _log("fill uc fallback by screen ocr dev=%s email=%s" % (_live_dev_no(w), _emf))
            except Exception as _e_fb:
                _log("fill uc fallback err %r" % (_e_fb,))
        return ok_uc, em_uc

    def _run():
        try:
            ok_uc, em_uc = _probe()
        except Exception as e:
            _log("fill bind probe err %r" % (e,))
            ok_uc, em_uc = False, ""
        _ui_post_pc(lambda: _fill_bind_apply(w, btn, ok_uc, em_uc))

    # 截图（HTTP）+ rapidocr 一起要 0.5~1.5 秒，绝不能占主线程，否则整机大屏一起冻
    try:
        _show_btn_tip(btn, "正在识别…")
    except Exception:
        pass
    _th.Thread(target=_run, daemon=True).start()
    return


def _fill_bind_apply(w, btn, ok_uc, em_uc):
    try:
        w._mh_fill_probing = False
    except Exception:
        pass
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
                # 与自动绑定逻辑一致：手点绑定识别到的账号，也从「盒子（全新）」移入「盒子库存（已用）」
                try:
                    _mv0 = str(em_uc or "").strip()
                    _mv0_line = line
                    for _ln in str(new or "").replace("\r", "\n").split("\n"):
                        if _mv0 and _mv0.lower() in _ln.lower():
                            _mv0_line = _ln.strip()
                            break
                    _mv_ok, _mv_msg = _wps_move_sync(_mv0, _mv0_line, "used")
                    _log("fill uc move used acct=%s ok=%s msg=%r" % (_mv0, _mv_ok, str(_mv_msg)[:80]))
                    res["moved"] = bool(_mv_ok)
                    res["move_msg"] = str(_mv_msg or "")
                except Exception as _mve:
                    _log("fill uc move used err %r" % (_mve,))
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


# 推送源：jsdelivr 为主（国内可达、推送后秒级刷新）；raw.githubusercontent 国内常超时，已剔除，
# 否则一轮轮询会先卡 30 秒再轮到下一个源，看起来像"推送了但没生效"。
try:
    _FLOW_RT_URLS = [
        "https://cdn.jsdelivr.net/gh/qq850900981-hash/mhgold-ios@main/pc_flow.py",
    ]
    _FLOW_RT_POLL = 5.0
except Exception:
    pass


def _flow_rt_fetch(timeout=12):
    """本地优先读流程源码；云端仅在本地拿不到时使用。
    远端 token 失效、仓库还挂着残缺旧版（175266 字节）时，云端会每 3 秒把本地新版整片覆盖回去，
    表现就是刚改好的流程过几秒又变回旧行为（验证码不识别、移错号），所以这里本地优先。"""
    try:
        _cand = []
        try:
            _cp = globals().get("_flow_rt_cache_path")
            if callable(_cp):
                _pv = _cp()
                if _pv:
                    _cand.append(_pv)
        except Exception:
            pass
        try:
            if __file__:
                _cand.append(__file__)
        except Exception:
            pass
        _cand.append("C:\\wxsniff\\pc_flow_cache.py")
        _cand.append("D:\\梦幻投屏开发\\梦幻源码\\pc_flow.py")
        for _p in _cand:
            try:
                if not _p or not str(_p).lower().endswith(".py"):
                    continue
                with open(_p, "r", encoding="utf-8") as _f:
                    _body = _f.read()
                if _body and "FLOW_VER" in _body and len(_body) > 200000:
                    return _body
            except Exception:
                continue
    except Exception as _e0:
        _log("flow rt local fetch err %r" % (_e0,))
    try:
        return _flow_rt_fetch_cloud_unused(timeout=timeout)
    except Exception as _e:
        _log("flow rt fetch err %r" % (_e,))
        return ""


def _flow_rt_fetch_cloud_unused(timeout=12):
    """拉云端流程：GitHub API（带 token，绕 CDN 缓存）→ jsdelivr。"""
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
            _log("flow rt src empty %s" % u)
        except Exception as _e:
            _log("flow rt src err %s %r" % (u, _e))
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


# ==================== 收货助手：两个端口各挂一个实时状态点 ====================
# 读服务 19520（抓群消息）、发服务 19530（发微信）是两套程序，原来灯只判 19520 端口通不通，
# 发送那套死了灯照样绿，人根本不知道。这里每 5 秒把两个端口各测一次，直接显示「读 ● 发 ●」。
def _mh_plamp_install():
    import sys as _sys
    _gp = _sys.modules.get("gold_panel")
    if _gp is None:
        return
    _RP = getattr(_gp, "RecvPanel", None)
    if _RP is None or not hasattr(_RP, "_live_guard_tick"):
        return
    # 按 FLOW_VER 重装：只允许版本更大的装上来，旧版本模块的定时器再来就被挡掉
    _ver = str(globals().get("FLOW_VER", ""))
    _curver = str(getattr(_gp, "_mh_plamp_ver", "") or "")
    if _curver and _ver <= _curver:
        return

    def _port_open(_p):
        try:
            import socket as _sk
            _s = _sk.create_connection(("127.0.0.1", _p), 0.5)
            _s.close()
            return True
        except Exception:
            return False

    _cur = _RP._live_guard_tick
    _orig_tick = getattr(_cur, "_mh_prev", None) or _cur

    def _tick(self, force=False):
        # 不再调用旧补丁链：旧链闭包指向旧模块的 _mh_abn_popup，会一直弹无按钮的旧卡
        try:
            _lb = getattr(self, "lb_live", None)
            if _lb is None:
                return
            # 热载入会把后台线程的 auto_done 回调掐断，_auto_busy 从此永远为真，
            # 「自动拉取」定格不再拉新数据。这里做超时自愈，超 75 秒强制复位并重拉一次。
            try:
                import time as _t2
                if getattr(self, "_auto_busy", False):
                    _bt = getattr(self, "_mh_busy_since", 0) or _t2.time()
                    self._mh_busy_since = _bt
                    if _t2.time() - _bt > 45:
                        self._auto_busy = False
                        self._mh_busy_since = 0
                        _log("auto_busy stuck -> reset")
                        try:
                            self._auto_pull_tick()
                        except Exception:
                            pass
                else:
                    self._mh_busy_since = 0
            except Exception:
                pass
            # 夜间近1小时没有新收货时，面板会一直停在「0条 · 拉空 / 比对未跑」：
            # 自动切回今日并主动拉一次，让已有收货数据恢复显示和比对。
            try:
                import time as _t7
                _sp7 = self.cb_span.currentData() if hasattr(self, "cb_span") else None
                if (not getattr(self, "_mh_span_auto_fix", False)
                        and _sp7 == 1 and not getattr(self, "_raw_groups", None)):
                    self._mh_span_auto_fix = True
                    if hasattr(self, "cb_span"):
                        self.cb_span.setCurrentIndex(0)
                    self._auto_busy = False
                    try:
                        self.pull_wx()
                    except Exception:
                        pass
                    _log("recv span -> today (empty 1h) + repull")
            except Exception as _e7:
                try:
                    _log("recv span fix err %r" % (_e7,))
                except Exception:
                    pass
            _taila = _mh_tail_age(_gp)
            if _taila < 0:
                _tailtxt = "末?"
            elif _taila < 90:
                _tailtxt = "末%.0fs" % _taila
            elif _taila < 3600:
                _tailtxt = "末%.0f分" % (_taila / 60.0)
            else:
                _tailtxt = "末%.0f时" % (_taila / 3600.0)
            _rd = _port_open(19520)
            _wr = _port_open(19530)
            # 灯走这个 tick（它一定是当前版本在跑），在上灯左边挂一条「比对」灯条
            try:
                import time as _t2
                from PySide6.QtWidgets import QLabel as _QLc
                from PySide6.QtCore import QPoint as _QPc, Qt as _Qtc
                _W5 = self.window()
                _lu = getattr(self, "_mh_lb_pull", None)
                _lbc = getattr(self, "_mh_lb_cmp", None)
                if _lbc is None or _lbc.parent() is not _W5:
                    try:
                        if _lbc is not None:
                            _lbc.hide()
                            _lbc.deleteLater()
                    except Exception:
                        pass
                    _lbc = _QLc(_W5)
                    _lbc.setAlignment(_Qtc.AlignCenter)
                    _lbc.setText("比对 未跑")
                    _lbc.setStyleSheet(_MH_LAMP_QSS["wait"])
                    self._mh_lb_cmp = _lbc
                    _lbc.show()
                    _log("cmp lamp created(parent=window)")
                if not self.isVisible():
                    if _lbc.isVisible():
                        _lbc.hide()
                elif _lu is not None and _lu.isVisible():
                    _gu = _lu.mapTo(_W5, _QPc(0, 0))
                    _lbc.setGeometry(max(0, int(_gu.x()) - 138), int(_gu.y()), 132, int(_lu.height()))
                    if not _lbc.isVisible():
                        _lbc.show()
                    _lbc.raise_()
                    _mts = float(getattr(self, "_mh_match_ts", 0) or 0)
                    _mn = getattr(self, "_mh_match_n", None)
                    if not (isinstance(_mn, int) and _mn >= 0):
                        try:
                            _mn = sum(len((x or {}).get("hits") or [])
                                      for x in (getattr(self, "_blocks_data", None) or []))
                        except Exception:
                            _mn = None
                    if _mts <= 0:
                        _t6, _st6 = "比对 未跑", "dead"
                    else:
                        _age6 = _t2.time() - _mts
                        if _age6 < 90:
                            _ags = "%.0fs前" % _age6
                        elif _age6 < 3600:
                            _ags = "%.0f分前" % (_age6 / 60.0)
                        else:
                            _ags = "%.0f时前" % (_age6 / 3600.0)
                        _ns = ("可出 %d条" % _mn) if isinstance(_mn, int) and _mn >= 0 else "—"
                        _t6 = "比对 %s · %s" % (_ags, _ns)
                        _st6 = "ok" if _age6 < 180 else ("slow" if _age6 < 600 else "dead")
                    if _lbc.text() != _t6:
                        _lbc.setText(_t6)
                    if getattr(self, "_mh_cmp_st", "") != _st6:
                        self._mh_cmp_st = _st6
                        _lbc.setStyleSheet(_MH_LAMP_QSS.get(_st6, _MH_LAMP_QSS["wait"]))
            except Exception as _e6c:
                try:
                    _log("cmp lamp err %r lu=%r lb=%r" % (_e6c, type(getattr(self, "_mh_lb_pull", None)).__name__, type(getattr(self, "_mh_lb_cmp", None)).__name__))
                except Exception:
                    pass
            # 全局快捷键 / 「设置」按钮：由文件前部注入的补丁段自行安装
            try:
                _hkf2 = globals().get("_mh_hk_tick_hook")
                if _hkf2 is not None:
                    _hkf2()
            except Exception:
                pass
            _s = "读 %s %s 发 %s" % ("●" if _rd else "✕", _tailtxt, "●" if _wr else "✕")
            _k2 = ""
            if _rd and _wr:
                self._live_style("ok", _s)
            elif _rd:
                self._live_style("slow", _s + " 发断")
                _k2 = "发服务 19530 断了"
            elif _wr:
                self._live_style("slow", _s + " 读断")
                _k2 = "读服务 19520 断了"
            else:
                self._live_style("dead", _s + " 全断")
                _k2 = "读服务 19520、发服务 19530 都断了"
            # 不再自动清卡（曾把正在用的窗口一起惹麻烦），只显示灯
            # 这盏灯出问题，同样弹命中弹窗那种提醒卡（同类 10 分钟只弹一次）
            try:
                import time as _t3
                _n3 = _t3.time()
                if _k2:
                    if (getattr(self, "_mh_abn2_kind", "") != _k2
                            or (_n3 - float(getattr(self, "_mh_abn2_ts", 0) or 0)) > 600):
                        self._mh_abn2_kind = _k2
                        self._mh_abn2_ts = _n3
                        _mh_abn_popup("出货助手异常：%s\n%s" % (_k2, _s), _k2)
                        _log("abn2 popup: %s | %s" % (_k2, _s))
                elif getattr(self, "_mh_abn2_kind", ""):
                    self._mh_abn2_kind = ""
            except Exception:
                pass
        except Exception:
            pass

    _tick._mh_prev = _orig_tick
    _tick._mh_tick_ver = _ver
    _RP._live_guard_tick = _tick
    _gp._mh_plamp_ver = _ver
    # 热载入会重建 gold_panel.RecvPanel，屏幕上那个面板实例还挂在旧类上：
    # ① 把新 _tick 装到实例真正的类上；② 把旧模块 globals 里的 _mh_abn_popup 也换成新的，
    # 这样即使还有旧 tick 在跑，弹出来的卡也带「知道了」按钮。
    try:
        from PySide6.QtWidgets import QApplication as _QA9
        _n9 = 0
        for _w9 in _QA9.allWidgets():
            try:
                if not (hasattr(_w9, "_auto_sec_timer") or hasattr(_w9, "lb_live")):
                    continue
                _c9 = type(_w9)
                _f9 = getattr(_c9, "_live_guard_tick", None)
                _g9 = getattr(_f9, "__globals__", None)
                if isinstance(_g9, dict):
                    _g9["_mh_abn_popup"] = _mh_abn_popup
                    _g9["_MH_LAMP_QSS"] = _MH_LAMP_QSS
                    _gc9 = globals().get("_mh_cleanup_legacy_cards")
                    if _gc9:
                        _g9["_mh_cleanup_legacy_cards"] = _gc9
                if getattr(_f9, "_mh_tick_ver", "") != _ver:
                    _c9._live_guard_tick = _tick
                    _c9._mh_plamp_ver = _ver
                    _n9 += 1
                    _log("rebound live class %s ver=%s" % (_c9.__name__, _ver))
            except Exception:
                pass
        _log("rebind done n=%d" % _n9)
    except Exception as _e9:
        _log("rebind live class err %r" % (_e9,))
    _log("port lamp installed ver=%s: 读19520 发19530" % _ver)


try:
    _mh_plamp_install()
    _T0 = globals().get("_T")
    _tm0 = _T0.get("timer") if isinstance(_T0, dict) else None
    if _tm0 is not None:
        try:
            _tm0.timeout.connect(_mh_plamp_install)
        except Exception:
            pass
except Exception as _e_pl:
    _log("port lamp err %r" % (_e_pl,))


# ============ 收货助手数据源修正：指向真正在跑的监听池 ============
# 程序是昨晚启动的，那时 %APPDATA%\梦幻投屏\wxrt 还没建，gold_panel 的 WXSNIFF 被锁死在
# C:\wxsniff 那份旧副本（只有 20 来人、时间停在 09:30 之前）。真正在主跑的监听写的是
# %APPDATA%\梦幻投屏\wxrt，人更多、时间是最新的。这里把模块里的路径改过去，并立刻重拉一次。
def _mh_merged_raw_apply(_gp):
    """面板数据源：固定用合并文件 C:\wxsniff\merged_raw.json（主监听+备用两路并集，每 5 秒刷新）。
    主监听单独跑会间歇停写（几分钟不出数），合并文件才是全的、最新的。
    合并文件不存在或超过 10 分钟没更新时，才回退主监听那份。"""
    import os as _o3
    try:
        import time as _tmg
        _mg = r"C:\wxsniff\merged_raw.json"
        _main = r"C:\wxsniff\rcv_raw.json"
        if _o3.path.exists(_mg) and (_tmg.time() - _o3.path.getmtime(_mg) < 600):
            _gp.RAW_PATH = _mg
            return
        if _o3.path.exists(_main):
            _gp.RAW_PATH = _main
    except Exception:
        pass


def _mh_rawdir_install():
    import sys as _s3
    import os as _o3
    _gp = _s3.modules.get("gold_panel")
    if _gp is None:
        return
    _p = _o3.path.join(_o3.environ.get("APPDATA", ""), "梦幻投屏", "wxrt")
    if not _p or not _o3.path.isdir(_p):
        return
    if not _o3.path.exists(_o3.path.join(_p, "rcv_raw.json")):
        return
    _old = getattr(_gp, "WXSNIFF", "")
    if _old and _o3.path.normcase(_old) == _o3.path.normcase(_p):
        if getattr(_gp, "_mh_rawdir_done", False):
            _mh_merged_raw_apply(_gp)
            return
    _gp.WXSNIFF = _p
    _gp.RAW_PATH = _o3.path.join(_p, "rcv_raw.json")
    # 主监听(C:\wxsniff) 与 备用监听(wxrt) 各收一部分群，合并后才是全量
    _mh_merged_raw_apply(_gp)
    _gp._mh_rawdir_done = True
    _log("raw dir -> %s (was %s)" % (_p, _old))
    try:
        from PySide6.QtWidgets import QApplication as _QA
        for _w in _QA.allWidgets():
            if hasattr(_w, "pull_wx") and hasattr(_w, "_raw_groups"):
                try:
                    _w.pull_wx()
                    _log("raw dir repull ok")
                except Exception:
                    pass
                break
    except Exception as _e3:
        _log("raw dir repull err %r" % (_e3,))


try:
    _mh_rawdir_install()
    _T1 = globals().get("_T")
    _tm1 = _T1.get("timer") if isinstance(_T1, dict) else None
    if _tm1 is not None:
        try:
            _tm1.timeout.connect(_mh_rawdir_install)
        except Exception:
            pass
except Exception as _e_rd:
    _log("rawdir err %r" % (_e_rd,))


# ============ 面板加「豆包监测在线」按钮：点一下让豆包体检一次 ============
# 位置：收货面板里「解析并比对」下面那条统计行的右侧（结果红字左边），绝对定位跟随，不动原布局。
# 点击：本地跑一遍全链路体检 -> 弹窗给结论 + 结果复制到剪贴板 + 顺手把豆包客户端拉到前台。
_MH_DB_ICON = r"D:\Doubao\icon.ico"
_MH_DB_EXE = r"D:\Doubao\Doubao.exe"
_MH_DB_ST = {"btn": None}


def _mh_db_port_ok(port=19520, host="127.0.0.1"):
    import socket as _sk
    try:
        s = _sk.socket()
        s.settimeout(0.35)
        s.connect((host, int(port)))
        try:
            s.close()
        except Exception:
            pass
        return True
    except Exception:
        return False


def _mh_db_file_info(p):
    import os as _o
    import time as _t
    import json as _j
    if not _o.path.isfile(p):
        return None
    try:
        age = _t.time() - _o.path.getmtime(p)
    except Exception:
        age = -1.0
    n = -1
    today = -1
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = _j.load(f)
        items = d.get("items") if isinstance(d, dict) else d
        if isinstance(items, list):
            n = len(items)
            _t2 = _t.localtime()
            mid = _t.mktime((_t2.tm_year, _t2.tm_mon, _t2.tm_mday, 0, 0, 0, 0, 0, -1))
            c = 0
            for it in items:
                try:
                    if float((it or {}).get("ts") or 0) >= mid:
                        c += 1
                except Exception:
                    pass
            today = c
    except Exception:
        pass
    return {"age": age, "n": n, "today": today}


def _mh_db_ago(ts):
    import time as _t
    try:
        ts = float(ts or 0)
    except Exception:
        ts = 0.0
    if ts <= 0:
        return "没跑过"
    a = _t.time() - ts
    if a < 90:
        return "%.0f 秒前" % a
    if a < 5400:
        return "%.0f 分钟前" % (a / 60.0)
    return "%.1f 小时前" % (a / 3600.0)


def _mh_db_collect(panel=None, tag=""):
    import os as _o
    import time as _t
    L = ["豆包体检 · " + _t.strftime("%m-%d %H:%M:%S") + ((" · " + tag) if tag else ""), ""]
    # 抓取端
    L.append("【抓取端】")
    L.append("· 端口 19520：" + ("在听" if _mh_db_port_ok() else "没在听"))
    _bases = (("主监听 wxsniff", r"C:\wxsniff"),
              ("备用监听 wxrt", _o.path.join(_o.environ.get("APPDATA", ""), "梦幻投屏", "wxrt")))
    _fresh = []
    for tag, base in _bases:
        st = _mh_db_file_info(_o.path.join(base, "watch_state.json"))
        rc = _mh_db_file_info(_o.path.join(base, "rcv_raw.json"))
        a = "无文件" if not st else ("%.0f 分钟前" % (st["age"] / 60.0))
        b = "无文件" if not rc else ("共 %d 条｜今日 %d 条" % (rc["n"], rc["today"]))
        L.append("· %s：心跳 %s ｜ %s" % (tag, a, b))
        if rc is not None and rc.get("today", -1) > 0:
            _fresh.append(rc["today"])
    # 面板
    L.append("")
    L.append("【面板】")
    if panel is None:
        L.append("· 没拿到面板对象")
    else:
        _rg = getattr(panel, "_raw_groups", None)
        if _rg is not None or hasattr(panel, "_mh_pull_ts"):
            try:
                _ng = len(_rg or [])
            except Exception:
                _ng = -1
            _pts = float(getattr(panel, "_mh_pull_ts", 0) or 0)
            if _pts > 0:
                _pull_s = _mh_db_ago(_pts)
            else:
                # 面板没装到拉取埋点时，退回看抓取端数据文件有多新，避免误报「没跑过」
                _rci = _mh_db_file_info(_o.path.join(r"C:\wxsniff", "rcv_raw.json"))
                _pull_s = ("抓取端数据 %.0f 秒前" % _rci["age"]) if _rci else "不在"
            L.append("· 当前 %d 组 ｜ 最近拉取 %s ｜ 最近比对 %s" % (
                _ng, _pull_s, _mh_db_ago(getattr(panel, "_mh_match_ts", 0))))
            try:
                L.append("· 状态：%s" % (panel.lab_stat.text() or ""))
            except Exception:
                pass
        else:
            # 运行版面板没有埋点：退回读实时文件 + 真实控件，避免误报「0 组 / 没跑过」
            _li = _mh_db_file_info(_o.path.join(r"C:\wxsniff", "live.json"))
            _ji = _mh_db_file_info(_o.path.join(r"C:\wxsniff", "job_live.json"))
            _lc = 0
            try:
                import json as _jj
                with open(_o.path.join(r"C:\wxsniff", "live.json"), "r", encoding="utf-8") as _f3:
                    _dd3 = _jj.load(_f3)
                if isinstance(_dd3, dict):
                    _lc = int(_dd3.get("count") or 0)
                if _lc <= 0 and _li:
                    _lc = max(0, _li["n"])
            except Exception:
                _lc = (_li["n"] if _li else 0)
            _ng = 0
            try:
                _ng = len(getattr(panel, "groups", []) or [])
            except Exception:
                pass
            _nr = _nl = 0
            try:
                _nr = len(getattr(panel, "rows", []) or [])
                _nl = len(getattr(panel, "bind_rows", []) or [])
            except Exception:
                pass
            L.append("· 收货 %d 条 ｜ 绑定 %d 台 ｜ 金币 %d 行 ｜ 分组 %d 组" % (_lc, _nl, _nr, _ng))
            L.append("· 最近拉取 %s ｜ 最近比对输入 %s" % (
                ("%.0f 秒前" % _li["age"]) if _li else "不在",
                ("%.0f 秒前" % _ji["age"]) if _ji else "不在"))
            _st = ""
            for _attr in ("stat", "lab_stat"):
                try:
                    _st = getattr(panel, _attr).text() or ""
                except Exception:
                    _st = ""
                if _st:
                    break
            if _st:
                L.append("· 状态：%s" % _st)
    # 守护
    _gl = _o.path.join(r"C:\wxsniff", "guard.log")
    if _o.path.isfile(_gl):
        try:
            with open(_gl, "r", encoding="utf-8", errors="ignore") as f:
                _ls = [x.strip() for x in f.read().strip().splitlines() if x.strip()]
            L.append("")
            L.append("【守护最近动作】")
            for _x in _ls[-3:]:
                L.append("· " + _x)
        except Exception:
            pass
    # 结论
    L.append("")
    _port = _mh_db_port_ok()
    _today = max(_fresh) if _fresh else 0
    if not _port:
        L.append("结论：抓取端没在听端口，需要拉起来。")
    elif _today <= 0:
        L.append("结论：抓取端在跑，今天到现在没有金币收货广告，面板空是正常的。")
    else:
        L.append("结论：抓取端在跑，今天已收到 %d 条收货消息，面板应能拉到。" % _today)
    return "\n".join(L)


def _mh_db_find_doubao():
    """找豆包客户端主窗口：进程名 Doubao.exe、可见、尺寸够大"""
    try:
        import ctypes as _c
        from ctypes import wintypes as _w
    except Exception:
        return 0
    u = _c.windll.user32
    k = _c.windll.kernel32
    out = []
    try:
        _PFN = _c.WINFUNCTYPE(_w.BOOL, _w.HWND, _w.LPARAM)
    except Exception:
        _PFN = _c.CFUNCTYPE(_c.c_int, _c.c_void_p, _c.c_void_p)

    def _cb(hwnd, _lp):
        try:
            if not u.IsWindowVisible(hwnd):
                return True
            r = _w.RECT()
            if not u.GetWindowRect(hwnd, _c.byref(r)):
                return True
            if (r.right - r.left) < 480 or (r.bottom - r.top) < 360:
                return True
            pid = _w.DWORD(0)
            u.GetWindowThreadProcessId(hwnd, _c.byref(pid))
            if not pid.value:
                return True
            hp = k.OpenProcess(0x1000, False, pid.value)
            if not hp:
                return True
            ok = False
            buf = _c.create_unicode_buffer(1024)
            try:
                size = _w.DWORD(1024)
                ok = k.QueryFullProcessImageNameW(hp, 0, buf, _c.byref(size))
            finally:
                try:
                    k.CloseHandle(hp)
                except Exception:
                    pass
            if ok and str(buf.value).lower().endswith("doubao.exe"):
                try:
                    _n9 = int(u.GetWindowTextLengthW(hwnd))
                    _tb = _c.create_unicode_buffer(_n9 + 1)
                    u.GetWindowTextW(hwnd, _tb, _n9 + 1)
                    _tt = str(_tb.value)
                except Exception:
                    _tt = ""
                out.append((hwnd, _tt, int(r.right - r.left), int(r.bottom - r.top)))
        except Exception:
            pass
        return True

    try:
        u.EnumWindows(_PFN(_cb), 0)
    except Exception:
        return 0
    if not out:
        return 0
    # 优先标题里带「豆包」的对话主窗口，再按面积从大到小
    out.sort(key=lambda x: (1 if "豆包" in (x[1] or "") else 0, x[2] * x[3]), reverse=True)
    return out[0][0]


def _mh_db_foreground(u, h):
    import time as _t

    def _try():
        # Windows 前台锁定：先点一下 ALT 释放，再 SetForegroundWindow；
        # 还不行就用 SwitchToThisWindow（对后台进程更宽松）
        try:
            u.keybd_event(0x12, 0, 0, 0)
            u.keybd_event(0x12, 0, 2, 0)
        except Exception:
            pass
        try:
            u.SetForegroundWindow(h)
        except Exception:
            pass
        _t.sleep(0.18)
        try:
            if u.GetForegroundWindow() == h:
                return True
        except Exception:
            pass
        try:
            u.SwitchToThisWindow(h, True)
        except Exception:
            pass
        _t.sleep(0.20)
        try:
            return u.GetForegroundWindow() == h
        except Exception:
            return False

    try:
        if u.IsIconic(h):
            u.ShowWindow(h, 9)
    except Exception:
        pass
    try:
        u.ShowWindow(h, 9)
    except Exception:
        pass
    if _try():
        return True
    try:
        u.ShowWindow(h, 6)
        _t.sleep(0.15)
        u.ShowWindow(h, 9)
    except Exception:
        pass
    return _try()


def _mh_db_push_to_doubao():
    """拉豆包到前台 → 自动 Ctrl+V 粘体检报告 → 自动回车发送。
    返回 True 表示报告已经发进豆包对话里。
    失败（找不到窗口/抢不到前台/粘贴后前台断了）返回 False，此时报告仍在剪贴板里可以手动粘。"""
    import os as _o
    import time as _t
    try:
        import ctypes as _c
    except Exception:
        return False
    u = _c.windll.user32
    h = _mh_db_find_doubao()
    if not h:
        try:
            if _o.path.isfile(_MH_DB_EXE):
                _o.startfile(_MH_DB_EXE)
        except Exception:
            pass
        for _i in range(40):
            _t.sleep(0.25)
            h = _mh_db_find_doubao()
            if h:
                break
    if not h:
        return False
    if not _mh_db_foreground(u, h):
        return False
    _t.sleep(0.18)
    try:
        if u.GetForegroundWindow() != h:
            return False
    except Exception:
        return False

    def _vk(_code, _up=False):
        try:
            u.keybd_event(_code, 0, 2 if _up else 0, 0)
        except Exception:
            pass

    # 先松掉可能卡住的修饰键，免得变成 Ctrl+Shift+V 之类
    for _k in (0x10, 0x11, 0x12):
        _vk(_k, True)
    _t.sleep(0.06)
    # 焦点归位输入框：点一下窗口底部输入区（豆包输入框在底部中央）
    try:
        _rc = _c.wintypes.RECT()
        if u.GetWindowRect(h, _c.byref(_rc)):
            _wx = (_rc.left + _rc.right) // 2
            _wy = _rc.bottom - 95
            u.SetCursorPos(_wx, _wy)
            _t.sleep(0.08)
            u.mouse_event(0x0002, 0, 0, 0, 0)
            _t.sleep(0.05)
            u.mouse_event(0x0004, 0, 0, 0, 0)
            _t.sleep(0.18)
    except Exception:
        pass
    _vk(0x11)
    _vk(0x56)
    _vk(0x56, True)
    _vk(0x11, True)
    _t.sleep(0.55)
    _vk(0x0D)
    _vk(0x0D, True)
    _t.sleep(0.15)
    try:
        return u.GetForegroundWindow() == h
    except Exception:
        return True


def _mh_db_auto_path():
    import os as _oa
    return _oa.path.join(_oa.environ.get("APPDATA", ""), "梦幻投屏", "doubao_auto.json")


def _mh_db_auto_state():
    import json as _ja
    import os as _ob
    p = _mh_db_auto_path()
    try:
        if _ob.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                d = _ja.load(f)
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def _mh_db_auto_save(d):
    import json as _jb
    try:
        with open(_mh_db_auto_path(), "w", encoding="utf-8") as f:
            _jb.dump(d, f, ensure_ascii=False)
    except Exception:
        pass


def _mh_db_last_rcv_ts():
    """两套监听里最新一条收货的时间戳（取大的）"""
    import os as _oc
    import json as _jc
    mx = 0.0
    for base in (r"C:\wxsniff", _oc.path.join(_oc.environ.get("APPDATA", ""), "梦幻投屏", "wxrt")):
        p = _oc.path.join(base, "rcv_raw.json")
        try:
            if not _oc.path.isfile(p):
                continue
            with open(p, "r", encoding="utf-8") as f:
                d = _jc.load(f)
            for it in (d.get("items") if isinstance(d, dict) else d) or []:
                try:
                    v = float((it or {}).get("ts") or 0)
                    if v > mx:
                        mx = v
                except Exception:
                    pass
        except Exception:
            pass
    return mx


def _mh_db_autofix():
    """明显故障就直接修：抓取端没在听 / 心跳停太久 -> 触发 guard 重新拉起"""
    import os as _od
    import subprocess as _sp
    out = []
    _port = _mh_db_port_ok()
    _stale = 0
    for base in (r"C:\wxsniff", _od.path.join(_od.environ.get("APPDATA", ""), "梦幻投屏", "wxrt")):
        st = _mh_db_file_info(_od.path.join(base, "watch_state.json"))
        if st is not None and st["age"] > 900:
            _stale += 1
    if (not _port) or _stale >= 2:
        try:
            _sp.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", r"C:\wxsniff\guard.ps1"],
                      creationflags=0x08000000)
            out.append("抓取端异常，已触发 guard 重启")
        except Exception as _ef:
            out.append("触发 guard 失败 %r" % (_ef,))
    return out


def _mh_db_auto_tick():
    """白天每 2 小时：2 小时没有新收货就自动发一次体检，顺手修明显故障"""
    import time as _tt
    try:
        now = _tt.time()
        if _tt.localtime(now).tm_hour < 8:
            return
        st = _mh_db_auto_state()
        if now - float(st.get("last") or 0) < 7200:
            return
        last = _mh_db_last_rcv_ts()
        if last > 0 and (now - last) < 7200:
            return
        fixed = []
        try:
            fixed = _mh_db_autofix()
        except Exception:
            fixed = []
        st["last"] = now
        st["last_at"] = _tt.strftime("%m-%d %H:%M", _tt.localtime(now))
        _mh_db_auto_save(st)
        _tag = "自动·2小时无收货"
        if fixed:
            _tag += "（" + "；".join(fixed) + "）"
        _mh_db_run(None, _tag)
    except Exception as _eauto:
        try:
            _log("doubao auto tick err %r" % (_eauto,))
        except Exception:
            pass


def _mh_db_auto_timer():
    """自己的 60 秒巡检定时器，只在 GUI 线程建，按 objectName 去重"""
    try:
        from PySide6.QtWidgets import QApplication as _QAa
        from PySide6.QtCore import QTimer as _QTa, QThread as _QTha
    except Exception:
        return
    _appa = _QAa.instance()
    if _appa is None:
        return
    try:
        if _QTha.currentThread() is not _appa.thread():
            return
    except Exception:
        return
    try:
        for _t9 in _appa.findChildren(_QTa):
            if _t9.objectName() == "mhDoubaoAutoTimer":
                if not _t9.isActive():
                    _t9.start(60000)
                return
    except Exception:
        pass
    try:
        _tm9 = _QTa(_appa)
        _tm9.setObjectName("mhDoubaoAutoTimer")
        _tm9.setInterval(60000)
        _tm9.timeout.connect(_mh_db_auto_tick)
        _tm9.start()
        _log("doubao auto timer started")
    except Exception as _e9t:
        _log("doubao auto timer err %r" % (_e9t,))


def _mh_db_run(panel=None, tag=""):
    import os as _o
    try:
        from PySide6.QtWidgets import QApplication as _QA8, QMessageBox as _QMB8
    except Exception:
        _QA8 = None
        _QMB8 = None
    _b = _MH_DB_ST.get("btn")
    if _b is not None:
        try:
            _b.setText("  检测中…")
            _b.setEnabled(False)
            if _QA8 is not None:
                _QA8.processEvents()
        except Exception:
            pass
    try:
        _msg = _mh_db_collect(panel, tag)
    except Exception as _e8:
        _msg = "体检失败：%r" % (_e8,)
    try:
        _p8 = _o.path.join(_o.environ.get("APPDATA", ""), "梦幻投屏", "doubao_check.txt")
        with open(_p8, "w", encoding="utf-8") as _f8:
            _f8.write(_msg)
    except Exception:
        pass
    _payload = ("帮我检测一次：\n" + _msg).rstrip()
    try:
        if _QA8 is not None:
            _QA8.clipboard().setText(_payload)
    except Exception:
        pass
    _ok8 = False
    # 推送放后台线程：_mh_db_push_to_doubao 里有 1.5~10 秒的窗口等待 + 按键间隔，
    # 留在 GUI 线程上会把整个面板卡成「未响应」（日志里 1506ms 卡顿就是这段）。
    _stD = {"done": False, "ok": False}

    def _workerD():
        try:
            _stD["ok"] = _mh_db_push_to_doubao()
        except Exception:
            _stD["ok"] = False
        _stD["done"] = True

    def _pollD():
        if not _stD["done"]:
            try:
                from PySide6.QtCore import QTimer as _QTp
                _QTp.singleShot(120, _pollD)
            except Exception:
                pass
            return
        _mh_db_finish(panel, _payload, bool(_stD["ok"]), _b)

    try:
        from PySide6.QtCore import QTimer as _QTp2
        import threading as _thD
        _thD.Thread(target=_workerD, name="mhDbPush", daemon=True).start()
        _QTp2.singleShot(120, _pollD)
        return
    except Exception:
        pass
    try:
        _ok8 = _mh_db_push_to_doubao()
    except Exception:
        _ok8 = False
    if _ok8:
        try:
            _p8b = _o.path.join(_o.environ.get("APPDATA", ""), "梦幻投屏", "doubao_last_push.txt")
            with open(_p8b, "w", encoding="utf-8") as _f8b:
                _f8b.write(_payload)
        except Exception:
            pass
        try:
            import sys as _s8a
            _ut8a = _s8a.modules.get("ui_tweak")
            if _ut8a is not None and hasattr(_ut8a, "_w_toast") and panel is not None:
                _ut8a._w_toast(panel, "体检报告已自动发到豆包", "ok")
        except Exception:
            pass
        if _b is not None:
            try:
                _b.setText("  已发送 · 豆包")
            except Exception:
                pass
            try:
                _b.setEnabled(True)
            except Exception:
                pass
            try:
                from PySide6.QtCore import QTimer as _QT8

                def _rst8():
                    try:
                        _b.setText("  豆包监测在线")
                    except Exception:
                        pass
                    try:
                        _b.setEnabled(True)
                    except Exception:
                        pass

                _QT8.singleShot(3000, _rst8)
            except Exception:
                pass
        return
    # 没能把豆包拉到前台：不弹模态框（弹在后面看着像卡死），只在大屏底部弹胶囊 + 改按钮字
    try:
        import sys as _s8
        _ut8 = _s8.modules.get("ui_tweak")
        if _ut8 is not None and hasattr(_ut8, "_w_toast") and panel is not None:
            _ut8._w_toast(panel, "体检报告已复制，去豆包 Ctrl+V 发送", "ok")
    except Exception:
        pass
    if _b is not None:
        try:
            _b.setText("  体检已复制 · 去豆包粘贴")
        except Exception:
            pass
        try:
            _b.setEnabled(True)
        except Exception:
            pass
        try:
            from PySide6.QtCore import QTimer as _QT9

            def _rst9():
                try:
                    _b.setText("  豆包监测在线")
                except Exception:
                    pass
                try:
                    _b.setEnabled(True)
                except Exception:
                    pass

            _QT9.singleShot(6000, _rst9)
        except Exception:
            try:
                _b.setEnabled(True)
            except Exception:
                pass


def _mh_db_finish(panel=None, _payload="", _ok8=False, _b=None):
    """_mh_db_run 的收尾，只在 GUI 线程调用：存档、提示、恢复按钮。"""
    import os as _o
    if _b is None:
        _b = _MH_DB_ST.get("btn")
    if _ok8:
        try:
            _p8b = _o.path.join(_o.environ.get("APPDATA", ""), "梦幻投屏", "doubao_last_push.txt")
            with open(_p8b, "w", encoding="utf-8") as _f8b:
                _f8b.write(_payload)
        except Exception:
            pass
        try:
            import sys as _s8a
            _ut8a = _s8a.modules.get("ui_tweak")
            if _ut8a is not None and hasattr(_ut8a, "_w_toast") and panel is not None:
                _ut8a._w_toast(panel, "体检报告已自动发到豆包", "ok")
        except Exception:
            pass
        if _b is not None:
            try:
                _b.setText("  已发送 · 豆包")
            except Exception:
                pass
            try:
                _b.setEnabled(True)
            except Exception:
                pass
            try:
                from PySide6.QtCore import QTimer as _QT8

                def _rst8():
                    try:
                        _b.setText("  豆包监测在线")
                    except Exception:
                        pass
                    try:
                        _b.setEnabled(True)
                    except Exception:
                        pass

                _QT8.singleShot(3000, _rst8)
            except Exception:
                pass
        return
    # 没能把豆包拉到前台：不弹模态框，只在大屏底部弹胶囊 + 改按钮字
    try:
        import sys as _s8
        _ut8 = _s8.modules.get("ui_tweak")
        if _ut8 is not None and hasattr(_ut8, "_w_toast") and panel is not None:
            _ut8._w_toast(panel, "体检报告已复制，去豆包 Ctrl+V 发送", "ok")
    except Exception:
        pass
    if _b is not None:
        try:
            _b.setText("  体检已复制 · 去豆包粘贴")
        except Exception:
            pass
        try:
            _b.setEnabled(True)
        except Exception:
            pass
        try:
            from PySide6.QtCore import QTimer as _QT9

            def _rst9():
                try:
                    _b.setText("  豆包监测在线")
                except Exception:
                    pass
                try:
                    _b.setEnabled(True)
                except Exception:
                    pass

            _QT9.singleShot(6000, _rst9)
        except Exception:
            try:
                _b.setEnabled(True)
            except Exception:
                pass


def _mh_doubao_btn_install():
    import sys as _s6
    import os as _o6
    try:
        from PySide6.QtWidgets import QPushButton as _QPB6, QApplication as _QA6
        from PySide6.QtGui import QIcon as _QI6
        from PySide6.QtCore import Qt as _Qt6, QPoint as _QP6
    except Exception:
        return
    _gp6 = _s6.modules.get("gold_panel")
    if _gp6 is None:
        return
    _RP6 = getattr(_gp6, "RecvPanel", None)
    if _RP6 is None:
        return
    _w6 = None
    try:
        for _x6 in _QA6.allWidgets():
            if isinstance(_x6, _RP6):
                _w6 = _x6
                if _x6.isVisible():
                    break
    except Exception:
        return
    if _w6 is None:
        return
    _b6 = _MH_DB_ST.get("btn")
    # 把历史上泄漏出来的重复按钮收掉，只留一个
    try:
        _cands6 = [_x8 for _x8 in _w6.findChildren(_QPB6)
                   if _x8.objectName() == "mhDoubaoBtn"]
        if _cands6:
            if _b6 is None or _b6 not in _cands6:
                _b6 = _cands6[0]
            for _d8 in _cands6:
                if _d8 is not _b6:
                    try:
                        _d8.hide()
                        _d8.deleteLater()
                    except Exception:
                        pass
    except Exception:
        pass
    if _b6 is None:
        # 热载会把模块全局重置，旧按钮还在窗口上：先按 objectName 认回来，避免叠两个
        try:
            for _x8 in _w6.findChildren(_QPB6):
                if _x8.objectName() == "mhDoubaoBtn":
                    _b6 = _x8
                    break
        except Exception:
            pass
    if _b6 is not None:
        # 只做幂等处理：面板被隐藏/最小化时 isVisible() 为 False，这时绝不能删掉重建，
        # 否则这个函数被定时器每几秒调一次就成了「每几秒新建一个按钮」，主线程布局重算会把投屏卡住。
        try:
            if _b6.parent() is not _w6:
                _b6.setParent(_w6)
                _b6.show()
        except Exception:
            _b6 = None
    if _b6 is None:
        try:
            _b6 = _QPB6(_w6)
            _b6.setObjectName("mhDoubaoBtn")
            _b6.setCursor(_Qt6.PointingHandCursor)
            _b6.setText("  豆包监测在线")
            _b6.setToolTip("点一下：跑一遍全链路体检，顺手把豆包拉到前台")
            _b6.setStyleSheet(
                "QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #4f6ef7,stop:1 #8a5cf6);"
                "color:#ffffff;border:0;border-radius:11px;font-family:'Microsoft YaHei UI';"
                "font-size:12px;font-weight:700;padding:0 10px;}"
                "QPushButton:hover{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #5f7cff,stop:1 #9a6dff);}"
                "QPushButton:pressed{background:#3f57d8;}"
                "QPushButton:disabled{background:#b9c2e6;color:#eef1fb;}")
            try:
                if _o6.path.isfile(_MH_DB_ICON):
                    _b6.setIcon(_QI6(_MH_DB_ICON))
                    _b6.setIconSize(_b6.iconSize())
            except Exception:
                pass
            _b6.clicked.connect(lambda _=False: _mh_db_run(_w6))
            _b6.show()
            _MH_DB_ST["btn"] = _b6
            _log("doubao btn created")
        except Exception as _e6:
            _log("doubao btn err %r" % (_e6,))
            return
    # 跟随定位：贴在统计行右侧红字左边
    try:
        _lt6 = getattr(_w6, "lab_total", None)
        _ls6 = getattr(_w6, "lab_stat", None)
        if _lt6 is not None and _ls6 is not None and _ls6.isVisible():
            _h6 = max(22, int(_ls6.height()) + 4)
            _y6 = int(_ls6.mapTo(_w6, _QP6(0, 0)).y()) - 2
            _x6b = int(_lt6.mapTo(_w6, _QP6(0, 0)).x()) - 128
            _p6 = int(_ls6.mapTo(_w6, _QP6(0, 0)).x())
            if _x6b < _p6 + 90:
                _x6b = _p6 + 90
            _b6.setGeometry(_x6b, _y6, 120, _h6)
            _b6.raise_()
    except Exception:
        pass
    try:
        _mh_db_auto_timer()
    except Exception:
        pass


try:
    _mh_doubao_btn_install()
    # 注意：这里绝对不能再把 _mh_doubao_btn_install 挂到面板每 1 秒的刷新定时器上。
    # 每次热载都会重新执行本段，connect 会一次次叠加（曾经叠到 6 个），
    # 结果就是每秒重建好几个按钮、主线程布局反复重算，投屏直接卡成每两秒一顿。
    # 按钮只靠 RecvPanel 的 pull/showEvent 钩子装一次即可。
except Exception as _e_db6:
    _log("doubao btn install err %r" % (_e_db6,))


def _mh_db_hook():
    """热载那一刻面板多半还没建好，借面板自己的 25 秒自动拉取和 showEvent 把按钮装上（都在 GUI 线程）"""
    import sys as _sA
    _gpA = _sA.modules.get("gold_panel")
    if _gpA is None:
        return
    _RPA = getattr(_gpA, "RecvPanel", None)
    if _RPA is None:
        return
    if not getattr(_RPA, "_mh_db_pull_hooked", False):
        try:
            _opA = _RPA.pull_wx

            def _pullA(self, *a, **k):
                _rA = _opA(self, *a, **k)
                try:
                    _mh_doubao_btn_install()
                except Exception:
                    pass
                return _rA

            _RPA.pull_wx = _pullA
            _RPA._mh_db_pull_hooked = True
            _log("doubao hook pull ok")
        except Exception as _eA:
            _log("doubao hook pull err %r" % (_eA,))
    if not getattr(_RPA, "_mh_db_show_hooked", False):
        try:
            _osA = _RPA.showEvent

            def _showA(self, e):
                try:
                    _osA(self, e)
                except Exception:
                    pass
                try:
                    _mh_doubao_btn_install()
                except Exception:
                    pass

            _RPA.showEvent = _showA
            _RPA._mh_db_show_hooked = True
            _log("doubao hook show ok")
        except Exception as _eA2:
            _log("doubao hook show err %r" % (_eA2,))


try:
    _mh_db_hook()
except Exception as _e_A:
    _log("doubao hook err %r" % (_e_A,))


# ============ 收货助手：在 读/发 灯正上方再加一个「面板」灯 ============
# 读/发 灯只能证明两个服务端口活着，面板自己拉取/比对卡死时它照样绿。这盏灯盯的是面板本体：
# 最近一次成功拉取多久前、比对线程是否卡住。绝对定位叠在 lb_live 上方，不动原布局、不挤任何控件。
_MH_LAMP_QSS = {
    "ok": "color:#0f9d58;background:#e9f9f0;border:1px solid #b5e8c9;border-radius:10px;font-size:12px;",
    "slow": "color:#ad6800;background:#fffbe6;border:1px solid #ffe58f;border-radius:10px;font-size:12px;",
    "dead": "color:#cf1322;background:#fff1f0;border:1px solid #ffa39e;border-radius:10px;font-size:12px;",
    "wait": "color:#8c8c8c;background:#f5f5f5;border:1px solid #e0e0e0;border-radius:10px;font-size:12px;",
}


def _mh_pull_lamp_install():
    import sys as _s5
    import time as _t5
    _gp = _s5.modules.get("gold_panel")
    if _gp is None:
        return
    _RP = getattr(_gp, "RecvPanel", None)
    if _RP is None:
        return
    # 版本守卫：挡掉更旧的版本；同版本允许重跑，好让新开的面板实例也能装上灯
    _ver5 = str(globals().get("FLOW_VER", ""))
    _cur5 = str(getattr(_gp, "_mh_pullver", "") or "")
    if _cur5 and _ver5 < _cur5:
        return
    if getattr(_RP, "_mh_lamp2_hooked_ver", "") != _ver5:
        try:
            if not hasattr(_RP, "_mh_pullwx_orig"):
                _RP._mh_pullwx_orig = _RP.pull_wx
            if not hasattr(_RP, "_mh_omat_orig"):
                _RP._mh_omat_orig = _RP._on_matched
            _opull = _RP._mh_pullwx_orig
            _omat = _RP._mh_omat_orig

            def _pull_wx(self, *a, **k):
                r = _opull(self, *a, **k)
                try:
                    self._mh_pull_ts = _t5.time()
                except Exception:
                    pass
                return r

            def _on_matched(self, res):
                r = _omat(self, res)
                try:
                    self._mh_match_ts = _t5.time()
                    _n5 = -1
                    if isinstance(res, dict):
                        for _k5 in ("n_hits", "hits", "n", "count", "total"):
                            _v5c = res.get(_k5)
                            if isinstance(_v5c, (list, tuple)):
                                _n5 = len(_v5c)
                                break
                            if isinstance(_v5c, int):
                                _n5 = _v5c
                                break
                    self._mh_match_n = _n5
                except Exception:
                    pass
                return r

            _RP.pull_wx = _pull_wx
            _RP._on_matched = _on_matched
            if not hasattr(_RP, "_mh_oad_orig"):
                _RP._mh_oad_orig = _RP._on_auto_done
            _oadr = _RP._mh_oad_orig

            def _on_auto_done(self, p):
                r = _oadr(self, p)
                try:
                    self._mh_pull_ts = _t5.time()   # 自动拉取完成即算一次拉取（埋点补齐）
                except Exception:
                    pass
                try:
                    _r7 = (p or {}).get("res") or []
                    if p and p.get("ok") and _r7:
                        self._mh_match_ts = _t5.time()
                        _n7 = 0
                        for _x7 in _r7:
                            _n7 += len((_x7 or {}).get("hits") or [])
                        self._mh_match_n = _n7
                except Exception:
                    pass
                return r

            _RP._on_auto_done = _on_auto_done
            _RP._mh_lamp2_hooked = True
            _RP._mh_lamp2_hooked_ver = _ver5
            _log("pull lamp hooked ver=%s" % _ver5)
        except Exception as _e5:
            _log("pull lamp hook err %r" % (_e5,))
            return
    try:
        from PySide6.QtWidgets import QApplication as _QA5, QLabel as _QL5
        from PySide6.QtCore import QPoint as _QP5, Qt as _Qt5
    except Exception:
        return
    try:
        _gp._mh_pullver = _ver5
    except Exception:
        pass
    for _w in _QA5.allWidgets():
        try:
            if not isinstance(_w, _RP):
                continue
        except Exception:
            continue
        _live = getattr(_w, "lb_live", None)
        if _live is None:
            continue
        _lb = getattr(_w, "_mh_lb_pull", None)
        if _lb is None:
            try:
                _lb = _QL5(_w)
                _lb.setCursor(_Qt5.PointingHandCursor)
                _lb.setAlignment(_Qt5.AlignCenter)
                _lb.setText("面板 ● 检测中")
                _lb.setStyleSheet(_MH_LAMP_QSS["wait"])
                _w._mh_lb_pull = _lb
                _w._mh_lamp2_st = "wait"
                _lb.show()
                _log("pull lamp created")
            except Exception as _e6:
                _log("pull lamp create err %r" % (_e6,))
                return
        try:
            _p5 = _live.mapTo(_w, _QP5(0, 0))
            _wid = max(112, int(_live.width()) + 34)
            _lb.setGeometry(int(_p5.x()), max(0, int(_p5.y()) - 23), _wid, 21)
            _lb.raise_()
            if not getattr(_w, "_mh_lamp2_geo_logged", False):
                _w._mh_lamp2_geo_logged = True
                _log("pull lamp geo x=%d y=%d w=%d h=21 (live %dx%d@%d,%d)" % (
                    int(_p5.x()), max(0, int(_p5.y()) - 23), _wid,
                    int(_live.width()), int(_live.height()), int(_p5.x()), int(_p5.y())))
        except Exception:
            pass
        _now5 = _t5.time()
        _ncnt = len(getattr(_w, "_raw_groups", []) or [])
        _busy5 = bool(getattr(_w, "_auto_busy", False))
        _bs5 = float(getattr(_w, "_mh_busy_since", 0) or 0)
        _taila = _mh_tail_age(_gp)
        # 面板最新一条 vs 群里最新一条，差多少就是面板落后多少——这才是「没命中」的真实信号
        _gt = 0.0
        for _g5 in (getattr(_w, "_raw_groups", None) or []):
            try:
                _tv = float(_g5.get("ts") or 0)
            except Exception:
                _tv = 0.0
            if not _tv:
                # gl 里没有 ts 时用 at 文本兜底，别让灯误报「未拉取」
                try:
                    _ats = str(_g5.get("at") or "").strip()
                    if len(_ats) >= 11:
                        _tv = _t5.mktime(_t5.strptime(
                            "%d-%s" % (_t5.localtime().tm_year, _ats[:11]), "%Y-%m-%d %H:%M"))
                except Exception:
                    _tv = 0.0
            if _tv > _gt:
                _gt = _tv
        _tts = _mh_tail_ts(_gp)
        _meas5 = (_tts > 0 and _gt > 0)
        # 面板读的是 rcv_raw（更实时），合并文件可能落后几十秒，
        # 于是 _tts-_gt 经常是负数——负数说明面板比源头还新，是「齐」，不是「未拉取」
        _lag5 = (_tts - _gt) if _meas5 else -1.0
        # 夜里群安静，阈值放宽到 1 小时；白天仍是 20/45 分钟
        _gh5 = _t5.localtime().tm_hour
        if 1 <= _gh5 < 6:
            _lim_soft5, _lim_hard5 = 3600, 5400
        else:
            _lim_soft5, _lim_hard5 = 1200, 2700
        _alive5 = _mh_pipe_alive()
        if _busy5 and _bs5 and (_now5 - _bs5) > 60:
            _txt5, _st5, _kind = "面板 比对卡住", "slow", "比对卡住"
        elif _ncnt <= 0:
            _txt5, _st5, _kind = "面板 0条 · 拉空", "slow", "拉取到 0 条"
        elif _taila > _lim_hard5 and not _alive5:
            # 抓取端彻底停了（且心跳也没了）：原始数据最新一条已经很久没动
            _txt5, _st5, _kind = "面板 %d条 · 数据源停%.0f分" % (_ncnt, _taila / 60.0), "dead", "收货数据源停了"
        elif _taila > _lim_soft5 and not _alive5:
            _txt5, _st5, _kind = "面板 %d条 · 数据源停%.0f分" % (_ncnt, _taila / 60.0), "slow", "收货数据源停了"
        elif _taila > _lim_soft5:
            # 心跳还在、只是群里没人发新收货 —— 群安静，不算异常，不弹卡
            _txt5, _st5, _kind = "面板 %d条 · 群安静%.0f分" % (_ncnt, _taila / 60.0), "ok", ""
        elif not _meas5:
            _txt5, _st5, _kind = "面板 %d条 · 未拉取" % _ncnt, "wait", ""
        elif _lag5 > 600 and not _alive5:
            _txt5, _st5, _kind = "面板 %d条 · 落%.0f分" % (_ncnt, _lag5 / 60.0), "dead", "面板比对彻底停了"
        elif _lag5 > 180 and not _alive5:
            _txt5, _st5, _kind = "面板 %d条 · 落%.0f分" % (_ncnt, _lag5 / 60.0), "slow", "面板比对停了"
        elif _lag5 > 180:
            # 心跳正常：群里一直在说话，只是最近没有新的「收货」消息 —— 不是比对停了
            _txt5, _st5, _kind = "面板 %d条 · 近%.0f分无新收货" % (_ncnt, _lag5 / 60.0), "ok", ""
        else:
            _txt5, _st5, _kind = "面板 %d条 · 齐" % _ncnt, "ok", ""
        try:
            if getattr(_w, "_mh_lamp2_st", "") != _st5:
                _w._mh_lamp2_st = _st5
                _lb.setStyleSheet(_MH_LAMP_QSS.get(_st5, _MH_LAMP_QSS["wait"]))
            if _lb.text() != _txt5:
                _lb.setText(_txt5)
        except Exception:
            pass
        # 灯变黄/红时，跟「新命中」一样在桌面上弹一张提示卡，同一类异常 10 分钟内只弹一次
        try:
            if _st5 in ("slow", "dead"):
                _kind = ("比对卡住" if "卡住" in _txt5
                         else ("数据源停了" if "数据源停" in _txt5
                               else ("面板拉取停了" if _st5 == "slow" else "面板彻底停了")))
                _last5 = getattr(_w, "_mh_abn_kind", "")
                _lastts5 = float(getattr(_w, "_mh_abn_ts", 0) or 0)
                if _last5 != _kind or (_now5 - _lastts5) > 600:
                    _w._mh_abn_kind = _kind
                    _w._mh_abn_ts = _now5
                    _mh_abn_popup("出货助手异常：%s\n%s" % (_kind, _txt5), _kind)
                    _log("abn popup: %s | %s" % (_kind, _txt5))
            else:
                if getattr(_w, "_mh_abn_kind", ""):
                    _w._mh_abn_kind = ""
        except Exception:
            pass
        return


def _mh_pipe_alive():
    """链路心跳：抓取端还在不在。原始池/合并池任一文件仍在写（90 秒内）就算活着。
    群安静（没新消息）和链路断了是两回事，判「数据源停了」必须先过这道心跳。"""
    try:
        import os as _op
        import time as _tp
        _now = _tp.time()
        _c = globals().setdefault("_MH_PIPE_CACHE", {"t": 0.0, "ok": False})
        if _c.get("t") and (_now - float(_c["t"])) < 10:
            return bool(_c.get("ok"))
        _fresh = 0
        for _p in (r"C:\wxsniff\merged_raw.json", r"C:\wxsniff\rcv_raw.json"):
            try:
                if _op.path.exists(_p) and (_now - _op.path.getmtime(_p)) < 90:
                    _fresh += 1
            except Exception:
                pass
        _c["t"] = _now
        _c["ok"] = bool(_fresh >= 1)
        return bool(_c["ok"])
    except Exception:
        return True


def _mh_tail_ts(_gp):
    """群里最新一条的绝对时间戳（秒）"""
    try:
        _mh_tail_age(_gp)
        _c = getattr(_gp, "_mh_tail_cache", None)
        return float(_c[1]) if _c else 0.0
    except Exception:
        return 0.0


def _mh_tail_age(_gp):
    """最新一条群消息距今多少秒。按 mtime 变化才重新解析，20 秒最多解析一次，不拖慢界面"""
    try:
        import os as _o9
        import json as _j9
        import time as _t9
        _p9 = getattr(_gp, "RAW_PATH", "") or ""
        if not _p9 or not _o9.path.exists(_p9):
            # GoldPanel 上没有 RAW_PATH（面板实际读合并文件），
            # 以前这里直接返回 -1，导致灯只能吃到陈旧缓存、误报「落X分 / 数据源停」。
            _p9 = r"C:\wxsniff\merged_raw.json"
        if not _p9 or not _o9.path.exists(_p9):
            return -1.0
        _now9 = _t9.time()
        _c9 = getattr(_gp, "_mh_tail_cache", None)
        _mt9 = _o9.path.getmtime(_p9)
        if _c9 and _c9[0] == _mt9 and _c9[1]:
            return _now9 - _c9[1]
        if _c9 and _c9[1] and (_now9 - float(getattr(_gp, "_mh_tail_try", 0) or 0)) < 20:
            return _now9 - _c9[1]
        _gp._mh_tail_try = _now9
        _ts9 = 0.0
        try:
            _its9 = (_j9.load(open(_p9, encoding="utf-8")).get("items") or [])
            # 不能假设 items[0] 是最新：合并文件是升序排列的，原始文件顺序也不保证。
            # 取最大 ts 才是真正的「群里最新一条」。
            for _it9 in _its9:
                try:
                    _v9 = float(_it9.get("ts") or 0)
                except Exception:
                    continue
                if _v9 > _ts9:
                    _ts9 = _v9
        except Exception:
            _ts9 = 0.0
        if not _ts9 and _c9 and _c9[1]:
            # 撞上写入中途解析失败时，沿用上次有效值，避免灯跳到「未拉取」
            _gp._mh_tail_cache = (_c9[0], _c9[1])
            return _now9 - float(_c9[1])
        _gp._mh_tail_cache = (_mt9, _ts9)
        return (_now9 - _ts9) if _ts9 else -1.0
    except Exception:
        return -1.0


_MH_ALERT_SENT = {"ts": 0.0, "kind": ""}


def _mh_push_alert(kind, text):
    """已按用户要求停用：不再向微信发送【出货助手异常】播报（2026-12-24）"""
    return
    try:
        import threading as _thA
        import json as _jA
        import time as _tA
        import urllib.parse as _upA
        import urllib.request as _uA
        _nowA = _tA.time()
        if (str(_MH_ALERT_SENT.get("kind") or "") == kind
                and (_nowA - float(_MH_ALERT_SENT.get("ts") or 0)) < 1800):
            return
        _MH_ALERT_SENT["ts"] = _nowA
        _MH_ALERT_SENT["kind"] = kind
        _body = _upA.urlencode({"who": "A嘟嘟工作室-小A包转", "wxid": "", "group": "",
                                "text": "【出货助手异常】%s\n%s\n%s" % (
                                    kind, text, _tA.strftime("%m-%d %H:%M"))}).encode("utf-8")

        def _go():
            try:
                _rq = _uA.Request("http://127.0.0.1:19520/openchat", data=_body)
                _rsp = _uA.urlopen(_rq, timeout=120).read().decode("utf-8", "ignore")
                _log("alert wx: %s" % (_rsp or "")[:140])
            except Exception as _eA:
                _log("alert wx err %r" % (_eA,))

        _thA.Thread(target=_go, daemon=True).start()
    except Exception as _eB:
        _log("alert push err %r" % (_eB,))


_MH_ABN_CARDS = []
_MH_LAST_CLEAN = [0.0]


def _mh_abn_popup(text, kind=""):
    """桌面提示卡：无边框置顶、不阻塞、右上「知道了」按钮可关，30 秒自动消失"""
    try:
        import time as _t6
        from PySide6.QtWidgets import (QApplication as _QA6, QWidget as _QW6, QLabel as _QL6,
                                       QVBoxLayout as _QV6, QHBoxLayout as _QH6,
                                       QPushButton as _QB6)
        from PySide6.QtCore import Qt as _Qt6, QTimer as _QT6
        # 只留一张，避免叠一堆关不掉
        for _old6 in list(_MH_ABN_CARDS):
            try:
                _old6.close()
            except Exception:
                pass
        _MH_ABN_CARDS[:] = []
        _w6 = _QW6(None)
        _w6.setObjectName("abncard")
        _w6.setWindowFlags(_Qt6.FramelessWindowHint | _Qt6.WindowStaysOnTopHint | _Qt6.Tool)
        _w6.setAttribute(_Qt6.WA_TranslucentBackground, True)
        _w6.setAttribute(_Qt6.WA_StyledBackground, True)
        _w6.setFixedWidth(440)
        _w6.setStyleSheet("#abncard{background:#fff6e3;border:2px solid #f07a1a;border-radius:16px;}")
        _lay6 = _QV6(_w6)
        _lay6.setContentsMargins(16, 14, 16, 12)
        _lay6.setSpacing(6)
        _c6 = _QL6(text)
        _c6.setWordWrap(True)
        _c6.setStyleSheet("background:transparent;border:none;color:#c22a1c;"
                          "font-size:15px;font-weight:900;")
        _lay6.addWidget(_c6)
        _bar6 = _QH6()
        _bar6.addStretch(1)
        _b6 = _QB6("知道了")
        _b6.setCursor(_Qt6.PointingHandCursor)
        _b6.setStyleSheet("QPushButton{background:#f07a1a;color:#ffffff;border:none;"
                          "border-radius:12px;font-size:14px;font-weight:800;padding:6px 22px;}"
                          "QPushButton:hover{background:#d9690c;}")
        _b6.clicked.connect(_w6.close)
        _bar6.addWidget(_b6)
        _lay6.addLayout(_bar6)
        _w6.mousePressEvent = lambda _e: _w6.close()
        _w6.adjustSize()
        _sc6 = _QA6.primaryScreen().availableGeometry()
        _w6.move(_sc6.right() - _w6.width() - 26, _sc6.bottom() - _w6.height() - 120)
        _w6.show()
        _w6.raise_()
        _w6.activateWindow()
        _MH_ABN_CARDS.append(_w6)
        _QT6.singleShot(30000, _w6.close)
        if kind:
            _mh_push_alert(kind, text)
        return _w6
    except Exception as _e7:
        _log("abn popup err %r" % (_e7,))
        return None


try:
    _mh_pull_lamp_install()
    _T2 = globals().get("_T")
    _tm2 = _T2.get("timer") if isinstance(_T2, dict) else None
    if _tm2 is not None:
        try:
            _tm2.timeout.connect(_mh_pull_lamp_install)
        except Exception:
            pass
except Exception as _e_l2:
    _log("pull lamp err %r" % (_e_l2,))


_CANCEL_PORT = 19520


def _mh_cancel_hit(sec=90):
    """调用读服务 /cancel：关掉发送闸门 + 把前台窗口还给用户"""
    import threading as _thA
    import urllib.request as _urA
    import urllib.parse as _upA

    def _w():
        try:
            body = _upA.urlencode({"sec": str(int(sec))}).encode("utf-8")
            req = _urA.Request("http://127.0.0.1:%d/cancel" % _CANCEL_PORT, data=body)
            with _urA.urlopen(req, timeout=8) as r:
                r.read()
            _log("取消发送：/cancel ok sec=%s" % sec)
        except Exception as _e:
            _log("取消发送 /cancel 失败 %r" % (_e,))
    try:
        _thA.Thread(target=_w, daemon=True).start()
    except Exception:
        pass


def _mh_cancel_resume():
    """正常点发送前把闸门复位，别让刚才的取消挡住这次真的想发"""
    try:
        import urllib.request as _urB
        import urllib.parse as _upB
        body = _upB.urlencode({}).encode("utf-8")
        req = _urB.Request("http://127.0.0.1:%d/resume" % _CANCEL_PORT, data=body)
        with _urB.urlopen(req, timeout=5) as r:
            r.read()
    except Exception:
        pass


def _mh_do_cancel(panel, sec=90):
    _mh_cancel_hit(sec)
    try:
        panel.lab_stat.setText("已取消发送：这一轮马上停手，微信窗口还给你")
    except Exception:
        pass
    try:
        for _b in (getattr(panel, "_copy_btns", None) or []):
            if getattr(_b, "_is_cancel", False):
                _b.setText("已取消")
    except Exception:
        pass


def _mh_add_cancel_btns(self):
    """已停用：卡片按钮反复重建会拖死主线程（e46 曾把 138 窗卡住），保持空实现"""
    return
    try:
        from PySide6.QtWidgets import QPushButton as _QPB
        from PySide6.QtCore import Qt as _QtC
    except Exception:
        return
    out = getattr(self, "out", None)
    if out is None:
        return
    spans = getattr(self, "_block_spans", None) or []
    btns = getattr(self, "_copy_btns", None)
    if btns is None:
        btns = []
        try:
            self._copy_btns = btns
        except Exception:
            return
    old = [b for b in list(btns) if getattr(b, "_is_cancel", False)]
    try:
        _key = tuple((int(a[1]), int(a[2])) for a in spans)
    except Exception:
        _key = ()
    # 块结构没变就一行日志都不打、什么都不重建（这个函数每 40ms~1s 会被调，重建会卡面板）
    if old and getattr(self, "_mh_cancel_key", None) == _key:
        return
    if not spans:
        return
    try:
        _log("取消按钮：panel=%s 显示=%s out显示=%s spans=%d old=%d 全部按钮=%d" % (
            id(self), self.isVisible(), out.isVisible(), len(spans), len(old), len(btns)))
    except Exception:
        pass
    try:
        self._mh_cancel_key = _key
    except Exception:
        pass
    for b in old:
        try:
            btns.remove(b)
            b.hide()
            b.deleteLater()
        except Exception:
            pass
    try:
        vp = out.viewport()
    except Exception:
        return
    for _bi, _st, _en in spans:
        try:
            btn = _QPB("取消发送", vp)
            btn.setObjectName("rcvFloatMini")
            btn.setCursor(_QtC.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton#rcvFloatMini{border:0;border-radius:9px;"
                "background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #2bdc6b,stop:1 #07c160);"
                "color:#ffffff;font-family:\"Microsoft YaHei\";font-size:11px;font-weight:800;"
                "padding:0 8px;}"
                "QPushButton#rcvFloatMini:hover{background:#05a851;}")
            btn._is_cancel = True
            btn._doc_pos = max(int(_st), int(_en) - 2)
            btn._doc_len = 0
            btn._label = "取消发送"
            btn._base_x = 0
            btn._base_y = 0
            btn.clicked.connect(lambda _=False, _p=self: _mh_do_cancel(_p))
            btn.show()
            btns.append(btn)
        except Exception as _e3:
            _log("取消按钮创建失败 %r" % (_e3,))
            continue
    try:
        self._layout_copy_btns()
        _tm = getattr(self, "_btn_timer", None)
        if _tm is not None and not _tm.isActive():
            _tm.start(40)
        _cs = [b for b in (getattr(self, "_copy_btns", None) or []) if getattr(b, "_is_cancel", False)]
        _log("取消按钮：建了 %d 个 %s" % (len(_cs), [(b._base_x, b._base_y, b.width(), b.height(), b.isVisible()) for b in _cs][:6]))
    except Exception:
        pass


_MH_CXL_KEY = "&nbsp;复制&nbsp;</span></a></div>"
_MH_CXL_KEY2 = "</table></td></tr></table>"
_MH_CXL_LINK = ('<a href="cancel:%d" style="text-decoration:none">'
                '<span style="background-color:#07c160;color:#ffffff;font-size:11px;'
                'font-weight:800">&nbsp;取消发送&nbsp;</span></a>')


def _mh_cxl_inject(html):
    """已按用户要求撤掉卡片上的取消链接（改成标题栏一个总按钮）"""
    return html


def _mh_do_cancel2(panel, sec=90):
    _mh_cancel_hit(sec)
    try:
        panel.lab_stat.setText("已取消发送：这一轮马上停手，微信窗口还给你")
    except Exception:
        pass


_MH_CXL_TRIES = {"n": 0}


def _mh_cancel_btn_install():
    """出货助手标题栏「取消发送」：每个面板只插一次，插完打标永不再碰。
    （曾因每秒重插导致控件堆积把主线程拖死，必须一次收工）"""
    import sys as _sA
    _gp = _sA.modules.get("gold_panel")
    if _gp is None:
        return
    _RP = getattr(_gp, "RecvPanel", None)
    if _RP is None:
        return
    if int(getattr(_gp, "_mh_cxl_tries", 0) or 0) >= 4:
        return
    try:
        from PySide6.QtWidgets import QApplication as _QAi, QPushButton as _QPB, QLayout as _QLy
        from PySide6.QtCore import Qt as _QtC
    except Exception:
        return

    def _findhl(node, live, depth=0):
        if depth > 6:
            return None
        try:
            _ch = list(node.children())
        except Exception:
            return None
        for _c in _ch:
            try:
                if isinstance(_c, _QLy) and _c.indexOf(live) >= 0:
                    return _c
            except Exception:
                pass
        for _c in _ch:
            try:
                _r = _findhl(_c, live, depth + 1)
                if _r is not None:
                    return _r
            except Exception:
                continue
        return None

    _nA = 0
    for _w in _QAi.allWidgets():
        try:
            if not isinstance(_w, _RP):
                continue
            if getattr(_w, "_mh_cxl_btn", None) is not None:
                _old = getattr(_w, "_mh_cxl_btn", None)
                _ok = False
                try:
                    _ok = bool(_old.isVisible()) and _old.parent() is _w
                except Exception:
                    _ok = False
                if _ok:
                    continue
                try:
                    _log("cancel bar 旧按钮不可用(vis=%s) 删掉重建" % (
                        bool(_old.isVisible()) if _old is not None else None,))
                except Exception:
                    pass
                try:
                    _old.hide()
                    _old.deleteLater()
                except Exception:
                    pass
                try:
                    _w._mh_cxl_btn = None
                except Exception:
                    pass
            _live = getattr(_w, "lb_live", None)
            if _live is None:
                continue
            _lay = _findhl(_w, _live)
            if _lay is None:
                continue
            _i0 = int(_lay.indexOf(_live))
            if _i0 < 0:
                continue
            _b = _QPB("取消发送", _w)
            _b.setCursor(_QtC.PointingHandCursor)
            _b.setFixedHeight(26)
            _b.setStyleSheet(
                "QPushButton{background:#07c160;color:#ffffff;border:0;border-radius:8px;"
                "font-family:\"Microsoft YaHei\";font-size:12.5px;font-weight:800;padding:0 12px;}"
                "QPushButton:hover{background:#05a851;}"
                "QPushButton:pressed{background:#049447;}")
            _b.setToolTip("这一条不发了：立刻让发送停手，把微信窗口还给你（点了之后 90 秒内不再自动抢窗口）")
            _b.clicked.connect(lambda _=False, _p=_w: _mh_do_cancel2(_p))
            _lay.insertWidget(_i0 + 1, _b)
            _w._mh_cxl_btn = _b
            _nA += 1
        except Exception as _e1:
            try:
                _log("cancel bar err %r" % (_e1,))
            except Exception:
                pass
            continue
    if _nA:
        _log("cancel bar 插上 %d 个" % _nA)
    else:
        _log("cancel bar 本轮没插上")
    # 计数放在 gold_panel 模块上（它不重载），跨热载入版本累积，最多 4 轮就彻底收手
    try:
        _gp._mh_cxl_tries = int(getattr(_gp, "_mh_cxl_tries", 0) or 0) + 1
        _log("cancel bar 轮次 %d/4" % _gp._mh_cxl_tries)
    except Exception:
        pass


def _mh_cancel_btn_install_old():
    return


def _mh_cancel_panic():
    """紧急止血：把各版本 pc_flow 模块里的「取消发送」按钮补丁全换成空壳，
    恢复被包装的 _btn_anim_start，删掉残留按钮（e46 那版每 40ms 重建按钮会把主线程拖死）"""
    import sys as _sP

    def _noopP(*a, **k):
        return None

    _nP = 0
    _curP = str(globals().get("FLOW_VER", ""))
    _selfP = _sP.modules.get(__name__)
    for _mP in list(_sP.modules.values()):
        if _mP is _selfP:
            continue
        _dP = getattr(_mP, "__dict__", None)
        try:
            if not isinstance(_dP, dict):
                continue
            _vP = str(_dP.get("FLOW_VER") or "")
            if not _vP or _vP >= _curP:      # 只压制比当前版本旧的模块，本版本不压制
                continue
            if "_mh_add_cancel_btns" in _dP or "_mh_cancel_btn_install" in _dP:
                _mP._mh_add_cancel_btns = _noopP
                _mP._mh_cancel_btn_install = _noopP
                if "_mh_cancel_btn_install_old" in _dP:
                    _mP._mh_cancel_btn_install_old = _noopP
                _nP += 1
        except Exception:
            pass
    _log("cancel panic: 已停用 %d 个模块的按钮补丁" % _nP)
    # 旧模块还在往卡片里插「取消发送」链接：把它的注入函数也打成空壳，并还原 _blocks_html
    _gpP = _sP.modules.get("gold_panel")
    _RPP = getattr(_gpP, "RecvPanel", None)
    try:
        if _RPP is not None and hasattr(_RPP, "_mh_blocks_html_orig"):
            _RPP._blocks_html = _RPP._mh_blocks_html_orig
            _log("cancel panic: _blocks_html 已还原（卡片链接撤掉）")
    except Exception as _eP0:
        _log("cancel panic restore blocks_html err %r" % (_eP0,))
    _nQ = 0
    for _mQ in list(_sP.modules.values()):
        try:
            _dQ = getattr(_mQ, "__dict__", None)
            if not isinstance(_dQ, dict) or _mQ is _sP.modules.get(__name__):
                continue
            if "_mh_cxl_inject" in _dQ:
                _mQ._mh_cxl_inject = _noopP
                _nQ += 1
        except Exception:
            pass
    if _nQ:
        _log("cancel panic: 旧注入函数静音 %d 个" % _nQ)
    if _RPP is not None and hasattr(_RPP, "_mh_rebuild_orig"):
        try:
            _RPP._btn_anim_start = _RPP._mh_rebuild_orig
            _log("cancel panic: _btn_anim_start 已还原")
        except Exception as _eP1:
            _log("cancel panic restore err %r" % (_eP1,))
    try:
        from PySide6.QtWidgets import QApplication as _QAP
        _rmP = 0
        for _wP in _QAP.allWidgets():
            try:
                if getattr(_wP, "_is_cancel", False):
                    _wP.hide()
                    _wP.deleteLater()
                    _rmP += 1
            except Exception:
                continue
        _log("cancel panic: 删残留按钮 %d 个" % _rmP)
    except Exception:
        pass


try:
    _mh_cancel_panic()
    # 借主线程已有的 timer（1s 一跳）来装按钮；装按钮的内部有「最多 4 轮、每面板只插一次」的硬限制
    _mh_cancel_btn_install()
    _T4 = globals().get("_T")
    _tm4 = _T4.get("timer") if isinstance(_T4, dict) else None
    if _tm4 is not None:
        try:
            _tm4.timeout.disconnect(_mh_cancel_btn_install)
        except Exception:
            pass
        try:
            _tm4.timeout.connect(_mh_cancel_btn_install)
        except Exception:
            pass
except Exception as _e_l3:
    _log("cancel panic err %r" % (_e_l3,))


def _mh_abn_silent(text, kind=""):
    """空壳弹窗：热载入遗留的旧 tick 还在跑时，用它顶掉旧的弹窗函数，避免狂弹无按钮的卡"""
    try:
        _log("legacy abn suppressed: %s" % str(text or "").replace("\n", " ")[:70])
    except Exception:
        pass
    return None


def _mh_suppress_legacy_popups():
    """旧模块 globals 里的 _mh_abn_popup 指向旧弹窗函数，旧 tick 会一直弹（一弹就是几十张、还没按钮）。
    这里把所有旧模块里的它换成空壳，只记日志不弹。"""
    try:
        import gc as _gc
        _n9 = 0
        for _o9 in _gc.get_objects():
            try:
                if not isinstance(_o9, dict):
                    continue
                if "_mh_abn_popup" not in _o9:
                    continue
                if _o9.get("_mh_abn_popup") is _mh_abn_silent:
                    continue
                if _o9.get("_mh_abn_popup") is _mh_abn_popup:
                    continue
                _o9["_mh_abn_popup"] = _mh_abn_silent
                _n9 += 1
            except Exception:
                pass
        if _n9:
            _log("legacy popup suppressed in %d module globals" % _n9)
        return _n9
    except Exception as _e9:
        _log("suppress legacy err %r" % (_e9,))
        return 0


def _mh_cleanup_legacy_cards():
    """关掉热载入之前留下的旧异常卡（那种没有「知道了」按钮、点也点不掉的）"""
    try:
        from PySide6.QtWidgets import QApplication as _QA8, QLabel as _QL8, QPushButton as _QB8
        _app8 = _QA8.instance()
        if _app8 is None:
            return 0
        _n8 = 0
        for _w8 in _app8.allWidgets():
            try:
                if not _w8.isWindow():
                    continue
                _hit8 = False
                for _l8 in _w8.findChildren(_QL8):
                    if "出货助手异常" in (_l8.text() or ""):
                        _hit8 = True
                        break
                if not _hit8:
                    continue
                if _w8.findChildren(_QB8):
                    continue
                _w8.hide()
                _w8.close()
                _w8.deleteLater()
                _n8 += 1
            except Exception:
                pass
        if _n8:
            _log("legacy abn card closed x%d" % _n8)
        return _n8
    except Exception as _e8:
        _log("legacy card cleanup err %r" % (_e8,))
        return 0


_MH_GUARD = {"timer": None, "n": 0}


def _mh_guard_tick():
    """每 3 秒扫一遍：关掉没按钮的旧卡；每分钟再把旧模块的弹窗函数静音一次"""
    try:
        _MH_GUARD["n"] = int(_MH_GUARD.get("n") or 0) + 1
        _mh_cleanup_legacy_cards()
        if _MH_GUARD["n"] % 20 == 1:
            _mh_suppress_legacy_popups()
    except Exception as _g9:
        _log("guard tick err %r" % (_g9,))


try:
    raise RuntimeError('disabled')
    from PySide6.QtCore import QTimer as _QTg
    from PySide6.QtWidgets import QApplication as _QAg
    for _ms9 in (200, 1200, 4000, 10000, 25000):
        _QTg.singleShot(_ms9, _mh_suppress_legacy_popups)
        _QTg.singleShot(_ms9, _mh_cleanup_legacy_cards)
    if _QAg.instance() is not None:
        _tg9 = _QTg()
        _tg9.timeout.connect(_mh_guard_tick)
        _tg9.start(3000)
        _MH_GUARD["timer"] = _tg9
        _log("guard timer started")
    else:
        _log("guard timer skipped: no QApplication")
except Exception as _eg:
    _log("guard timer err %r" % (_eg,))


# ==================== e61：登录后等「标题页」再操作 ====================
def _flow_is_connecting_page(img, check_text=True):
    """「正在连接……」转圈弹框：中央深色半透明框 + 橙黄色转圈 + 白字。
    先做像素快判（纯 Python，几毫秒），像了再 OCR 文字确认。"""
    try:
        from PySide6.QtGui import QImage
        q = img
        if q.format() != QImage.Format_RGB888:
            q = q.convertToFormat(QImage.Format_RGB888)
        W = q.width(); H = q.height(); bpl = q.bytesPerLine()
        buf = bytes(q.constBits())
        dark = 0; orange = 0; tot = 0
        for y in range(int(H * 0.36), int(H * 0.64), 4):
            row = y * bpl
            for x in range(int(W * 0.28), int(W * 0.72), 4):
                p = row + 3 * x
                r = buf[p]; g = buf[p + 1]; b = buf[p + 2]
                tot += 1
                if r < 95 and g < 75 and b < 65:
                    dark += 1
                elif r > 185 and 120 < g < 215 and b < 130:
                    orange += 1
        if tot <= 0:
            return False
        if not (dark / float(tot) > 0.30 and orange / float(tot) > 0.003):
            return False
    except Exception:
        return False
    if not check_text:
        # 同一段「正在连接」连续等待时不再每秒全屏 OCR，像素命中就直接算连接中
        return True
    try:
        txt = _flow_ocr_text(img, False)
    except Exception:
        txt = ""
    if not txt:
        return True
    for k in ("正在连接", "连接中", "正在登录", "正在进入", "加载中", "正在加载", "请稍候", "正在获取"):
        if k in txt:
            return True
    return False


def _wait_entered_game(w, stop_fn, timeout=200.0, status_fn=None):
    """e61：点完登录必须等到「标题页（区服名 + 登录游戏按钮）」出现才算进入。
    - 「正在连接……」转圈：继续等，每看到一次再顺延 2 分钟，绝不当失败
    - 验证码页：自动识别六位码 → 发码 → 点已发送
    - 设备风险 / 安全验证 / 人脸弹窗 / 温馨提示：按异常返回
    """
    t0 = _time.monotonic()
    deadline = t0 + max(45.0, float(timeout))
    hard_max = t0 + 900.0
    _time.sleep(2.4)
    polls = 0
    last_code = ""
    conn = 0

    def _st(msg):
        if status_fn is not None:
            try:
                status_fn(msg)
            except Exception:
                pass

    while True:
        now = _time.monotonic()
        if stop_fn():
            return False
        if now > hard_max:
            _log("lian enter: 兜底 15 分钟到，仍未出现标题页 -> 失败")
            return False
        if now > deadline:
            _log("lian enter: 超时未出现标题页 -> 失败")
            return False
        img = None
        try:
            img = _dev_shot_image(w)
        except Exception:
            img = None
        polls += 1
        if img is None:
            _time.sleep(0.8)
            continue
        # 1) 正在连接转圈：等，并顺延
        try:
            if _flow_is_connecting_page(img):
                conn += 1
                if conn in (1, 3) or conn % 30 == 0:
                    _log("lian enter: 正在连接…第%d次，继续等" % conn)
                    _st("游戏正在连接…继续等")
                deadline = max(deadline, _time.monotonic() + 120.0)
                _time.sleep(1.0)
                continue
        except Exception as _c1:
            _log("lian enter conn check err %r" % (_c1,))
        # 1.5) 已经直接进游戏（跳过标题页，停在角色场景/主界面）：同样算进入
        try:
            _stq = None
            try:
                _stq = _ocr_login_state_q(img)
            except Exception:
                _stq = None
            if _stq in ("in_game", "menu"):
                _log("lian enter: 已在游戏内（%s）-> 进入" % _stq)
                _st("已在游戏内，继续绑定…")
                _time.sleep(0.8)
                return True
        except Exception as _c15:
            _log("lian enter in_game check err %r" % (_c15,))
        # 2) 标题页：出现「登录游戏」按钮（其上方即区服名）就算进入
        _btn_hit = False
        try:
            if _ocr_find_login_game_btn_rgb(img) is not None:
                _btn_hit = True
        except Exception as _c2:
            _log("lian enter title check err %r" % (_c2,))
        # 2.1) 区服条显示具体区服名（如「三阳开泰」）＝登录成功；「未选择服务器」不算
        if not _btn_hit and polls % 2 == 0:
            try:
                _sn_txt = ""
                for _it in (_ocr_region_q(img, 0.26, 0.47, 0.62, 0.63) or []):
                    _sn_txt += str(_it.get("text") or "")
                _sn_txt = _sn_txt.replace(" ", "").replace("\u3000", "")
                if (len(_sn_txt) >= 2
                        and "未选择" not in _sn_txt
                        and "选择服务器" not in _sn_txt
                        and "登录游戏" not in _sn_txt
                        and "游戏下载" not in _sn_txt):
                    _log("lian enter: 区服条已显示区服名「%s」-> 进入" % _sn_txt)
                    _st("区服名已显示（%s），继续绑定…" % _sn_txt)
                    _time.sleep(1.0)
                    return True
            except Exception as _c22:
                _log("lian enter server name err %r" % (_c22,))
        # 2.2) RGB 没命中时，每 3 轮 OCR 兜底：读到「登录游戏」四字＝标题页已就绪
        if not _btn_hit and polls % 3 == 0:
            try:
                _otxt = "".join(str(_oi.get("text") or "") for _oi in (_clean_ocr_q(img) or []))
                _otxt = _otxt.replace(" ", "").replace("\u3000", "")
                if "登录游戏" in _otxt:
                    _log("lian enter: OCR 读到标题页「登录游戏」-> 进入")
                    _btn_hit = True
            except Exception as _c25:
                _log("lian enter ocr title err %r" % (_c25,))
        if _btn_hit:
            _log("lian enter: 标题页已出现（登录游戏/区服名）-> 进入")
            _st("标题页已出现，继续绑定…")
            _time.sleep(1.0)
            return True
        # 3) 验证码页：自动发码
        st = None
        try:
            st = _dev_shot_stats(w)
        except Exception:
            st = None
        if st is not None and st.get("center_white", 0.0) >= 0.35 and st.get("luma", 0.0) >= 45.0:
            info = None
            try:
                info = _ocr_verify_screen(w)
            except Exception:
                info = None
            if info and info.get("code"):
                if info["code"] != last_code:
                    last_code = info["code"]
                    _st("识别到验证码%s，自动发送…" % last_code)
                    ok = False
                    try:
                        ok = _verify_auto_worker(w, stop_fn, status_fn, True)
                    except Exception as _v1:
                        _log("lian enter verify err %r" % (_v1,))
                    if ok:
                        _time.sleep(1.2)
                        deadline = max(deadline, _time.monotonic() + 120.0)
                        continue
                elif polls % 4 == 0:
                    _log("lian enter: 验证码页还在 code=%s 补点已发送" % last_code)
                    try:
                        _verify_tap_sent_retry(w, status_fn, 2)
                    except Exception:
                        pass
        # 4) 风险/人脸/提示
        try:
            if _is_device_risk_page(img):
                _log("lian enter: 设备风险页 -> 停止")
                return "device_risk"
            if _is_safe_verify_page(img) or _is_account_risk_page(img):
                _log("lian enter: 安全验证/账号风险页 -> 异常")
                return "safe_verify"
            if _ocr_find_green_btn_rgb(img) is not None:
                _log("lian enter: 人脸弹窗 -> 异常")
                return False
            if _ocr_is_tips_q(img):
                _log("lian enter: 温馨提示弹窗 -> 异常")
                return False
        except Exception as _c4:
            _log("lian enter risk check err %r" % (_c4,))
        _time.sleep(0.8)


# ============ 投屏服务端口自适应（4399 / 5589 双口兼容）============
# 同一套 NX HTTP Server，有的手机在 4399 起服务，有的在 5589 起服务，
# 接口完全相同（/api/health /api/info /api/command /api/screenshot /api/upload ...）。
# 所有调用先探测再发，不再硬编码单一端口。
_API_PORT_KINDS = (4399, 5589)
_API_PORT_CACHE = {}
_API_PORT_TTL = 30.0


def _api_probe(host, port, timeout=1.2):
    """探测某台设备的某个 API 端口是否在听。"""
    import urllib.request
    try:
        url = "http://%s:%d/api/health" % (host, int(port))
        req = urllib.request.Request(url, headers={"User-Agent": "mhgold"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return int(getattr(r, "status", 200) or 200) == 200
    except Exception:
        return False


def _api_pick(host, prefer=None, force=False):
    """返回该设备当前在听的 API 端口；优先 prefer，再试 4399 / 5589。"""
    import time as _t
    host = str(host or "").strip()
    if not host:
        return 4399
    now = _t.time()
    if not force:
        hit = _API_PORT_CACHE.get(host)
        if hit and (now - hit[1]) < _API_PORT_TTL:
            return hit[0]
    order = []
    for p in ([prefer] if prefer else []) + list(_API_PORT_KINDS):
        try:
            p = int(p)
        except Exception:
            continue
        if p > 0 and p not in order:
            order.append(p)
    for p in order:
        if _api_probe(host, p):
            _API_PORT_CACHE[host] = (p, now)
            return p
    _API_PORT_CACHE[host] = (order[0] if order else 4399, now)
    return order[0] if order else 4399


def _api_url(host, path, prefer=None):
    """拼出可用端口的完整 API 地址。"""
    return "http://%s:%d%s" % (host, _api_pick(host, prefer), path)


def _api_post(host, path, body, prefer=None, timeout=6):
    """POST 到可用端口，失败自动在 4399 / 5589 之间回退。"""
    import time as _t
    import urllib.request as _u
    host = str(host or "").strip()
    data = body if isinstance(body, (bytes, bytearray)) else str(body).encode("utf-8")
    errs = []
    tried = []
    first = _api_pick(host, prefer)
    for p in [first] + [int(x) for x in _API_PORT_KINDS]:
        if p in tried:
            continue
        tried.append(p)
        try:
            req = _u.Request("http://%s:%d%s" % (host, p, path), data=data,
                             headers={"Content-Type": "application/json"})
            with _u.urlopen(req, timeout=timeout) as r:
                txt = r.read().decode("utf-8", "ignore")
            _API_PORT_CACHE[host] = (p, _t.time())
            return txt
        except Exception as e:
            errs.append("%d:%r" % (p, e))
    raise RuntimeError("; ".join(errs) or "no api port")


# ============ 应用操作（放在「一键对时」左边）============
# 手机投屏服务只提供三个可用动作：runapp（启动）、stopapp（停止）、
# cleardata（清除数据，服务活跃时服务端会要本地二次确认）。
# 没有列已装应用的接口，因此应用清单来自 %APPDATA%\梦幻投屏\app_ops.json，
# 首次自动生成一份默认清单，用户可自行增删。卸载服务端不支持，按钮置灰。
_AO_APPS_DEFAULT = [
    ["com.mhgold.timesync", "投屏对时"],
    ["com.netease.my", "梦幻西游手游"],
    ["com.tencent.xin", "微信"],
    ["com.apple.Preferences", "设置"],
    ["com.apple.mobilesafari", "Safari"],
    ["com.apple.mobiletimer", "时钟"],
]

_AO_STATE = {"busy": False}


def _ao_log(msg):
    try:
        _log("app ops: %s" % (msg,))
    except Exception:
        pass


def _ao_dir():
    import os
    return os.path.join(os.environ.get("APPDATA", ""), "梦幻投屏")


def _ao_cfg_path():
    import os
    return os.path.join(_ao_dir(), "app_ops.json")


def _ao_dev_cfg_path():
    import os
    return os.path.join(_ao_dir(), "config_gold.json")


def _ao_apps():
    """[{"bundle":..., "name":...}]，配置不存在就落一份默认。"""
    import json
    import os
    path = _ao_cfg_path()
    data = None
    try:
        with open(path, "r", encoding="utf-8") as f:
            j = json.load(f)
        if isinstance(j, dict) and isinstance(j.get("apps"), list):
            data = j["apps"]
    except Exception:
        data = None
    if not data:
        data = [{"bundle": b, "name": n} for b, n in _AO_APPS_DEFAULT]
        try:
            os.makedirs(_ao_dir(), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"apps": data}, f, ensure_ascii=False, indent=2)
        except Exception as e:
            _ao_log("write apps cfg err %r" % (e,))
    out = []
    for it in data:
        if not isinstance(it, dict):
            continue
        b = str(it.get("bundle") or "").strip()
        n = str(it.get("name") or b).strip()
        if b:
            out.append({"bundle": b, "name": n})
    return out


def _ao_checked_devs():
    """主界面已勾选（或选中）的设备：[(num, host)]。"""
    import json
    hosts = set()
    nums = set()
    try:
        import sys as _s
        _u = _s.modules.get("ui_tweak")
        hosts |= set(getattr(_u, "_mh_checked_hosts_cache", set()) or set())
        nums |= set(getattr(_u, "_mh_checked_nums_cache", set()) or set())
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QApplication as _QA
        app = _QA.instance()
        if app is not None:
            for _w in app.topLevelWidgets():
                for _tl in getattr(_w, "tiles", []) or []:
                    try:
                        sel = bool(getattr(_tl, "selected", False))
                        ck = getattr(_tl, "check", None)
                        if ck is not None:
                            sel = sel or bool(ck.isChecked())
                        if sel:
                            d = getattr(_tl, "dev", {}) or {}
                            if d.get("host"):
                                hosts.add(str(d.get("host")))
                            if d.get("num") is not None:
                                nums.add(str(d.get("num")))
                    except Exception:
                        pass
    except Exception:
        pass
    out = []
    try:
        with open(_ao_dev_cfg_path(), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        for d in cfg.get("devices") or []:
            h = str(d.get("host") or "").strip()
            n = str(d.get("num") or "").strip()
            if not h:
                continue
            if h in hosts or (n and n in nums):
                out.append((n, h))
    except Exception as e:
        _ao_log("read dev cfg err %r" % (e,))
    out.sort(key=lambda x: (len(x[0]), x[0]))
    return out


def _ao_send(host, cmd, bundle):
    """发一个应用动作，返回 (是否被接受, 结果说明)。"""
    import json
    body = json.dumps({"cmd": cmd, "bundleid": bundle})
    try:
        txt = _api_post(host, "/api/command", body, timeout=10)
    except Exception as e:
        return False, "连不上(%s)" % (str(e)[:60],)
    try:
        j = json.loads(txt)
        st = str(j.get("status") or "")
        rp = j.get("response")
        if isinstance(rp, dict):
            rp = rp.get("raw_response") or rp
        rp = str(rp or "")
        if st == "error":
            return False, rp[:110] or "服务端报错"
        if rp.startswith("failed"):
            low = rp.strip().lower()
            if low in ("failed", "failed."):
                if cmd == "stopapp":
                    return False, "failed（手机端该应用没在运行，或停不掉）"
                if cmd == "runapp":
                    return False, "failed（手机端没能启动，可能未安装）"
                return False, "failed（手机端执行失败）"
            return False, rp[:110]
        return True, rp[:110] or "success"
    except Exception:
        return ("success" in txt), txt[:110]


def _ao_run_batch(logbox, devs, cmd, bundle, title):
    """把一台台设备丢给 8 个线程发，结果回填到 logbox。"""
    import threading
    import time as _t
    lock = threading.Lock()
    todo = list(devs)
    res = []
    total = len(devs)

    def _worker():
        while True:
            with lock:
                if not todo:
                    return
                num, host = todo.pop(0)
            ok, msg = _ao_send(host, cmd, bundle)
            with lock:
                res.append((num, host, ok, msg))

    ths = []
    for _i in range(max(1, min(8, total))):
        th = threading.Thread(target=_worker, daemon=True)
        th.start()
        ths.append(th)

    from PySide6.QtCore import QTimer as _QT
    shown = {"i": 0}
    box = logbox

    def _flush():
        with lock:
            new = res[shown["i"]:]
            shown["i"] = len(res)
        for num, host, ok, msg in new:
            try:
                box.append("%s  %3s 号  %s  %-12s  %s" % (
                    _t.strftime("%H:%M:%S"), num or "-", host, "成功" if ok else "失败", msg))
            except Exception:
                pass
        if shown["i"] >= total:
            tmr.stop()
            try:
                box.append("—— %s 完成：共 %d 台 ——" % (title, total))
            except Exception:
                pass
            _AO_STATE["busy"] = False

    tmr = _QT(box)
    tmr.timeout.connect(_flush)
    tmr.start(200)
    box._mh_ao_timer = tmr
    return tmr


def _ao_open(w):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                                   QScrollArea, QWidget, QTextEdit, QMessageBox, QFrame)
    devs = _ao_checked_devs()
    if not devs:
        QMessageBox.warning(w, "应用操作", "主界面没有勾选任何窗口。")
        return
    apps = _ao_apps()

    dlg = QDialog(w)
    dlg.setWindowTitle("应用操作")
    dlg.resize(620, 640)
    dlg.setStyleSheet(
        "QDialog{background:#f7f8fb;}"
        "QLabel#aoTip{color:#5b6478;font-family:'Microsoft YaHei UI';font-size:12px;}"
        "QWidget#aoRow{background:#ffffff;border:1px solid #e6e9f1;border-radius:10px;}"
        "QPushButton#aoName{border:none;background:transparent;text-align:left;"
        "color:#1f2434;font-family:'Microsoft YaHei UI';font-size:13px;font-weight:700;}"
        "QPushButton#aoName:hover{color:#2f6bff;}"
        "QPushButton#aoAct{border:1px solid #d7dcea;border-radius:8px;background:#ffffff;"
        "color:#3d465c;font-family:'Microsoft YaHei UI';font-size:12px;padding:2px 8px;}"
        "QPushButton#aoAct:hover{background:#eef2ff;border-color:#2f6bff;color:#2f6bff;}"
        "QPushButton#aoAct:disabled{color:#c3c8d6;border-color:#eceff5;background:#fafbfd;}"
        "QTextEdit#aoLog{border:1px solid #e6e9f1;border-radius:10px;background:#ffffff;"
        "font-family:Consolas,'Microsoft YaHei UI';font-size:12px;color:#2a3042;}"
    )
    root = QVBoxLayout(dlg)
    root.setContentsMargins(14, 12, 14, 12)
    root.setSpacing(9)

    tip = QLabel("已勾选 %d 台设备 ｜ 应用清单 %s ｜ 点应用名 = 一键启动" % (len(devs), _ao_cfg_path()))
    tip.setObjectName("aoTip")
    root.addWidget(tip)

    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setStyleSheet("QScrollArea{background:transparent;}")
    inner = QWidget()
    inner.setStyleSheet("background:transparent;")
    il = QVBoxLayout(inner)
    il.setContentsMargins(0, 0, 0, 0)
    il.setSpacing(7)

    log = QTextEdit()
    log.setObjectName("aoLog")
    log.setReadOnly(True)
    log.setFixedHeight(190)

    for app in apps:
        bundle = app["bundle"]
        name = app["name"]
        row = QWidget()
        row.setObjectName("aoRow")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(12, 8, 10, 8)
        rl.setSpacing(8)

        bname = QPushButton("%s\n%s" % (name, bundle))
        bname.setObjectName("aoName")
        bname.setCursor(Qt.PointingHandCursor)
        bname.setToolTip("点击：对已勾选的 %d 台一键启动" % len(devs))

        def _mk(bundle_=bundle, label_=name):
            btn = QPushButton(label_)
            btn.setObjectName("aoAct")
            btn.setCursor(Qt.PointingHandCursor)
            return btn

        b_start = _mk(label_="启动")
        b_stop = _mk(label_="停止")
        b_clear = _mk(label_="清除数据")
        b_del = _mk(label_="卸载")
        b_del.setEnabled(False)
        b_del.setToolTip("手机侧服务没有卸载命令，只能启动/停止/清除数据")
        b_clear.setToolTip("服务活跃时手机会要求本地确认，会返回 failed: service active")

        def _fire(cmd_, label_, bundle_=bundle, nm_=name):
            def _inner(_checked=False):
                if _AO_STATE.get("busy"):
                    log.append("上一批还没跑完，稍等")
                    return
                _AO_STATE["busy"] = True
                log.append("=== %s · %s（%d 台）===" % (nm_, label_, len(devs)))
                _ao_run_batch(log, devs, cmd_, bundle_, "%s %s" % (nm_, label_))
            return _inner

        bname.clicked.connect(_fire("runapp", "启动"))
        b_start.clicked.connect(_fire("runapp", "启动"))
        b_stop.clicked.connect(_fire("stopapp", "停止"))
        b_clear.clicked.connect(_fire("cleardata", "清除数据"))

        rl.addWidget(bname, 1)
        for b in (b_start, b_stop, b_clear, b_del):
            b.setFixedHeight(26)
            rl.addWidget(b, 0)
        il.addWidget(row)

    il.addStretch(1)
    area.setWidget(inner)
    root.addWidget(area, 1)

    foot = QLabel("卸载不支持（服务端无此命令）｜ 清除数据在服务活跃时需手机端确认 ｜ 清单可改 %s" % _ao_cfg_path())
    foot.setObjectName("aoTip")
    root.addWidget(foot)
    root.addWidget(log)

    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    _ao_log("dialog opened devs=%d apps=%d" % (len(devs), len(apps)))
    return dlg


def _appops_btn_patch(w):
    """在「一键对时」左边插一个「应用操作」按钮。"""
    if getattr(w, "_mh_ao_patched", False):
        return
    anchor = None
    parent = None
    btn_ts = getattr(w, "_mh_ts_btn", None)
    if btn_ts is not None:
        anchor = btn_ts.parentWidget()
    if anchor is None:
        anchor = getattr(w, "btn_ipbind", None)
    if anchor is None:
        return
    parent = anchor.parentWidget()
    if parent is None:
        return
    lay = parent.layout()
    if lay is None:
        return
    idx = lay.indexOf(anchor)
    if idx < 0:
        return
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QToolButton, QWidget, QGraphicsDropShadowEffect
    from PySide6.QtGui import QColor

    holder = QWidget(parent)
    holder.setObjectName("aoHolder")
    holder.setFixedSize(92, 40)
    holder.setStyleSheet("QWidget#aoHolder{background:transparent;}")
    btn = QToolButton(holder)
    btn.setObjectName("aoBtn")
    btn.setText("应用操作")
    btn.setToolTip("勾选窗口后批量启动/停止/清除手机应用")
    btn.setCursor(Qt.PointingHandCursor)
    btn.setFixedSize(84, 32)
    btn.setStyleSheet(
        "QToolButton#aoBtn{border:none;border-radius:10px;background:#2f6bff;"
        "color:#ffffff;font-family:'Microsoft YaHei UI';font-size:12px;font-weight:700;}"
        "QToolButton#aoBtn:hover{background:#4a80ff;}"
        "QToolButton#aoBtn:pressed{background:#2559e0;}"
    )
    try:
        sh = QGraphicsDropShadowEffect(btn)
        sh.setBlurRadius(14)
        sh.setColor(QColor(47, 107, 255, 180))
        sh.setOffset(0, 0)
        btn.setGraphicsEffect(sh)
    except Exception:
        pass
    btn.clicked.connect(lambda _=False, ww=w: _ao_open(ww))
    lay.insertWidget(idx, holder, 0, Qt.AlignVCenter)
    btn.move(4, 5)
    btn.show()
    holder.show()
    w._mh_ao_btn = btn
    w._mh_ao_patched = True
    _ao_log("btn created idx=%d ver=%s" % (idx, FLOW_VER))


# ============ 金币列表删除后回魂修复（删除墓碑）============
# 现象：删完异常账号，行会再冒出来，过一会才消失。
# 原因：GoldPanel 每十几秒 _ls_work 从云控后台 rows_all 整表同步，
# 后台还没真删完时，下一轮同步把刚删的行又填回来。
# 做法：删除成功后把被删的 _id 记进墓碑，同步时过滤掉；
# 等后台真的不再返回这些 _id，墓碑自动清掉，不永久挡数据。
def _mh_gp_grave_install():
    import sys
    gp = sys.modules.get("gold_panel")
    if gp is None:
        return False
    cls = getattr(gp, "GoldPanel", None)
    if cls is None:
        return False
    if getattr(cls, "_mh_grave_patched", False):
        return True
    orig_del = getattr(cls, "del_selected", None)
    orig_apply = getattr(cls, "_ls_apply", None)
    if orig_del is None or orig_apply is None:
        return False

    import time as _tg

    def _grave(self):
        g = getattr(self, "_mh_del_grave", None)
        if not isinstance(g, dict):
            g = {}
            self._mh_del_grave = g
        return g

    def _rowcount(self):
        try:
            if int(getattr(self, "page", 0) or 0) == 0:
                return len(getattr(self, "rows", None) or [])
            return len(getattr(self, "bind_rows", None) or [])
        except Exception:
            return 0

    def _del(self):
        picked = []
        try:
            picked = [str(x) for x in (self._picked_ids() or []) if x]
        except Exception:
            picked = []
        n_before = _rowcount(self)
        out = orig_del(self)
        try:
            if _rowcount(self) < n_before and picked:
                g = _grave(self)
                now = _tg.time()
                for i in picked:
                    g[i] = now
                for k in [k for k, v in list(g.items()) if now - float(v or 0) > 1800]:
                    g.pop(k, None)
                _log("gold grave mark %d ids" % len(picked))
        except Exception:
            pass
        return out

    def _apply(self, rows, tot):
        try:
            g = getattr(self, "_mh_del_grave", None)
            if isinstance(g, dict) and g:
                rows = [r for r in (rows or []) if isinstance(r, dict)]
                live = set(str(r.get("_id")) for r in rows)
                for k in [k for k in list(g.keys()) if k not in live]:
                    g.pop(k, None)
                if g:
                    before = len(rows)
                    rows = [r for r in rows if str(r.get("_id")) not in g]
                    if len(rows) != before:
                        _log("gold grave filter %d -> %d" % (before, len(rows)))
        except Exception:
            pass
        return orig_apply(self, rows, tot)

    cls.del_selected = _del
    cls._ls_apply = _apply
    cls._mh_grave_patched = True
    _log("gold grave patch installed ver=%s" % FLOW_VER)
    return True


def _mh_gp_grave_timer():
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        if getattr(app, "_mh_gp_grave_timer", None) is not None:
            return
        t = QTimer(app)
        t.setObjectName("mhGpGraveTimer")

        def _tick():
            try:
                if _mh_gp_grave_install():
                    t.stop()
            except Exception as e:
                _log("gold grave tick err %r" % (e,))

        t.timeout.connect(_tick)
        t.start(1500)
        app._mh_gp_grave_timer = t
        _tick()
    except Exception as e:
        try:
            _log("gold grave timer err %r" % (e,))
        except Exception:
            pass


try:
    _mh_gp_grave_timer()
except Exception:
    pass


# ==================== 一键对时按钮（放在「ip 绑定」左边） ====================
# 本模块经 ui_tweak 的 flow 热载入 exec 进 ui_tweak 命名空间，覆盖同名函数即生效。
_TS_BUNDLE = "com.mhgold.timesync"
_TS_PORT = 8765
_TS_WAIT = 14
_TS_SRV = {"started": False}
_TS_STATE = {"busy": False, "msg": "", "done": True}


def _ts_log(msg):
    try:
        _log("ts btn: %s" % (msg,))
    except Exception:
        pass


def _ts_cfg_path():
    import os
    return os.path.join(os.environ.get("APPDATA", ""), "梦幻投屏", "config_gold.json")


def _ts_devices():
    """[(窗口号, 线路备注, host, api端口)]，按窗口号数字排序。"""
    import json
    out = []
    try:
        with open(_ts_cfg_path(), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        for d in (cfg.get("devices") or []):
            host = str(d.get("host") or "").strip()
            if not host:
                continue
            try:
                port = int(d.get("api") or 5589)
            except Exception:
                port = 5589
            out.append((str(d.get("num") or ""), str(d.get("note") or ""), host, port))
    except Exception as e:
        _ts_log("read cfg err %r" % (e,))

    def _k(it):
        try:
            return int(it[0])
        except Exception:
            return 9999
    out.sort(key=_k)
    return out


def _ts_cmd(host, port, cmd, timeout=6):
    import json
    data = json.dumps({"cmd": cmd, "bundleid": _TS_BUNDLE})
    return _api_post(host, "/api/command", data, prefer=port, timeout=timeout)


_TS_LUA_PORT = 8766
_TS_ANOM_SEC = 60


def _ts_lua_get(host, path, timeout=3):
    """访问手机投屏服务里的静默接口（8766）。"""
    import time as _t
    import urllib.request
    sep = "&" if "?" in path else "?"
    url = "http://%s:%d%s%st=%d" % (host, _TS_LUA_PORT, path, sep, int(_t.time()))
    req = urllib.request.Request(url, headers={"User-Agent": "mhgold-timesync"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore").strip()


def _ts_phone_epoch(host, port=5589, timeout=3.0):
    """读手机当前系统时间。

    走投屏服务 5589 的 /api/upload 探针：POST 1 个字节，返回体里的
    timestamp 就是手机侧 time(NULL)，80ms 左右一台，不依赖 8766/8767
    这些需要 App 或 RootService 在跑才存在的接口。
    """
    import json
    import urllib.request
    url = "http://%s:%s/api/upload" % (host, int(port or 5589))
    try:
        req = urllib.request.Request(
            url, data=b"\x00", method="POST",
            headers={"Content-Type": "application/octet-stream",
                     "User-Agent": "mhgold-timesync"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "ignore")
        j = json.loads(raw)
        if isinstance(j, dict):
            ts = j.get("timestamp")
            if ts:
                return float(ts)
    except Exception:
        pass
    return None


def _ts_sync_direct(host, timeout=3):
    """不打开 App，直接调用手机投屏服务的 /sync 静默对时。"""
    try:
        raw = _ts_lua_get(host, "/sync", timeout=timeout)
        return (raw.startswith("OK"), raw)
    except Exception as e:
        return (False, repr(e))


def _ts_sync_8767(host, timeout=3):
    """投屏对时 App 自己的 8767 /sync。"""
    import time as _t
    import urllib.request
    try:
        url = "http://%s:8767/sync?t=%d" % (host, int(_t.time()))
        req = urllib.request.Request(url, headers={"User-Agent": "mhgold-timesync"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
        return True
    except Exception:
        return False


def _ts_sync_any(host, port=5589, wake=None, timeout=3):
    """只走两条静默通道：8766（RootService）、8767（对时 App）。

    不发任何 runapp / stopapp / 按键 / 电源命令，不改变手机界面，
    因此对时和锁屏没有任何关系。两条都不通就如实报不通。
    """
    ok, _info = _ts_sync_direct(host, timeout=timeout)
    if ok:
        return True, "8766"
    if _ts_sync_8767(host, timeout=timeout):
        return True, "8767"
    return False, "8766/8767都不通"


def _ts_timeserver_ensure():
    """8765 授时服务不在跑就用本进程起一个（对时 App 从这里取时间）。"""
    import socket

    def _alive():
        s = socket.socket()
        s.settimeout(0.6)
        try:
            s.connect(("127.0.0.1", _TS_PORT))
            return True
        except Exception:
            return False
        finally:
            try:
                s.close()
            except Exception:
                pass

    if _alive():
        return True
    if _TS_SRV.get("started"):
        return _alive()
    _TS_SRV["started"] = True

    def _serve():
        import json
        import time as _t
        import http.server
        import socketserver
        from datetime import datetime

        class _H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                try:
                    path = self.path.split("?")[0]
                    now = _t.time()
                    if path in ("/time", "/api/time"):
                        body = ("%d\n" % int(now)).encode("utf-8")
                        ctype = "text/plain; charset=utf-8"
                    elif path in ("/time.json", "/api/time.json"):
                        body = json.dumps(
                            {"epoch": int(now), "ms": int(now * 1000),
                             "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
                            ensure_ascii=False).encode("utf-8")
                        ctype = "application/json; charset=utf-8"
                    else:
                        body = ("timeserver ok epoch=%d\n" % int(now)).encode("utf-8")
                        ctype = "text/plain; charset=utf-8"
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    self.wfile.write(body)
                except Exception:
                    pass

        class _S(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        try:
            srv = _S(("0.0.0.0", _TS_PORT), _H)
            _ts_log("timeserver started on %d" % _TS_PORT)
            srv.serve_forever()
        except Exception as e:
            _ts_log("timeserver err %r" % (e,))

    import threading
    threading.Thread(target=_serve, daemon=True, name="ts_server").start()
    return True


def _ts_btn_patch(w):
    """在「ip 绑定」左边插一个「一键对时」（同款红底 + 上下浮动）。"""
    if getattr(w, "_mh_ts_patched", False):
        # 热载入换掉 _ts_open 后，按钮上那个 lambda 的 __globals__ 还是当年那次
        # exec 的命名空间副本，点开跑的还是旧逻辑。这里每轮扫描检查一次，
        # 发现不是当前实现就重绑，保证点开的永远是最新代码。
        btn = getattr(w, "_mh_ts_btn", None)
        if btn is None:
            holder = getattr(w, "btn_timesync", None)
            if holder is not None:
                try:
                    from PySide6.QtWidgets import QToolButton
                    btn = holder.findChild(QToolButton, "tsBtn") or holder.findChild(QToolButton)
                except Exception:
                    btn = None
        if btn is not None and getattr(w, "_mh_ts_fn", None) is not _ts_open:
            try:
                btn.clicked.disconnect()
            except Exception:
                pass
            try:
                btn.clicked.connect(lambda _=False, ww=w: _ts_open(ww))
                w._mh_ts_fn = _ts_open
                _ts_log("btn rebound ver=%s" % FLOW_VER)
            except Exception as e:
                _ts_log("btn rebind err %r" % (e,))
        return
    holder_ip = getattr(w, "btn_ipbind", None)
    if holder_ip is None:
        return
    parent = holder_ip.parentWidget()
    if parent is None:
        return
    lay = parent.layout()
    if lay is None:
        return
    idx = lay.indexOf(holder_ip)
    if idx < 0:
        return
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QToolButton, QWidget, QGraphicsDropShadowEffect
    from PySide6.QtGui import QColor

    holder = QWidget(parent)
    holder.setObjectName("tsHolder")
    holder.setFixedSize(92, 40)
    holder.setStyleSheet("QWidget#tsHolder{background:transparent;}")
    btn = QToolButton(holder)
    btn.setObjectName("tsBtn")
    btn.setText("一键对时")
    btn.setToolTip("勾选窗口批量对时：打开对时 App 取时后自动关闭")
    btn.setCursor(Qt.PointingHandCursor)
    btn.setFixedSize(84, 32)
    btn.setStyleSheet(
        "QToolButton#tsBtn{border:none;border-radius:10px;background:#ff3b30;"
        "color:#ffffff;font-family:'Microsoft YaHei UI';font-size:12px;font-weight:700;}"
        "QToolButton#tsBtn:hover{background:#ff5b52;}"
        "QToolButton#tsBtn:pressed{background:#e0342a;}"
    )
    try:
        sh = QGraphicsDropShadowEffect(btn)
        sh.setBlurRadius(14)
        sh.setColor(QColor(229, 28, 35, 190))
        sh.setOffset(0, 0)
        btn.setGraphicsEffect(sh)
    except Exception:
        pass
    btn.clicked.connect(lambda _=False, ww=w: _ts_open(ww))
    w._mh_ts_btn = btn
    w._mh_ts_fn = _ts_open
    lay.insertWidget(idx, holder, 0, Qt.AlignVCenter)
    btn.move(4, 5)
    btn.show()
    holder.show()
    phase = [0.0]

    def _tick():
        try:
            if not holder.isVisible() or not btn.isVisible():
                return
            import math
            phase[0] += 0.16
            dy = int(round((math.sin(phase[0]) * 0.5 + 0.5) * 5))
            btn.move(4, 5 - dy)
        except Exception:
            pass

    tmr = QTimer(w)
    tmr.timeout.connect(_tick)
    tmr.start(40)
    holder._mh_bob_timer = tmr
    w.btn_timesync = holder
    w._mh_ts_patched = True
    _ts_log("patched")


def _ts_global_checked_nums():
    """读投屏主界面（设备行 DeviceRow）里已经勾上的窗口号集合。"""
    import re as _re
    try:
        from PySide6.QtWidgets import QApplication, QCheckBox
        app = QApplication.instance()
        if app is None:
            return set()
        nums = set()
        for w in app.allWidgets():
            if not isinstance(w, QCheckBox):
                continue
            try:
                if not w.isChecked():
                    continue
                t = w.text() or ""
            except Exception:
                continue
            m = _re.match(r"^\s*(\d{1,3})\s*号", t)
            if not m:
                continue
            # 对时窗口自己的行也长这样，用它自带属性排除掉
            try:
                if w.property("mh_host") is not None:
                    continue
            except Exception:
                pass
            nums.add(int(m.group(1)))
        return nums
    except Exception:
        return set()


def _ts_open(w):
    """勾选窗口 → 批量对时；显示手机系统时间，支持筛选时间异常窗口。"""
    import time as _time
    import threading
    import concurrent.futures
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QCheckBox,
                                   QPushButton, QLabel, QScrollArea, QWidget, QMessageBox)
    devs = _ts_devices()
    try:
        _ts_log("ts open enter ver=%s devs=%d" % (FLOW_VER, len(devs)))
    except Exception:
        pass
    if not devs:
        try:
            QMessageBox.warning(w, "一键对时", "读不到设备列表（config_gold.json）")
        except Exception:
            pass
        return
    from PySide6.QtCore import Qt as _QtT, QEvent as _QEvT, QObject as _QObT
    from PySide6.QtWidgets import QFrame as _QFrT
    dlg = QDialog(w)
    dlg.setWindowTitle("一键对时")
    try:
        dlg.setWindowFlags(_QtT.FramelessWindowHint | _QtT.Dialog)
        dlg.setAttribute(_QtT.WA_TranslucentBackground, True)
    except Exception:
        pass
    dlg.resize(660, 700)
    dlg.setStyleSheet(
        "QDialog{background:transparent;}"
        "QCheckBox{font-family:'Microsoft YaHei UI';font-size:13px;color:#222;padding:3px 0;}"
        "QLabel{font-family:'Microsoft YaHei UI';font-size:12px;color:#444;}"
        "QPushButton{font-family:'Microsoft YaHei UI';font-size:12px;padding:5px 12px;"
        "border:1px solid #d8d8d8;border-radius:8px;background:#fff;}"
        "QPushButton:hover{background:#f3f3f3;}"
    )
    _wrapT = QVBoxLayout(dlg)
    _wrapT.setContentsMargins(8, 8, 8, 8)
    _cardT = _QFrT(dlg)
    _cardT.setObjectName("tscard")
    try:
        _cardT.setAttribute(_QtT.WA_StyledBackground, True)
    except Exception:
        pass
    _cardT.setStyleSheet(
        "QFrame#tscard{background:#ffffff;border:1px solid #e3e7ee;border-radius:16px;}")
    _wrapT.addWidget(_cardT)
    outer = QVBoxLayout(_cardT)
    outer.setContentsMargins(14, 12, 14, 12)
    # 无边框卡片：按住卡片空白/标题可拖动
    _dragT = {"p": None}

    class _DragT(_QObT):
        def eventFilter(self, obj, ev):
            try:
                t = ev.type()
                if t == _QEvT.MouseButtonPress and ev.button() == _QtT.LeftButton:
                    _dragT["p"] = ev.globalPosition().toPoint() - dlg.frameGeometry().topLeft()
                elif t == _QEvT.MouseMove and _dragT["p"] is not None and (ev.buttons() & _QtT.LeftButton):
                    dlg.move(ev.globalPosition().toPoint() - _dragT["p"])
                elif t == _QEvT.MouseButtonRelease:
                    _dragT["p"] = None
            except Exception:
                pass
            return False

    _drgT = _DragT(dlg)
    for _wt in (_cardT,):
        try:
            _wt.installEventFilter(_drgT)
        except Exception:
            pass
    dlg._mh_drag = _drgT
    outer.addWidget(QLabel("勾选要校时的窗口；每行显示手机当前系统时间，点「开始对时」直接走投屏服务静默对时："))
    bar = QHBoxLayout()
    b_all = QPushButton("全选")
    b_none = QPushButton("全不选")
    b_anom = QPushButton("时间异常")
    b_anom.setToolTip("只勾选手机系统时间与电脑标准时间相差超过 %d 秒的窗口" % _TS_ANOM_SEC)
    bar.addWidget(b_all)
    bar.addWidget(b_none)
    bar.addWidget(b_anom)
    bar.addStretch(1)
    outer.addLayout(bar)
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setStyleSheet("QScrollArea{border:1px solid #eee;border-radius:8px;background:#fafafa;}")
    inner = QWidget()
    iv = QVBoxLayout(inner)
    iv.setContentsMargins(8, 6, 8, 6)
    boxes = []
    times = {}
    fails = {}
    syncs = {}
    hist = {}
    hist_sync = {}
    pending = {}
    queued = {}
    reasons = {}
    loading = {"done": True, "running": False}
    pending_anom = [False]
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=16)
    _sel_hosts = set()
    _sel_nums = set()
    try:
        from PySide6.QtWidgets import QApplication as _QAsel
        _cands = [w]
        _appsel = _QAsel.instance()
        if _appsel is not None:
            _cands += list(_appsel.topLevelWidgets())
        for _cand in _cands:
            try:
                _raw_sel = getattr(_cand, "selected", None)
                _sel_keys = set(_raw_sel() if callable(_raw_sel) else (_raw_sel or []))
                if not _sel_keys:
                    continue
                if hasattr(_cand, "filtered") and hasattr(_cand, "key_of"):
                    for _d in _cand.filtered():
                        try:
                            if _cand.key_of(_d) in _sel_keys:
                                _sel_hosts.add(str(_d.get("host") or ""))
                                if _d.get("num") is not None:
                                    _sel_nums.add(str(_d.get("num")))
                        except Exception:
                            pass
            except Exception:
                pass
    except Exception:
        pass
    try:
        import sys as _systs
        _uts = _systs.modules.get("ui_tweak")
        _sel_hosts |= set(getattr(_uts, "_mh_checked_hosts_cache", set()) or set())
        _sel_nums |= set(getattr(_uts, "_mh_checked_nums_cache", set()) or set())
        from PySide6.QtWidgets import QApplication as _QAts
        _appts = _QAts.instance()
        if _appts is not None:
            for _w in _appts.topLevelWidgets():
                for _tl in getattr(_w, "tiles", []) or []:
                    try:
                        _sel = bool(getattr(_tl, "selected", False))
                        _ck = getattr(_tl, "check", None)
                        if _ck is not None:
                            _sel = _sel or bool(_ck.isChecked())
                        if _sel:
                            _td = getattr(_tl, "dev", {}) or {}
                            _sel_hosts.add(str(_td.get("host") or ""))
                            if _td.get("num") is not None:
                                _sel_nums.add(str(_td.get("num")))
                    except Exception:
                        pass
    except Exception:
        pass
    for num, note, host, port in devs:
        base = "%3s 号  {TIME}  %s  %s" % (num, note or "-", host)
        cb = QCheckBox(base.replace("{TIME}", "手机 --"))
        cb.setChecked(bool(str(host) in _sel_hosts or str(num) in _sel_nums))
        cb.setProperty("mh_host", host)
        cb.setProperty("mh_port", port)
        cb.setProperty("mh_num", num)
        cb._mh_base = base
        cb._mh_anom = False
        # 让勾选框可以被压缩，避免整行过长把右边的「对时」按钮挤出可视区
        try:
            from PySide6.QtWidgets import QSizePolicy as _QSPT
            cb.setSizePolicy(_QSPT.Ignored, _QSPT.Fixed)
            cb.setMinimumWidth(150)
        except Exception:
            pass
        try:
            row = QWidget(inner)
            row.setObjectName("tsrow")
            row.setStyleSheet("QWidget#tsrow{background:transparent;}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(6)
            rl.addWidget(cb, 1)
            bs = QPushButton("对时")
            bs.setObjectName("tssingle")
            bs.setCursor(_QtT.CursorShape.PointingHandCursor)
            bs.setFixedSize(52, 26)
            bs.setToolTip("只对这台手机对时")
            bs.setStyleSheet(
                "QPushButton#tssingle{font-family:'Microsoft YaHei UI';font-size:12px;"
                "border:1px solid #ffd0cd;border-radius:8px;background:#fff5f4;color:#e0342a;padding:0;}"
                "QPushButton#tssingle:hover{background:#ffe8e6;border-color:#ffb3ae;}"
                "QPushButton#tssingle:pressed{background:#ffdad6;}")
            bs.setProperty("mh_host", host)
            bs.setProperty("mh_num", num)
            bs.setProperty("mh_port", port)
            bs.clicked.connect(lambda _f=False, n=num, h=host, p=port: _sync_one(n, h, p))
            rl.addWidget(bs)
            iv.addWidget(row)
        except Exception:
            # 出任何意外都退回原来的单勾选框，保证窗口还能开
            try:
                iv.addWidget(cb)
            except Exception:
                pass
        boxes.append(cb)
    iv.addStretch(1)
    sc.setWidget(inner)
    outer.addWidget(sc, 1)
    st = QLabel("共 %d 台；勾选哪个窗口就自动读它的手机时间并对时" % len(devs))
    st.setWordWrap(True)
    outer.addWidget(st)
    bb = QHBoxLayout()
    b_run = QPushButton("开始对时")
    b_run.setStyleSheet(
        "QPushButton{background:#ff3b30;color:#fff;border:none;border-radius:10px;"
        "padding:7px 18px;font-weight:700;}QPushButton:hover{background:#ff5b52;}")
    b_close = QPushButton("关闭")
    bb.addStretch(1)
    bb.addWidget(b_run)
    bb.addWidget(b_close)
    outer.addLayout(bb)

    def _fmt_epoch(ep):
        try:
            return _time.strftime("%H:%M:%S", _time.localtime(ep))
        except Exception:
            return "--"

    def _update_boxes():
        now = _time.time()
        for cb in boxes:
            host = cb.property("mh_host")
            ep_live = times.get(host)
            ep = ep_live if ep_live is not None else hist.get(host)
            stale = (ep_live is None and ep is not None)
            tag = ""
            if host in pending:
                timestr = "手机 读取中…"
                anom = False
            elif host in queued:
                timestr = "手机 排队中…"
                anom = False
            elif ep is None:
                timestr = "手机 读取失败" if host in fails else "手机 --"
                anom = False
            else:
                # 没勾选/取消勾选时不清空，继续显示上次读到的时间，方便分批恢复
                timestr = "手机 " + _fmt_epoch(ep) + (" 上次" if stale else "")
                anom = abs(ep - now) > _TS_ANOM_SEC
                if (host in syncs) or (stale and host in hist_sync):
                    _okv = syncs.get(host) if (host in syncs) else hist_sync.get(host)
                    if _okv:
                        tag = "  ✓已对时"
                    elif not stale:
                        tag = "  ⚠对时失败·%s" % (reasons.get(host) or "")
            warn = "  ⚠时间异常" if anom else ""
            if ep is not None and ep < 1000000000 and host not in pending and host not in queued:
                warn = ""
                tag = "  ⚠手机时间停在1970，手机端开「自动设置时间」"
            txt = (cb._mh_base.replace("{TIME}", timestr) + warn + tag)
            if txt != getattr(cb, "_mh_txt", None):
                cb._mh_txt = txt
                cb.setText(txt)
            if anom != getattr(cb, "_mh_anom", False):
                cb._mh_anom = anom
                if anom:
                    cb.setStyleSheet(
                        "font-family:'Microsoft YaHei UI';font-size:13px;"
                        "color:#d93025;font-weight:700;padding:3px 0;")
                else:
                    cb.setStyleSheet("")
                try:
                    cb.style().unpolish(cb)
                    cb.style().polish(cb)
                except Exception:
                    pass

    def _queue_one(num, host, port):
        """只处理这一台：读手机时间 → 静默对时 → 再读一次确认。"""
        if host in pending:
            return
        if host in times or host in fails:
            return
        queued[host] = True

        def _job():
            try:
                queued.pop(host, None)
                pending[host] = True
                ep = _ts_phone_epoch(host, port, timeout=2.0)
                if ep is None:
                    fails[host] = True
                    return
                times[host] = ep
                hist[host] = ep
                ok, why = _ts_sync_any(host, port)
                ep2 = _ts_phone_epoch(host, port, timeout=2.0)
                if ep2 is not None:
                    times[host] = ep2
                    hist[host] = ep2
                    ok = abs(ep2 - _time.time()) <= _TS_ANOM_SEC
                syncs[host] = bool(ok)
                hist_sync[host] = bool(ok)
                reasons[host] = "" if ok else (why or "未对上")
                try:
                    _ts_log("ts auto dev=%s host=%s ok=%s" % (num, host, ok))
                except Exception:
                    pass
            except Exception:
                fails[host] = True
            finally:
                pending.pop(host, None)
                queued.pop(host, None)

        try:
            pool.submit(_job)
        except Exception:
            pending.pop(host, None)
            queued.pop(host, None)

    def _sync_one(num, host, port):
        """单台「对时」按钮：立刻重读这台手机时间 → 静默对时 → 再读确认。"""
        times.pop(host, None)
        fails.pop(host, None)
        syncs.pop(host, None)
        reasons.pop(host, None)
        pending.pop(host, None)
        queued.pop(host, None)
        try:
            st.setText("%s 号：正在读取手机时间并对时…" % (num,))
        except Exception:
            pass
        queued[host] = True
        _queue_one(num, host, port)
        _update_boxes()

    def _reload_selected():
        sel = [c for c in boxes if c.isChecked()]
        for cb in boxes:
            host = cb.property("mh_host")
            times.pop(host, None)
            fails.pop(host, None)
            syncs.pop(host, None)
            queued.pop(host, None)
            reasons.pop(host, None)
        for cb in sel:
            _queue_one(cb.property("mh_num"), cb.property("mh_host"),
                       cb.property("mh_port"))
        _update_boxes()

    def _apply_anomaly():
        _update_boxes()
        now = _time.time()
        sel = 0
        unknown = 0
        for cb in boxes:
            host = cb.property("mh_host")
            ep = times.get(host)
            if ep is None:
                ep = hist.get(host)
            if ep is None:
                cb.setChecked(False)
                unknown += 1
                continue
            anom = abs(ep - now) > _TS_ANOM_SEC
            cb.setChecked(anom)
            if anom:
                sel += 1
        pending_anom[0] = False
        msg = "时间异常已勾选 %d 台（与标准时间差超过 %d 秒）" % (sel, _TS_ANOM_SEC)
        if unknown:
            msg += "；还没读到时间的 %d 台先跳过" % unknown
        st.setText(msg)
        _TS_STATE["msg"] = msg

    def _on_toggle(cb):
        host = cb.property("mh_host")
        if cb.isChecked():
            _queue_one(cb.property("mh_num"), host, cb.property("mh_port"))
        else:
            times.pop(host, None)
            fails.pop(host, None)
            syncs.pop(host, None)
            queued.pop(host, None)
            reasons.pop(host, None)
        _update_boxes()

    for cb in boxes:
        cb.stateChanged.connect(lambda _s, c=cb: _on_toggle(c))

    b_all.clicked.connect(lambda: [c.setChecked(True) for c in boxes])
    b_none.clicked.connect(lambda: [c.setChecked(False) for c in boxes])
    b_anom.clicked.connect(_apply_anomaly)
    b_close.clicked.connect(dlg.reject)

    poll = QTimer(dlg)
    poll.setInterval(300)

    def _tick():
        try:
            t0 = loading.get("t0")
            if (not loading.get("done")) and t0 and (_time.time() - t0 > 25):
                loading["done"] = True
                loading["running"] = False
                loading["t0"] = None
            _update_boxes()
            if pending_anom[0] and loading["done"]:
                _apply_anomaly()
            st.setText(_TS_STATE.get("msg") or "")
            b_run.setEnabled(bool(_TS_STATE.get("done")))
            if _TS_STATE.pop("refresh_time", False):
                _reload_selected()
        except Exception:
            pass

    poll.timeout.connect(_tick)
    poll.start()

    def _run():
        targets = [(c.property("mh_num"), c.property("mh_host"), c.property("mh_port"))
                   for c in boxes if c.isChecked()]
        if not targets:
            st.setText("没勾选任何窗口")
            return
        if _TS_STATE.get("busy"):
            st.setText("上一轮还没跑完")
            return
        _TS_STATE["busy"] = True
        _TS_STATE["done"] = False
        _TS_STATE["msg"] = "准备中…"
        _ts_timeserver_ensure()

        def _work():
            import time as _t
            ok_silent = []
            legacy_triggered = []
            fail = []
            legacy_wait = []
            try:
                _TS_STATE["msg"] = "正在静默对时 %d 台…" % len(targets)

                def _one(item):
                    num, host, port = item
                    ok, info = _ts_sync_direct(host, timeout=20)
                    return num, host, port, ok, info

                res = {}
                with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(targets)))) as ex:
                    futs = [ex.submit(_one, t) for t in targets]
                    for f in concurrent.futures.as_completed(futs):
                        try:
                            r = f.result()
                            res[r[0]] = r
                        except Exception:
                            pass
                legacy = []
                for num, host, port in targets:
                    r = res.get(num)
                    if r and r[3]:
                        ok_silent.append(num)
                    else:
                        legacy.append((num, host, port, r[4] if r else "no result"))
                # 静默接口不通：拉起对时 App 取时对时，完成后关闭
                silent_fail = [num for num, host, port, info in legacy if num not in fail]
                ok_wake = []
                still_fail = []
                if silent_fail:
                    _TS_STATE["msg"] = "静默无响应 %d 台，拉起对时 App…" % len(silent_fail)
                    def _wake_one(item):
                        num, host, port, info = item
                        try:
                            _ts_cmd(host, port, "runapp", timeout=8)
                        except Exception:
                            pass
                        ok = False
                        for _wi in range(14):
                            _t.sleep(1.0)
                            if _ts_sync_8767(host, timeout=1):
                                ok = True
                                break
                        try:
                            _ts_cmd(host, port, "stopapp", timeout=5)
                        except Exception:
                            pass
                        return num, ok
                    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(legacy)))) as ex2:
                        futs2 = [ex2.submit(_wake_one, x) for x in legacy]
                        for f2 in concurrent.futures.as_completed(futs2):
                            try:
                                n2, ok2 = f2.result()
                                if ok2:
                                    ok_wake.append(n2)
                                else:
                                    still_fail.append(n2)
                            except Exception:
                                pass
                msg = "完成：静默对时 %d 台" % len(ok_silent)
                if ok_wake:
                    msg += "；拉起 App 对时 %d 台" % len(ok_wake)
                if still_fail:
                    msg += "；仍未成功 " + "、".join(still_fail[:15])
                if fail:
                    msg += "；失败：" + "、".join(fail[:12])
                _TS_STATE["msg"] = msg
                _ts_log(msg)
            except Exception as e:
                _TS_STATE["msg"] = "出错：%r" % (e,)
                _ts_log("run err %r" % (e,))
            finally:
                _TS_STATE["busy"] = False
                _TS_STATE["done"] = True
                _TS_STATE["refresh_time"] = True

        threading.Thread(target=_work, daemon=True, name="ts_run").start()

    b_run.clicked.connect(_run)
    _TS_STATE["busy"] = False
    _TS_STATE["done"] = True
    _TS_STATE["msg"] = "共 %d 台；勾选后自动读取该台手机时间并对时" % len(devs)
    # 默认勾选与投屏全局勾选保持一致，省得勾两遍
    try:
        _gl = _ts_global_checked_nums()
        if _gl:
            _hit = 0
            for _cb in boxes:
                try:
                    if int(_cb.property("mh_num")) in _gl and not _cb.isChecked():
                        _cb.setChecked(True)
                        _hit += 1
                except Exception:
                    pass
            try:
                _ts_log("ts preset from global checked=%d hit=%d" % (len(_gl), _hit))
            except Exception:
                pass
    except Exception:
        pass
    def _ts_on_done(_r=None):
        try:
            pool.shutdown(wait=False)
        except Exception:
            pass
        try:
            if dlg in _ts_dlg_keep:
                _ts_dlg_keep.remove(dlg)
        except Exception:
            pass

    try:
        dlg.setWindowModality(_QtT.NonModal)
    except Exception:
        pass
    dlg.finished.connect(_ts_on_done)
    # 非模态：开着对时窗口也能继续投屏操作；重复点「一键对时」只留一个
    try:
        _ts_dlg_keep = globals().setdefault("_ts_dlg_keep", [])
        for _od in list(_ts_dlg_keep):
            try:
                if _od is not dlg:
                    _od.close()
                    _od.deleteLater()
            except Exception:
                pass
        _ts_dlg_keep.clear()
        _ts_dlg_keep.append(dlg)
    except Exception:
        pass
    dlg.show()
    try:
        dlg.raise_()
    except Exception:
        pass

def _patch_ip_bind_button(w):
    """覆盖 ui_tweak 原版：ip 绑定逻辑保持不变，末尾追加「一键对时」。"""
    try:
        if getattr(w, "_mh_ipbind_patched", False):
            try:
                _ts_btn_patch(w)
                _appops_btn_patch(w)
            except Exception as e:
                _ts_log("patch err %r" % (e,))
            return
        from PySide6.QtCore import Qt, QTimer, QSize
        from PySide6.QtWidgets import (QToolButton, QFrame, QLabel, QWidget,
                                      QGraphicsDropShadowEffect)
        from PySide6.QtGui import QColor
        topbar = w.findChild(QFrame, "topbar")
        if topbar is None:
            topbar = w.findChild(QWidget, "topbar")
        if topbar is None:
            return
        lay = topbar.layout()
        if lay is None:
            return
        label = None
        for lb in topbar.findChildren(QLabel):
            if str(lb.text() or "").strip() == "刷新间隔":
                label = lb
                break
        if label is None:
            return
        idx = lay.indexOf(label)
        if idx < 0:
            return
        w._mh_ipbind_patched = True
        holder = QWidget(topbar)
        holder.setObjectName("ipBindHolder")
        holder.setFixedSize(90, 40)
        holder.setStyleSheet("QWidget#ipBindHolder{background:transparent;}")
        btn = QToolButton(holder)
        btn.setObjectName("ipBindBtn")
        btn.setText("ip 绑定")
        btn.setToolTip("窗口绑定 ROS 线路 · 启动/断开 · 改IP")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedSize(82, 32)
        btn.setStyleSheet(
            "QToolButton#ipBindBtn{border:none;border-radius:10px;background:#ff3b30;"
            "color:#ffffff;font-family:'Microsoft YaHei UI';font-size:12px;font-weight:700;}"
            "QToolButton#ipBindBtn:hover{background:#ff5b52;}"
            "QToolButton#ipBindBtn:pressed{background:#e0342a;}"
        )
        try:
            sh = QGraphicsDropShadowEffect(btn)
            sh.setBlurRadius(14)
            sh.setColor(QColor(229, 28, 35, 190))
            sh.setOffset(0, 0)
            btn.setGraphicsEffect(sh)
        except Exception:
            pass
        btn.clicked.connect(lambda _=False, ww=w: _open_ip_bind_panel(ww))
        lay.insertWidget(idx, holder, 0, Qt.AlignVCenter)
        btn.move(4, 5)
        btn.show()
        holder.show()
        phase = [0.0]
        timer = QTimer(w)

        def _tick():
            try:
                if not holder.isVisible() or not btn.isVisible():
                    return
                import math
                phase[0] += 0.16
                dy = int(round((math.sin(phase[0]) * 0.5 + 0.5) * 5))
                btn.move(4, 5 - dy)
            except Exception:
                pass

        timer.timeout.connect(_tick)
        timer.start(40)
        holder._mh_bob_timer = timer
        w.btn_ipbind = holder
        _log("ip bind button injected before refresh interval")
        try:
            _ts_btn_patch(w)
            _appops_btn_patch(w)
        except Exception as e:
            _ts_log("patch err %r" % (e,))
    except Exception as e:
        _log("ip bind button err %r" % (e,))


# ---- 探针：侧栏「锁」与自带 上一台/下一台 按钮现状（只读） ----
def _mh_probe_side_nav():
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        rows = []
        for _w in app.topLevelWidgets():
            if _w.__class__.__name__ != "LiveWindow":
                continue
            if getattr(_w, "b_gold", None) is None:
                continue
            try:
                _no = _live_dev_no(_w)
            except Exception:
                _no = "?"
            parts = ["dev=%s" % _no]
            for attr in ("b_prev", "b_next", "b_lock", "b_reboot_row"):
                b = getattr(_w, attr, None)
                if b is None:
                    parts.append("%s=None" % attr)
                    continue
                try:
                    txt = b.text()
                except Exception:
                    txt = "-"
                try:
                    hid = b.isHidden()
                except Exception:
                    hid = "?"
                try:
                    g = b.geometry()
                    geo = "%dx%d@(%d,%d)" % (g.width(), g.height(), g.x(), g.y())
                except Exception:
                    geo = "?"
                parts.append("%s[txt=%r hid=%s %s cls=%s]" % (
                    attr, txt, hid, geo, b.__class__.__name__))
            _side = getattr(_w, "_side", None)
            if _side is not None and _side.layout() is not None:
                parts.append("lay_count=%d" % _side.layout().count())
            rows.append(" | ".join(parts))
        _log("side nav probe >>> " + " ;; ".join(rows))
    except Exception as e:
        _log("side nav probe err %r" % (e,))


def _mh_side_nav_fix():
    """「锁」左右两侧各放一个 上一台/下一台（复用程序自带的 b_prev / b_next）。幂等。"""
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return 0
        done = 0
        first = None
        for w in app.topLevelWidgets():
            if w.__class__.__name__ != "LiveWindow":
                continue
            lock = getattr(w, "b_lock", None)
            if lock is None:
                continue
            prev = getattr(w, "b_prev", None)
            nxt = getattr(w, "b_next", None)
            if prev is None or nxt is None:
                continue
            side = getattr(w, "_side", None) or lock.parentWidget()
            if side is None:
                continue
            try:
                lay = side.layout()
                if lay is not None:
                    for b in (prev, nxt):
                        if lay.indexOf(b) >= 0:
                            lay.removeWidget(b)
            except Exception:
                pass
            g = lock.geometry()
            h = g.height() if g.height() > 10 else 28
            y = g.y()
            wd = 24
            for b, x, txt, tip in ((prev, 2, "◀", "上一台"),
                                   (nxt, max(0, side.width() - wd - 2), "▶", "下一台")):
                try:
                    if b.parentWidget() is not side:
                        b.setParent(side)
                    if b.width() != wd or b.height() != h:
                        b.setFixedSize(wd, h)
                    if b.text() != txt:
                        b.setText(txt)
                    if b.toolTip() != tip:
                        b.setToolTip(tip)
                    cur = b.geometry()
                    if cur.x() != x or cur.y() != y:
                        b.setGeometry(x, y, wd, h)
                    if b.isHidden():
                        b.show()
                except Exception:
                    pass
            if not getattr(w, "_mh_nav_done", False):
                w._mh_nav_done = True
                try:
                    _log("side nav done dev=%s y=%d side_w=%d" % (_live_dev_no(w), y, side.width()))
                except Exception:
                    first = y
            done += 1
        return done
    except Exception as e:
        _log("side nav fix err %r" % (e,))
        return 0


def _mh_side_nav_tick():
    try:
        _mh_side_nav_fix()
    except Exception:
        pass


try:
    _mh_side_nav_fix()
    _T0 = globals().get("_T")
    _tm0 = _T0.get("timer") if isinstance(_T0, dict) else None
    if _tm0 is not None:
        _tm0.timeout.connect(_mh_side_nav_tick)
        _log("side nav hooked timer")
except Exception as _e9:
    _log("side nav hook err %r" % (_e9,))


def _mh_nav_verify():
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        rows = []
        for w in app.allWidgets():
            if w.__class__.__name__ != "LiveWindow":
                continue
            lock = getattr(w, "b_lock", None)
            if lock is None:
                continue
            try:
                no = _live_dev_no(w)
            except Exception:
                no = "?"
            parts = ["dev=%s" % no]
            for attr in ("b_prev", "b_lock", "b_next"):
                b = getattr(w, attr, None)
                if b is None:
                    parts.append("%s=None" % attr)
                    continue
                g = b.geometry()
                recv = -1
                for sig in ("2clicked()", "clicked()"):
                    try:
                        recv = b.receivers(sig)
                        break
                    except Exception:
                        recv = -2
                parts.append("%s[%r %dx%d@(%d,%d) hid=%s recv=%s]" % (
                    attr, b.text(), g.width(), g.height(), g.x(), g.y(), b.isHidden(), recv))
            lay = None
            try:
                side = getattr(w, "_side", None) or lock.parentWidget()
                lay = side.layout() if side is not None else None
            except Exception:
                lay = None
            if lay is not None:
                parts.append("lay_locked=%s" % (lay.indexOf(lock) >= 0))
            rows.append(" | ".join(parts))
            if len(rows) >= 3:
                break
        _log("nav verify >>> " + " ;; ".join(rows))
    except Exception as e:
        _log("nav verify err %r" % (e,))


_mh_nav_verify()


def _mh_probe_sel():
    try:
        from PySide6.QtWidgets import QApplication, QCheckBox, QAbstractButton
        app = QApplication.instance()
        if app is None:
            return
        ws = app.allWidgets()
        # 1) 所有复选框
        cbs = []
        for w in ws:
            if isinstance(w, QCheckBox):
                try:
                    t = w.text()
                except Exception:
                    t = "-"
                cbs.append("%r chk=%s par=%s" % (t[:16], w.isChecked(),
                                                 w.parentWidget().__class__.__name__ if w.parentWidget() else None))
        _log("probe_sel checkboxes n=%d >>> %s" % (len(cbs), " ;; ".join(cbs[:12])))
        # 2) GoldPanel 的已勾选集合
        for w in ws:
            if w.__class__.__name__ != "GoldPanel":
                continue
            names = [a for a in dir(w) if ("sel" in a.lower() or "check" in a.lower()) and not a.startswith("__")]
            info = ["attrs=%s" % ",".join(names[:12])]
            rs = getattr(w, "row_sel", None)
            if rs is not None:
                try:
                    info.append("row_sel n=%d sample=%s" % (len(rs), list(rs)[:3]))
                except Exception:
                    info.append("row_sel type=%s" % type(rs))
            for nm in ("sel", "selected", "dev_sel", "checked"):
                v = getattr(w, nm, None)
                if v is None:
                    continue
                try:
                    info.append("%s n=%d" % (nm, len(v)))
                except Exception:
                    info.append("%s=%r" % (nm, v))
            _log("probe_sel goldpanel >>> " + " | ".join(info))
            break
    except Exception as e:
        _log("probe_sel err %r" % (e,))


_mh_probe_sel()


def _mh_test_global_nums():
    try:
        from PySide6.QtWidgets import QCheckBox
        cb = QCheckBox("  123 \u53f7  \u624b\u673a --  sk-TEST")
        cb.setChecked(True)
        got = _ts_global_checked_nums()
        cb.setChecked(False)
        cb.deleteLater()
        _log("ts global selftest >>> got=%s has123=%s" % (sorted(got), 123 in got))
    except Exception as e:
        _log("ts global selftest err %r" % (e,))


_mh_test_global_nums()

# ==== 大屏画面控件探针（一次性，只为定位画面载体的类型与尺寸）====
_TSV_DONE = [False]


def _mh_probe_live_view():
    if _TSV_DONE[0]:
        return
    try:
        from PySide6.QtWidgets import QApplication as _QV
        from PySide6.QtWidgets import QWidget as _QW
    except Exception:
        return
    try:
        app = _QV.instance()
        if app is None:
            return
        rows = []
        for w in app.allWidgets():
            if w.__class__.__name__ != "LiveWindow":
                continue
            try:
                no = _live_dev_no(w)
            except Exception:
                no = "?"
            if no in ("?", "", None):
                continue
            c = w.centralWidget()
            if c is None:
                continue
            parts = []

            def _walk(x, d):
                try:
                    kids = x.children()
                except Exception:
                    return
                for ch in kids:
                    if not isinstance(ch, _QW):
                        continue
                    info = ch.__class__.__name__
                    pm = getattr(ch, "pixmap", None)
                    if callable(pm):
                        try:
                            p = pm()
                            if p is not None and not p.isNull():
                                info += "(pm=%dx%d)" % (p.width(), p.height())
                        except Exception:
                            pass
                    parts.append("%d:%s %dx%d" % (d, info, ch.width(), ch.height()))
                    if d < 2:
                        _walk(ch, d + 1)
            _walk(c, 0)
            rows.append("dev=%s cen=%s | %s" % (no, c.__class__.__name__, " ; ".join(parts[:10])))
            if len(rows) >= 4:
                break
        if rows:
            _TSV_DONE[0] = True
            _log("liveview probe >>> " + " ;; ".join(rows))
    except Exception:
        pass


try:
    _T2 = globals().get("_T")
    _tm2 = _T2.get("timer") if isinstance(_T2, dict) else None
    if _tm2 is not None:
        _tm2.timeout.connect(_mh_probe_live_view)
except Exception:
    pass

# ==== 大屏画质上限：宽度 <= 720、帧率 <= 30 ====
_MH_LIVE_MAXW = 720
_MH_LIVE_MIN_MS = 34   # 1000/34 ≈ 29.4fps，保证不超过 30 帧


def _mh_limit_live_view():
    return  # 暂停：lab 是 RoundBtn（home 图标），真实画面控件还没定位到
    try:
        from PySide6.QtWidgets import QApplication as _QLV
        from PySide6.QtCore import Qt as _Qtl
    except Exception:
        return
    try:
        app = _QLV.instance()
        if app is None:
            return
        hit = 0
        for w in app.allWidgets():
            if w.__class__.__name__ != "LiveWindow":
                continue
            lab = getattr(w, "lab", None)
            tm = getattr(w, "timer", None)
            if lab is None and tm is None:
                continue
            hit += 1
            try:
                if not getattr(w, "_mh_limdbg", False):
                    w._mh_limdbg = True
                    _pm = "-"
                    _lbt = "None"
                    try:
                        _lb = getattr(w, "lab", None)
                        if _lb is not None:
                            _lbt = _lb.__class__.__name__
                            _p = _lb.pixmap() if hasattr(_lb, "pixmap") else None
                            if _p is not None and not _p.isNull():
                                _pm = "%dx%d" % (_p.width(), _p.height())
                    except Exception:
                        _lbt = "err"
                    _it = -1
                    try:
                        _t0 = getattr(w, "timer", None)
                        if _t0 is not None and hasattr(_t0, "interval"):
                            _it = _t0.interval()
                    except Exception:
                        pass
                    _log("live dbg >>> lab=%s pm=%s timer_ms=%d" % (_lbt, _pm, _it))
            except Exception:
                pass
            # 1) 帧率上限
            try:
                if tm is not None and hasattr(tm, "interval"):
                    if tm.interval() < _MH_LIVE_MIN_MS:
                        tm.setInterval(_MH_LIVE_MIN_MS)
            except Exception:
                pass
            # 2) 分辨率上限（只缩不放）
            try:
                if lab is not None and not getattr(lab, "_mh_limw", False):
                    _orig_sp = lab.setPixmap

                    def _sp(pm, _o=_orig_sp, _lab=lab):
                        try:
                            if pm is not None and not pm.isNull() and pm.width() > _MH_LIVE_MAXW:
                                w0 = pm.width()
                                h0 = pm.height()
                                pm = pm.scaledToWidth(_MH_LIVE_MAXW, _Qtl.SmoothTransformation)
                                try:
                                    n = getattr(_lab, "_mh_limn", 0) + 1
                                    _lab._mh_limn = n
                                    if n <= 3:
                                        _log("live scale >>> %dx%d -> %dx%d (n=%d)"
                                             % (w0, h0, pm.width(), pm.height(), n))
                                except Exception:
                                    pass
                        except Exception:
                            pass
                        return _o(pm)
                    lab.setPixmap = _sp
                    lab._mh_limw = True
            except Exception:
                pass
        if hit:
            try:
                if not globals().get("_MH_LIVE_DONE"):
                    globals()["_MH_LIVE_DONE"] = 1
                    _log("live limit on >>> %d window(s) maxw=%d minms=%d"
                         % (hit, _MH_LIVE_MAXW, _MH_LIVE_MIN_MS))
            except Exception:
                pass
    except Exception:
        pass


try:
    _T3 = globals().get("_T")
    _tm3 = _T3.get("timer") if isinstance(_T3, dict) else None
    if _tm3 is not None:
        _tm3.timeout.connect(_mh_limit_live_view)
    _mh_limit_live_view()
except Exception:
    pass

# ==== 大屏画面控件枚举（一次性）====
_TSV2_DONE = [False]


def _mh_probe_live2():
    if _TSV2_DONE[0]:
        return
    try:
        from PySide6.QtWidgets import QApplication as _QV2
    except Exception:
        return
    try:
        app = _QV2.instance()
        if app is None:
            return
        rows = []
        for w in app.allWidgets():
            if w.__class__.__name__ != "LiveWindow":
                continue
            try:
                no = _live_dev_no(w)
            except Exception:
                no = "?"
            parts = []
            c = None
            # 1) python 属性
            try:
                for k, v in list(w.__dict__.items()):
                    tn = type(v).__name__
                    sz = ""
                    try:
                        if hasattr(v, "width") and hasattr(v, "height"):
                            sz = " %dx%d" % (v.width(), v.height())
                    except Exception:
                        pass
                    pm = ""
                    try:
                        p = v.pixmap() if hasattr(v, "pixmap") else None
                        if p is not None and not p.isNull():
                            pm = " pm=%dx%d" % (p.width(), p.height())
                    except Exception:
                        pass
                    parts.append("A:%s=%s%s%s" % (k, tn, sz, pm))
            except Exception:
                pass
            # 2) 子控件树
            try:
                c = w.centralWidget()
                if c is not None:

                    def _wk(x, d=0):
                        try:
                            kids = x.children()
                        except Exception:
                            return
                        for ch in kids:
                            try:
                                if not hasattr(ch, "width"):
                                    continue
                                pm = ""
                                p = ch.pixmap() if hasattr(ch, "pixmap") else None
                                if p is not None and not p.isNull():
                                    pm = " pm=%dx%d" % (p.width(), p.height())
                                parts.append("C%d:%s %dx%d%s" % (d, ch.__class__.__name__, ch.width(), ch.height(), pm))
                                if d < 2:
                                    _wk(ch, d + 1)
                            except Exception:
                                pass
                    _wk(c, 0)
            except Exception:
                pass
            rows.append("dev=%s cen=%s | %s" % (no, c.__class__.__name__ if c is not None else "None", " ; ".join(parts[:26])))
            if len(rows) >= 2:
                break
        if rows:
            _TSV2_DONE[0] = True
            _log("live2 probe >>> " + " ;; ".join(rows))
    except Exception:
        pass


try:
    _T4 = globals().get("_T")
    _tm4 = _T4.get("timer") if isinstance(_T4, dict) else None
    if _tm4 is not None:
        _tm4.timeout.connect(_mh_probe_live2)
    _mh_probe_live2()
except Exception:
    pass

# ==== 大屏拉图耗时统计 ====
def _mh_fetch_timer_patch():
    try:
        from PySide6.QtWidgets import QApplication as _QVF
    except Exception:
        return
    try:
        app = _QVF.instance()
        if app is None:
            return
        import time as _tf
        for w in app.allWidgets():
            if w.__class__.__name__ != "LiveWindow":
                continue
            if getattr(w, "_mh_ftw", False):
                continue
            f = getattr(w, "fetch", None)
            if f is None or not callable(f):
                continue
            try:
                w._mh_ftw = True
                _orig_f = f

                def _wrap(*a, _f=_orig_f, _w=w, **k):
                    _t0 = _tf.time()
                    try:
                        return _f(*a, **k)
                    finally:
                        try:
                            _dt = (_tf.time() - _t0) * 1000.0
                            _n = getattr(_w, "_mh_ftn", 0) + 1
                            _w._mh_ftn = _n
                            if _n <= 12 or (_n % 40) == 0:
                                _log("fetch ms=%.0f n=%d" % (_dt, _n))
                        except Exception:
                            pass
                w.fetch = _wrap
                _log("fetch probe hooked")
            except Exception:
                pass
    except Exception:
        pass


try:
    _T5 = globals().get("_T")
    _tm5 = _T5.get("timer") if isinstance(_T5, dict) else None
    if _tm5 is not None:
        _tm5.timeout.connect(_mh_fetch_timer_patch)
    _mh_fetch_timer_patch()
except Exception:
    pass


# ============ 小屏磁贴「角色总数」扫描减负 ============
# 原逻辑每 2 秒遍历全部磁贴：每个都 adjustSize/show/raise/findChild/写日志，
# 130 台时主线程每 2 秒卡 300~600ms（滑动/开大屏都卡）。这里改成：
# 8 秒一次，只对数量或可见状态真的变化的磁贴调用原绘制函数，其余直接跳过。
def _mh_role_fast_patch():
    try:
        import sys as _s, time as _t
        from PySide6.QtWidgets import QApplication as _QA
        app = _QA.instance()
        if app is None:
            return
        _target = None
        _rt = None
        for _mn, _mod in list(_s.modules.items()):
            try:
                _d = getattr(_mod, "__dict__", None)
                if isinstance(_d, dict) and isinstance(_d.get("_ROLE_TILE"), dict):
                    _r = _d.get("_ROLE_TILE")
                    if _r.get("timer") is not None:
                        _target, _rt = _mod, _r
                        break
            except Exception:
                continue
        if _rt is None or _target is None:
            if not globals().get("_MH_RFP_QUIET"):
                globals()["_MH_RFP_QUIET"] = True
                _log("role fast patch: _ROLE_TILE not found (silenced)")
            return
        _tm = _rt.get("timer")
        if _tm is None or getattr(_tm, "_mh_role_fast", False):
            return
        try:
            _tm.timeout.disconnect()
        except Exception:
            pass
        _one = getattr(_target, "_role_tile_one", None)
        _utr = _s.modules.get("ui_tweak")
        if _one is None or _utr is None:
            return

        def _fast_scan():
            try:
                _mp = _utr._role_total_refresh()
                _show = _utr._role_show_enabled()
                _tiles = list(_rt.get("tiles") or [])
                _alive = []
                _changed = 0
                for _tile in _tiles:
                    try:
                        _w = int(_tile.width())
                        _alive.append(_tile)
                    except Exception:
                        continue
                    try:
                        _lb = getattr(_tile, "_role_total_lb", None)
                        if _lb is None:
                            continue
                        if not _show:
                            if _lb.isVisible():
                                _lb.hide()
                            continue
                        _dev = _utr._live_dev_no(_tile)
                        _n = int(_mp.get(_utr._bind_match_key(_dev), 0) or 0)
                        _txt = "%d个角色" % _n
                        if _lb.text() != _txt or not _lb.isVisible():
                            _one(_tile)
                            _changed += 1
                    except Exception:
                        continue
                if _alive:
                    _rt["tiles"] = _alive[-400:]
                if _changed:
                    _log("role fast scan updated=%d" % _changed)
            except Exception as _e:
                try:
                    _log("role fast scan err %r" % (_e,))
                except Exception:
                    pass

        _tm.timeout.connect(_fast_scan)
        _tm.setInterval(8000)
        _tm.start()
        _tm._mh_role_fast = True
        _log("role fast patch installed (timer 8s, changed-only)")
    except Exception as _e:
        try:
            _log("role fast patch err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_role_fast_patch()
    _T6 = globals().get("_T")
    _tm6 = _T6.get("timer") if isinstance(_T6, dict) else None
    if _tm6 is not None:
        _tm6.timeout.connect(_mh_role_fast_patch)
except Exception:
    pass


# ============ 主线程减负：摘掉每 400ms 的全控件树扫描 ============
def _mh_perf_fix():
    try:
        import sys as _spf, time as _tpf, math as _mpf
        from PySide6.QtWidgets import QApplication as _Qpf
        _u = _spf.modules.get("ui_tweak")
        _Tt = globals().get("_T")
        _tmo = _Tt.get("timer") if isinstance(_Tt, dict) else None
        if _tmo is None or getattr(_tmo, "_mh_perf_fixed", False):
            return
        try:
            _tmo.timeout.disconnect()
        except Exception:
            pass
        _dct = _u.__dict__ if _u is not None else globals()
        for _m in (globals(), _dct):
            for _k in ("_mh_fetch_timer_patch", "_mh_probe_live_view", "_mh_probe_live2", "_mh_limit_live_view"):
                try:
                    _m[_k] = lambda *a, **k: None
                except Exception:
                    pass
        try:
            _dct["_TSV_DONE"][0] = True
            _dct["_TSV2_DONE"][0] = True
        except Exception:
            pass

        def _nav_fast():
            try:
                app = _Qpf.instance()
                if app is None:
                    return
                for w in app.topLevelWidgets():
                    if w.__class__.__name__ != "LiveWindow":
                        continue
                    lock = getattr(w, "b_lock", None)
                    if lock is None:
                        continue
                    prev = getattr(w, "b_prev", None)
                    nxt = getattr(w, "b_next", None)
                    if prev is None or nxt is None:
                        continue
                    side = getattr(w, "_side", None) or lock.parentWidget()
                    if side is None:
                        continue
                    g = lock.geometry()
                    h = g.height() if g.height() > 10 else 28
                    y = g.y()
                    wd = 24
                    for b, x, txt, tip in ((prev, 2, "◀", "上一台"),
                                           (nxt, max(0, side.width() - wd - 2), "▶", "下一台")):
                        try:
                            if b.parentWidget() is not side:
                                b.setParent(side)
                            if b.width() != wd or b.height() != h:
                                b.setFixedSize(wd, h)
                            if b.text() != txt:
                                b.setText(txt)
                            cur = b.geometry()
                            if cur.x() != x or cur.y() != y:
                                b.setGeometry(x, y, wd, h)
                            if b.isHidden():
                                b.show()
                        except Exception:
                            pass
            except Exception:
                pass

        _st = {"n": 0}

        def _tick():
            try:
                _st["n"] += 1
                n = _st["n"]
                if _u is not None:
                    try:
                        _u._scan()
                    except Exception:
                        pass
                if n % 3 == 1:
                    _nav_fast()
                if n % 12 == 1 and _u is not None:
                    for _fn in ("_mh_rawdir_install", "_mh_pull_lamp_install", "_mh_fix_side_stack"):
                        try:
                            f = getattr(_u, _fn, None)
                            if callable(f):
                                f()
                        except Exception:
                            pass
            except Exception:
                pass

        _tmo.setInterval(900)
        _tmo.timeout.connect(_tick)
        _tmo.start()
        _tmo._mh_perf_fixed = True
        _log("perf fix installed: timer 900ms, drop allWidgets probes")
    except Exception as _e:
        try:
            _log("perf fix err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_perf_fix()
except Exception:
    pass


# ============ 彻底移除小屏磁贴「角色总数」浮层 ============
def _mh_remove_role_overlay():
    try:
        import sys as _sro
        from PySide6.QtWidgets import QApplication as _Qro
        _u = _sro.modules.get("ui_tweak")
        _target = None
        _rt = None
        for _mn, _mod in list(_sro.modules.items()):
            try:
                _d = getattr(_mod, "__dict__", None)
                if isinstance(_d, dict) and isinstance(_d.get("_ROLE_TILE"), dict):
                    _target, _rt = _mod, _d["_ROLE_TILE"]
                    break
            except Exception:
                continue
        if _target is None:
            _log("remove role overlay: module not found")
            return
        # 已经清过一次就当空操作：这个函数挂在 1 秒定时器上，
        # 每趟都 app.allWidgets() 扫全部顶层窗口太贵，会把界面拖卡。
        if _rt.get("removed"):
            return

        def _clean_tile(tile):
            try:
                lb = getattr(tile, "_role_total_lb", None)
                if lb is not None:
                    try:
                        lb.hide()
                        lb.setParent(None)
                        lb.deleteLater()
                    except Exception:
                        pass
                    try:
                        tile._role_total_lb = None
                    except Exception:
                        pass
            except Exception:
                pass

        _tm = _rt.get("timer")
        if _tm is not None:
            try:
                _tm.stop()
                _tm.timeout.disconnect()
            except Exception:
                pass
            try:
                _tm.deleteLater()
            except Exception:
                pass
        _rt["timer"] = None
        _rt["removed"] = True
        for _tile in list(_rt.get("tiles") or []):
            _clean_tile(_tile)
        _rt["tiles"] = []
        # 以后 style patch 再调也只会清理，不再创建
        _target.__dict__["_role_tile_one"] = lambda tile=None: _clean_tile(tile)
        _target.__dict__["_role_tile_boot"] = lambda: None
        _target.__dict__["_role_tile_scan"] = lambda: None
        _target.__dict__["_role_tile_lb"] = lambda tile=None: None
        try:
            _orig_cb = _target.__dict__.get("_orig_open_settings2")
            _dc = _target.__dict__.get("dc")
            if _orig_cb is not None and _dc is not None:
                _dc.MainWindow.open_settings = _orig_cb
        except Exception:
            pass
        # 扫一次现存控件，把已有浮层删干净
        app = _Qro.instance()
        if app is not None:
            try:
                for _w in app.allWidgets():
                    try:
                        if _w.objectName() == "tileRoleTotal":
                            _w.hide()
                            _w.setParent(None)
                            _w.deleteLater()
                    except Exception:
                        pass
            except Exception:
                pass
        try:
            _u._log("role overlay removed: timer stopped, labels deleted")
        except Exception:
            pass
    except Exception as _e:
        try:
            _log("remove role overlay err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_remove_role_overlay()
    _T7 = globals().get("_T")
    _tm7 = _T7.get("timer") if isinstance(_T7, dict) else None
    if _tm7 is not None:
        _tm7.timeout.connect(_mh_remove_role_overlay)
except Exception:
    pass


# ============ 主线程安全生效：云端热载入在后台线程，QTimer 必须回到 GUI 线程启动 ============
def _mh_ui_mainthread_fix():
    try:
        import sys as _smt
        from PySide6.QtCore import QObject as _QOmt, Signal as _SIGmt, Slot as _SLmt, Qt as _Qtm
        from PySide6.QtWidgets import QApplication as _QAmt
        app = _QAmt.instance()
        if app is None:
            return
        _u = _smt.modules.get("ui_tweak")

        def _apply():
            try:
                if _u is None:
                    return
                _T = _u.__dict__.get("_T") or globals().get("_T") or {}
                t = _T.get("timer")
                if t is not None and not getattr(t, "_mh_gui_fixed", False):
                    try:
                        t.timeout.disconnect()
                    except Exception:
                        pass
                    st = {"n": [0]}

                    def _tick():
                        try:
                            st["n"][0] += 1
                            n = st["n"][0]
                            try:
                                _u._scan()
                            except Exception:
                                pass
                            if n % 3 == 1:
                                try:
                                    # 新开的 LiveWindow 立即补侧栏按钮（只遍历顶层窗口，不做 allWidgets）
                                    for w in app.topLevelWidgets():
                                        if w.__class__.__name__ == "LiveWindow" and not getattr(w, "_mh_side_ready", False):
                                            w._mh_side_ready = False
                                            w._mh_side_dirty = True
                                    _scan_new_live_windows()
                                except Exception:
                                    pass
                            if n % 12 == 1:
                                for fn in ("_mh_rawdir_install", "_mh_pull_lamp_install", "_mh_fix_side_stack"):
                                    try:
                                        f = getattr(_u, fn, None)
                                        if callable(f):
                                            f()
                                    except Exception:
                                        pass
                        except Exception:
                            pass

                    def _scan_new_live_windows():
                        for w in app.topLevelWidgets():
                            if w.__class__.__name__ != "LiveWindow":
                                continue
                            try:
                                if getattr(w, "_mh_side_dirty", False) or not getattr(w, "_mh_side_ready", False):
                                    b = getattr(w, "b_rot", None)
                                    if b is not None:
                                        _u._patch_rot_button(w)
                                        w._mh_side_ready = True
                                        w._mh_side_dirty = False
                                    else:
                                        w._mh_side_dirty = True
                            except Exception:
                                pass

                    t.setInterval(800)
                    t.timeout.connect(_tick)
                    t.start()
                    t._mh_gui_fixed = True
                    t._mh_perf_fixed = True
                    try:
                        _u._log("ui timer restarted in GUI thread 800ms")
                    except Exception:
                        pass
                    try:
                        _mh_remove_role_overlay()
                    except Exception:
                        pass
                    try:
                        _scan_new_live_windows()
                    except Exception:
                        pass
            except Exception as _e:
                try:
                    _u._log("ui mainthread apply err %r" % (_e,))
                except Exception:
                    pass

        class _Bridge(_QOmt):
            sig = _SIGmt()

            def __init__(self, fn):
                super().__init__()
                self._fn = fn
                self.sig.connect(self._go)

            @_SLmt()
            def _go(self):
                try:
                    self._fn()
                except Exception:
                    pass

        br = _Bridge(_apply)
        br.moveToThread(app.thread())
        try:
            _u.__dict__["_mh_ui_bridge"] = br
        except Exception:
            globals()["_mh_ui_bridge"] = br
        br.sig.emit()
    except Exception as _e:
        try:
            import sys as _s2
            _u2 = _s2.modules.get("ui_tweak")
            if _u2 is not None:
                _u2._log("ui mainthread bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_ui_mainthread_fix()
except Exception:
    pass


# ============ 强制恢复侧栏按钮并在 GUI 线程重启巡检 ============
def _mh_sidebar_restore():
    try:
        import sys as _ssr, threading as _thsr
        from PySide6.QtCore import QObject as _QOsr, Slot as _SLsr, Qt as _Qtsr, QMetaObject as _QMsr
        from PySide6.QtWidgets import QApplication as _QAsr
        app = _QAsr.instance()
        if app is None:
            return
        _u = _ssr.modules.get("ui_tweak")

        class _B(_QOsr):
            @_SLsr()
            def run(self):
                try:
                    _u._log("sidebar restore in gui thread=%s" % _thsr.get_ident())
                    n = 0
                    for w in app.topLevelWidgets():
                        if w.__class__.__name__ != "LiveWindow":
                            continue
                        try:
                            w._mh_side_ready = False
                            w._mh_side_dirty = True
                            b = getattr(w, "b_rot", None)
                            if b is not None:
                                _u._patch_rot_button(w)
                                w._mh_side_ready = True
                                w._mh_side_dirty = False
                                n += 1
                        except Exception as _e1:
                            try:
                                _u._log("sidebar one err %r" % (_e1,))
                            except Exception:
                                pass
                    _u._log("sidebar restored n=%d" % n)
                    _T = _u.__dict__.get("_T") or {}
                    t = _T.get("timer")
                    if t is not None:
                        try:
                            t.timeout.disconnect()
                        except Exception:
                            pass
                        cnt = [0]

                        def _tick():
                            try:
                                cnt[0] += 1
                                try:
                                    _u._scan()
                                except Exception:
                                    pass
                                if cnt[0] % 2 == 1:
                                    for w in app.topLevelWidgets():
                                        if w.__class__.__name__ != "LiveWindow":
                                            continue
                                        try:
                                            if getattr(w, "_mh_side_dirty", False) or not getattr(w, "_mh_side_ready", False):
                                                bb = getattr(w, "b_rot", None)
                                                if bb is not None:
                                                    _u._patch_rot_button(w)
                                                    w._mh_side_ready = True
                                                    w._mh_side_dirty = False
                                        except Exception:
                                            pass
                                if cnt[0] % 10 == 1:
                                    for fn in ("_mh_rawdir_install", "_mh_pull_lamp_install", "_mh_fix_side_stack"):
                                        try:
                                            f = getattr(_u, fn, None)
                                            if callable(f):
                                                f()
                                        except Exception:
                                            pass
                            except Exception:
                                pass

                        t.setInterval(700)
                        t.timeout.connect(_tick)
                        t.start()
                        t._mh_gui_fixed = True
                        t._mh_perf_fixed = True
                        _u._log("timer running in gui thread=%s active=%s" % (_thsr.get_ident(), t.isActive()))
                except Exception as _e:
                    try:
                        _u._log("sidebar restore err %r" % (_e,))
                    except Exception:
                        pass

        b = _B()
        b.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_bridge"] = b
        _QMsr.invokeMethod(b, "run", _Qtsr.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s3
            _s3.modules["ui_tweak"]._log("sidebar bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_restore()
    try:
        _mh_remove_role_overlay()
    except Exception:
        pass
except Exception:
    pass


# ============ 恢复侧栏「上一台 / 下一台」箭头（GUI 线程，轻量遍历顶层窗口） ============
def _mh_nav_arrows_fix():
    try:
        import sys as _sna
        from PySide6.QtCore import QObject as _QOna, Slot as _SLna, Qt as _Qtna, QMetaObject as _QMna, QTimer as _QTna
        from PySide6.QtWidgets import QApplication as _QAa
        app = _QAa.instance()
        if app is None:
            return
        _u = _sna.modules.get("ui_tweak")

        class _BN(_QOna):
            @_SLna()
            def run(self):
                try:
                    _u._log("nav arrows fix in gui thread")

                    def _apply_nav():
                        n = 0
                        for w in app.topLevelWidgets():
                            if w.__class__.__name__ != "LiveWindow":
                                continue
                            lock = getattr(w, "b_lock", None)
                            if lock is None:
                                continue
                            prev = getattr(w, "b_prev", None)
                            nxt = getattr(w, "b_next", None)
                            if prev is None or nxt is None:
                                continue
                            side = getattr(w, "_side", None) or lock.parentWidget()
                            if side is None:
                                continue
                            try:
                                lay = side.layout()
                                if lay is not None:
                                    for b in (prev, nxt):
                                        if lay.indexOf(b) >= 0:
                                            lay.removeWidget(b)
                            except Exception:
                                pass
                            g = lock.geometry()
                            h = g.height() if g.height() > 10 else 28
                            y = g.y()
                            wd = 24
                            for b, x, txt, tip in ((prev, 2, "◀", "上一台"),
                                                   (nxt, max(0, side.width() - wd - 2), "▶", "下一台")):
                                try:
                                    if b.parentWidget() is not side:
                                        b.setParent(side)
                                    if b.width() != wd or b.height() != h:
                                        b.setFixedSize(wd, h)
                                    if b.text() != txt:
                                        b.setText(txt)
                                    if b.toolTip() != tip:
                                        b.setToolTip(tip)
                                    cur = b.geometry()
                                    if cur.x() != x or cur.y() != y:
                                        b.setGeometry(x, y, wd, h)
                                    if b.isHidden():
                                        b.show()
                                    b.raise_()
                                except Exception:
                                    pass
                            n += 1
                        return n

                    try:
                        cnt = _apply_nav()
                        _u._log("nav arrows applied n=%d" % cnt)
                    except Exception as _e:
                        _u._log("nav arrows apply err %r" % (_e,))
                    if getattr(self, "_nt", None) is None:
                        nt = _QTna(app)
                        nt.setInterval(1200)
                        nt.timeout.connect(lambda: _apply_nav())
                        nt.start()
                        self._nt = nt
                        _u.__dict__["_mh_nav_timer"] = nt
                except Exception as _e:
                    try:
                        _u._log("nav arrows run err %r" % (_e,))
                    except Exception:
                        pass

        bn = _BN()
        bn.moveToThread(app.thread())
        _u.__dict__["_mh_nav_bridge"] = bn
        _QMna.invokeMethod(bn, "run", _Qtna.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s4
            _s4.modules["ui_tweak"]._log("nav arrows bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_nav_arrows_fix()
except Exception:
    pass


# ============ 去掉大屏「已上传并安装」成功弹窗 + 缩略图刷新提速 + 端口检测不卡主线程 ============
def _mh_popup_and_perf():
    try:
        import sys as _spp, json as _jpp, threading as _tjpp, socket as _skpp, time as _tpp
        # 1) 大屏上传成功弹窗静默
        for _mn, _mod in list(_spp.modules.items()):
            try:
                _cls = getattr(_mod, "LiveWindow", None)
                if _cls is None or not hasattr(_cls, "_up_ok"):
                    continue
                if getattr(_cls, "_mh_up_quiet", False):
                    continue
                _orig_up = _cls._up_ok

                def _up_quiet(self, txt, _o=_orig_up):
                    try:
                        j = _jpp.loads(txt)
                        if isinstance(j, dict) and j.get("open_ok"):
                            b = getattr(self, "b_up", None)
                            if b is not None:
                                b.setEnabled(True)
                                b.setText("⤒")
                            return
                    except Exception:
                        pass
                    return _o(self, txt)

                _cls._up_ok = _up_quiet
                _cls._mh_up_quiet = True
            except Exception:
                continue
        # 2) 小屏缩略图刷新率提高
        for _mn, _mod in list(_spp.modules.items()):
            try:
                _mw = getattr(_mod, "MainWindow", None)
                if _mw is None or not hasattr(_mw, "RATE"):
                    continue
                try:
                    _mw.RATE = max(int(getattr(_mw, "RATE", 0) or 0), 260)
                except Exception:
                    pass
                try:
                    _mw.MAX_PAR = max(int(getattr(_mw, "MAX_PAR", 0) or 0), 14)
                except Exception:
                    pass
                _pool = getattr(_mod, "POOL", None)
                if _pool is not None:
                    try:
                        _pool.setMaxThreadCount(14)
                    except Exception:
                        pass
            except Exception:
                continue
        # 3) 19520/19530 端口检测改后台缓存，不在 GUI 线程阻塞 connect
        try:
            if not getattr(_skpp, "_mh_port_cache_patch", False):
                _real_cc = _skpp.create_connection
                _cache = {19520: True, 19530: True}
                _lockp = _tjpp.Lock()

                class _Dummy:
                    def close(self):
                        pass

                def _bg_ports():
                    while True:
                        for _p in (19520, 19530):
                            try:
                                _s = _real_cc(("127.0.0.1", _p), 0.3)
                                _s.close()
                                _ok = True
                            except Exception:
                                _ok = False
                            with _lockp:
                                _cache[_p] = _ok
                        _tpp.sleep(3.0)

                _tjpp.Thread(target=_bg_ports, daemon=True, name="mh_port_cache").start()

                def _cc_fast(addr, timeout=None, source_address=None, *a, **k):
                    try:
                        if isinstance(addr, tuple) and len(addr) >= 2 and str(addr[0]) == "127.0.0.1" and int(addr[1]) in (19520, 19530) and timeout == 0.5:
                            with _lockp:
                                _ok = _cache.get(int(addr[1]), False)
                            if _ok:
                                return _Dummy()
                            raise ConnectionRefusedError("port closed (cached)")
                    except ConnectionRefusedError:
                        raise
                    except Exception:
                        pass
                    return _real_cc(addr, timeout, source_address, *a, **k)

                _skpp.create_connection = _cc_fast
                _skpp._mh_port_cache_patch = True
        except Exception:
            pass
        try:
            import sys as _s5
            _s5.modules["ui_tweak"]._log("popup quiet + tile rate raised + port check cached")
        except Exception:
            pass
    except Exception as _e:
        try:
            import sys as _s6
            _s6.modules["ui_tweak"]._log("popup/perf fix err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_popup_and_perf()
except Exception:
    pass


# ============ 打开大屏去卡顿：show 时不再同步跑全量 _scan，改为合并延迟执行 ============
def _mh_open_debounce_fix():
    try:
        import sys as _sod
        from PySide6.QtCore import QObject as _QOod, Slot as _SLod, Qt as _Qtod, QMetaObject as _QMod, QTimer as _QTod
        from PySide6.QtWidgets import QApplication as _QAod
        app = _QAod.instance()
        if app is None:
            return
        _u = _sod.modules.get("ui_tweak")

        class _BO(_QOod):
            @_SLod()
            def run(self):
                try:
                    if _u is None or getattr(_u, "_mh_scan_debounced", False):
                        return
                    orig = _u.__dict__.get("_scan")
                    if not callable(orig):
                        return
                    st = {"pending": False}

                    def _scan_later():
                        if st["pending"]:
                            return
                        st["pending"] = True

                        def _do():
                            st["pending"] = False
                            try:
                                orig()
                            except Exception:
                                pass

                        try:
                            _QTod.singleShot(180, _do)
                        except Exception:
                            _do()

                    _u.__dict__["_scan"] = _scan_later
                    _u._mh_scan_debounced = True
                    try:
                        _T = _u.__dict__.get("_T") or {}
                        t = _T.get("timer")
                        if t is not None:
                            t.setInterval(1000)
                    except Exception:
                        pass
                    try:
                        _u._log("open debounce installed: scan deferred 180ms, timer 1000ms")
                    except Exception:
                        pass
                except Exception as _e:
                    try:
                        _u._log("open debounce err %r" % (_e,))
                    except Exception:
                        pass

        bo = _BO()
        bo.moveToThread(app.thread())
        _u.__dict__["_mh_open_bridge"] = bo
        _QMod.invokeMethod(bo, "run", _Qtod.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s7
            _s7.modules["ui_tweak"]._log("open debounce bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_open_debounce_fix()
except Exception:
    pass


# ============ 回退：恢复小屏原有刷新/并发，避免抢大屏解码资源 ============
def _mh_revert_rate():
    try:
        import sys as _srr
        _u = _srr.modules.get("ui_tweak")
        for _mn, _mod in list(_srr.modules.items()):
            try:
                _mw = getattr(_mod, "MainWindow", None)
                if _mw is None or not hasattr(_mw, "RATE"):
                    continue
                try:
                    _mw.RATE = 120
                except Exception:
                    pass
                try:
                    _mw.MAX_PAR = 10
                except Exception:
                    pass
                _pool = getattr(_mod, "POOL", None)
                if _pool is not None:
                    try:
                        _pool.setMaxThreadCount(10)
                    except Exception:
                        pass
            except Exception:
                continue
        try:
            _u._log("rate reverted 120/10, pool 10")
        except Exception:
            pass
    except Exception as _e:
        try:
            import sys as _s8
            _s8.modules["ui_tweak"]._log("revert rate err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_revert_rate()
except Exception:
    pass


# ============ 进一步降低大屏卡顿：全量扫描限频，新窗口补按钮仍走轻量巡检 ============
def _mh_scan_throttle_install():
    try:
        import sys as _sst, time as _tst
        _u = _sst.modules.get("ui_tweak")
        if _u is None or getattr(_u, "_mh_scan_throttle", False):
            return
        prev = _u.__dict__.get("_scan")
        if not callable(prev):
            return
        st = {"last": 0.0}

        def _scan_slow():
            now = _tst.time()
            if now - st["last"] < 2.5:
                return
            st["last"] = now
            try:
                prev()
            except Exception:
                pass

        _u.__dict__["_scan"] = _scan_slow
        _u._mh_scan_throttle = True
        try:
            _T = _u.__dict__.get("_T") or {}
            t = _T.get("timer")
            if t is not None:
                t.setInterval(1000)
        except Exception:
            pass
        try:
            nt = _u.__dict__.get("_mh_nav_timer")
            if nt is not None:
                nt.setInterval(2500)
        except Exception:
            pass
        try:
            _u._log("scan throttle installed: full scan >=2.5s, nav 2.5s")
        except Exception:
            pass
    except Exception as _e:
        try:
            import sys as _s9
            _s9.modules["ui_tweak"]._log("scan throttle err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_revert_rate()
    _mh_scan_throttle_install()
except Exception:
    pass


# ============ 侧栏兜底：独立 GUI 定时器直接补 LiveWindow 侧栏按钮 ============
def _mh_sidebar_watchdog():
    return  # 已停用：不再反复改侧栏
    try:
        import sys as _swd
        from PySide6.QtCore import QObject as _QOwd, Slot as _SLwd, Qt as _QtWD, QMetaObject as _QMwd, QTimer as _QTwd
        from PySide6.QtWidgets import QApplication as _QAwd
        app = _QAwd.instance()
        if app is None:
            return
        _u = _swd.modules.get("ui_tweak")
        if _u is None:
            return

        class _BW(_QOwd):
            @_SLwd()
            def run(self):
                try:
                    def _fix_all(tag=""):
                        n = 0
                        for w in app.topLevelWidgets():
                            if w.__class__.__name__ != "LiveWindow":
                                continue
                            try:
                                need = (getattr(w, "b_gold", None) is None or getattr(w, "b_ip", None) is None
                                        or getattr(w, "b_rot", None) is None or str(getattr(getattr(w, "b_rot", None), "text", lambda: "")()) not in ("登录", "盒子", "起号"))
                                if not need:
                                    continue
                                w._mh_side_ready = False
                                w._mh_side_dirty = True
                                if getattr(w, "b_rot", None) is not None:
                                    _u._patch_rot_button(w)
                                    w._mh_side_ready = True
                                    w._mh_side_dirty = False
                                    n += 1
                            except Exception as _e1:
                                try:
                                    _u._log("sidebar wd one err %r" % (_e1,))
                                except Exception:
                                    pass
                        if n or tag:
                            try:
                                _u._log("sidebar watchdog fixed n=%d %s" % (n, tag))
                            except Exception:
                                pass

                    _fix_all("initial")
                    if getattr(self, "_wt", None) is None:
                        wt = _QTwd(app)
                        wt.setInterval(900)
                        wt.timeout.connect(lambda: _fix_all(""))
                        wt.start()
                        self._wt = wt
                        _u.__dict__["_mh_sidebar_watchdog_timer"] = wt
                        _u._log("sidebar watchdog timer started")
                except Exception as _e:
                    try:
                        _u._log("sidebar watchdog run err %r" % (_e,))
                    except Exception:
                        pass

        bw = _BW()
        bw.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_wd_bridge"] = bw
        _QMwd.invokeMethod(bw, "run", _QtWD.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s10
            _s10.modules["ui_tweak"]._log("sidebar watchdog bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_watchdog()
except Exception:
    pass


# ============ 强制补回当前可见大屏侧栏（即使属性存在但被隐藏/未布局） ============
def _mh_sidebar_force_restore():
    return  # 已停用：不再反复改侧栏
    try:
        import sys as _sfr
        from PySide6.QtCore import QObject as _QOfr, Slot as _SLfr, Qt as _Qtf, QMetaObject as _QMfr, QTimer as _QTfr
        from PySide6.QtWidgets import QApplication as _QAf
        app = _QAf.instance()
        if app is None:
            return
        _u = _sfr.modules.get("ui_tweak")

        class _BF(_QOfr):
            @_SLfr()
            def run(self):
                try:
                    def _force(tag=""):
                        n = 0
                        for w in app.topLevelWidgets():
                            if w.__class__.__name__ != "LiveWindow":
                                continue
                            try:
                                if not w.isVisible():
                                    continue
                                b = getattr(w, "b_rot", None)
                                if b is None:
                                    continue
                                need = (not b.isVisible()) or (str(b.text()) not in ("登录", "盒子", "起号"))
                                for attr in ("b_gold", "b_ip"):
                                    bb = getattr(w, attr, None)
                                    if bb is None or not bb.isVisible():
                                        need = True
                                if need or tag == "initial":
                                    w._mh_side_ready = False
                                    w._mh_side_dirty = True
                                    _u._patch_rot_button(w)
                                    w._mh_side_ready = True
                                    w._mh_side_dirty = False
                                    n += 1
                            except Exception as _e1:
                                try:
                                    _u._log("sidebar force one err %r" % (_e1,))
                                except Exception:
                                    pass
                        try:
                            _u._log("sidebar force fixed n=%d %s" % (n, tag))
                        except Exception:
                            pass

                    _force("initial")
                    if getattr(self, "_ft", None) is None:
                        ft = _QTfr(app)
                        ft.setInterval(1500)
                        ft.timeout.connect(lambda: _force(""))
                        ft.start()
                        self._ft = ft
                        _u.__dict__["_mh_sidebar_force_timer"] = ft
                except Exception as _e:
                    try:
                        _u._log("sidebar force run err %r" % (_e,))
                    except Exception:
                        pass

        bf = _BF()
        bf.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_force_bridge"] = bf
        _QMfr.invokeMethod(bf, "run", _Qtf.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s11
            _s11.modules["ui_tweak"]._log("sidebar force bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_force_restore()
except Exception:
    pass


# ============ 一次全量兜底：不管窗口是否在 topLevelWidgets，只要有 b_rot 就补侧栏 ============
def _mh_sidebar_deep_restore():
    return  # 已停用：不再反复改侧栏
    try:
        import sys as _sdr
        from PySide6.QtCore import QObject as _QOdr, Slot as _SLdr, Qt as _Qtdr, QMetaObject as _QMdr, QTimer as _QTdr
        from PySide6.QtWidgets import QApplication as _QAdr
        app = _QAdr.instance()
        if app is None:
            return
        _u = _sdr.modules.get("ui_tweak")

        class _BD(_QOdr):
            @_SLdr()
            def run(self):
                try:
                    def _deep(tag=""):
                        seen = set()
                        n = 0
                        try:
                            ws = list(app.topLevelWidgets()) + list(app.allWidgets())
                        except Exception:
                            ws = []
                        for w in ws:
                            try:
                                if id(w) in seen:
                                    continue
                                seen.add(id(w))
                                if not hasattr(w, "b_rot") or getattr(w, "b_rot", None) is None:
                                    continue
                                if not hasattr(w, "b_gold") and not hasattr(w, "b_lock"):
                                    continue
                                need = tag == "initial"
                                b = getattr(w, "b_rot", None)
                                if b is not None and (not b.isVisible() or str(b.text()) not in ("登录", "盒子", "起号")):
                                    need = True
                                for attr in ("b_gold", "b_ip"):
                                    bb = getattr(w, attr, None)
                                    if bb is None or not bb.isVisible():
                                        need = True
                                if need:
                                    w._mh_side_ready = False
                                    w._mh_side_dirty = True
                                    _u._patch_rot_button(w)
                                    w._mh_side_ready = True
                                    w._mh_side_dirty = False
                                    n += 1
                            except Exception as _e1:
                                try:
                                    _u._log("sidebar deep one err %r" % (_e1,))
                                except Exception:
                                    pass
                        try:
                            _u._log("sidebar deep fixed n=%d %s" % (n, tag))
                        except Exception:
                            pass

                    _deep("initial")
                    if getattr(self, "_dt", None) is None:
                        dt = _QTdr(app)
                        dt.setInterval(5000)
                        dt.timeout.connect(lambda: _deep(""))
                        dt.start()
                        self._dt = dt
                        _u.__dict__["_mh_sidebar_deep_timer"] = dt
                except Exception as _e:
                    try:
                        _u._log("sidebar deep run err %r" % (_e,))
                    except Exception:
                        pass

        bd = _BD()
        bd.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_deep_bridge"] = bd
        _QMdr.invokeMethod(bd, "run", _Qtdr.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s12
            _s12.modules["ui_tweak"]._log("sidebar deep bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_deep_restore()
except Exception:
    pass


# ============ 撤掉所有额外的侧栏兜底定时器，恢复只由原巡检维护 ============
def _mh_stop_extra_sidebar_timers():
    try:
        import sys as _sx
        _u = _sx.modules.get("ui_tweak")
        names = ("_mh_sidebar_watchdog_timer", "_mh_sidebar_force_timer", "_mh_sidebar_deep_timer")
        for nm in names:
            try:
                t = _u.__dict__.get(nm)
                if t is not None:
                    try:
                        t.stop()
                        t.timeout.disconnect()
                        t.deleteLater()
                    except Exception:
                        pass
                    _u.__dict__[nm] = None
            except Exception:
                pass
        for nm in ("_mh_sidebar_bridge", "_mh_sidebar_wd_bridge", "_mh_sidebar_force_bridge", "_mh_sidebar_deep_bridge"):
            try:
                _u.__dict__[nm] = None
            except Exception:
                pass
        try:
            _u._log("extra sidebar watchdog timers stopped")
        except Exception:
            pass
    except Exception as _e:
        try:
            import sys as _sx2
            _sx2.modules["ui_tweak"]._log("stop sidebar timers err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_stop_extra_sidebar_timers()
except Exception:
    pass


# ============ 一次性补回侧栏按钮（不装任何定时器，不反复改） ============
def _mh_sidebar_once():
    try:
        import sys as _so
        from PySide6.QtCore import QObject as _QOo, Slot as _SLo, Qt as _Qto, QMetaObject as _QMo
        from PySide6.QtWidgets import QApplication as _QAo
        app = _QAo.instance()
        if app is None:
            return
        _u = _so.modules.get("ui_tweak")

        class _BOnce(_QOo):
            @_SLo()
            def run(self):
                n = 0
                try:
                    for w in app.topLevelWidgets():
                        if w.__class__.__name__ != "LiveWindow":
                            continue
                        try:
                            if getattr(w, "b_rot", None) is None:
                                continue
                            w._mh_side_ready = False
                            w._mh_side_dirty = True
                            _u._patch_rot_button(w)
                            w._mh_side_ready = True
                            w._mh_side_dirty = False
                            n += 1
                        except Exception as _e1:
                            try:
                                _u._log("sidebar once one err %r" % (_e1,))
                            except Exception:
                                pass
                    _u._log("sidebar once restored n=%d" % n)
                except Exception as _e:
                    try:
                        _u._log("sidebar once err %r" % (_e,))
                    except Exception:
                        pass

        b = _BOnce()
        b.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_once_bridge"] = b
        _QMo.invokeMethod(b, "run", _Qto.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s13
            _s13.modules["ui_tweak"]._log("sidebar once bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_once()
except Exception:
    pass


# ============ 一次性补回所有窗口（含非顶层/后台窗口）的侧栏功能按钮 ============
def _mh_sidebar_once_all():
    try:
        import sys as _soa
        from PySide6.QtCore import QObject as _QOa2, Slot as _SLa2, Qt as _Qta2, QMetaObject as _QMa2
        from PySide6.QtWidgets import QApplication as _QAa2
        app = _QAa2.instance()
        if app is None:
            return
        _u = _soa.modules.get("ui_tweak")

        class _BA(_QOa2):
            @_SLa2()
            def run(self):
                n = 0
                seen = set()
                try:
                    for w in list(app.topLevelWidgets()) + list(app.allWidgets()):
                        try:
                            if id(w) in seen:
                                continue
                            seen.add(id(w))
                            if getattr(w, "b_rot", None) is None or getattr(w, "b_lock", None) is None:
                                continue
                            w._mh_side_ready = False
                            w._mh_side_dirty = True
                            _u._patch_rot_button(w)
                            w._mh_side_ready = True
                            w._mh_side_dirty = False
                            n += 1
                        except Exception as _e1:
                            try:
                                _u._log("sidebar all one err %r" % (_e1,))
                            except Exception:
                                pass
                    _u._log("sidebar all restored n=%d" % n)
                except Exception as _e:
                    try:
                        _u._log("sidebar all err %r" % (_e,))
                    except Exception:
                        pass

        b = _BA()
        b.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_all_bridge"] = b
        _QMa2.invokeMethod(b, "run", _Qta2.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s14
            _s14.modules["ui_tweak"]._log("sidebar all bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_once_all()
except Exception:
    pass


# ============ 新开大屏才补一次侧栏（已补过的不动） ============
def _mh_sidebar_new_only():
    try:
        import sys as _sn
        from PySide6.QtCore import QObject as _QOn, Slot as _SLn, Qt as _Qtn, QMetaObject as _QMn, QTimer as _QTn
        from PySide6.QtWidgets import QApplication as _QAn
        app = _QAn.instance()
        if app is None:
            return
        _u = _sn.modules.get("ui_tweak")
        if _u is None:
            return

        class _BN2(_QOn):
            @_SLn()
            def run(self):
                def _chk():
                    for w in app.topLevelWidgets():
                        if w.__class__.__name__ != "LiveWindow":
                            continue
                        try:
                            b = getattr(w, "b_rot", None)
                            if b is None:
                                continue
                            missing = (getattr(w, "b_gold", None) is None or getattr(w, "b_ip", None) is None
                                       or getattr(w, "b_mode", None) is None
                                       or str(b.text()) not in ("登录", "盒子", "起号"))
                            if not missing:
                                continue
                            w._mh_side_ready = False
                            w._mh_side_dirty = True
                            _u._patch_rot_button(w)
                            w._mh_side_ready = True
                            w._mh_side_dirty = False
                            try:
                                _u._log("sidebar new fixed dev=%s" % _u._live_dev_no(w))
                            except Exception:
                                pass
                        except Exception:
                            pass

                _chk()
                if getattr(self, "_nt2", None) is None:
                    t = _QTn(app)
                    t.setInterval(1200)
                    t.timeout.connect(_chk)
                    t.start()
                    self._nt2 = t
                    _u.__dict__["_mh_sidebar_new_timer"] = t
                    _u._log("sidebar new-window fix timer started")

        bn = _BN2()
        bn.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_new_bridge"] = bn
        _QMn.invokeMethod(bn, "run", _Qtn.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s15
            _s15.modules["ui_tweak"]._log("sidebar new bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_new_only()
except Exception:
    pass


# ============ 停止重复补丁，只给真正新开的窗口补一次 ============
def _mh_sidebar_new_fix2():
    try:
        import sys as _sx
        from PySide6.QtCore import QObject as _QOx, Slot as _SLx, Qt as _Qtx, QMetaObject as _QMx, QTimer as _QTx
        from PySide6.QtWidgets import QApplication as _QAx
        app = _QAx.instance()
        if app is None:
            return
        _u = _sx.modules.get("ui_tweak")
        if _u is None:
            return

        class _BX(_QOx):
            @_SLx()
            def run(self):
                for nm in ("_mh_sidebar_new_timer", "_mh_nav_timer"):
                    t = _u.__dict__.get(nm)
                    if t is not None:
                        try:
                            t.stop()
                        except Exception:
                            pass
                for w in app.topLevelWidgets():
                    if w.__class__.__name__ == "LiveWindow":
                        try:
                            w._mh_sidebar_new_seen = True
                        except Exception:
                            pass

                def _chk():
                    for w in app.topLevelWidgets():
                        if w.__class__.__name__ != "LiveWindow":
                            continue
                        try:
                            if getattr(w, "_mh_sidebar_new_seen", False):
                                continue
                            b = getattr(w, "b_rot", None)
                            if b is None:
                                continue
                            w._mh_sidebar_new_seen = True
                            w._mh_side_ready = False
                            w._mh_side_dirty = True
                            _u._patch_rot_button(w)
                            w._mh_side_ready = True
                            w._mh_side_dirty = False
                            try:
                                _u._log("sidebar new2 patched dev=%s" % (getattr(w, "dev", {}) or {}).get("no", "?"))
                            except Exception:
                                pass
                        except Exception:
                            pass

                _chk()
                t2 = _QTx(app)
                t2.setInterval(900)
                t2.timeout.connect(_chk)
                t2.start()
                _u.__dict__["_mh_sidebar_new2_timer"] = t2
                _u._log("sidebar new2 timer started")

        bx = _BX()
        bx.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_new2_bridge"] = bx
        _QMx.invokeMethod(bx, "run", _Qtx.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s16
            _s16.modules["ui_tweak"]._log("sidebar new2 bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_new_fix2()
except Exception:
    pass


# ============ 补回侧栏「号」「IP」按钮（只补缺失，不重建已有） ============
def _mh_ensure_coin_ip(w, _u):
    from PySide6.QtCore import Qt as _Qtci
    from PySide6.QtWidgets import QPushButton as _QPci, QWidget as _QWci, QHBoxLayout as _QHci
    btn = getattr(w, "b_home", None)
    if btn is None:
        return 0
    CSZ = _u.SIZE - 4
    side = getattr(w, "_side", None) or btn.parentWidget() or w
    made = 0
    cb = getattr(w, "b_gold", None)
    if not isinstance(cb, _QPci):
        cb = _QPci(side)
        cb.setObjectName("b_gold")
        cb.setCursor(_Qtci.PointingHandCursor)
        cb.setFixedSize(CSZ, CSZ)
        cb.setToolTip("打开这台设备的绑定数据")
        cb.clicked.connect(lambda _=False, ww=w: _u._open_bind_for(ww))
        w.b_gold = cb
        cb.setText("号")
        _u._smooth_paint_btn(cb, "#ff3b30", "#ff5b52", "#e0342a", "#ffffff", 12, None)
        cb.show(); cb.raise_()
        made += 1
        _u._log("coin added dev=%s" % _u._live_dev_no(w))
    ib = getattr(w, "b_ip", None)
    if not isinstance(ib, _QPci):
        ib = _QPci("IP", side)
        ib.setObjectName("b_ip")
        ib.setCursor(_Qtci.PointingHandCursor)
        ib.setFixedSize(CSZ, CSZ)
        ib.setToolTip("打开该窗口对应线路的小卡片（线路名 / 启用断开 / 改IP）")
        ib.clicked.connect(lambda _=False, ww=w, bb=ib: _u._live_ip_clicked(ww, bb))
        w.b_ip = ib
        _u._smooth_paint_btn(ib, "#ff3b30", "#ff5b52", "#e0342a", "#ffffff", 12, None)
        ib.show(); ib.raise_()
        made += 1
        _u._log("ip button added dev=%s" % _u._live_dev_no(w))
    lay = side.layout() if side is not None else None
    grow = getattr(w, "b_gold_row", None)
    if grow is None or not isinstance(grow, _QWci):
        grow = _QWci(side)
        grow.setObjectName("b_gold_row")
        grow.setStyleSheet("QWidget#b_gold_row{background:transparent;}")
        gl = _QHci(grow)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(2)
        w.b_gold_row = grow
    gl = grow.layout()
    if gl is None:
        gl = _QHci(grow)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(2)
    for _gb in (cb, ib):
        if _gb.parent() is not grow:
            if lay is not None and lay.indexOf(_gb) >= 0:
                try:
                    lay.removeWidget(_gb)
                except Exception:
                    pass
            _gb.setParent(grow)
        if gl.indexOf(_gb) < 0:
            gl.addWidget(_gb, 0, _Qtci.AlignHCenter)
        if _gb.width() != CSZ or _gb.height() != CSZ:
            _gb.setFixedSize(CSZ, CSZ)
        _gb.show()
    _gw = CSZ * 2 + 2
    if grow.width() != _gw or grow.height() != CSZ:
        grow.setFixedSize(_gw, CSZ)
    if lay is not None and lay.indexOf(grow) < 0:
        try:
            idx = lay.indexOf(btn)
            if idx >= 0:
                lay.insertWidget(idx + 1, grow, 0, _Qtci.AlignHCenter)
            else:
                lay.addWidget(grow, 0, _Qtci.AlignHCenter)
        except Exception:
            pass
    grow.show(); grow.raise_()
    return made


def _mh_sidebar_new_fix3():
    try:
        import sys as _sy
        from PySide6.QtCore import QObject as _QOy, Slot as _SLy, Qt as _Qty, QMetaObject as _QMy, QTimer as _QTy
        from PySide6.QtWidgets import QApplication as _QAy
        app = _QAy.instance()
        _u = _sy.modules.get("ui_tweak")
        if app is None or _u is None:
            return

        class _BY(_QOy):
            @_SLy()
            def run(self):
                old = _u.__dict__.get("_mh_sidebar_new2_timer")
                if old is not None:
                    try:
                        old.stop()
                    except Exception:
                        pass

                def _chk():
                    for w in app.topLevelWidgets():
                        if w.__class__.__name__ != "LiveWindow":
                            continue
                        try:
                            if not getattr(w, "_mh_sidebar_new_seen", False):
                                b = getattr(w, "b_rot", None)
                                if b is None:
                                    continue
                                w._mh_sidebar_new_seen = True
                                w._mh_side_ready = False
                                w._mh_side_dirty = True
                                _u._patch_rot_button(w)
                                w._mh_side_ready = True
                                w._mh_side_dirty = False
                            _mh_ensure_coin_ip(w, _u)
                        except Exception as _e2:
                            try:
                                _u._log("sidebar new3 one err %r" % (_e2,))
                            except Exception:
                                pass

                _chk()
                t3 = _QTy(app)
                t3.setInterval(1200)
                t3.timeout.connect(_chk)
                t3.start()
                _u.__dict__["_mh_sidebar_new3_timer"] = t3
                _u._log("sidebar new3 timer started")

        by = _BY()
        by.moveToThread(app.thread())
        _u.__dict__["_mh_sidebar_new3_bridge"] = by
        _QMy.invokeMethod(by, "run", _Qty.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s17
            _s17.modules["ui_tweak"]._log("sidebar new3 bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_sidebar_new_fix3()
except Exception:
    pass


# ============ 重新挂上「上一台 / 下一台」箭头（放在所有停定时器补丁之后） ============
try:
    _mh_nav_arrows_fix()
except Exception:
    pass


# ============ 上一台/下一台箭头：常驻轻量重排（放在最后，不被前面的停表影响） ============
def _mh_nav_fix_final():
    try:
        import sys as _sz
        from PySide6.QtCore import QObject as _QOz, Slot as _SLz, Qt as _Qtz, QMetaObject as _QMz, QTimer as _QTz
        from PySide6.QtWidgets import QApplication as _QAz
        app = _QAz.instance()
        _u = _sz.modules.get("ui_tweak")
        if app is None or _u is None:
            return

        class _BZ(_QOz):
            @_SLz()
            def run(self):
                old = _u.__dict__.get("_mh_nav2_timer")
                if old is not None:
                    try:
                        old.stop()
                    except Exception:
                        pass

                def _place():
                    n = 0
                    for w in app.topLevelWidgets():
                        if w.__class__.__name__ != "LiveWindow":
                            continue
                        lock = getattr(w, "b_lock", None)
                        if lock is None:
                            continue
                        prev = getattr(w, "b_prev", None)
                        nxt = getattr(w, "b_next", None)
                        if prev is None or nxt is None:
                            continue
                        side = getattr(w, "_side", None) or lock.parentWidget()
                        if side is None:
                            continue
                        try:
                            lay = side.layout()
                            if lay is not None:
                                for b in (prev, nxt):
                                    if lay.indexOf(b) >= 0:
                                        lay.removeWidget(b)
                        except Exception:
                            pass
                        g = lock.geometry()
                        h = g.height() if g.height() > 10 else 28
                        y = g.y()
                        wd = 24
                        for b, x, txt, tip in ((prev, 2, "◀", "上一台"),
                                               (nxt, max(0, side.width() - wd - 2), "▶", "下一台")):
                            try:
                                if b.parentWidget() is not side:
                                    b.setParent(side)
                                if b.width() != wd or b.height() != h:
                                    b.setFixedSize(wd, h)
                                if b.text() != txt:
                                    b.setText(txt)
                                if b.toolTip() != tip:
                                    b.setToolTip(tip)
                                cur = b.geometry()
                                if cur.x() != x or cur.y() != y:
                                    b.setGeometry(x, y, wd, h)
                                if b.isHidden():
                                    b.show()
                                b.raise_()
                            except Exception:
                                pass
                        n += 1
                    return n

                c = _place()
                t = _QTz(app)
                t.setInterval(1500)
                t.timeout.connect(lambda: _place())
                t.start()
                _u.__dict__["_mh_nav2_timer"] = t
                _u._log("nav final timer started n=%d" % c)

        bz = _BZ()
        bz.moveToThread(app.thread())
        _u.__dict__["_mh_nav2_bridge"] = bz
        _QMz.invokeMethod(bz, "run", _Qtz.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s18
            _s18.modules["ui_tweak"]._log("nav final bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_nav_fix_final()
except Exception:
    pass


# ============ 主界面「批量上传」前加「批量重启」（勾选窗口弹窗） ============
def _mh_batch_reboot_patch():
    try:
        import sys as _sb
        from PySide6.QtCore import QObject as _QOb, Slot as _SLb, Qt as _Qtb, QMetaObject as _QMb, QTimer as _QTb
        from PySide6.QtWidgets import QApplication as _QAb
        app = _QAb.instance()
        if app is None:
            return

        class _BB(_QOb):
            @_SLb()
            def run(self):
                from PySide6.QtWidgets import (QPushButton, QDialog, QVBoxLayout, QHBoxLayout,
                                               QCheckBox, QLabel, QScrollArea, QWidget, QMessageBox)
                import threading as _thb, json as _jb, urllib.request as _ub

                def _send_reboot(dev):
                    host = str(dev.get("host") or "")
                    try:
                        port = _api_pick(host, dev.get("api"))
                    except Exception:
                        port = 4399
                    if not host:
                        return False, "无 host"
                    msg = ""
                    for cmd in ("reboot", "restart", "reboot_device"):
                        try:
                            body = _jb.dumps({"cmd": cmd}).encode()
                            req = _ub.Request("http://%s:%d/api/command" % (host, port), data=body,
                                              headers={"Content-Type": "application/json"})
                            with _ub.urlopen(req, timeout=6) as r:
                                txt = r.read().decode("utf-8", "ignore")
                            if "Unknown command" in txt or "not found" in txt:
                                msg = txt
                                continue
                            return True, txt[:200]
                        except Exception as ex:
                            msg = str(ex)
                    return False, msg

                def _open_dialog(mw):
                    try:
                        dlg = QDialog(mw)
                        dlg.setWindowTitle("勾选重启窗口")
                        dlg.resize(360, 520)
                        root = QVBoxLayout(dlg)
                        tip = QLabel("勾选要重启的窗口：")
                        root.addWidget(tip)
                        hb = QHBoxLayout()
                        b_all = QPushButton("全选")
                        b_none = QPushButton("全不选")
                        hb.addWidget(b_all); hb.addWidget(b_none); root.addLayout(hb)
                        sc = QScrollArea(dlg)
                        sc.setWidgetResizable(True)
                        box = QWidget(); vl = QVBoxLayout(box)
                        try:
                            devs = list(mw.filtered())
                        except Exception:
                            devs = []
                        try:
                            sel = set(mw.selected())
                        except Exception:
                            sel = set()
                        checks = []
                        for d in devs:
                            try:
                                k = mw.key_of(d)
                                name = str(d.get("name") or d.get("host") or k)
                                host = str(d.get("host") or "")
                                lb = (name + "  " + host).strip()
                                c = QCheckBox(lb)
                                c._dev = d
                                c.setChecked(k in sel)
                                vl.addWidget(c)
                                checks.append(c)
                            except Exception:
                                pass
                        vl.addStretch(1)
                        sc.setWidget(box)
                        root.addWidget(sc, 1)
                        br = QHBoxLayout()
                        okb = QPushButton("确定重启")
                        cancel = QPushButton("取消")
                        br.addStretch(1); br.addWidget(okb); br.addWidget(cancel); root.addLayout(br)

                        def _all():
                            for c in checks: c.setChecked(True)

                        def _none():
                            for c in checks: c.setChecked(False)

                        def _do():
                            picked = [c._dev for c in checks if c.isChecked()]
                            if not picked:
                                QMessageBox.information(dlg, "批量重启", "先勾选要重启的窗口。")
                                return
                            dlg.accept()
                            try:
                                mw.notify("批量重启", "正在发送重启指令… %d 台" % len(picked))
                            except Exception:
                                pass

                            def _work():
                                okn = 0
                                fails = []
                                for d in picked:
                                    ok, msg = _send_reboot(d)
                                    if ok:
                                        okn += 1
                                    else:
                                        fails.append(str(d.get("name") or d.get("host") or "?") + ": " + str(msg)[:60])
                                txt = "批量重启完成 · 成功 %d/%d" % (okn, len(picked))
                                if fails:
                                    txt += "\n失败：" + "；".join(fails[:6])
                                try:
                                    QMetaObject.invokeMethod(mw, "_mh_batch_reboot_done", Qt.QueuedConnection,
                                                             __import__("PySide6.QtCore", fromlist=["Q_ARG"]).Q_ARG(str, txt)) if False else None
                                except Exception:
                                    pass
                                # 用 QTimer 在 GUI 线程弹通知
                                try:
                                    QTimer.singleShot(0, lambda: mw.notify("批量重启", txt))
                                except Exception:
                                    pass

                            _thb.Thread(target=_work, daemon=True).start()

                        b_all.clicked.connect(_all)
                        b_none.clicked.connect(_none)
                        okb.clicked.connect(_do)
                        cancel.clicked.connect(dlg.reject)
                        dlg.exec()
                    except Exception as e:
                        try:
                            mw.notify("批量重启", "打开弹窗失败：%s" % e)
                        except Exception:
                            pass

                def _inject():
                    n = 0
                    for w in app.topLevelWidgets():
                        try:
                            if getattr(w, "_mh_batch_reboot_btn", None) is not None:
                                continue
                            up = None
                            for b in w.findChildren(QPushButton):
                                if str(b.text()).strip() == "批量上传":
                                    up = b
                                    break
                            if up is None:
                                continue
                            btn = QPushButton("批量重启", up.parentWidget())
                            btn.setObjectName("mh_batch_reboot")
                            btn.setFixedHeight(32)
                            btn.setCursor(Qt.PointingHandCursor)
                            btn.setToolTip("勾选要重启的窗口并批量发送重启指令")
                            lay = up.parentWidget().layout() if up.parentWidget() is not None else None
                            if lay is not None:
                                idx = lay.indexOf(up)
                                if idx >= 0:
                                    lay.insertWidget(idx, btn)
                                else:
                                    lay.addWidget(btn)
                            else:
                                btn.move(max(0, up.x() - 90), up.y())
                                btn.show()
                            btn.clicked.connect(lambda _=False, ww=w: _open_dialog(ww))
                            w._mh_batch_reboot_btn = btn
                            n += 1
                            try:
                                _sb.modules["ui_tweak"]._log("batch reboot button inserted")
                            except Exception:
                                pass
                        except Exception:
                            pass
                    return n

                _inject()
                t = _QTb(app)
                t.setInterval(2500)
                t.timeout.connect(_inject)
                t.start()
                _sb.modules["ui_tweak"].__dict__["_mh_batch_reboot_timer"] = t

        bb = _BB()
        bb.moveToThread(app.thread())
        _sb.modules["ui_tweak"].__dict__["_mh_batch_reboot_bridge"] = bb
        _QMb.invokeMethod(bb, "run", _Qtb.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s19
            _s19.modules["ui_tweak"]._log("batch reboot bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_batch_reboot_patch()
except Exception:
    pass


# ============ 批量重启按钮注入（诊断并直接按文字包含匹配） ============
def _mh_batch_reboot_patch2():
    try:
        import sys as _sc
        from PySide6.QtCore import QObject as _QOc, Slot as _SLc, Qt as _Qtc, QMetaObject as _QMc, QTimer as _QTc
        from PySide6.QtWidgets import QApplication as _QAc, QPushButton as _QPc
        app = _QAc.instance()
        _u = _sc.modules.get("ui_tweak")
        if app is None or _u is None:
            return

        class _BC(_QOc):
            @_SLc()
            def run(self):
                txts = []
                for w in app.topLevelWidgets():
                    for b in w.findChildren(_QPc):
                        t = str(b.text()).strip()
                        if "上传" in t or "批量" in t:
                            txts.append(w.__class__.__name__ + ":" + t)
                _u._log("batch reboot diag " + " | ".join(txts[:20]))
                for w in app.topLevelWidgets():
                    if getattr(w, "_mh_batch_reboot_btn", None) is not None:
                        continue
                    up = None
                    for b in w.findChildren(_QPc):
                        if "批量上传" in str(b.text()):
                            up = b
                            break
                    if up is None:
                        continue
                    btn = _QPc("批量重启", up.parentWidget())
                    btn.setFixedHeight(32)
                    btn.setCursor(_Qtc.PointingHandCursor)
                    btn.setToolTip("勾选要重启的窗口并批量发送重启指令")
                    par = up.parentWidget()
                    lay = par.layout() if par is not None else None
                    if lay is not None:
                        idx = lay.indexOf(up)
                        if idx >= 0:
                            lay.insertWidget(idx, btn)
                        else:
                            lay.addWidget(btn)
                    bn = getattr(w, "_mh_batch_reboot_fn", None)
                    if bn is not None:
                        btn.clicked.connect(lambda _=False, f=bn: f())
                    w._mh_batch_reboot_btn = btn
                    _u._log("batch reboot2 inserted into " + w.__class__.__name__)

        bc = _BC()
        bc.moveToThread(app.thread())
        _u.__dict__["_mh_batch_reboot2_bridge"] = bc
        _QMc.invokeMethod(bc, "run", _Qtc.QueuedConnection)
    except Exception as _e:
        try:
            _u._log("batch reboot2 err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_batch_reboot_patch2()
except Exception:
    pass


# ============ 批量重启按钮：清理重复项，只保留一个，并绑定勾选窗口弹窗 ============
def _mh_batch_reboot_patch3():
    try:
        import sys as _sd
        from PySide6.QtCore import QObject as _QOd, Slot as _SLd, Qt as _Qtd, QMetaObject as _QMd, QTimer as _QTd, Signal as _Sig
        from PySide6.QtWidgets import (QApplication as _QAd, QPushButton as _QPd, QDialog as _QDd,
                                       QVBoxLayout as _QVd, QHBoxLayout as _QHd, QCheckBox as _QCd,
                                       QLabel as _QLd, QScrollArea as _QSd, QWidget as _QWd, QMessageBox as _QMbd)
        app = _QAd.instance()
        _u = _sd.modules.get("ui_tweak")
        if app is None or _u is None:
            return

        class _Bridge(_QOd):
            @_SLd()
            def run(self):
                import threading as _thd, json as _jd, urllib.request as _ud

                class _SigBox(_QOd):
                    sig = _Sig(str)

                def _send(dev):
                    host = str(dev.get("host") or "")
                    try:
                        port = _api_pick(host, dev.get("api"))
                    except Exception:
                        port = 4399
                    if not host:
                        return False, "无 host"
                    msg = ""
                    for cmd in ("reboot", "restart", "reboot_device"):
                        try:
                            body = _jd.dumps({"cmd": cmd}).encode()
                            req = _ud.Request("http://%s:%d/api/command" % (host, port), data=body,
                                              headers={"Content-Type": "application/json"})
                            with _ud.urlopen(req, timeout=6) as r:
                                txt = r.read().decode("utf-8", "ignore")
                            if "Unknown command" in txt or "not found" in txt:
                                msg = txt
                                continue
                            return True, txt[:200]
                        except Exception as ex:
                            msg = str(ex)
                    return False, msg

                def _open_dialog(mw):
                    dlg = _QDd(mw)
                    dlg.setWindowTitle("勾选重启窗口")
                    dlg.resize(380, 540)
                    root = _QVd(dlg)
                    root.addWidget(_QLd("勾选要重启的窗口："))
                    hb = _QHd()
                    b_all = _QPd("全选"); b_none = _QPd("全不选")
                    hb.addWidget(b_all); hb.addWidget(b_none); root.addLayout(hb)
                    sc = _QSd(dlg); sc.setWidgetResizable(True)
                    box = _QWd(); vl = _QVd(box)
                    try:
                        devs = list(mw.filtered())
                    except Exception:
                        devs = []
                    try:
                        sel = set(mw.selected())
                    except Exception:
                        sel = set()
                    checks = []
                    for d in devs:
                        try:
                            k = mw.key_of(d)
                            name = str(d.get("name") or d.get("host") or k)
                            host = str(d.get("host") or "")
                            c = _QCd((name + "  " + host).strip())
                            c._dev = d
                            c.setChecked(k in sel)
                            vl.addWidget(c)
                            checks.append(c)
                        except Exception:
                            pass
                    vl.addStretch(1)
                    sc.setWidget(box); root.addWidget(sc, 1)
                    br = _QHd(); okb = _QPd("确定重启"); cancel = _QPd("取消")
                    br.addStretch(1); br.addWidget(okb); br.addWidget(cancel); root.addLayout(br)
                    b_all.clicked.connect(lambda: [c.setChecked(True) for c in checks])
                    b_none.clicked.connect(lambda: [c.setChecked(False) for c in checks])

                    sigbox = _SigBox()
                    def _done(txt):
                        try:
                            mw.notify("批量重启", txt)
                        except Exception:
                            pass
                    sigbox.sig.connect(_done)

                    def _do():
                        picked = [c._dev for c in checks if c.isChecked()]
                        if not picked:
                            _QMbd.information(dlg, "批量重启", "先勾选要重启的窗口。")
                            return
                        dlg.accept()
                        try:
                            mw.notify("批量重启", "正在发送重启指令… %d 台" % len(picked))
                        except Exception:
                            pass

                        def _work():
                            okn = 0; fails = []
                            for d in picked:
                                ok, msg = _send(d)
                                if ok:
                                    okn += 1
                                else:
                                    fails.append(str(d.get("name") or d.get("host") or "?") + ": " + str(msg)[:60])
                            txt = "批量重启完成 · 成功 %d/%d" % (okn, len(picked))
                            if fails:
                                txt += "\n失败：" + "；".join(fails[:6])
                            try:
                                sigbox.sig.emit(txt)
                            except Exception:
                                pass

                        _thd.Thread(target=_work, daemon=True).start()

                    okb.clicked.connect(_do)
                    cancel.clicked.connect(dlg.reject)
                    dlg.exec()

                def _inject():
                    n = 0
                    for w in app.topLevelWidgets():
                        try:
                            up = None
                            for b in w.findChildren(_QPd):
                                if "批量上传" in str(b.text()):
                                    up = b
                                    break
                            if up is None:
                                continue
                            par = up.parentWidget()
                            lay = par.layout() if par is not None else None
                            if lay is None:
                                continue
                            # 清理同一工具条里重复的批量重启
                            for i in range(lay.count() - 1, -1, -1):
                                it = lay.itemAt(i)
                                wb = it.widget() if it is not None else None
                                if isinstance(wb, _QPd) and str(wb.text()).strip() == "批量重启":
                                    if wb is getattr(w, "_mh_batch_top_ok", None):
                                        continue
                                    lay.removeWidget(wb)
                                    wb.setParent(None)
                                    wb.deleteLater()
                            ok = getattr(w, "_mh_batch_top_ok", None)
                            if ok is None:
                                ok = _QPd("批量重启", par)
                                ok.setFixedHeight(32)
                                ok.setCursor(_Qtd.PointingHandCursor)
                                ok.setToolTip("勾选要重启的窗口并批量发送重启指令")
                                ok.clicked.connect(lambda _=False, ww=w: _open_dialog(ww))
                                w._mh_batch_top_ok = ok
                            idx = lay.indexOf(up)
                            if idx >= 0:
                                lay.insertWidget(idx, ok)
                            else:
                                lay.addWidget(ok)
                            ok.show()
                            n += 1
                        except Exception as _e1:
                            try:
                                _u._log("batch reboot3 one err %r" % (_e1,))
                            except Exception:
                                pass
                    return n

                _inject()
                oldt = _u.__dict__.get("_mh_batch_top_timer")
                if oldt is not None:
                    try:
                        oldt.stop()
                    except Exception:
                        pass
                t = _QTd(app)
                t.setInterval(2000)
                t.timeout.connect(lambda: _inject())
                t.start()
                _u.__dict__["_mh_batch_top_timer"] = t
                _u._log("batch reboot3 ready")

        br = _Bridge()
        br.moveToThread(app.thread())
        _u.__dict__["_mh_batch_reboot3_bridge"] = br
        _QMd.invokeMethod(br, "run", _Qtd.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s20
            _s20.modules["ui_tweak"]._log("batch reboot3 bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_batch_reboot_patch3()
except Exception:
    pass


# ============ 批量重启按钮：不再弹窗，直接重启主界面已勾选的窗口 ============
def _mh_batch_reboot_direct():
    try:
        import sys as _se
        from PySide6.QtCore import QObject as _QOe, Slot as _SLe, Qt as _Qte, QMetaObject as _QMe, QTimer as _QTe, Signal as _Sige
        from PySide6.QtWidgets import QApplication as _QAe, QPushButton as _QPe
        app = _QAe.instance()
        _u = _se.modules.get("ui_tweak")
        if app is None or _u is None:
            return

        class _BE(_QOe):
            @_SLe()
            def run(self):
                import threading as _the, json as _je, urllib.request as _ue

                class _SigBox(_QOe):
                    sig = _Sige(str)

                def _send(dev):
                    host = str(dev.get("host") or "")
                    try:
                        port = _api_pick(host, dev.get("api"))
                    except Exception:
                        port = 4399
                    if not host:
                        return False, "无 host"
                    msg = ""
                    for cmd in ("reboot", "restart", "reboot_device"):
                        try:
                            body = _je.dumps({"cmd": cmd}).encode()
                            req = _ue.Request("http://%s:%d/api/command" % (host, port), data=body,
                                              headers={"Content-Type": "application/json"})
                            with _ue.urlopen(req, timeout=6) as r:
                                txt = r.read().decode("utf-8", "ignore")
                            if "Unknown command" in txt or "not found" in txt:
                                msg = txt
                                continue
                            return True, txt[:200]
                        except Exception as ex:
                            msg = str(ex)
                    return False, msg

                def _direct_reboot(mw):
                    try:
                        keys = set(mw.selected())
                        devs = [d for d in mw.filtered() if mw.key_of(d) in keys]
                    except Exception:
                        devs = []
                    if not devs:
                        try:
                            mw.notify("批量重启", "先勾选要重启的窗口。")
                        except Exception:
                            pass
                        return
                    try:
                        mw.notify("批量重启", "正在发送重启指令… %d 台" % len(devs))
                    except Exception:
                        pass
                    sb = _SigBox()
                    def _done(txt):
                        try:
                            mw.notify("批量重启", txt)
                        except Exception:
                            pass
                    sb.sig.connect(_done)

                    def _work():
                        okn = 0; fails = []
                        for d in devs:
                            ok, msg = _send(d)
                            if ok:
                                okn += 1
                            else:
                                fails.append(str(d.get("name") or d.get("host") or "?") + ": " + str(msg)[:60])
                        txt = "批量重启完成 · 成功 %d/%d" % (okn, len(devs))
                        if fails:
                            txt += "\n失败：" + "；".join(fails[:6])
                        try:
                            sb.sig.emit(txt)
                        except Exception:
                            pass

                    _the.Thread(target=_work, daemon=True).start()

                def _wire():
                    for w in app.topLevelWidgets():
                        try:
                            up = None
                            for b in w.findChildren(_QPe):
                                if "批量上传" in str(b.text()):
                                    up = b
                                    break
                            if up is None:
                                continue
                            par = up.parentWidget()
                            lay = par.layout() if par is not None else None
                            if lay is None:
                                continue
                            # 清理重复按钮
                            keep = getattr(w, "_mh_batch_top_ok", None)
                            for i in range(lay.count() - 1, -1, -1):
                                it = lay.itemAt(i)
                                wb = it.widget() if it is not None else None
                                if isinstance(wb, _QPe) and str(wb.text()).strip() == "批量重启" and wb is not keep:
                                    lay.removeWidget(wb)
                                    wb.setParent(None)
                                    wb.deleteLater()
                            if keep is None:
                                keep = _QPe("批量重启", par)
                                keep.setFixedHeight(32)
                                keep.setCursor(_Qte.PointingHandCursor)
                                keep.setToolTip("重启主界面已勾选的窗口")
                                w._mh_batch_top_ok = keep
                            try:
                                keep.clicked.disconnect()
                            except Exception:
                                pass
                            keep.clicked.connect(lambda _=False, ww=w: _direct_reboot(ww))
                            idx = lay.indexOf(up)
                            if idx >= 0:
                                lay.insertWidget(idx, keep)
                            else:
                                lay.addWidget(keep)
                            keep.show()
                        except Exception:
                            pass

                _wire()
                oldt = _u.__dict__.get("_mh_batch_direct_timer")
                if oldt is not None:
                    try:
                        oldt.stop()
                    except Exception:
                        pass
                t = _QTe(app)
                t.setInterval(2000)
                t.timeout.connect(lambda: _wire())
                t.start()
                _u.__dict__["_mh_batch_direct_timer"] = t
                _u._log("batch reboot direct ready")

        be = _BE()
        be.moveToThread(app.thread())
        _u.__dict__["_mh_batch_direct_bridge"] = be
        _QMe.invokeMethod(be, "run", _Qte.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s21
            _s21.modules["ui_tweak"]._log("batch reboot direct bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_batch_reboot_direct()
except Exception:
    pass


# ============ 停掉反复重排按钮的定时器，只固定放一次 ============
def _mh_batch_reboot_stop_jump():
    try:
        import sys as _sf
        from PySide6.QtCore import QObject as _QOf, Slot as _SLf, Qt as _Qtf, QMetaObject as _QMf, Signal as _Sigf
        from PySide6.QtWidgets import QApplication as _QAf, QPushButton as _QPf
        app = _QAf.instance()
        _u = _sf.modules.get("ui_tweak")
        if app is None or _u is None:
            return

        class _BF(_QOf):
            @_SLf()
            def run(self):
                import threading as _thf, json as _jf, urllib.request as _uf
                for nm in ("_mh_batch_top_timer", "_mh_batch_direct_timer"):
                    t = _u.__dict__.get(nm)
                    if t is not None:
                        try:
                            t.stop()
                        except Exception:
                            pass

                class _SigBox(_QOf):
                    sig = _Sigf(str)

                def _send(dev):
                    host = str(dev.get("host") or "")
                    try:
                        port = _api_pick(host, dev.get("api"))
                    except Exception:
                        port = 4399
                    if not host:
                        return False, "无 host"
                    msg = ""
                    for cmd in ("reboot", "restart", "reboot_device"):
                        try:
                            body = _jf.dumps({"cmd": cmd}).encode()
                            req = _uf.Request("http://%s:%d/api/command" % (host, port), data=body,
                                              headers={"Content-Type": "application/json"})
                            with _uf.urlopen(req, timeout=6) as r:
                                txt = r.read().decode("utf-8", "ignore")
                            if "Unknown command" in txt or "not found" in txt:
                                msg = txt
                                continue
                            return True, txt[:200]
                        except Exception as ex:
                            msg = str(ex)
                    return False, msg

                def _direct(mw):
                    try:
                        keys = set(mw.selected())
                        devs = [d for d in mw.filtered() if mw.key_of(d) in keys]
                    except Exception:
                        devs = []
                    if not devs:
                        try:
                            mw.notify("批量重启", "先勾选要重启的窗口。")
                        except Exception:
                            pass
                        return
                    try:
                        mw.notify("批量重启", "正在发送重启指令… %d 台" % len(devs))
                    except Exception:
                        pass
                    sb = _SigBox()
                    sb.sig.connect(lambda txt: mw.notify("批量重启", txt))
                    def _work():
                        okn = 0; fails = []
                        for d in devs:
                            ok, msg = _send(d)
                            if ok:
                                okn += 1
                            else:
                                fails.append(str(d.get("name") or d.get("host") or "?") + ": " + str(msg)[:60])
                        txt = "批量重启完成 · 成功 %d/%d" % (okn, len(devs))
                        if fails:
                            txt += "\n失败：" + "；".join(fails[:6])
                        sb.sig.emit(txt)
                    _thf.Thread(target=_work, daemon=True).start()

                for w in app.topLevelWidgets():
                    try:
                        up = None
                        for b in w.findChildren(_QPf):
                            if "批量上传" in str(b.text()):
                                up = b
                                break
                        if up is None:
                            continue
                        par = up.parentWidget()
                        lay = par.layout() if par is not None else None
                        if lay is None:
                            continue
                        keep = getattr(w, "_mh_batch_top_ok", None)
                        for i in range(lay.count() - 1, -1, -1):
                            it = lay.itemAt(i)
                            wb = it.widget() if it is not None else None
                            if isinstance(wb, _QPf) and str(wb.text()).strip() == "批量重启" and wb is not keep:
                                lay.removeWidget(wb); wb.setParent(None); wb.deleteLater()
                        if keep is None:
                            keep = _QPf("批量重启", par)
                            keep.setFixedHeight(32)
                            keep.setCursor(_Qtf.PointingHandCursor)
                            keep.setToolTip("重启主界面已勾选的窗口")
                            w._mh_batch_top_ok = keep
                        try:
                            keep.clicked.disconnect()
                        except Exception:
                            pass
                        keep.clicked.connect(lambda _=False, ww=w: _direct(ww))
                        iu = lay.indexOf(up)
                        ik = lay.indexOf(keep)
                        if ik != iu - 1:
                            lay.removeWidget(keep)
                            lay.insertWidget(iu if iu >= 0 else lay.count(), keep)
                        keep.show()
                    except Exception:
                        pass
                _u._log("batch reboot jump fixed")

        bf = _BF()
        bf.moveToThread(app.thread())
        _u.__dict__["_mh_batch_stop_bridge"] = bf
        _QMf.invokeMethod(bf, "run", _Qtf.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s22
            _s22.modules["ui_tweak"]._log("batch reboot jump err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_batch_reboot_stop_jump()
except Exception:
    pass


# ============ 批量重启确认/结果弹窗（无边框圆角卡片，跟随明/暗主题） ============
def _mh_batch_reboot_popup(parent, title, body, ok_text="确定", cancel_text=None):
    """返回 True = 点了确定；取消/关窗返回 False。"""
    try:
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame
        from PySide6.QtCore import Qt, QObject, QEvent
        theme = "light"
        try:
            theme = str((getattr(parent, "cfg", None) or {}).get("theme") or "light").lower()
        except Exception:
            theme = "light"
        dark = (theme == "dark")
        dlg = QDialog(parent)
        dlg.setWindowTitle(title)
        dlg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        try:
            dlg.setAttribute(Qt.WA_TranslucentBackground, True)
        except Exception:
            pass
        outer = QVBoxLayout(dlg)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(dlg)
        card.setObjectName("rbcard")
        try:
            card.setAttribute(Qt.WA_StyledBackground, True)
        except Exception:
            pass
        outer.addWidget(card)
        v = QVBoxLayout(card)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(12)
        lb_t = QLabel(title)
        lb_t.setObjectName("rbtitle")
        lb_b = QLabel(body)
        lb_b.setObjectName("rbbody")
        lb_b.setWordWrap(True)
        v.addWidget(lb_t)
        v.addWidget(lb_b)
        h = QHBoxLayout()
        h.setSpacing(10)
        h.addStretch(1)
        if cancel_text:
            bc = QPushButton(cancel_text)
            bc.setObjectName("rbcancel")
            bc.setCursor(Qt.PointingHandCursor)
            bc.setFixedHeight(34)
            bc.setMinimumWidth(84)
            bc.clicked.connect(dlg.reject)
            h.addWidget(bc)
        bo = QPushButton(ok_text)
        bo.setObjectName("rbok")
        bo.setCursor(Qt.PointingHandCursor)
        bo.setFixedHeight(34)
        bo.setMinimumWidth(96)
        bo.setDefault(True)
        bo.clicked.connect(dlg.accept)
        h.addWidget(bo)
        v.addLayout(h)
        if dark:
            qss = """
            QFrame#rbcard{background:#171a20;border:1px solid #2f353d;border-radius:14px;}
            QLabel#rbtitle{color:#f2f6fb;font-size:14.5px;font-weight:800;background:transparent;}
            QLabel#rbbody{color:#c9d1d9;font-size:12.5px;background:transparent;}
            QPushButton#rbok{background:#1a73e8;color:#fff;border:0;border-radius:8px;font-size:12.5px;font-weight:700;padding:0 16px;}
            QPushButton#rbok:hover{background:#2f86f6;}
            QPushButton#rbcancel{background:#232831;color:#c9d1d9;border:1px solid #343b44;border-radius:8px;font-size:12.5px;padding:0 14px;}
            QPushButton#rbcancel:hover{background:#2c333d;}
            """
        else:
            qss = """
            QFrame#rbcard{background:#ffffff;border:1px solid #e3e7ee;border-radius:14px;}
            QLabel#rbtitle{color:#16181d;font-size:14.5px;font-weight:800;background:transparent;}
            QLabel#rbbody{color:#4b5563;font-size:12.5px;background:transparent;}
            QPushButton#rbok{background:#0a7cff;color:#fff;border:0;border-radius:8px;font-size:12.5px;font-weight:700;padding:0 16px;}
            QPushButton#rbok:hover{background:#2b8dff;}
            QPushButton#rbcancel{background:#f3f5f8;color:#374151;border:1px solid #dfe3ea;border-radius:8px;font-size:12.5px;padding:0 14px;}
            QPushButton#rbcancel:hover{background:#e9edf3;}
            """
        card.setStyleSheet(qss)
        dlg.setFixedWidth(400)
        dlg.adjustSize()
        # 卡片空白处/标题/正文都可以拖动
        st = {"press": None}

        class _Drag(QObject):
            def eventFilter(self, obj, ev):
                try:
                    t = ev.type()
                    if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
                        st["press"] = ev.globalPosition().toPoint() - dlg.frameGeometry().topLeft()
                    elif t == QEvent.MouseMove and st["press"] is not None and (ev.buttons() & Qt.LeftButton):
                        dlg.move(ev.globalPosition().toPoint() - st["press"])
                    elif t == QEvent.MouseButtonRelease:
                        st["press"] = None
                except Exception:
                    pass
                return False

        _dr = _Drag(dlg)
        for _w in (card, lb_t, lb_b):
            try:
                _w.installEventFilter(_dr)
            except Exception:
                pass
        dlg._mh_drag = _dr
        try:
            if parent is not None and parent.isVisible():
                g = parent.frameGeometry()
                dlg.move(g.center().x() - dlg.width() // 2, g.center().y() - dlg.height() // 2)
        except Exception:
            pass
        dlg.raise_()
        dlg.activateWindow()
        return dlg.exec() == QDialog.Accepted
    except Exception as _e:
        try:
            _log("batch reboot popup err %r" % (_e,))
        except Exception:
            pass
        return True


# ============ 修复读取已勾选窗口：selected 是集合不是方法 ============
def _mh_batch_reboot_fix_sel():
    try:
        import sys as _sg
        from PySide6.QtCore import QObject as _QOg, Slot as _SLg, Qt as _Qtg, QMetaObject as _QMg, Signal as _Sigg
        from PySide6.QtWidgets import QApplication as _QAg, QPushButton as _QPg
        app = _QAg.instance()
        _u = _sg.modules.get("ui_tweak")
        if app is None or _u is None:
            return

        class _BG(_QOg):
            @_SLg()
            def run(self):
                import threading as _thg, json as _jg, urllib.request as _ug

                class _SigBox(_QOg):
                    sig = _Sigg(str)

                def _send(dev):
                    host = str(dev.get("host") or "")
                    try:
                        port = _api_pick(host, dev.get("api"))
                    except Exception:
                        port = 4399
                    if not host:
                        return False, "无 host"
                    msg = ""
                    for cmd in ("reboot", "restart", "reboot_device"):
                        try:
                            body = _jg.dumps({"cmd": cmd}).encode()
                            req = _ug.Request("http://%s:%d/api/command" % (host, port), data=body,
                                              headers={"Content-Type": "application/json"})
                            with _ug.urlopen(req, timeout=6) as r:
                                txt = r.read().decode("utf-8", "ignore")
                            if "Unknown command" in txt or "not found" in txt:
                                msg = txt
                                continue
                            return True, txt[:200]
                        except Exception as ex:
                            msg = str(ex)
                    return False, msg

                def _direct(mw):
                    try:
                        raw = getattr(mw, "selected", None)
                        keys = set(raw() if callable(raw) else (raw or []))
                        devs = [d for d in mw.filtered() if mw.key_of(d) in keys]
                    except Exception as _e:
                        _u._log("batch reboot sel err %r" % (_e,))
                        devs = []
                    if not devs:
                        _mh_batch_reboot_popup(mw, "批量重启", "还没有勾选窗口。\n先在主界面勾选要重启的窗口，再点「批量重启」。",
                                               ok_text="知道了")
                        return
                    _names = [str(d.get("name") or d.get("host") or "?") for d in devs]
                    _preview = "、".join(_names[:8]) + (" 等" if len(_names) > 8 else "")
                    if not _mh_batch_reboot_popup(mw, "批量重启",
                                                  "将重启已勾选的 %d 个窗口：\n%s\n\n重启指令发出后，这些窗口会断开并自动重新连接。"
                                                  % (len(devs), _preview),
                                                  ok_text="确定重启", cancel_text="取消"):
                        return
                    try:
                        mw.notify("批量重启", "正在发送重启指令… %d 台" % len(devs))
                    except Exception:
                        pass
                    sb = _SigBox()

                    def _fin(txt):
                        try:
                            mw.notify("批量重启", txt)
                        except Exception:
                            pass
                        _mh_batch_reboot_popup(mw, "批量重启完成", txt, ok_text="知道了")

                    sb.sig.connect(_fin, _Qtg.QueuedConnection)

                    def _work():
                        okn = 0; fails = []
                        for d in devs:
                            ok, msg = _send(d)
                            if ok:
                                okn += 1
                            else:
                                fails.append(str(d.get("name") or d.get("host") or "?") + ": " + str(msg)[:60])
                        txt = "批量重启完成 · 成功 %d/%d" % (okn, len(devs))
                        if fails:
                            txt += "\n失败：" + "；".join(fails[:6])
                        sb.sig.emit(txt)
                    _thg.Thread(target=_work, daemon=True).start()

                for w in app.topLevelWidgets():
                    for b in w.findChildren(_QPg):
                        if "批量上传" in str(b.text()):
                            par = b.parentWidget()
                            lay = par.layout() if par is not None else None
                            if lay is None:
                                continue
                            keep = getattr(w, "_mh_batch_top_ok", None)
                            if keep is None:
                                continue
                            try:
                                keep.clicked.disconnect()
                            except Exception:
                                pass
                            keep.clicked.connect(lambda _=False, ww=w: _direct(ww))
                            _u._log("batch reboot sel fixed")
                            return

        bg = _BG()
        bg.moveToThread(app.thread())
        _u.__dict__["_mh_batch_sel_bridge"] = bg
        _QMg.invokeMethod(bg, "run", _Qtg.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s23
            _s23.modules["ui_tweak"]._log("batch reboot sel bridge err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_batch_reboot_fix_sel()
except Exception:
    pass


# ============ 小屏滚轮缩放防卡顿：合并连续滚轮，停一下再统一重排 ============
def _mh_small_wheel_zoom_smooth():
    try:
        import sys as _sh
        _u = _sh.modules.get("ui_tweak")
        mods = [m for n, m in _sh.modules.items() if m is not None and "device_center" in str(getattr(m, "__name__", "")) and hasattr(m, "MainWindow")]
        for mod in mods:
            MW = mod.MainWindow
            if getattr(MW, "_mh_wheel_debounced", False):
                continue
            def _wheel_zoom_smooth(self, dy):
                try:
                    from PySide6.QtCore import QTimer as _QZ
                    cur = getattr(self, "_mh_zoom_pending_w", None)
                    if cur is None:
                        cur = int(self.cfg.get("tile_w") or 290)
                    step = 12 if dy > 0 else -12
                    w = max(120, min(640, cur + step))
                    self._mh_zoom_pending_w = w
                    if hasattr(self, "sl_size"):
                        self.sl_size.blockSignals(True)
                        self.sl_size.setValue(w)
                        self.sl_size.blockSignals(False)
                    t = getattr(self, "_mh_zoom_timer", None)
                    if t is None:
                        t = _QZ(self)
                        t.setSingleShot(True)
                        self._mh_zoom_timer = t
                    try:
                        t.timeout.disconnect()
                    except Exception:
                        pass
                    def _apply():
                        try:
                            ww = int(getattr(self, "_mh_zoom_pending_w", w))
                            self._mh_zoom_pending_w = None
                            self.on_size(ww)
                            self.update_counts()
                        except Exception:
                            pass
                    t.timeout.connect(_apply)
                    t.start(140)
                except Exception as _e:
                    try:
                        _u._log("wheel zoom smooth err %r" % (_e,))
                    except Exception:
                        pass
            MW.wheel_zoom = _wheel_zoom_smooth
            MW._mh_wheel_debounced = True
            try:
                _u._log("small wheel zoom debounced")
            except Exception:
                pass
    except Exception as _e:
        try:
            import sys as _s24
            _s24.modules["ui_tweak"]._log("small wheel zoom patch err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_small_wheel_zoom_smooth()
except Exception:
    pass


# ============ 小屏滚轮缩放：逐帧平滑缩放，重活分批收尾 ============
def _mh_small_wheel_zoom_anim():
    try:
        import sys as _si
        from PySide6.QtCore import QTimer as _QZi
        _u = _si.modules.get("ui_tweak")
        mods = [m for n, m in _si.modules.items() if m is not None and "device_center" in str(getattr(m, "__name__", "")) and hasattr(m, "MainWindow") and hasattr(m, "Tile")]
        for mod in mods:
            MW = mod.MainWindow
            Tile = mod.Tile
            if not getattr(Tile, "_mh_fast_zoom_patched", False):
                orig_setw = Tile.set_tile_width
                Tile._mh_orig_set_tile_width = orig_setw

                def _fast_setw(self, w, *a, **k):
                    if not _u.__dict__.get("_mh_fast_zoom", False):
                        return orig_setw(self, w, *a, **k)
                    try:
                        self._w = int(w)
                        self._last = None
                        self._apply_size()
                        self.head.setGeometry(2, 2, self._w - 2 * self.CARD, self.HEAD - 4)
                        self.video.setGeometry(self.CARD, self.HEAD, self._w - 2 * self.CARD, self._h - self.HEAD - self.CARD)
                        self.img.setGeometry(0, 0, self._w - 2 * self.CARD, self._h - self.HEAD - self.CARD)
                        if getattr(self, "_hov", None):
                            self._apply_hover(self._hov)
                    except Exception:
                        return orig_setw(self, w, *a, **k)

                Tile.set_tile_width = _fast_setw
                Tile._mh_fast_zoom_patched = True

            class _Zoomer:
                pass

            def _wheel_zoom_anim(self, dy):
                try:
                    cur = getattr(self, "_mh_zoom_target", None)
                    if cur is None:
                        cur = int(self.cfg.get("tile_w") or 290)
                    step = 12 if dy > 0 else -12
                    w = max(120, min(640, int(cur) + step))
                    self._mh_zoom_target = w
                    if hasattr(self, "sl_size"):
                        try:
                            self.sl_size.blockSignals(True)
                            self.sl_size.setValue(w)
                            self.sl_size.blockSignals(False)
                        except Exception:
                            pass
                    if getattr(self, "_mh_zoom_cur", None) is None:
                        self._mh_zoom_cur = int(self.cfg.get("tile_w") or 290)
                    # 动画定时器
                    tm = getattr(self, "_mh_zoom_anim_timer", None)
                    if tm is None:
                        tm = _QZi(self)
                        tm.setInterval(22)
                        self._mh_zoom_anim_timer = tm
                        def _tick():
                            try:
                                target = int(getattr(self, "_mh_zoom_target", self._mh_zoom_cur))
                                curw = float(getattr(self, "_mh_zoom_cur", target))
                                diff = target - curw
                                if abs(diff) <= 1.2:
                                    curw = float(target)
                                else:
                                    curw += diff * 0.38
                                curi = int(round(curw))
                                self._mh_zoom_cur = curi
                                _u.__dict__["_mh_fast_zoom"] = True
                                self.cfg["tile_w"] = curi
                                for t in getattr(self, "tiles", []):
                                    try:
                                        t.set_tile_width(curi)
                                    except Exception:
                                        pass
                                try:
                                    self.wall_host.adjustSize()
                                except Exception:
                                    pass
                                if hasattr(self, "sl_size"):
                                    try:
                                        self.sl_size.blockSignals(True)
                                        self.sl_size.setValue(curi)
                                        self.sl_size.blockSignals(False)
                                    except Exception:
                                        pass
                                if curi == target:
                                    tm.stop()
                                    self._mh_zoom_target = None
                                    # 收尾：恢复样式/图片/播放器尺寸，分批处理避免一次性卡顿
                                    st = getattr(self, "_mh_zoom_settle_timer", None)
                                    if st is None:
                                        st = _QZi(self)
                                        st.setSingleShot(True)
                                        self._mh_zoom_settle_timer = st
                                    try:
                                        st.timeout.disconnect()
                                    except Exception:
                                        pass
                                    def _settle():
                                        try:
                                            _u.__dict__["_mh_fast_zoom"] = False
                                            tiles = list(getattr(self, "tiles", []))
                                            orig = getattr(Tile, "_mh_orig_set_tile_width", None)
                                            final_w = int(getattr(self, "_mh_zoom_cur", curi))
                                            idx = [0]
                                            def _batch():
                                                try:
                                                    end = min(len(tiles), idx[0] + 6)
                                                    for j in range(idx[0], end):
                                                        try:
                                                            if orig is not None:
                                                                orig(tiles[j], final_w)
                                                            else:
                                                                tiles[j].set_tile_width(final_w)
                                                        except Exception:
                                                            pass
                                                    idx[0] = end
                                                    if end < len(tiles):
                                                        _QZi.singleShot(0, _batch)
                                                    else:
                                                        try:
                                                            self.wall_host.adjustSize()
                                                            self.save_config()
                                                            self.update_counts()
                                                        except Exception:
                                                            pass
                                                except Exception:
                                                    pass
                                            _batch()
                                        except Exception:
                                            _u.__dict__["_mh_fast_zoom"] = False
                                    st.timeout.connect(_settle)
                                    st.start(90)
                            except Exception as _e1:
                                try:
                                    _u.__dict__["_mh_fast_zoom"] = False
                                    tm.stop()
                                except Exception:
                                    pass
                        tm.timeout.connect(_tick)
                    if not tm.isActive():
                        tm.start()
                except Exception as _e:
                    try:
                        _u._log("wheel zoom anim err %r" % (_e,))
                    except Exception:
                        pass

            MW.wheel_zoom = _wheel_zoom_anim
            MW._mh_wheel_anim = True
            try:
                _u._log("small wheel zoom anim ready")
            except Exception:
                pass
    except Exception as _e:
        try:
            import sys as _s25
            _s25.modules["ui_tweak"]._log("small wheel zoom anim patch err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_small_wheel_zoom_anim()
except Exception:
    pass


# ============ 大屏窗口尺寸上限：离线/异常比例时不让窗口超出屏幕导致卡顿 ============
def _mh_live_window_size_cap():
    try:
        import sys as _sj
        _u = _sj.modules.get("ui_tweak")
        mods = [m for n, m in _sj.modules.items() if m is not None and "rtclive" in str(getattr(m, "__name__", "")) and hasattr(m, "LiveWindow")]
        for mod in mods:
            LW = mod.LiveWindow
            if getattr(LW, "_mh_size_cap", False):
                continue
            orig_fit = LW._fit_window
            def _fit_cap(self):
                try:
                    orig_fit(self)
                except Exception:
                    pass
                try:
                    from PySide6.QtWidgets import QApplication as _QAm
                    app = _QAm.instance()
                    scr = app.primaryScreen().availableGeometry() if app is not None and app.primaryScreen() is not None else None
                    if scr is None:
                        return
                    maxw = int(scr.width() * 0.92)
                    maxh = int(scr.height() * 0.92)
                    w, h = self.width(), self.height()
                    if w > maxw or h > maxh or w <= 20 or h <= 20:
                        r = min(maxw / max(1, w), maxh / max(1, h))
                        nw, nh = max(200, int(w * r)), max(200, int(h * r))
                        self.resize(nw, nh)
                        try:
                            self.move(scr.x() + (scr.width() - nw) // 2, scr.y() + (scr.height() - nh) // 2)
                        except Exception:
                            pass
                except Exception:
                    pass
            LW._fit_window = _fit_cap
            def _do_fit_cap(self):
                try:
                    self.setUpdatesEnabled(False)
                    _fit_cap(self)
                finally:
                    try:
                        self.setUpdatesEnabled(True)
                    except Exception:
                        pass
                    try:
                        self.update()
                    except Exception:
                        pass
            LW._do_fit = _do_fit_cap
            LW._mh_size_cap = True
            try:
                _u._log("live window size cap ready")
            except Exception:
                pass
    except Exception as _e:
        try:
            import sys as _s26
            _s26.modules["ui_tweak"]._log("live window size cap err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_live_window_size_cap()
except Exception:
    pass


# ============ 大屏打开不再闪现「正在连接实时画面…」 ============
def _mh_live_no_connecting_text():
    try:
        import sys as _sk
        _u = _sk.modules.get("ui_tweak")
        mods = [m for n, m in _sk.modules.items() if m is not None and "rtclive" in str(getattr(m, "__name__", "")) and hasattr(m, "Canvas")]
        for mod in mods:
            CV = mod.Canvas
            if getattr(CV, "_mh_no_conn_text", False):
                continue
            orig_paint = CV.paintEvent
            def _paint(self, ev):
                try:
                    if getattr(self, "img", None) is None:
                        from PySide6.QtGui import QPainter, QPainterPath, QColor
                        from PySide6.QtCore import QRectF
                        p = QPainter(self)
                        p.setRenderHint(QPainter.Antialiasing, True)
                        try:
                            if getattr(self, "_radius", 0) > 0:
                                path = QPainterPath()
                                path.addRoundedRect(QRectF(self.rect()), self._radius, self._radius)
                                p.setClipPath(path)
                        except Exception:
                            pass
                        p.fillRect(self.rect(), QColor("#000"))
                        return
                    return orig_paint(self, ev)
                except Exception:
                    try:
                        return orig_paint(self, ev)
                    except Exception:
                        pass
            CV.paintEvent = _paint
            CV._mh_no_conn_text = True
            try:
                _u._log("live connecting text removed")
            except Exception:
                pass
    except Exception as _e:
        try:
            import sys as _s27
            _s27.modules["ui_tweak"]._log("live connecting text err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_live_no_connecting_text()
except Exception:
    pass


# ============ 大屏等第一帧到了才显示，彻底不要黑屏/连接中闪现 ============
def _mh_live_wait_first_frame():
    try:
        import sys as _sl
        _u = _sl.modules.get("ui_tweak")
        mods = [m for n, m in _sl.modules.items() if m is not None and "rtclive" in str(getattr(m, "__name__", "")) and hasattr(m, "LiveWindow")]
        for mod in mods:
            LW = mod.LiveWindow
            if getattr(LW, "_mh_wait_frame", False):
                continue
            orig_init = LW.__init__
            def _init(self, *a, **k):
                orig_init(self, *a, **k)
                try:
                    from PySide6.QtCore import QTimer as _QZw, QElapsedTimer as _QEl
                    from PySide6.QtWidgets import QApplication as _QAw
                    self.setWindowOpacity(0.0)
                    t = _QZw(self)
                    t.setInterval(25)
                    et = _QEl(); et.start()
                    def _poll():
                        try:
                            cv = getattr(self, "canvas", None)
                            if cv is None:
                                return
                            if getattr(cv, "img", None) is not None:
                                self.setWindowOpacity(1.0)
                                t.stop()
                                return
                            # 用主界面小屏已经缓存的那张画面先顶上，避免黑屏
                            try:
                                dev = getattr(self, "dev", {}) or {}
                                host = str(dev.get("host") or "")
                                app = _QAw.instance()
                                for mw in app.topLevelWidgets():
                                    for tl in getattr(mw, "tiles", []) or []:
                                        td = getattr(tl, "dev", {}) or {}
                                        if host and str(td.get("host") or "") == host:
                                            im = getattr(tl, "_img", None)
                                            if im is not None and not im.isNull():
                                                cv.img = im.copy()
                                                cv.update()
                                                self.setWindowOpacity(1.0)
                                                t.stop()
                                                return
                            except Exception:
                                pass
                            if et.elapsed() > 2500:
                                self.setWindowOpacity(1.0)
                                t.stop()
                        except Exception:
                            try:
                                self.setWindowOpacity(1.0)
                                t.stop()
                            except Exception:
                                pass
                    t.timeout.connect(_poll)
                    t.start()
                    self._mh_reveal_timer = t
                    _poll()
                except Exception:
                    try:
                        self.setWindowOpacity(1.0)
                    except Exception:
                        pass
            LW.__init__ = _init
            LW._mh_wait_frame = True
            try:
                _u._log("live wait first frame ready")
            except Exception:
                pass
    except Exception as _e:
        try:
            import sys as _s28
            _s28.modules["ui_tweak"]._log("live wait frame err %r" % (_e,))
        except Exception:
            pass


try:
    pass  # tsh33 disabled: 回退大屏到 tsh32 状态
except Exception:
    pass


# ============ 大屏打开直接用主界面小屏当前画面顶上，窗口直接出来 ============
def _mh_live_direct_preload():
    try:
        import sys as _sm
        _u = _sm.modules.get("ui_tweak")
        mods = [m for n, m in _sm.modules.items() if m is not None and "rtclive" in str(getattr(m, "__name__", "")) and hasattr(m, "LiveWindow")]
        for mod in mods:
            LW = mod.LiveWindow
            if getattr(LW, "_mh_direct_preload", False):
                continue
            prev_init = LW.__init__
            def _init(self, *a, **k):
                prev_init(self, *a, **k)
                try:
                    from PySide6.QtWidgets import QApplication as _QAx2
                    cv = getattr(self, "canvas", None)
                    if cv is not None and getattr(cv, "img", None) is None:
                        try:
                            dev = getattr(self, "dev", {}) or {}
                            host = str(dev.get("host") or "")
                            app = _QAx2.instance()
                            for mw in app.topLevelWidgets():
                                for tl in getattr(mw, "tiles", []) or []:
                                    td = getattr(tl, "dev", {}) or {}
                                    if host and str(td.get("host") or "") == host:
                                        im = getattr(tl, "_img", None)
                                        if im is None or im.isNull():
                                            try:
                                                if getattr(tl, "_img", None) is not None:
                                                    im = tl._img
                                            except Exception:
                                                im = None
                                        if im is not None and not im.isNull():
                                            cv.img = im.copy()
                                            cv.update()
                                            break
                                else:
                                    continue
                                break
                        except Exception:
                            pass
                    try:
                        self.setWindowOpacity(1.0)
                    except Exception:
                        pass
                    t = getattr(self, "_mh_reveal_timer", None)
                    if t is not None:
                        try:
                            t.stop()
                        except Exception:
                            pass
                except Exception:
                    try:
                        self.setWindowOpacity(1.0)
                    except Exception:
                        pass
            LW.__init__ = _init
            LW._mh_direct_preload = True
            try:
                _u._log("live direct preload ready")
            except Exception:
                pass
    except Exception as _e:
        try:
            import sys as _s29
            _s29.modules["ui_tweak"]._log("live direct preload err %r" % (_e,))
        except Exception:
            pass


try:
    pass  # tsh34 disabled: 回退大屏到 tsh32 状态
except Exception:
    pass


# ============ 回退大屏“等首帧/缓存预载”包装，恢复原始打开逻辑 ============
def _mh_live_direct_preload_revert():
    try:
        import sys as _sn, inspect as _insn
        from PySide6.QtCore import QObject as _QOn3, Slot as _SLn3, Qt as _Qtn3, QMetaObject as _QMn3
        from PySide6.QtWidgets import QApplication as _QAn3
        mods = [m for n, m in _sn.modules.items() if m is not None and "rtclive" in str(getattr(m, "__name__", "")) and hasattr(m, "LiveWindow")]
        for mod in mods:
            LW = mod.LiveWindow
            fn = LW.__init__
            orig = None
            seen = set()
            cur = fn
            # 顺着闭包找最底层原始 __init__
            for _ in range(8):
                if cur is None or id(cur) in seen:
                    break
                seen.add(id(cur))
                if getattr(cur, "__name__", "") == "__init__":
                    orig = cur
                    break
                nxt = None
                try:
                    for c in (cur.__closure__ or ()):
                        v = c.cell_contents
                        if callable(v) and getattr(v, "__name__", "") in ("__init__", "_init"):
                            nxt = v
                            break
                except Exception:
                    pass
                cur = nxt
            if orig is None:
                # 备用：从 closure 里找最深的函数
                cur = fn; cands = []
                for _ in range(8):
                    found = None
                    try:
                        for c in (cur.__closure__ or ()):
                            v = c.cell_contents
                            if callable(v) and getattr(v, "__name__", "") in ("__init__", "_init"):
                                found = v; break
                    except Exception:
                        pass
                    if found is None: break
                    cands.append(found); cur = found
                orig = cands[-1] if cands else None
            if orig is not None:
                LW.__init__ = orig
            for attr in ("_mh_wait_frame", "_mh_direct_preload"):
                try:
                    delattr(LW, attr)
                except Exception:
                    pass

        app = _QAn3.instance()
        if app is not None:
            class _BR(_QOn3):
                @_SLn3()
                def run(self):
                    for w in app.topLevelWidgets():
                        if w.__class__.__name__ == "LiveWindow":
                            try:
                                t = getattr(w, "_mh_reveal_timer", None)
                                if t is not None:
                                    t.stop()
                            except Exception:
                                pass
                            try:
                                w.setWindowOpacity(1.0)
                            except Exception:
                                pass
                    try:
                        _sn.modules["ui_tweak"]._log("live direct preload reverted, orig=%s" % (orig.__qualname__ if orig else None))
                    except Exception:
                        pass
            br = _BR()
            br.moveToThread(app.thread())
            _sn.modules["ui_tweak"].__dict__["_mh_revert_live_bridge"] = br
            _QMn3.invokeMethod(br, "run", _Qtn3.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s30
            _s30.modules["ui_tweak"]._log("live revert err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_live_direct_preload_revert()
except Exception:
    pass


# ============ 同步回退 Canvas 无“连接中”改动，恢复原始画布绘制 ============
try:
    import sys as _s31
    for _m in list(_s31.modules.values()):
        if _m is not None and "rtclive" in str(getattr(_m, "__name__", "")) and hasattr(_m, "Canvas"):
            CV = _m.Canvas
            cur = CV.paintEvent
            seen = set()
            orig = None
            for _ in range(6):
                if cur is None or id(cur) in seen:
                    break
                seen.add(id(cur))
                if getattr(cur, "__name__", "") == "paintEvent":
                    orig = cur
                    break
                nxt = None
                try:
                    for c in (cur.__closure__ or ()):
                        v = c.cell_contents
                        if callable(v) and getattr(v, "__name__", "") in ("paintEvent", "_paint"):
                            nxt = v
                            break
                except Exception:
                    pass
                cur = nxt
            if orig is not None:
                CV.paintEvent = orig
            try:
                delattr(CV, "_mh_no_conn_text")
            except Exception:
                pass
            try:
                _s31.modules["ui_tweak"]._log("canvas paint reverted")
            except Exception:
                pass
except Exception:
    pass


# ============ 强制恢复原始 LiveWindow.__init__ ============
try:
    import sys as _s32
    _u32 = _s32.modules.get("ui_tweak")
    for _m in list(_s32.modules.values()):
        if _m is not None and "rtclive" in str(getattr(_m, "__name__", "")) and hasattr(_m, "LiveWindow"):
            LW = _m.LiveWindow
            cur = LW.__init__
            orig = None
            for _ in range(10):
                if cur is None:
                    break
                if getattr(cur, "__name__", "") == "__init__":
                    orig = cur
                    break
                nxt = None
                try:
                    for c in (cur.__closure__ or ()):
                        v = c.cell_contents
                        if callable(v) and getattr(v, "__name__", "") in ("__init__", "_init"):
                            nxt = v
                            break
                except Exception:
                    pass
                cur = nxt
            if orig is not None:
                LW.__init__ = orig
                _u32._log("forced live init restored name=%s" % orig.__name__)
            for a in ("_mh_wait_frame", "_mh_direct_preload"):
                try:
                    delattr(LW, a)
                except Exception:
                    pass
except Exception as _e:
    try:
        _u32._log("forced live init err %r" % (_e,))
    except Exception:
        pass


# ============ 恢复被隐藏的大屏窗口 + 对时预勾选补齐磁贴已勾选状态 ============
def _mh_fix_live_visible_and_ts_sel():
    try:
        import sys as _sq
        from PySide6.QtCore import QObject as _QOq, Slot as _SLq, Qt as _Qtq, QMetaObject as _QMq
        from PySide6.QtWidgets import QApplication as _QAq
        app = _QAq.instance()
        _u = _sq.modules.get("ui_tweak")
        if app is None or _u is None:
            return

        class _BQ(_QOq):
            @_SLq()
            def run(self):
                try:
                    from PySide6.QtWidgets import QPushButton as _QPq
                    mx = None
                    for w in getattr(app, "topLevelWidgets", lambda: [])():
                        if w.__class__.__name__ == "LiveWindow":
                            try:
                                t = getattr(w, "_mh_reveal_timer", None)
                                if t is not None:
                                    t.stop()
                            except Exception:
                                pass
                            try:
                                w.setWindowOpacity(1.0)
                            except Exception:
                                pass
                            try:
                                if not w.isVisible():
                                    w.show()
                                w.raise_()
                            except Exception:
                                pass
                            mx = w
                        # 诊断/兜底：主界面的磁贴勾选状态写入 host/num 集合缓存
                    hosts = set(); nums = set()
                    for w in app.topLevelWidgets():
                        for tl in getattr(w, "tiles", []) or []:
                            try:
                                sel = bool(getattr(tl, "selected", False))
                                ck = getattr(tl, "check", None)
                                if ck is not None:
                                    try:
                                        sel = sel or bool(ck.isChecked())
                                    except Exception:
                                        pass
                                if sel:
                                    td = getattr(tl, "dev", {}) or {}
                                    hosts.add(str(td.get("host") or ""))
                                    if td.get("num") is not None:
                                        nums.add(str(td.get("num")))
                            except Exception:
                                pass
                    _u.__dict__["_mh_checked_hosts_cache"] = hosts
                    _u.__dict__["_mh_checked_nums_cache"] = nums
                    _u._log("live visible fix + checked cache h=%d n=%d" % (len(hosts), len(nums)))
                    if mx is not None:
                        _u._log("live window raised %s" % mx.__class__.__name__)
                except Exception as _e:
                    try:
                        _u._log("live visible fix err %r" % (_e,))
                    except Exception:
                        pass

        bq = _BQ()
        bq.moveToThread(app.thread())
        _u.__dict__["_mh_fix_live_bridge"] = bq
        _QMq.invokeMethod(bq, "run", _Qtq.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _s33
            _s33.modules["ui_tweak"]._log("live visible bridge err %r" % (_e,))
        except Exception:
            pass


try:
    pass  # tsh39 disabled: 不自动 show/raise 大屏
except Exception:
    pass



# tsh44: 清理诊断定时器，大屏维持 tsh32 原始逻辑
try:
    import sys as _s37
    _u37 = _s37.modules.get("ui_tweak")
    for _k in ("_mh_livedbg_timer", "_mh_livedbg2", "_mh_livedbg3"):
        _o = _u37.__dict__.get(_k)
        try:
            if _o is not None and hasattr(_o, "stop"):
                _o.stop()
            if _o is not None and hasattr(_o, "t") and _o.t is not None:
                _o.t.stop()
        except Exception:
            pass
    try:
        _u37._log("tsh44 live reverted to tsh32 baseline")
    except Exception:
        pass
except Exception:
    pass


# tsh45 read-only diagnostics for big screen open
try:
    import sys as _s45, traceback as _tb45
    _u45 = _s45.modules.get("ui_tweak")
    _dc45 = None
    for _n, _m in list(_s45.modules.items()):
        if _m is not None and "device_center" in str(getattr(_m, "__name__", "")) and hasattr(_m, "MainWindow"):
            _dc45 = _m
            break
    if _dc45 is not None and not getattr(_dc45.MainWindow, "_mh_diag45", False):
        _o45 = _dc45.MainWindow._open_live
        def _open_live_diag(self, *a, **k):
            try:
                _u45._log("OPENLIVE call args=%r kwargs=%r" % (a, k))
            except Exception:
                pass
            try:
                r = _o45(self, *a, **k)
                try:
                    _u45._log("OPENLIVE ok live_wins=%d" % len(getattr(self, "_live_wins", {}) or {}))
                except Exception:
                    pass
                return r
            except Exception as _e:
                try:
                    _u45._log("OPENLIVE EXC %r\n%s" % (_e, _tb45.format_exc()))
                except Exception:
                    pass
                raise
        _dc45.MainWindow._open_live = _open_live_diag
        _dc45.MainWindow._mh_diag45 = True
    from PySide6.QtCore import QObject as _QO45, Slot as _SL45, Qt as _Qt45, QMetaObject as _QM45, QTimer as _QT45
    from PySide6.QtWidgets import QApplication as _QA45
    _app45 = _QA45.instance()
    class _D45(_QO45):
        def __init__(self):
            super().__init__(); self.t = None
        @_SL45()
        def start(self):
            self.t = _QT45(self); self.t.setInterval(700); self.t.timeout.connect(self.bl); self.t.start(); self.bl()
        @_SL45()
        def bl(self):
            try:
                rows = []
                for w in _app45.allWidgets():
                    if w.__class__.__name__ == "LiveWindow":
                        g = w.geometry()
                        rows.append("vis=%s hid=%s op=%.2f geo=%d,%d %dx%d top=%s par=%s flags=%s" % (w.isVisible(), w.isHidden(), w.windowOpacity(), g.x(), g.y(), g.width(), g.height(), w.isWindow(), w.parent().__class__.__name__ if w.parent() else None, int(w.windowFlags())))
                _u45._log("LIVESTATE " + ("; ".join(rows) if rows else "none"))
            except Exception as _e:
                _u45._log("LIVESTATE err %r" % (_e,))
    _d45 = _D45(); _d45.moveToThread(_app45.thread())
    _u45.__dict__["_mh_diag45"] = _d45
    _QM45.invokeMethod(_d45, "start", _Qt45.QueuedConnection)
except Exception as _e:
    try:
        _u45._log("DIAG45 setup err %r" % (_e,))
    except Exception:
        pass


# tsh46: 打开大屏返回后强制显示/不透明（修复已存在但隐藏的大屏被 _open_live 提前 return 不 show）
try:
    import sys as _s46, traceback as _tb46
    _u46 = _s46.modules.get("ui_tweak")
    _dc46 = None
    for _n, _m in list(_s46.modules.items()):
        if _m is not None and "device_center" in str(getattr(_m, "__name__", "")) and hasattr(_m, "MainWindow"):
            _dc46 = _m; break
    if _dc46 is not None and not getattr(_dc46.MainWindow, "_mh_openfix46", False):
        _o46 = _dc46.MainWindow._open_live
        def _open_live_fix46(self, dev, *a, **k):
            try:
                win = _o46(self, dev, *a, **k)
            except Exception as _e:
                try:
                    _u46._log("OPEN46 EXC %r\n%s" % (_e, _tb46.format_exc()))
                except Exception:
                    pass
                raise
            try:
                _u46._log("OPEN46 ret=%s" % (win.__class__.__name__ if win is not None else None))
                if win is not None:
                    try:
                        win.setWindowOpacity(1.0)
                    except Exception:
                        pass
                    try:
                        if not win.isVisible():
                            win.show()
                    except Exception:
                        pass
                    try:
                        win.raise_(); win.activateWindow()
                    except Exception:
                        pass
                    try:
                        g = win.geometry()
                        _u46._log("OPEN46 win vis=%s op=%.2f geo=%d,%d %dx%d" % (win.isVisible(), win.windowOpacity(), g.x(), g.y(), g.width(), g.height()))
                    except Exception:
                        pass
            except Exception as _e:
                try:
                    _u46._log("OPEN46 post err %r" % (_e,))
                except Exception:
                    pass
            return win
        _dc46.MainWindow._open_live = _open_live_fix46
        _dc46.MainWindow._mh_openfix46 = True
        try:
            _u46._log("OPEN46 installed")
        except Exception:
            pass
except Exception as _e:
    try:
        _u46._log("OPEN46 setup err %r" % (_e,))
    except Exception:
        pass


# tsh47: 用原版 pyc 的 code object + 目标类 __class__ cell 重建每个 LiveWindow/Canvas 的原始方法，修复 super() 类型不匹配
try:
    import sys as _s47, types as _t47, os as _os47, importlib.util as _iu47
    _u47 = _s47.modules.get("ui_tweak")
    _orig_mod47 = None
    for _n, _m in list(_s47.modules.items()):
        if _m is not None and "rtclive" in str(getattr(_m, "__name__", "")) and hasattr(_m, "LiveWindow"):
            fp = getattr(_m, "__file__", None) or r"D:\梦幻投屏金币版\_internal\rt\rtclive.pyc"
            if not _os47.path.isfile(fp):
                fp = r"D:\梦幻投屏金币版\_internal\rt\rtclive.pyc"
            try:
                spec = _iu47.spec_from_file_location("_mh_orig_rtclive47", fp)
                om = _iu47.module_from_spec(spec)
                _s47.modules["_mh_orig_rtclive47"] = om
                spec.loader.exec_module(om)
                _orig_mod47 = om
                break
            except Exception as _e:
                try: _u47._log("TSH47 load orig err %r" % (_e,))
                except Exception: pass
    def _mk47(code, moddict, cls):
        fv = code.co_freevars
        if fv:
            cells = tuple((lambda c=cls: (lambda: c))() for _ in fv)
            cells = tuple(type((lambda: None).__closure__[0])(cls) if False else (lambda c=cls: (lambda: c))().__closure__[0] for _ in fv)
            return _t47.FunctionType(code, moddict, "__init__", None, cells)
        return _t47.FunctionType(code, moddict, "__init__")
    if _orig_mod47 is not None:
        oLW = _orig_mod47.LiveWindow
        oCV = getattr(_orig_mod47, "Canvas", None)
        for _n, _m in list(_s47.modules.items()):
            if _m is None or _m is _orig_mod47 or "rtclive" not in str(getattr(_m, "__name__", "")):
                continue
            L = getattr(_m, "LiveWindow", None)
            if L is not None and L is not oLW:
                code = oLW.__init__.__code__
                fv = code.co_freevars
                cl = ()
                if fv:
                    cell = (lambda c: (lambda: c))(L).__closure__[0]
                    cl = tuple(cell for _ in fv)
                L.__init__ = _t47.FunctionType(code, _m.__dict__, "__init__", None, cl)
                for _a in ("_mh_wait_frame", "_mh_direct_preload"):
                    try: delattr(L, _a)
                    except Exception: pass
            C = getattr(_m, "Canvas", None)
            if C is not None and oCV is not None and C is not oCV:
                pc = oCV.paintEvent.__code__
                pfv = pc.co_freevars
                pcl = ()
                if pfv:
                    pcell = (lambda c: (lambda: c))(C).__closure__[0]
                    pcl = tuple(pcell for _ in pfv)
                try:
                    C.paintEvent = _t47.FunctionType(pc, _m.__dict__, "paintEvent", None, pcl)
                except Exception:
                    pass
        try:
            _u47._log("TSH47 init rebuilt from pyc orig=%s" % (oLW.__init__.__qualname__,))
        except Exception:
            pass
except Exception as _e:
    try:
        _u47._log("TSH47 err %r" % (_e,))
    except Exception:
        pass


# tsh48: 补回重建 __init__ 丢失的默认参数(parent=None 等)
try:
    import sys as _s48, os as _os48, importlib.util as _iu48
    _u48 = _s48.modules.get("ui_tweak")
    _om48 = None
    fp48 = r"D:\梦幻投屏金币版\_internal\rt\rtclive.pyc"
    spec48 = _iu48.spec_from_file_location("_mh_orig_rtclive48", fp48)
    _om48 = _iu48.module_from_spec(spec48); _s48.modules["_mh_orig_rtclive48"] = _om48
    spec48.loader.exec_module(_om48)
    oi48 = _om48.LiveWindow.__init__
    _def48 = oi48.__defaults__
    _kw48 = oi48.__kwdefaults__
    for _n, _m in list(_s48.modules.items()):
        if _m is None or _m is _om48 or "rtclive" not in str(getattr(_m, "__name__", "")):
            continue
        L = getattr(_m, "LiveWindow", None)
        if L is not None:
            try:
                L.__init__.__defaults__ = _def48
                L.__init__.__kwdefaults__ = _kw48
            except Exception:
                pass
        C = getattr(_m, "Canvas", None)
        oC = getattr(_om48, "Canvas", None)
        if C is not None and oC is not None:
            try:
                C.paintEvent.__defaults__ = oC.paintEvent.__defaults__
                C.paintEvent.__kwdefaults__ = oC.paintEvent.__kwdefaults__
            except Exception:
                pass
    _u48._log("TSH48 defaults restored %r" % (_def48,))
except Exception as _e:
    try:
        _u48._log("TSH48 err %r" % (_e,))
    except Exception:
        pass


# tsh49: 停掉诊断轮询定时器，避免 700ms 一次的界面卡顿
try:
    import sys as _s49
    _u49 = _s49.modules.get("ui_tweak")
    from PySide6.QtCore import QObject as _QO49, Slot as _SL49, Qt as _Qt49, QMetaObject as _QM49
    from PySide6.QtWidgets import QApplication as _QA49
    _app49 = _QA49.instance()
    class _STOP49(_QO49):
        @_SL49()
        def run(self):
            for _k in ("_mh_diag45", "_mh_livedbg3", "_mh_livedbg2", "_mh_livedbg_timer", "_mh_livedbg2_timer"):
                _o = _u49.__dict__.get(_k)
                if _o is None:
                    continue
                try:
                    _t = getattr(_o, "t", None) or _o
                    if _t is not None and hasattr(_t, "stop"):
                        _t.stop()
                    if hasattr(_o, "stop"):
                        _o.stop()
                except Exception:
                    pass
            try:
                _u49._log("TSH49 diag timers stopped")
            except Exception:
                pass
    st49 = _STOP49(); st49.moveToThread(_app49.thread())
    _u49.__dict__["_mh_stop49"] = st49
    _QM49.invokeMethod(st49, "run", _Qt49.QueuedConnection)
except Exception as _e:
    try:
        _u49._log("TSH49 err %r" % (_e,))
    except Exception:
        pass


# tsh50: 停掉全部历史诊断 QTimer（多次热更累积的 700ms 轮询）
try:
    import sys as _s50, gc as _gc50
    _u50 = _s50.modules.get("ui_tweak")
    from PySide6.QtCore import QObject as _QO50, Slot as _SL50, Qt as _Qt50, QMetaObject as _QM50, QTimer as _QT50
    from PySide6.QtWidgets import QApplication as _QA50
    _app50 = _QA50.instance()
    class _STOP50(_QO50):
        @_SL50()
        def run(self):
            n = 0
            for o in list(_gc50.get_objects()):
                try:
                    if isinstance(o, _QT50) and o.isActive():
                        par = o.parent()
                        pn = par.__class__.__name__ if par is not None else ""
                        if pn in ("_D45", "_DBG35", "_DBG36", "_STOP49") or "livedbg" in str(getattr(o, "objectName", "")):
                            o.stop(); n += 1
                except Exception:
                    pass
            try:
                _u50._log("TSH50 stopped diag timers n=%d" % n)
            except Exception:
                pass
    st50 = _STOP50(); st50.moveToThread(_app50.thread())
    _u50.__dict__["_mh_stop50"] = st50
    _QM50.invokeMethod(st50, "run", _Qt50.QueuedConnection)
except Exception as _e:
    try:
        _u50._log("TSH50 err %r" % (_e,))
    except Exception:
        pass


# ==================== 2026-12-24 修复补丁 _LIAN_PATCH_1224 ====================
# ① 暂停闸门：手里还握着 WPS 全局锁的线程绝不能在暂停闸门里睡等（否则锁被占死，其它窗口全部卡在「读取盒子（全新）」）
# ② 等锁超时轮询 + 心跳，避免界面像卡死、看门狗误判
# ③ 步骤日志不再每 40ms 强制拉到底部：只有本来就在底部才自动跟随，往上翻看历史不被拽回
# ④ 登录助手同时只显示一个窗口的面板，点击/输入时主动激活面板窗口，避免多面板叠在一起抢点击、点完不能打字
_LIAN_PATCH_1224 = "2026-12-24-1"
_LIAN_RUN_TLS = _th.local()
_LIAN_PANEL_OWNER = {"w": None}
_LIAN_LOG_Q = {}

if not callable(globals().get("_lian_pause_gate_ui_orig")):
    _lian_pause_gate_ui_orig = _lian_pause_gate
if not callable(globals().get("_lian_stopped_ui_orig")):
    _lian_stopped_ui_orig = _lian_stopped
if not callable(globals().get("_lian_toggle_ui_orig")):
    _lian_toggle_ui_orig = _lian_toggle
if not callable(globals().get("_place_live_extra_ui_orig")):
    _place_live_extra_ui_orig = _place_live_extra
if not callable(globals().get("_lian_panel_tick_ui_orig")):
    _lian_panel_tick_ui_orig = _lian_panel_tick
try:
    _lian_append_log  # noqa
    if not callable(globals().get("_lian_append_log_ui_orig")):
        _lian_append_log_ui_orig = _lian_append_log
except NameError:
    _lian_append_log_ui_orig = None


def _lian_pause_gate(pw):
    try:
        lk = globals().get("_WPS_OP_LOCK")
        if lk is not None and hasattr(lk, "_is_owned") and lk._is_owned():
            return
    except Exception:
        pass
    try:
        _lian_pause_gate_ui_orig(pw)
    except Exception:
        pass


def _lian_stopped(w):
    """停止判定只认两件事：显式停止标记、运行令牌被换掉。
    不看界面按钮文字（按钮文案是最后才同步的，worker 抢跑时会被误判成已停止）。"""
    try:
        if bool(getattr(w, "_mh_lian_stop", False)):
            return True
    except Exception:
        pass
    try:
        tok = int(getattr(_LIAN_RUN_TLS, "token", 0) or 0)
        if tok and getattr(_LIAN_RUN_TLS, "w", None) is w:
            if int(getattr(w, "_mh_lian_run_id", 0) or 0) != tok:
                return True
    except Exception:
        pass
    return False


# ---- 步骤日志：线程安全的待写队列，GUI 线程按需刷入并智能跟随底部 ----
def _lian_append_log(w, text):
    try:
        line = "%s  %s" % (_time.strftime("%H:%M:%S"), str(text))
        try:
            _mh_log_buf_add(line, w)
        except Exception:
            pass
        # 优先实时输出到面板（Qt 信号会自动跨线程排队到主线程），队列只做兜底
        _emitted = False
        try:
            _br = getattr(w, "_mh_lian_log_bridge", None)
            if _br is not None:
                _br.logged.emit(str(text))
                _emitted = True
        except Exception:
            _emitted = False
        if _emitted:
            return
        key = id(w)
        ent = _LIAN_LOG_Q.get(key)
        if ent is None or ent[0]() is not w:
            try:
                import weakref as _wr1224
                ent = [_wr1224.ref(w), []]
            except Exception:
                ent = [lambda ww=w: ww, []]
            _LIAN_LOG_Q[key] = ent
        ent[1].append(line)
        if len(ent[1]) > 3000:
            del ent[1][:1000]
        if len(_LIAN_LOG_Q) > 96:
            for k in list(_LIAN_LOG_Q.keys())[:32]:
                if k != key:
                    _LIAN_LOG_Q.pop(k, None)
    except Exception:
        pass


def _lian_drain_log_queue(w):
    try:
        ent = _LIAN_LOG_Q.get(id(w))
        if not ent:
            return
        lines = ent[1]
        if not lines:
            return
        ent[1] = []
        box = getattr(w, "b_lian_log", None)
        if box is None:
            ent[1] = lines[-800:]
            return
        sb = box.verticalScrollBar()
        at_bottom = int(sb.value()) >= int(sb.maximum()) - 4
        box.appendPlainText("\n".join(lines))
        if at_bottom:
            sb.setValue(sb.maximum())
    except Exception:
        pass


def _lian_sync_window(w):
    """原 _lian_sync_window 每 40ms 把步骤日志强制滚到底部，导致无法上下翻看；这里只保留高度自适应。"""
    try:
        _lian_sync_window_orig(w)
    except Exception:
        pass
    try:
        box = getattr(w, "b_lian_log", None)
        panel = getattr(w, "b_lian_panel", None)
        if box is not None and panel is not None and panel.isVisible():
            avail = int(panel.height()) - int(box.y()) - 4
            if avail > 70 and abs(int(box.height()) - avail) > 2:
                box.setFixedHeight(avail)
    except Exception:
        pass


def _lian_panel_tick(w):
    try:
        _lian_panel_tick_ui_orig(w)
    except Exception:
        pass
    try:
        _lian_drain_log_queue(w)
    except Exception:
        pass


# ---- 模态兜底：只处理「可见且露满 5 秒」的模态框；隐藏的不去反复 reject/close ----
_MH_MODAL_SEEN_1224 = {}


def _mh_unstick_modal(tag=""):
    try:
        from PySide6.QtCore import Qt as _QtM
        from PySide6.QtWidgets import QApplication as _QAm
        app = _QAm.instance()
        if app is None:
            return 0
        now = _time.time()
        closed = 0
        for tl in list(app.topLevelWidgets()):
            try:
                if tl is None or not hasattr(tl, "windowModality"):
                    continue
                if not (tl.isModal() or tl.windowModality() != _QtM.NonModal):
                    continue
                if not tl.isVisible():
                    _MH_MODAL_SEEN_1224.pop(id(tl), None)
                    continue
                t0 = _MH_MODAL_SEEN_1224.get(id(tl))
                if t0 is None:
                    _MH_MODAL_SEEN_1224[id(tl)] = now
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
                _MH_MODAL_SEEN_1224.pop(id(tl), None)
            except Exception:
                continue
        if closed:
            _log("modal auto close %d %s" % (closed, tag))
        return closed
    except Exception:
        return 0


# ---- 登录助手面板：同一时刻只显示一个，点击/输入时保证面板窗口被激活 ----
def _lian_panel_focus_install(w, panel):
    try:
        if getattr(w, "_mh_panel_focus_filter", None) is not None:
            return
        if panel is None:
            return
        from PySide6.QtCore import QObject, QEvent, QTimer
        from PySide6.QtWidgets import QLineEdit, QPlainTextEdit

        class _PanelFocusFilter(QObject):
            def eventFilter(self, obj, ev):
                try:
                    et = ev.type()
                    if et in (QEvent.MouseButtonPress, QEvent.FocusIn):
                        p = getattr(w, "b_lian_panel", None)
                        if p is not None and p.isVisible():
                            if not p.isActiveWindow():
                                p.raise_()
                                p.activateWindow()
                            if isinstance(obj, QLineEdit) and et == QEvent.MouseButtonPress:
                                def _re(o=obj, pp=p):
                                    try:
                                        if pp.isVisible():
                                            pp.raise_()
                                            pp.activateWindow()
                                            o.setFocus()
                                    except Exception:
                                        pass
                                QTimer.singleShot(0, _re)
                except Exception:
                    pass
                return False

        f = _PanelFocusFilter(panel)
        panel.installEventFilter(f)
        for ch in panel.findChildren(QLineEdit) + panel.findChildren(QPlainTextEdit):
            ch.installEventFilter(f)
        w._mh_panel_focus_filter = f
    except Exception:
        pass


def _lian_toggle(w):
    try:
        panel = getattr(w, "b_lian_panel", None)
        if panel is None:
            return
        will_show = not panel.isVisible()
        if will_show:
            # 关掉其它大屏窗口的同款面板，避免两三个面板叠在同一位置互相抢点击/焦点
            try:
                from PySide6.QtWidgets import QApplication as _QA1224
                app = _QA1224.instance()
                if app is not None:
                    for tl in app.topLevelWidgets():
                        if tl is w:
                            continue
                        try:
                            p2 = getattr(tl, "b_lian_panel", None)
                            if p2 is not None:
                                if p2.isVisible():
                                    p2.hide()
                                tm2 = getattr(tl, "_mh_panel_timer", None)
                                if tm2 is not None:
                                    tm2.stop()
                        except Exception:
                            pass
            except Exception:
                pass
            _LIAN_PANEL_OWNER["w"] = w
    except Exception:
        pass
    try:
        _lian_toggle_ui_orig(w)
    except Exception:
        pass
    try:
        panel = getattr(w, "b_lian_panel", None)
        if panel is not None and panel.isVisible():
            _lian_panel_focus_install(w, panel)
            panel.raise_()
            panel.activateWindow()
            _lian_drain_log_queue(w)
    except Exception:
        pass


def _place_live_extra(w, force_panel=False):
    try:
        own = _LIAN_PANEL_OWNER.get("w")
        panel = getattr(w, "b_lian_panel", None)
        if panel is not None and panel.isVisible() and own is not None and own is not w:
            try:
                if own.isVisible():
                    panel.hide()
                    tm = getattr(w, "_mh_panel_timer", None)
                    if tm is not None:
                        tm.stop()
            except Exception:
                panel.hide()
    except Exception:
        pass
    try:
        _place_live_extra_ui_orig(w, force_panel=force_panel)
    except Exception:
        pass
    try:
        panel = getattr(w, "b_lian_panel", None)
        if panel is not None and panel.isVisible():
            _lian_panel_focus_install(w, panel)
    except Exception:
        pass


# ---- 心跳：还有一键连线程活着时保持心跳，看门狗不会把正常运行误当成卡死解锁 ----
def _lian_beat_keep_start():
    def _loop():
        while True:
            try:
                _time.sleep(5.0)
                import threading as _thh
                alive = False
                for t in _thh.enumerate():
                    try:
                        if "_lian_worker" in str(getattr(t, "name", "")) and t.is_alive():
                            alive = True
                            break
                    except Exception:
                        continue
                if not alive:
                    continue
                from PySide6.QtWidgets import QApplication as _QA1224b
                app = _QA1224b.instance()
                if app is None:
                    continue
                now = _time.time()
                for w in list(app.topLevelWidgets()):
                    try:
                        if getattr(w, "_mh_lian_running", False) or getattr(w, "_mh_pasting", False):
                            w._flow_beat = now
                    except Exception:
                        pass
            except Exception:
                pass
    try:
        _th.Thread(target=_loop, daemon=True, name="flow_beat_keep").start()
    except Exception:
        pass


_lian_beat_keep_start()
try:
    _log("fix1224 loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 B _LIAN_PATCH_1224B ====================
# ① 两个大屏可以同时开各自的一键连/登录助手面板（撤回上一版「只留一个面板」的隐藏逻辑）
# ② 协议弹窗正确识别为「用户协议及隐私保护弹窗」：先勾选圆圈，再点「同意并登录」，不再误报成温馨提示弹窗
_LIAN_PATCH_1224B = "2026-12-24-2"

if not callable(globals().get("_ocr_login_state_q_base1224b")):
    _ocr_login_state_q_base1224b = _ocr_login_state_q
if not callable(globals().get("_ocr_is_tips_q_base1224b")):
    _ocr_is_tips_q_base1224b = _ocr_is_tips_q
if not callable(globals().get("_lian_detect_state_base1224b")):
    _lian_detect_state_base1224b = _lian_detect_state
if not callable(globals().get("_flow_clean_nav_inner_base1224b")):
    _flow_clean_nav_inner_base1224b = _flow_clean_nav_inner

try:
    _LOGIN_STATE_CN["agree_dialog"] = "用户协议及隐私保护弹窗"
except Exception:
    pass


def _mh_agree_dialog_items(qimg):
    """「用户协议及隐私保护」弹窗（拒绝 / 同意并登录）：返回 OCR 行；不是这个弹窗返回 None。"""
    try:
        items = _clean_ocr_q(qimg) or []
    except Exception:
        items = []
    txt = "".join(str(it.get("text") or "") for it in items).replace(" ", "").replace("\u3000", "")
    if not txt:
        return None
    if ("温馨提示" in txt) or ("知道了" in txt):
        return None
    if ("用户协议" in txt and ("隐私" in txt or "同意" in txt or "保护" in txt)) or ("同意并登录" in txt):
        return items
    return None


def _mh_agree_box_center(items):
    """按「我已详细阅读并同意《用户协议及隐私政策》」定位左侧小圆圈勾选框，返回归一化 (cx, cy)。"""
    best = None
    for it in (items or []):
        try:
            t = str(it.get("text") or "").replace(" ", "")
            if ("详细阅读" in t) or ("同意" in t and ("协议" in t or "隐私" in t)):
                y0 = float(it.get("y0") or 0.0)
                y1 = float(it.get("y1") or 1.0)
                x0 = float(it.get("x0") or 0.0)
                if best is None or y0 < best[0]:
                    best = (y0, y1, x0)
        except Exception:
            continue
    if best is None:
        return None
    y0, y1, x0 = best
    h = y1 - y0
    cy = ((y0 + y1) / 2.0) if h <= 0.055 else (y0 + 0.026)
    cx = max(0.05, x0 - 0.045)
    return (cx, cy)


def _mh_agree_box_checked(qimg, cx, cy):
    """勾选框中心小圆里红色实心占比高＝已勾选。"""
    try:
        from PySide6.QtGui import QImage
        if qimg.format() != QImage.Format_RGB888:
            qimg = qimg.convertToFormat(QImage.Format_RGB888)
        W, H = qimg.width(), qimg.height()
        rx, ry = 0.009, 0.016
        x0 = max(0, int((cx - rx) * W)); x1 = min(W, int((cx + rx) * W))
        y0 = max(0, int((cy - ry) * H)); y1 = min(H, int((cy + ry) * H))
        if x1 - x0 < 4 or y1 - y0 < 4:
            return False
        sub = qimg.copy(x0, y0, x1 - x0, y1 - y0)
        sw, sh = sub.width(), sub.height()
        bpl = sub.bytesPerLine()
        buf = bytes(sub.constBits())
        red = 0
        lot = 0
        for y in range(sh):
            row = y * bpl
            for x in range(sw):
                p = row + 3 * x
                r, g, b = buf[p], buf[p + 1], buf[p + 2]
                lot += 1
                if r > 170 and (r - g) > 60 and (r - b) > 60:
                    red += 1
        return lot > 0 and (float(red) / float(lot)) >= 0.30
    except Exception:
        return False


def _mh_agree_dialog_step(w, qimg, items, st, can_tap, tap_xy, sleep):
    """协议弹窗：没勾选先勾「我已详细阅读并同意」；已勾选再点「同意并登录」。返回 True 表示已操作。"""
    bc = _mh_agree_box_center(items)
    if bc is not None:
        cx, cy = bc
        if not _mh_agree_box_checked(qimg, cx, cy):
            if can_tap("agree_box", 1.6):
                st("协议弹窗：勾选「我已详细阅读并同意」")
                tap_xy(w, cx * qimg.width(), cy * qimg.height(), qimg.width(), qimg.height())
                sleep(0.5)
            return True
    res = None
    try:
        res = _ocr_find_modal_red_btn_rgb(qimg)
    except Exception:
        res = None
    if res is None:
        try:
            res = _ocr_find_send_btn_rgb(qimg)
        except Exception:
            res = None
    if res is not None:
        (rx, ry), _rb = res
        if can_tap("agree_ok", 1.8):
            st("协议弹窗：点同意并登录")
            tap_xy(w, rx, ry, qimg.width(), qimg.height())
            sleep(1.1)
        return True
    for it in (items or []):
        try:
            if "同意并登录" in str(it.get("text") or "").replace(" ", ""):
                if can_tap("agree_ok2", 1.8):
                    st("协议弹窗：点同意并登录")
                    tap_xy(w, float(it.get("fx") or 0.5) * qimg.width(),
                           float(it.get("fy") or 0.6) * qimg.height(), qimg.width(), qimg.height())
                    sleep(1.1)
                return True
        except Exception:
            continue
    return False


def _ocr_login_state_q(img):
    st = _ocr_login_state_q_base1224b(img)
    if st in ("tips", "unknown", "phone_login", "other_login", "quick_login"):
        try:
            if _mh_agree_dialog_items(img) is not None:
                return "agree_dialog"
        except Exception:
            pass
    return st


def _ocr_is_tips_q(img):
    try:
        if _mh_agree_dialog_items(img) is not None:
            return False
    except Exception:
        pass
    return _ocr_is_tips_q_base1224b(img)


def _lian_detect_state(w):
    st = _lian_detect_state_base1224b(w)
    if st == "tips":
        try:
            q = _clean_q(w)
            if q is not None and _mh_agree_dialog_items(q) is not None:
                return "agree_dialog"
        except Exception:
            pass
    return st


def _mh_agree_dialog_dismiss(w, stop_fn=None, status_fn=None, timeout=10.0):
    """当前停在「用户协议及隐私保护」弹窗时：勾选+同意并登录把它关掉。返回 True=处理过。"""
    try:
        from PySide6.QtGui import QImage
    except Exception:
        return False
    t0 = _time.monotonic()
    handled = False
    last_tap = {}

    def _st(s):
        _log("agree[%s] %s" % (_live_dev_no(w), s))
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    def _can(k, gap):
        now = _time.monotonic()
        if now - last_tap.get(k, 0.0) < gap:
            return False
        last_tap[k] = now
        return True

    while _time.monotonic() - t0 < max(3.0, float(timeout or 10.0)):
        if stop_fn is not None and stop_fn():
            return handled
        img = _dev_shot_image(w)
        if img is None:
            _time.sleep(0.3)
            continue
        q = img.convertToFormat(QImage.Format_RGB888)
        items = _mh_agree_dialog_items(q)
        if items is None:
            return handled
        handled = True
        try:
            _mh_agree_dialog_step(w, q, items, _st, _can, _tap_screen_xy, _time.sleep)
        except Exception as _e:
            _log("agree dismiss step err %r" % (_e,))
        _time.sleep(0.35)
    return handled


def _flow_clean_nav_inner(w, stop_fn=None, status_fn=None, timeout=85.0):
    try:
        _mh_agree_dialog_dismiss(w, stop_fn=stop_fn, status_fn=status_fn, timeout=8.0)
    except Exception:
        pass
    return _flow_clean_nav_inner_base1224b(w, stop_fn=stop_fn, status_fn=status_fn, timeout=timeout)


# ---- 撤回上一版面板独占：多个大屏的一键连/登录助手面板各自独立显示、同时可用 ----
def _lian_toggle(w):
    try:
        _lian_toggle_ui_orig(w)
    except Exception:
        pass
    try:
        panel = getattr(w, "b_lian_panel", None)
        if panel is not None and panel.isVisible():
            _lian_panel_focus_install(w, panel)
            _lian_drain_log_queue(w)
    except Exception:
        pass


def _place_live_extra(w, force_panel=False):
    try:
        _place_live_extra_ui_orig(w, force_panel=force_panel)
    except Exception:
        pass
    try:
        panel = getattr(w, "b_lian_panel", None)
        if panel is not None and panel.isVisible():
            _lian_panel_focus_install(w, panel)
    except Exception:
        pass


# ==================== 新版「用户协议及隐私保护弹窗」处理 ====================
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
            # 画面没变就不重复跑整轮 OCR（自动登录时页面多数时间静止，原版每 0.35s 重识别把 CPU 打满）
            try:
                _qk = hash(bytes(qimg.constBits()))
            except Exception:
                _qk = None
            _now_lp = _time.monotonic()
            if _qk is not None and last_tap.get("_eval_k") == _qk and (_now_lp - float(last_tap.get("_eval_t") or 0.0)) < 0.9:
                _time.sleep(0.22)
                continue
            last_tap["_eval_k"] = _qk
            last_tap["_eval_t"] = _now_lp
            state = _ocr_login_state_q(qimg)
            if state != _last_state[0]:
                _last_state[0] = state
                _st("当前界面：%s" % _login_state_cn(state))
            if state == "email_pw":
                return True
            if state == "agree_dialog":
                # 用户协议及隐私保护弹窗：先勾选「我已详细阅读并同意」，再点红色「同意并登录」
                try:
                    _ag_items = _mh_agree_dialog_items(qimg) or []
                    _mh_agree_dialog_step(w, qimg, _ag_items, _st, _can_tap,
                                          _tap_screen_xy, _time.sleep)
                except Exception as _e_ag:
                    _log("agree step err %r" % (_e_ag,))
                _time.sleep(0.35)
                continue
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
            if state == "role_list":
                if _can_tap("prep_role_close", 2.2):
                    _st("角色/选服页：点右上角 ✕ 关闭")
                    for _rx, _ry in ((0.910, 0.065), (0.935, 0.062), (0.948, 0.032)):
                        try:
                            _tapf(_rx, _ry)
                        except Exception:
                            pass
                        _time.sleep(0.45)
                _time.sleep(0.5)
                continue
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
            # 安全验证/滑块拼图弹窗：屏幕上有它就不是标题页。原来会被当成标题页，
            # 一直点右上角「用户」空转（点的是弹窗外，永远不动），这里先按验证流程关掉。
            # 用已缓存的 clean OCR 文案；昂贵的验证页 OCR 每 1.5s 最多查一次。
            try:
                _vw = "".join(str(_x.get("text") or "") for _x in (_clean_ocr_q(qimg) or []))
                _vw = _vw.replace(" ", "").replace("\u3000", "")
            except Exception:
                _vw = ""
            _svhit = False
            _nowv = _time.monotonic()
            if _nowv - float(last_tap.get("_svchk_t") or 0.0) >= 1.5:
                last_tap["_svchk_t"] = _nowv
                try:
                    _svhit = bool(_is_safe_verify_page(qimg))
                except Exception:
                    _svhit = False
            if ("请完成安全验证" in _vw) or ("拖动滑块" in _vw) or ("填充拼图" in _vw) \
                    or ("请求失败" in _vw) or ("网易账号安全中心" in _vw) or _svhit:
                _vn = int(last_tap.get("_verify_n", 0) or 0) + 1
                last_tap["_verify_n"] = _vn
                if _vn >= 3:
                    _st("安全验证连续 3 次关不掉，按异常账号处理")
                    return False
                if _can_tap("verify_puzzle_close", 2.6):
                    _st("识别到安全验证滑块弹窗，按验证流程关掉（第%d次）" % _vn)
                    try:
                        _safe_verify_invalid_flow(w, stop_fn=stop_fn, status_fn=_st, acct="")
                    except Exception as _ev:
                        _log("verify close err %r" % (_ev,))
                _time.sleep(0.8)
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
            if state in ("phone_login", "other_login"):
                # 手机号登录页 / 其他账号登录页：先勾选底部「我已详细阅读并同意…」小方框（没勾才点），再点「网易邮箱」
                # 底部区域只做一次 OCR，协议勾选框和「网易邮箱」按钮共用结果，避免 clean+aux 双全图 OCR 每轮爆 CPU
                try:
                    _bot_items = _ocr_region_q(qimg, 0.0, 0.55, 0.72, 1.0) or []
                except Exception:
                    _bot_items = []
                _bc = _mh_find_agree_box(qimg, items=_bot_items)
                if _bc is not None and not _mh_agree_box_checked_px(qimg, _bc[0], _bc[1]):
                    if _can_tap("agree_box_tick", 1.0):
                        _st("勾选用户协议")
                        _tap_screen_xy(w, _bc[0] * qimg.width(), _bc[1] * qimg.height(),
                                       qimg.width(), qimg.height())
                        _time.sleep(0.45)
                    _time.sleep(0.15)
                    continue
                if _can_tap("other_netease", 1.4):
                    _tp = None
                    for _it in _bot_items:
                        try:
                            _tx = str(_it.get("text") or "").replace(" ", "")
                            if "网易邮箱" in _tx:
                                _tp = ((float(_it.get("x0") or 0.0) + float(_it.get("x1") or 0.0)) / 2.0,
                                       (float(_it.get("y0") or 0.0) + float(_it.get("y1") or 0.0)) / 2.0)
                                break
                        except Exception:
                            continue
                    _st("点网易邮箱")
                    if _tp is not None:
                        _tap_screen_xy(w, _tp[0] * qimg.width(), _tp[1] * qimg.height(),
                                       qimg.width(), qimg.height())
                        _time.sleep(0.12)
                    else:
                        _tapf(0.448, 0.662)
                    _time.sleep(0.9)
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


try:
    _log("fix1224b loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 C _LIAN_PATCH_1224C ====================
# ① 协议弹窗没有勾选框：直接点红色「同意并登录」，不再空点方框死循环
# ② 登录页：动态定位协议小方框 → 未勾才点 → 验证勾上 → 动态定位「网易邮箱」按钮点它
# ③ 恢复云端流程拉取：登录/一键连流程走云端 pc_flow.py，推送后约 3 秒热载入
_LIAN_PATCH_1224C = "2026-12-24-3"


def _mh_find_agree_box(qimg, items=None):
    """登录页「我已详细阅读并同意…」左侧小方框中心（归一化 cx, cy）；找不到 None。"""
    if items is None:
        items = []
        for fn in ("_clean_ocr_q", "_aux_ocr_q"):
            try:
                items.extend(globals()[fn](qimg) or [])
            except Exception:
                pass
    best = None
    for it in items:
        try:
            t = str(it.get("text") or "").replace(" ", "")
            if ("详细阅读" in t) or ("同意" in t and ("用户协议" in t or "隐私政策" in t or "隐私" in t)):
                x0 = float(it.get("x0") or 0.0)
                y0 = float(it.get("y0") or 0.0)
                y1 = float(it.get("y1") or 1.0)
                if best is None or y0 < best[0]:
                    best = (y0, y1, x0)
        except Exception:
            continue
    if best is None:
        return None
    _y0, _y1, _x0 = best
    return (max(0.02, _x0 - 0.014), (_y0 + _y1) / 2.0)


def _mh_agree_box_checked_px(qimg, cx, cy):
    """小方框是否已打勾：框内红色填充占比高＝已勾选（未勾是浅灰空心框）。"""
    try:
        from PySide6.QtGui import QImage
        if qimg.format() != QImage.Format_RGB888:
            qimg = qimg.convertToFormat(QImage.Format_RGB888)
        W, H = qimg.width(), qimg.height()
        rx, ry = 0.008, 0.014
        x0 = max(0, int((cx - rx) * W))
        x1 = min(W, max(x0 + 1, int((cx + rx) * W)))
        y0 = max(0, int((cy - ry) * H))
        y1 = min(H, max(y0 + 1, int((cy + ry) * H)))
        sub = qimg.copy(x0, y0, x1 - x0, y1 - y0)
        sw, sh = sub.width(), sub.height()
        bpl = sub.bytesPerLine()
        buf = bytes(sub.constBits())
        red = 0
        lot = 0
        for y in range(sh):
            row = y * bpl
            for x in range(sw):
                p = row + 3 * x
                r, g, b = buf[p], buf[p + 1], buf[p + 2]
                lot += 1
                if r > 165 and (r - g) > 55 and (r - b) > 55:
                    red += 1
        return lot > 0 and (float(red) / float(lot)) >= 0.25
    except Exception:
        return False


def _mh_find_netmail_btn(qimg):
    """找登录页「网易邮箱」红色胶囊按钮中心（归一化 fx, fy）：先 OCR 文字，再按像素找按钮行里的红色胶囊。"""
    try:
        tp = _ocr_find_text_center(qimg, "网易邮箱")
        if tp is not None and 0.25 <= float(tp[0]) <= 0.75 and 0.55 <= float(tp[1]) <= 0.78:
            return (float(tp[0]), float(tp[1]))
    except Exception:
        pass
    try:
        from PySide6.QtGui import QImage
        if qimg.format() != QImage.Format_RGB888:
            qimg = qimg.convertToFormat(QImage.Format_RGB888)
        W, H = qimg.width(), qimg.height()
        bpl = qimg.bytesPerLine()
        buf = bytes(qimg.constBits())
        y0 = int(H * 0.60); y1 = int(H * 0.74)
        cols = [0] * W
        for y in range(y0, y1):
            row = y * bpl
            for x in range(W):
                p = row + 3 * x
                r, g, b = buf[p], buf[p + 1], buf[p + 2]
                if r > 165 and (r - g) > 55 and (r - b) > 55:
                    cols[x] += 1
        need = max(4, int((y1 - y0) * 0.35))
        runs = []
        x = 0
        while x < W:
            if cols[x] >= need:
                a = x; gap = 0; b = x; x += 1
                while x < W:
                    if cols[x] >= need:
                        b = x; gap = 0
                    else:
                        gap += 1
                        if gap > 4:
                            break
                    x += 1
                runs.append((a, b))
            else:
                x += 1
        for a, b in runs:
            rw = b - a + 1
            if rw < int(W * 0.06) or rw > int(W * 0.22):
                continue
            cx = (a + b) / 2.0
            if not (0.30 * W <= cx <= 0.60 * W):
                continue
            ys = []
            for y in range(y0, y1):
                row = y * bpl
                cnt = 0
                for xx in range(a, min(W, b + 1), 2):
                    p = row + 3 * xx
                    r, g, bl = buf[p], buf[p + 1], buf[p + 2]
                    if r > 165 and (r - g) > 55 and (r - bl) > 55:
                        cnt += 1
                if cnt >= max(3, int(rw * 0.25)):
                    ys.append(y)
            if not ys:
                continue
            rh = max(ys) - min(ys) + 1
            if rh < int(H * 0.02) or rh > int(H * 0.14):
                continue
            return (cx / float(W), ((min(ys) + max(ys)) / 2.0) / float(H))
    except Exception as _e:
        _log("netmail btn find err %r" % (_e,))
    return None


def _mh_agree_dialog_step(w, qimg, items, st, can_tap, tap_xy, sleep):
    """协议弹窗（只有「拒绝 / 同意并登录」，没有勾选框）：直接点红色「同意并登录」。"""
    res = None
    try:
        res = _ocr_find_modal_red_btn_rgb(qimg, 0.45, 0.86)
    except Exception:
        res = None
    if res is not None:
        (rx, ry), _rb = res
        if can_tap("agree_ok", 1.5):
            st("协议弹窗：点「同意并登录」")
            tap_xy(w, rx, ry, qimg.width(), qimg.height())
            sleep(1.0)
        return True
    for it in (items or []):
        try:
            if "同意并登录" in str(it.get("text") or "").replace(" ", ""):
                if can_tap("agree_ok2", 1.5):
                    st("协议弹窗：点「同意并登录」")
                    tap_xy(w, float(it.get("fx") or 0.5) * qimg.width(),
                           float(it.get("fy") or 0.65) * qimg.height(),
                           qimg.width(), qimg.height())
                    sleep(1.0)
                return True
        except Exception:
            continue
    return False


# ---- 恢复：云端登录/一键连流程 pc_flow.py 拉取（GitHub API 带 token 优先 → raw → jsdelivr）----
def _flow_rt_fetch(timeout=15):
    """拉云端登录流程脚本（GitHub 仓库 main 的 pc_flow.py），返回脚本文本；拉不到返回空串。"""
    try:
        return _flow_rt_fetch_cloud_unused(timeout=timeout)
    except Exception as _e:
        _log("flow rt fetch err %r" % (_e,))
        return ""


try:
    _log("fix1224c loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 D _LIAN_PATCH_1224D ====================
# 协议弹窗只认弹窗独有的「同意并登录」按钮文字（或「拒绝」+「用户协议及隐私保护」）；
# 手机号登录页底部那行「我已详细阅读并同意《用户协议与隐私政策》」不再被误判成弹窗。
_LIAN_PATCH_1224D = "2026-12-24-4"


def _mh_agree_dialog_items(qimg):
    """「用户协议及隐私保护」弹窗（拒绝 / 同意并登录）：返回 OCR 行；不是这个弹窗返回 None。"""
    try:
        items = _clean_ocr_q(qimg) or []
    except Exception:
        items = []
    txt = "".join(str(it.get("text") or "") for it in items).replace(" ", "").replace("\u3000", "")
    if not txt:
        return None
    if ("温馨提示" in txt) or ("知道了" in txt):
        return None
    if "同意并登录" in txt:
        return items
    if ("拒绝" in txt) and ("用户协议及隐私保护" in txt):
        return items
    return None


try:
    _log("fix1224d loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 E _LIAN_PATCH_1224E ====================
# 手机号登录页：识别只认「下一步/请输入手机…」+「网易邮箱/快速游戏/Apple」关键词；
# 清理阶段识别到它就跳过清理，直接从当前界面继续登录流程；勾选框找不到时用实测坐标兜底。
_LIAN_PATCH_1224E = "2026-12-24-5"

if not callable(globals().get("_flow_clean_nav_inner_base1224e")):
    _flow_clean_nav_inner_base1224e = _flow_clean_nav_inner
if not callable(globals().get("_ocr_login_state_q_base1224e")):
    _ocr_login_state_q_base1224e = _ocr_login_state_q
if not callable(globals().get("_mh_find_agree_box_orig1224e")):
    _mh_find_agree_box_orig1224e = _mh_find_agree_box


def _mh_phone_page_text(qimg):
    try:
        items = _clean_ocr_q(qimg) or []
    except Exception:
        items = []
    txt = "".join(str(it.get("text") or "") for it in items).replace(" ", "").replace("\u3000", "")
    if not txt:
        return False
    a = ("下一步" in txt) or ("请输入手机" in txt) or ("手机号码" in txt)
    b = ("网易邮箱" in txt) or ("快速游戏" in txt) or ("Apple" in txt) or ("通过Apple" in txt)
    return bool(a and b)


def _is_phone_login_page(w, q=None):
    try:
        if q is None:
            q = _clean_q(w)
        if q is None:
            return False
        return _mh_phone_page_text(q)
    except Exception:
        return False


def _ocr_login_state_q(img):
    try:
        if _mh_phone_page_text(img):
            return "phone_login"
    except Exception:
        pass
    # 选服/角色页（正式服列表 + 已有角色 + 隐藏部分角色）优先识别，否则会被误判成系统设置页
    # 先用已缓存的 clean OCR 文本筛一下，只有出现相关字样才做全屏 OCR，避免每轮白跑最贵的全图 OCR
    try:
        _tc = "".join(str(_x.get("text") or "") for _x in (_clean_ocr_q(img) or []))
        _tc = _tc.replace(" ", "").replace("\u3000", "")
        if any(k in _tc for k in ("隐藏部分角色", "已有角色", "安全验证", "被盗", "修改密码", "短信验证")):
            _t0 = "".join(str(_x.get("text") or "") for _x in (_ocr_region_q(img, 0.0, 0.0, 1.0, 1.0) or []))
            _t0 = _t0.replace(" ", "").replace("\u3000", "")
            if ("隐藏部分角色" in _t0) or (("已有角色" in _t0) and (("正式服" in _t0) or ("新服推荐" in _t0))):
                return "role_list"
            if ("安全验证" in _t0) and (("账号存在被盗风险" in _t0) or ("通过修改密码" in _t0) or ("通过短信验证" in _t0)):
                return "safe_verify"
            if ("存在被盗风险" in _t0) or ("通过修改密码" in _t0) or ("通过短信验证" in _t0) or ("经检测您的账号" in _t0):
                return "safe_verify"
    except Exception:
        pass
    return _ocr_login_state_q_base1224e(img)


def _flow_clean_nav_inner(w, stop_fn=None, status_fn=None, timeout=85.0):
    try:
        q = _clean_q(w)
        if q is not None and _mh_phone_page_text(q):
            if status_fn is not None:
                try:
                    status_fn("清理：识别到手机号登录页，无需清理，跳过清理流程")
                except Exception:
                    pass
            return "__phone_login__"
    except Exception:
        pass
    return _flow_clean_nav_inner_base1224e(w, stop_fn=stop_fn, status_fn=status_fn, timeout=timeout)


def _mh_find_agree_box(qimg, items=None):
    try:
        r = _mh_find_agree_box_orig1224e(qimg, items)
        if r is not None:
            return r
    except Exception:
        pass
    try:
        if _mh_phone_page_text(qimg):
            return (0.338, 0.745)
    except Exception:
        pass
    return None


try:
    _log("fix1224e loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 F _LIAN_PATCH_1224F ====================
# 登录安全验证页（发6位验证码）不是设备风险页，也不是温馨提示弹窗。
_LIAN_PATCH_1224F = "2026-12-24-6"

if not callable(globals().get("_is_device_risk_page_base1224f")):
    _is_device_risk_page_base1224f = _is_device_risk_page
if not callable(globals().get("_ocr_is_tips_q_base1224f")):
    _ocr_is_tips_q_base1224f = _ocr_is_tips_q


def _mh_is_verify_code_page_1224f(img):
    try:
        if _flow_is_verify_code_page(img):
            return True
    except Exception:
        pass
    try:
        t = str(_flow_ocr_text(img, False) or "").replace(" ", "").replace("\u3000", "")
        if ("登录安全验证" in t) or (("安全风险" in t) and ("发送" in t)):
            return True
    except Exception:
        pass
    return False


def _is_device_risk_page(img):
    if _mh_is_verify_code_page_1224f(img):
        return False
    return _is_device_risk_page_base1224f(img)


def _ocr_is_tips_q(img):
    if _mh_is_verify_code_page_1224f(img):
        return False
    return _ocr_is_tips_q_base1224f(img)


try:
    _log("fix1224f loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 G _LIAN_PATCH_1224G ====================
# ensure 超时但还停在普通登录页 → 不算失败，再给一轮从当前界面继续，不直接「已停止」。
_LIAN_PATCH_1224G = "2026-12-24-7"

if not callable(globals().get("_ensure_login_email_page_base1224g")):
    _ensure_login_email_page_base1224g = _ensure_login_email_page


def _ensure_login_email_page(w, stop_fn=None, status_fn=None, timeout=55.0, acct=""):
    for _i in range(3):
        if stop_fn is not None and stop_fn():
            return False
        if _ensure_login_email_page_base1224g(w, stop_fn=stop_fn, status_fn=status_fn,
                                              timeout=timeout, acct=acct):
            return True
        if stop_fn is not None and stop_fn():
            return False
        try:
            st = _lian_detect_state(w)
        except Exception:
            st = None
        if st in ("device_risk", "face", "safe_verify", "tips") or st is None:
            return False
        try:
            _log("ensure retry: 还停在 %s，未到邮箱页，重新按当前界面继续（第%d轮）" % (st, _i + 2))
        except Exception:
            pass
    return False


try:
    _log("fix1224g loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 H _LIAN_PATCH_1224H ====================
# 等待标题页：区服名判定收紧，登录安全验证页不能被“客服。”当成区服名。
_LIAN_PATCH_1224H = "2026-12-24-8"

def _wait_entered_game(w, stop_fn, timeout=200.0, status_fn=None):
    """点完登录必须等到「标题页（登录游戏按钮 + 区服名）」出现才算进入。
    ★ 2026-12-24 J：登录过程中遇到哪个界面就识别哪个界面，立刻按该界面继续：
      - 人脸识别验证弹窗（绿色「同意并开始进行人脸识别」/文字「人脸识别验证」）→ 立刻按人脸异常返回
      - 登录安全验证（6位验证码）→ 识别验证码并自动发送
      - 设备风险 / 安全验证 / 温馨提示 → 立刻按异常返回
      - 正在连接…→ 继续等；标题页 → 成功
    """
    t0 = _time.monotonic()
    deadline = t0 + max(45.0, float(timeout))
    hard_max = t0 + 900.0
    _time.sleep(2.4)
    polls = 0
    last_code = ""
    conn = 0

    def _st(msg):
        if status_fn is not None:
            try:
                status_fn(msg)
            except Exception:
                pass

    while True:
        now = _time.monotonic()
        if stop_fn():
            return False
        if now > hard_max:
            _log("lian enter: 兜底 15 分钟到，仍未出现标题页 -> 失败")
            return False
        if now > deadline:
            _log("lian enter: 超时未出现标题页 -> 失败")
            return False
        img = None
        try:
            img = _dev_shot_image(w)
        except Exception:
            img = None
        polls += 1
        if img is None:
            _time.sleep(0.8)
            continue
        q = img
        try:
            from PySide6.QtGui import QImage as _QJ
            if q.format() != _QJ.Format_RGB888:
                q = q.convertToFormat(_QJ.Format_RGB888)
        except Exception:
            pass

        # 0) ★ 遇到哪个界面就先认哪个界面：人脸识别验证弹窗 → 立刻转异常处理（绝不傻等超时）
        try:
            if _ocr_find_green_btn_rgb(q) is not None:
                _log("lian enter: 人脸识别验证弹窗 -> 转异常处理")
                _st("当前界面是人脸识别验证弹窗，按人脸异常账号处理…")
                return False
        except Exception as _c0:
            _log("lian enter face check err %r" % (_c0,))
        if polls % 2 == 0:
            try:
                _ft = _flow_ocr_text(q, False)
                if ("人脸识别" in _ft) or ("人脸验证" in _ft) or ("开始进行人脸" in _ft):
                    _log("lian enter: OCR 到人脸识别验证弹窗 -> 转异常处理")
                    _st("当前界面是人脸识别验证弹窗，按人脸异常账号处理…")
                    return False
            except Exception:
                pass

        # 1) 正在连接转圈：等，并顺延
        try:
            if _flow_is_connecting_page(q):
                conn += 1
                if conn in (1, 3) or conn % 30 == 0:
                    _log("lian enter: 正在连接…第%d次，继续等" % conn)
                    _st("游戏正在连接…继续等")
                deadline = max(deadline, _time.monotonic() + 120.0)
                _time.sleep(1.0)
                continue
        except Exception as _c1:
            _log("lian enter conn check err %r" % (_c1,))

        # 2) 标题页：出现「登录游戏」按钮（其上方即区服名）就算进入
        _btn_hit = False
        try:
            if _ocr_find_login_game_btn_rgb(q) is not None:
                _btn_hit = True
        except Exception as _c2:
            _log("lian enter title check err %r" % (_c2,))
        # 2.1) 区服条显示具体区服名 ＝ 登录成功；「未选择服务器」不算
        if not _btn_hit and polls % 2 == 0:
            try:
                _sn_txt = ""
                for _it in (_ocr_region_q(q, 0.26, 0.47, 0.62, 0.63) or []):
                    _sn_txt += str(_it.get("text") or "")
                _sn_txt = _sn_txt.replace(" ", "").replace("\u3000", "")
                _bad_sn = ("未选择", "选择服务器", "登录游戏", "游戏下载", "客服", "发送",
                           "验证", "风险", "协议", "隐私", "下一步", "网易邮箱", "快速游戏",
                           "同意", "立即", "提示", "尊敬")
                if (2 <= len(_sn_txt) <= 12
                        and not any(_b in _sn_txt for _b in _bad_sn)
                        and not _mh_is_verify_code_page_1224f(q)):
                    _log("lian enter: 区服条已显示区服名「%s」-> 进入" % _sn_txt)
                    _st("区服名已显示（%s），继续绑定…" % _sn_txt)
                    _time.sleep(1.0)
                    return True
            except Exception as _c22:
                _log("lian enter server name err %r" % (_c22,))
        # 2.2) RGB 没命中时，每 3 轮 OCR 兜底：读到「登录游戏」四字＝标题页已就绪
        if not _btn_hit and polls % 3 == 0:
            try:
                _otxt = "".join(str(_oi.get("text") or "") for _oi in (_clean_ocr_q(q) or []))
                _otxt = _otxt.replace(" ", "").replace("\u3000", "")
                if "登录游戏" in _otxt:
                    _log("lian enter: OCR 读到标题页「登录游戏」-> 进入")
                    _btn_hit = True
            except Exception as _c25:
                _log("lian enter ocr title err %r" % (_c25,))
        if _btn_hit:
            _log("lian enter: 标题页已出现（登录游戏/区服名）-> 进入")
            _st("标题页已出现，继续绑定…")
            _time.sleep(1.0)
            return True

        # 2.5) 已经直接进游戏（跳过标题页，停在角色场景/主界面）：同样算进入
        if polls % 3 == 0:
            try:
                _stq = _ocr_login_state_q(q)
                if _stq in ("in_game", "menu"):
                    _log("lian enter: 已在游戏内（%s）-> 进入" % _stq)
                    _st("已在游戏内，继续绑定…")
                    _time.sleep(0.8)
                    return True
            except Exception:
                pass

        # 3) 验证码页：自动发码
        st = None
        try:
            st = _dev_shot_stats(w)
        except Exception:
            st = None
        if st is not None and st.get("center_white", 0.0) >= 0.35 and st.get("luma", 0.0) >= 45.0:
            info = None
            try:
                info = _ocr_verify_screen(w)
            except Exception:
                info = None
            if info and info.get("code"):
                if info["code"] != last_code:
                    last_code = info["code"]
                    _st("识别到验证码%s，自动发送…" % last_code)
                    ok = False
                    try:
                        ok = _verify_auto_worker(w, stop_fn, status_fn, True)
                    except Exception as _v1:
                        _log("lian enter verify err %r" % (_v1,))
                    if ok:
                        _time.sleep(1.2)
                        deadline = max(deadline, _time.monotonic() + 120.0)
                        continue
                elif polls % 4 == 0:
                    _log("lian enter: 验证码页还在 code=%s 补点已发送" % last_code)
                    try:
                        _verify_tap_sent_retry(w, status_fn, 2)
                    except Exception:
                        pass

        # 4) 设备风险 / 安全验证 / 温馨提示
        try:
            if _is_device_risk_page(q):
                _log("lian enter: 设备风险页 -> 停止")
                return "device_risk"
            if _is_safe_verify_page(q) or _is_account_risk_page(q):
                _log("lian enter: 安全验证/账号风险页 -> 异常")
                return "safe_verify"
            if _ocr_is_tips_q(q):
                _log("lian enter: 温馨提示弹窗 -> 异常")
                return False
        except Exception as _c4:
            _log("lian enter risk check err %r" % (_c4,))
        _time.sleep(0.8)


# ==================== 一键对时按钮（放在「ip 绑定」左边） ====================
# 本模块经 ui_tweak 的 flow 热载入 exec 进 ui_tweak 命名空间，覆盖同名函数即生效。
_TS_BUNDLE = "com.mhgold.timesync"
_TS_PORT = 8765
_TS_WAIT = 14
_TS_SRV = {"started": False}
_TS_STATE = {"busy": False, "msg": "", "done": True}


try:
    _log("fix1224h loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 I _LIAN_PATCH_1224I ====================
# 卡死/日志不动：等待标题页每轮在验证码页都要跑安全验证页的重型 OCR（RapidOCR），
# 多线程一起跑把 GIL/CPU 占满，界面定时器拿不到时间→面板日志不刷新像卡死。
# ① 没有蓝色「下一步」按钮的页面，不做安全验证页 OCR，只走便宜的旧判定；
# ② _flow_verify_code_step 加 30 秒冷却，同一窗口不会反复识别→发送→点已发送死循环。
_LIAN_PATCH_1224I = "2026-12-24-9"

if not callable(globals().get("_flow_verify_code_step_base1224i")):
    _flow_verify_code_step_base1224i = _flow_verify_code_step
_VFSTEP_TS_1224I = {}


def _flow_verify_code_step(w, stop_fn=None, status_fn=None, attempts=3):
    try:
        k = id(w)
        now = _time.monotonic()
        if now - float(_VFSTEP_TS_1224I.get(k, -9999.0)) < 30.0:
            _time.sleep(1.0)
            return True
        _VFSTEP_TS_1224I[k] = now
        if len(_VFSTEP_TS_1224I) > 64:
            _VFSTEP_TS_1224I.clear()
    except Exception:
        pass
    return _flow_verify_code_step_base1224i(w, stop_fn=stop_fn, status_fn=status_fn, attempts=attempts)


if not callable(globals().get("_is_safe_verify_page_base1224i")):
    _is_safe_verify_page_base1224i = _is_safe_verify_page


def _is_safe_verify_page(img):
    try:
        if not _sv_blue_btn(img):
            # 无蓝色下一步按钮的页面（验证码页/标题页/登录页等）：不走重型 OCR
            return _is_safe_verify_page_orig(img)
    except Exception:
        pass
    return _is_safe_verify_page_base1224i(img)


try:
    _log("fix1224i loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 J _LIAN_PATCH_1224J ====================
# ① 「明明是人脸账号却说不是人脸」：异常原因先被“人脸验证”设为 人脸识别，又被后面
#    温馨提示弹窗的文案覆盖成 温馨提示 → 用户中心判成“不是人脸、不移入无效”。
#    这里锁定：只要有“人脸”字样（除“不是人脸”本身）原因就固定为 人脸识别，后续不再覆盖。
# ② 一键连等待标题页：遇到人脸识别验证弹窗 / 安全验证 / 温馨提示 / 设备风险等界面，
#    立刻识别该界面并转对应流程，不再傻等 200 秒超时。
# ③ 人脸弹窗检测：统一先转 RGB888 再找绿按钮，并加 OCR 文案兜底（人脸识别/人脸验证/开始进行人脸）。
_LIAN_PATCH_1224J = "2026-12-24-10"


def _invalid_account_flow(w, stop_fn=None, status_fn=None, acct=""):
    try:
        _flow_inv_reason_set("")
    except Exception:
        pass
    _seen_face = [False]

    def _stf_(s_):
        t = str(s_ or "")
        if ("人脸" in t) and ("不是人脸" not in t):
            _seen_face[0] = True
            _flow_inv_reason_set("人脸识别")
        elif not _seen_face[0]:
            if "安全验证" in t:
                _flow_inv_reason_set("安全验证")
            elif "温馨提示" in t:
                _flow_inv_reason_set("温馨提示")
        if status_fn is not None:
            try:
                status_fn(s_)
            except Exception:
                pass

    return _invalid_account_flow_orig(w, stop_fn=stop_fn, status_fn=_stf_, acct=acct)


def _wait_entered_game(w, stop_fn, timeout=200.0, status_fn=None):
    """点完登录必须等到「标题页（登录游戏按钮 + 区服名）」出现才算进入。
    ★ 2026-12-24 J：登录过程中遇到哪个界面就识别哪个界面，立刻按该界面继续：
      - 人脸识别验证弹窗（绿色「同意并开始进行人脸识别」/文字「人脸识别验证」）→ 立刻按人脸异常返回
      - 登录安全验证（6位验证码）→ 识别验证码并自动发送
      - 设备风险 / 安全验证 / 温馨提示 → 立刻按异常返回
      - 正在连接…→ 继续等；标题页 → 成功
    """
    t0 = _time.monotonic()
    deadline = t0 + max(45.0, float(timeout))
    hard_max = t0 + 900.0
    _time.sleep(2.4)
    polls = 0
    last_code = ""
    conn = 0

    def _st(msg):
        if status_fn is not None:
            try:
                status_fn(msg)
            except Exception:
                pass

    while True:
        now = _time.monotonic()
        if stop_fn():
            return False
        if now > hard_max:
            _log("lian enter: 兜底 15 分钟到，仍未出现标题页 -> 失败")
            return False
        if now > deadline:
            _log("lian enter: 超时未出现标题页 -> 失败")
            return False
        img = None
        try:
            img = _dev_shot_image(w)
        except Exception:
            img = None
        polls += 1
        if img is None:
            _time.sleep(0.8)
            continue
        q = img
        try:
            from PySide6.QtGui import QImage as _QJ
            if q.format() != _QJ.Format_RGB888:
                q = q.convertToFormat(_QJ.Format_RGB888)
        except Exception:
            pass

        # 0) 纯像素快判：绿色人脸按钮 / 正在连接转圈（这两步不跑 OCR，避免等待时每秒全屏识别把 CPU 打满）
        try:
            if _ocr_find_green_btn_rgb(q) is not None:
                _log("lian enter: 人脸识别验证弹窗 -> 转异常处理")
                _st("当前界面是人脸识别验证弹窗，按人脸异常账号处理…")
                return False
        except Exception as _c0:
            _log("lian enter face check err %r" % (_c0,))
        # 1) 正在连接转圈：等，并顺延（像素命中后只在第 1 次/每 5 次做文字确认，其余直接算连接中）
        try:
            if _flow_is_connecting_page(q, (conn == 0 or conn % 5 == 0)):
                conn += 1
                if conn in (1, 3) or conn % 30 == 0:
                    _log("lian enter: 正在连接…第%d次，继续等" % conn)
                    _st("游戏正在连接…继续等")
                deadline = max(deadline, _time.monotonic() + 120.0)
                _time.sleep(1.2)
                continue
        except Exception as _c1:
            _log("lian enter conn check err %r" % (_c1,))

        # 1.5) 人脸识别弹窗文字兜底：降低频率，不再每 2 轮整屏 OCR
        if polls % 4 == 0:
            try:
                _ft = _flow_ocr_text(q, False)
                if ("人脸识别" in _ft) or ("人脸验证" in _ft) or ("开始进行人脸" in _ft):
                    _log("lian enter: OCR 到人脸识别验证弹窗 -> 转异常处理")
                    _st("当前界面是人脸识别验证弹窗，按人脸异常账号处理…")
                    return False
            except Exception:
                pass

        # 2) 标题页：出现「登录游戏」按钮（其上方即区服名）就算进入
        _btn_hit = False
        try:
            if _ocr_find_login_game_btn_rgb(q) is not None:
                _btn_hit = True
        except Exception as _c2:
            _log("lian enter title check err %r" % (_c2,))
        # 2.1) 区服条显示具体区服名 ＝ 登录成功；「未选择服务器」不算
        if not _btn_hit and polls % 4 == 0:
            try:
                _sn_txt = ""
                for _it in (_ocr_region_q(q, 0.26, 0.47, 0.62, 0.63) or []):
                    _sn_txt += str(_it.get("text") or "")
                _sn_txt = _sn_txt.replace(" ", "").replace("\u3000", "")
                _bad_sn = ("未选择", "选择服务器", "登录游戏", "游戏下载", "客服", "发送",
                           "验证", "风险", "协议", "隐私", "下一步", "网易邮箱", "快速游戏",
                           "同意", "立即", "提示", "尊敬")
                if (2 <= len(_sn_txt) <= 12
                        and not any(_b in _sn_txt for _b in _bad_sn)
                        and not _mh_is_verify_code_page_1224f(q)):
                    _log("lian enter: 区服条已显示区服名「%s」-> 进入" % _sn_txt)
                    _st("区服名已显示（%s），继续绑定…" % _sn_txt)
                    _time.sleep(1.0)
                    return True
            except Exception as _c22:
                _log("lian enter server name err %r" % (_c22,))
        # 2.2) RGB 没命中时，每 3 轮 OCR 兜底：读到「登录游戏」四字＝标题页已就绪
        if not _btn_hit and polls % 4 == 0:
            try:
                _otxt = "".join(str(_oi.get("text") or "") for _oi in (_clean_ocr_q(q) or []))
                _otxt = _otxt.replace(" ", "").replace("\u3000", "")
                if "登录游戏" in _otxt:
                    _log("lian enter: OCR 读到标题页「登录游戏」-> 进入")
                    _btn_hit = True
            except Exception as _c25:
                _log("lian enter ocr title err %r" % (_c25,))
        if _btn_hit:
            _log("lian enter: 标题页已出现（登录游戏/区服名）-> 进入")
            _st("标题页已出现，继续绑定…")
            _time.sleep(1.0)
            return True

        # 2.5) 已经直接进游戏（跳过标题页，停在角色场景/主界面）：同样算进入
        if polls % 6 == 0:
            try:
                _stq = _ocr_login_state_q(q)
                if _stq in ("in_game", "menu"):
                    _log("lian enter: 已在游戏内（%s）-> 进入" % _stq)
                    _st("已在游戏内，继续绑定…")
                    _time.sleep(0.8)
                    return True
            except Exception:
                pass

        # 3) 验证码页：自动发码
        st = None
        try:
            st = _dev_shot_stats(w)
        except Exception:
            st = None
        if (polls % 3 == 0 and st is not None
                and st.get("center_white", 0.0) >= 0.35 and st.get("luma", 0.0) >= 45.0):
            info = None
            try:
                # 白底标题页也满足 center_white 阈值；先确认确实是验证码页，避免每轮多跑 2~5 次 OCR
                if _mh_is_verify_code_page_1224f(q):
                    info = _ocr_verify_screen(w)
            except Exception:
                info = None
            if info and info.get("code"):
                if info["code"] != last_code:
                    last_code = info["code"]
                    _st("识别到验证码%s，自动发送…" % last_code)
                    ok = False
                    try:
                        ok = _verify_auto_worker(w, stop_fn, status_fn, True)
                    except Exception as _v1:
                        _log("lian enter verify err %r" % (_v1,))
                    if ok:
                        _time.sleep(1.2)
                        deadline = max(deadline, _time.monotonic() + 120.0)
                        continue
                elif polls % 4 == 0:
                    _log("lian enter: 验证码页还在 code=%s 补点已发送" % last_code)
                    try:
                        _verify_tap_sent_retry(w, status_fn, 2)
                    except Exception:
                        pass

        # 4) 设备风险 / 安全验证 / 温馨提示
        try:
            if _is_device_risk_page(q):
                _log("lian enter: 设备风险页 -> 停止")
                return "device_risk"
            if _is_safe_verify_page(q) or _is_account_risk_page(q):
                _log("lian enter: 安全验证/账号风险页 -> 异常")
                return "safe_verify"
            if _ocr_is_tips_q(q):
                _log("lian enter: 温馨提示弹窗 -> 异常")
                return False
        except Exception as _c4:
            _log("lian enter risk check err %r" % (_c4,))
        _time.sleep(0.8)




try:
    _log("fix1224j loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 K _LIAN_PATCH_1224K ====================
# 「辅助信息」按钮被改成了只做只读识别（只打“配置名称未识别到，无法判断”），不再一键填写。
# 恢复为：点「辅助信息」→ 一键填写中控辅助信息（云控账号/云控密码/设备名字/配置名称→校验→下载配置→改定时重启尾号→继续）；
# 运行中再点一次＝停止。
_LIAN_PATCH_1224K = "2026-12-24-11"


def _aux_fill_async(w):
    """辅助信息按钮：点一次一键填写中控辅助信息；运行中再点一次停止。"""
    if getattr(w, "_mh_aux_running", False):
        try:
            w._mh_aux_stop = True
        except Exception:
            pass
        _aux_log("辅助填写：点击停止，正在结束当前步骤…")
        return
    try:
        w._mh_aux_running = True
        w._mh_aux_stop = False
    except Exception:
        pass

    def _worker():
        try:
            _aux_fill_info(w)
        except Exception as _e_k:
            _log("aux fill err %r" % (_e_k,))
        finally:
            try:
                w._mh_aux_running = False
                w._mh_aux_stop = False
            except Exception:
                pass

    try:
        _th.Thread(target=_worker, daemon=True).start()
    except Exception as _e_k2:
        _log("aux thread err %r" % (_e_k2,))
        try:
            w._mh_aux_running = False
            w._mh_aux_stop = False
        except Exception:
            pass


try:
    _log("fix1224k loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 L _LIAN_PATCH_1224L ====================
# 「设备名字明明填对了 66，面板校验却说 got='字' FAIL」：
# _aux_panel_value 拿标签词去切 OCR 文本找后缀值，label_words=("设备名字","设备名") 先匹配整词
# 「设备名字」后缀为空，又拿短词「设备名」再切一次，切出来个「字」当成了值。
# 改为：最长标签词优先，整词匹配且没有后缀就认为标签本身没带值（改走右边同一行 OCR 找值）。
_LIAN_PATCH_1224L = "2026-12-24-12"


def _aux_panel_value(q, label_words):
    try:
        if q is None or q.isNull():
            return None
        items = _aux_ocr_q(q)
        lb = _aux_find(items, label_words, fx0=0.02, fx1=0.55, fy0=0.06, fy1=0.84)
        if lb is None:
            return None
        lb_txt = str(lb.get("text") or "").replace(" ", "")
        _words = sorted([str(wd) for wd in (label_words or []) if wd], key=len, reverse=True)
        for wd in _words:
            if wd in lb_txt:
                suf = lb_txt.split(wd, 1)[1]
                suf = _re.sub(r"[:：\s]", "", suf)
                if suf:
                    return suf
                break
        parts = []
        for it in (items or []):
            try:
                fx = float(it.get("fx") or 0)
                fy = float(it.get("fy") or 0)
                if abs(fy - float(lb.get("fy") or 0)) <= 0.045 and fx > float(lb.get("fx") or 0) + 0.05:
                    parts.append((fx, str(it.get("text") or "").replace(" ", "")))
            except Exception:
                continue
        parts.sort()
        txt = _re.sub(r"[\s:：]", "", "".join(t for _, t in parts))
        for wd in _words:
            txt = txt.replace(wd, "")
        if txt:
            return txt
        x0 = min(0.95, float(lb.get("x1") or 0.35) + 0.004)
        x1 = min(0.86, x0 + 0.42)
        y0 = max(0.04, float(lb.get("y0") or 0.2) - 0.018)
        y1 = min(0.88, float(lb.get("y1") or 0.3) + 0.018)
        if y1 - y0 < 0.055:
            cy = (y0 + y1) / 2.0
            y0, y1 = max(0.03, cy - 0.032), min(0.9, cy + 0.032)
        rows = _aux_ocr_region(q, x0, y0, x1, y1, scale=2)
        rows.sort(key=lambda z: z[0])
        txt = "".join(str(z[2] or "") for z in rows)
        txt = _re.sub(r"[\s:：]", "", txt)
        for wd in _words:
            txt = txt.replace(wd, "")
        return txt or None
    except Exception as _e_l:
        _aux_log("panel value err %r" % (_e_l,))
        return None


# ==================== 2026-12-24 修复补丁 M：登录成功后识别角色数量（55级及以上）→ 角色框填 1/12/123… ====================
# 流程：标题页已识别成功后 → 点区服条 → 点「已有角色」→ OCR 角色头像右下角等级（仅 ≥55 级计入）
#       → 把 1个填1 / 2个填12 / 3个填123… 写入登录助手「角色」框（绑定数据最后一位随之写入）
#       → 点右上角红色 X 关闭角色页 → 继续后续绑定；绑定完成后角色框恢复默认 1。
_ROLE_SCAN_TAP_REGION_FB = (0.455, 0.586)   # 标题页区服条兜底坐标（截图2 红圈位置）
_ROLE_SCAN_TAP_EXIST_FB = (0.201, 0.319)    # 「已有角色」按钮兜底坐标（截图3 箭头位置）
_ROLE_SCAN_TAP_CLOSE_X = (0.928, 0.072)     # 角色/区服面板右上角红色 X（截图7 箭头位置）
_ROLE_SCAN_MIN_LEVEL = 55                    # 只数 55 级及以上角色（角色框填前 n 个序号）
_ROLE_SCAN_BAD_SN = ("未选择", "选择服务器", "登录游戏", "游戏下载", "客服", "发送", "验证", "风险",
                     "协议", "隐私", "下一步", "网易邮箱", "快速游戏", "同意", "立即", "提示", "尊敬")


def _role_scan_shot_q(w):
    """取一张设备截图并转 RGB888，失败返回 None。"""
    try:
        img = _dev_shot_image(w)
        if img is None:
            return None
        from PySide6.QtGui import QImage as _QImgRS
        if img.format() != _QImgRS.Format_RGB888:
            img = img.convertToFormat(_QImgRS.Format_RGB888)
        return img
    except Exception as _e:
        _log("role scan shot err %r" % (_e,))
        return None


def _role_scan_ocr_text(q, x0=0.0, y0=0.0, x1=1.0, y1=1.0):
    """OCR 指定区域并拼接文字（去空格），失败返回空串。"""
    try:
        items = _ocr_region_q(q, x0, y0, x1, y1) or []
    except Exception:
        items = []
    return "".join(str(it.get("text") or "") for it in items).replace(" ", "").replace("\u3000", "")


def _role_scan_ocr_digits(q):
    """角色列表页：OCR 角色头像右下角的等级数字。多档放大 + 位置聚类多数投票，返回 [(val, cx, cy)]。"""
    try:
        from PySide6.QtCore import Qt as _QtRS
        from PySide6.QtGui import QImage as _QImgRS
        if q is None or q.isNull():
            return []
        if q.format() != _QImgRS.Format_RGB888:
            q = q.convertToFormat(_QImgRS.Format_RGB888)
        W, H = q.width(), q.height()
        # 只裁角色卡片网格区域：排除左侧按钮栏与顶部「隐藏部分角色（60级以下角色将被隐藏）」文字
        x0f, y0f, x1f, y1f = 0.33, 0.275, 0.92, 0.95
        ax0, ax1 = int(W * x0f), int(W * x1f)
        ay0, ay1 = int(H * y0f), int(H * y1f)
        if ax1 - ax0 < 40 or ay1 - ay0 < 40:
            return []
        crop = q.copy(ax0, ay0, ax1 - ax0, ay1 - ay0)
        clusters = []   # [[((v, scale), cx, cy)], ...]
        for scale in (4.0, 5.0, 3.5):
            try:
                bw = max(16, int(crop.width() * scale))
                bh = max(16, int(crop.height() * scale))
                big = crop.scaled(bw, bh, _QtRS.IgnoreAspectRatio, _QtRS.SmoothTransformation)
                items = _ocr_region_q(big, 0.0, 0.0, 1.0, 1.0) or []
            except Exception as _e:
                _log("role scan ocr scale %s err %r" % (scale, _e))
                continue
            for it in items:
                try:
                    t = str(it.get("text") or "").strip()
                    t = t.replace(" ", "").replace("\u3000", "")
                    if not t:
                        continue
                    t2 = t[:-1] if (len(t) >= 2 and t.endswith("级")) else t
                    if not _re.fullmatch(r"\d{1,3}", t2):
                        continue
                    v = int(t2)
                    if v < 1 or v > 200:
                        continue
                    cx = float(it.get("fx") or 0.0)
                    cy = float(it.get("fy") or 0.0)
                except Exception:
                    continue
                hit = None
                for cl in clusters:
                    _c0 = cl[0]
                    if abs(cx - _c0[1]) < 0.06 and abs(cy - _c0[2]) < 0.07:
                        hit = cl
                        break
                if hit is None:
                    clusters.append([(v, scale, cx, cy)])
                else:
                    hit.append((v, scale, cx, cy))
        out = []
        for cl in clusters:
            votes = {}
            first_seen = []
            for v, scale, cx, cy in cl:
                if v not in votes:
                    votes[v] = 0
                    first_seen.append(v)
                votes[v] += 1
            # 多数投票；平票取先出现的（scale 4.0 的结果优先）
            best_v = max(first_seen, key=lambda x_: (votes[x_], -first_seen.index(x_)))
            cxs = [c[2] for c in cl]
            cys = [c[3] for c in cl]
            out.append((int(best_v), sum(cxs) / len(cxs), sum(cys) / len(cys)))
        return out
    except Exception as _e:
        _log("role scan digits err %r" % (_e,))
        return []


def _role_find_close_x(qimg):
    """在手机画面右上角找红色 ✕ 的红色像素质心，返回归一化 (x, y)；找不到返回 None。"""
    try:
        if qimg is None:
            return None
        W = int(qimg.width())
        H = int(qimg.height())
        if W <= 0 or H <= 0:
            return None
        x0 = int(W * 0.86)
        x1 = W - 1
        y0 = 0
        y1 = int(H * 0.15)
        sx = 0
        sy = 0
        n = 0
        for yy in range(y0, y1, 2):
            for xx in range(x0, x1, 2):
                c = qimg.pixelColor(xx, yy)
                if c.red() >= 170 and c.green() <= 95 and c.blue() <= 95:
                    sx += xx
                    sy += yy
                    n += 1
        if n < 12:
            return None
        return (float(sx) / n / W, float(sy) / n / H)
    except Exception as e:
        _log("role find close x err %r" % (e,))
        return None


def _role_scan_card_count(q):
    """数角色列表页的角色卡片数：按角色卡片中部那行角色名计数。
    名字常带数字后缀或符号（如「飞龙太子20160928」「胡子哥、」），所以判据是
    「含 >=2 个中文字符且不是菜单词/纯数字」；左侧菜单文字（时空区被 OCR 成「空区」等）要排掉。"""
    if q is None:
        return 0
    try:
        items = _ocr_region_q(q, 0.30, 0.28, 0.90, 0.92) or []
    except Exception:
        return 0
    _bad = ("已有角色", "新服推荐", "正式服", "轻享服", "隐藏部分角色", "搜索", "空区",
            "七区", "六区", "五区", "四区", "三区", "二区", "一区", "角色", "推荐")
    xs = []
    for it in items:
        try:
            t = str(it.get("text") or "").strip().replace(" ", "").replace("\u3000", "")
            if not t:
                continue
            for _b in _bad:
                if _b in t:
                    t = ""
                    break
            if not t:
                continue
            if len(_re.findall(r"[\u4e00-\u9fa5]", t)) < 2:
                continue
            fx = float(it.get("fx") or 0)
            fy = float(it.get("fy") or 0)
            if fx < 0.32:
                continue
            if not (0.455 <= fy <= 0.598):
                continue
            dup = False
            for x0 in xs:
                if abs(fx - x0) < 0.06:
                    dup = True
                    break
            if dup:
                continue
            xs.append(fx)
            _log("role name hit=%s fx=%.3f fy=%.3f" % (t, fx, fy))
        except Exception:
            continue
    return len(xs)


def _role_scan_flow(w, stop_fn=None, status_fn=None):
    """登录成功识别后（标题页区服条已显示区服名）执行的角色数量识别流程。
    返回角色框要填的字符串：1个≥55级角色→"1"，2个→"12"，3个→"123"…；未识别到返回 ""（角色框保持默认）。"""
    def _st(s):
        try:
            _log("role scan: %s" % s)
        except Exception:
            pass
        if status_fn is not None:
            try:
                status_fn(s)
            except Exception:
                pass

    def _stop():
        try:
            return bool(stop_fn()) if stop_fn is not None else False
        except Exception:
            return False

    def _tapf(fx, fy):
        try:
            img = _dev_shot_image(w)
            sw, sh = (img.width(), img.height()) if img is not None else (930, 554)
            _tap_screen_xy(w, int(round(fx * sw)), int(round(fy * sh)), sw, sh)
            _time.sleep(0.15)
        except Exception as _e:
            _log("role scan tap err %r" % (_e,))

    try:
        q = None
        for _i in range(3):
            if _stop():
                return ""
            q = _role_scan_shot_q(w)
            if q is not None:
                break
            _time.sleep(0.4)
        if q is None:
            _st("取不到设备截图，跳过角色识别（角色框保持默认）")
            return ""

        # 1) 标题页 → 点区服条（截图2 红圈：区服名那一条）
        reg = None
        try:
            for it in (_ocr_region_q(q, 0.24, 0.45, 0.64, 0.66) or []):
                t = str(it.get("text") or "").replace(" ", "").replace("\u3000", "")
                if not t or len(t) < 2 or len(t) > 12:
                    continue
                if _re.search(r"\d", t):
                    continue
                if any(b in t for b in _ROLE_SCAN_BAD_SN):
                    continue
                reg = (float(it.get("fx") or 0), float(it.get("fy") or 0), t)
                break
        except Exception as _e1:
            _log("role scan region ocr err %r" % (_e1,))
        if reg is None:
            # 兜底：标题页有「登录游戏」按钮才点固定区服条位置；否则说明不在标题页（已在游戏内等），不处理
            ttl = _role_scan_ocr_text(q, 0.30, 0.66, 0.68, 0.82)
            if "登录游戏" not in ttl:
                _st("当前不是标题页（未识别到登录游戏/区服条），跳过角色识别（角色框保持默认）")
                return ""
            _st("未识别到区服名，按标题页固定位置点区服条")
            _tapf(_ROLE_SCAN_TAP_REGION_FB[0], _ROLE_SCAN_TAP_REGION_FB[1])
        else:
            _st("点区服条「%s」" % reg[2])
            _tapf(reg[0], reg[1])
        _time.sleep(0.8)

        # 2) 等区服列表页出现 → 点左边「已有角色」（截图3 箭头）
        server_page_seen = False
        clicked_exist = False
        _t0 = _time.monotonic()
        while _time.monotonic() - _t0 < 5.0:
            if _stop():
                return ""
            q = _role_scan_shot_q(w)
            if q is not None:
                hit = None
                try:
                    for it in (_ocr_region_q(q, 0.02, 0.14, 0.40, 0.46) or []):
                        t = str(it.get("text") or "").replace(" ", "").replace("\u3000", "")
                        if "已有角色" in t:
                            hit = it
                            break
                except Exception:
                    hit = None
                if hit is not None:
                    server_page_seen = True
                    _st("点「已有角色」")
                    _tapf(float(hit.get("fx") or _ROLE_SCAN_TAP_EXIST_FB[0]),
                          float(hit.get("fy") or _ROLE_SCAN_TAP_EXIST_FB[1]))
                    clicked_exist = True
                    break
                _all_t = _role_scan_ocr_text(q, 0.0, 0.05, 1.0, 0.55)
                if ("正式服" in _all_t) or ("轻享服" in _all_t) or ("新服推荐" in _all_t):
                    server_page_seen = True
            _time.sleep(0.45)
        if not clicked_exist:
            if server_page_seen:
                _st("未识别到「已有角色」文字，按固定位置点击")
                _tapf(_ROLE_SCAN_TAP_EXIST_FB[0], _ROLE_SCAN_TAP_EXIST_FB[1])
            else:
                _st("未进入区服列表页，跳过角色识别（角色框保持默认）")
                return ""
        _time.sleep(0.7)

        # 3) 等角色列表页（截图4：顶部「隐藏部分角色（60级以下角色将被隐藏）」）→ OCR ≥55 级角色
        role_page_seen = False
        digits = []
        tries_after_seen = 0
        q_last = q
        _t0 = _time.monotonic()
        while _time.monotonic() - _t0 < 7.0:
            if _stop():
                break
            q = _role_scan_shot_q(w)
            if q is None:
                _time.sleep(0.4)
                continue
            q_last = q
            top_t = _role_scan_ocr_text(q, 0.18, 0.10, 0.99, 0.34)
            seen_now = ("隐藏" in top_t) or ("级以下" in top_t) or ("部分角色" in top_t)
            if not seen_now:
                # 兜底：顶部那行小字 OCR 常掉，改看「角色卡片区有没有等级数字 + 左侧已有角色」
                _lv_try = _role_scan_ocr_digits(q)
                _left_t = _role_scan_ocr_text(q, 0.02, 0.14, 0.30, 0.60)
                if _lv_try and ("已有角色" in _left_t):
                    seen_now = True
            if seen_now:
                role_page_seen = True
                tries_after_seen += 1
                digits = _role_scan_ocr_digits(q)
                if digits:
                    break
                if tries_after_seen >= 3:
                    break
                _time.sleep(0.6)
                continue
            if role_page_seen:
                _time.sleep(0.4)
                continue
            _time.sleep(0.45)

        # 同一张卡的等级字常被 OCR 出多条（坐标几乎重合），先按坐标聚类去重
        _uniq = []
        for _v, _cx, _cy in digits:
            _dup = False
            for _v2, _x2, _y2 in _uniq:
                if abs(_cx - _x2) < 0.05 and abs(_cy - _y2) < 0.05:
                    _dup = True
                    break
            if not _dup:
                _uniq.append((int(_v), _cx, _cy))
        levels = [v for v, _cx, _cy in _uniq]
        good = [v for v in levels if v >= _ROLE_SCAN_MIN_LEVEL]
        # 角色数量以角色卡片数为准（列表页只显示 60 级以上角色），等级字 OCR 仅作参考
        try:
            cards = _role_scan_card_count(q_last)
        except Exception:
            cards = 0
        _n55 = len(good)
        if _n55 <= 0:
            _n55 = cards
        _log("role scan cards=%s lv55=%s levels=%s" % (cards, _n55, levels))

        # 4) 点右上角红色 X（截图7）关闭角色/区服页，回到标题页
        #    点一次常常关不掉（红 X 有热区偏移/动画），改成最多 4 次、每次确认角色页真的消失
        if role_page_seen or server_page_seen:
            closed = False
            _x_cands = [(0.990, 0.043), (0.985, 0.052), (0.948, 0.030), (0.795, 0.072)]
            for _k in range(4):
                if _stop():
                    break
                _fx = None
                try:
                    _fx = _role_find_close_x(_role_scan_shot_q(w))
                except Exception:
                    _fx = None
                if _fx:
                    _xcand = _fx
                else:
                    _xcand = _x_cands[min(_k, len(_x_cands) - 1)]
                _st("点红色 X 关闭角色列表页（第%d次 %s）" % (_k + 1, _xcand))
                _tapf(_xcand[0], _xcand[1])
                for _j in range(3):
                    _time.sleep(0.35)
                    if _stop():
                        break
                    qq = _role_scan_shot_q(w)
                    if qq is None:
                        continue
                    top_t2 = _role_scan_ocr_text(qq, 0.18, 0.10, 0.99, 0.34)
                    ttl2 = _role_scan_ocr_text(qq, 0.30, 0.66, 0.68, 0.82)
                    still_role = ("隐藏" in top_t2) or ("级以下" in top_t2) or ("部分角色" in top_t2)
                    left_has = _role_scan_ocr_text(qq, 0.02, 0.14, 0.30, 0.60)
                    left_has = ("已有角色" in left_has) or ("新服推荐" in left_has) or ("正式服" in left_has)
                    if ("登录游戏" in ttl2) or (not still_role and not left_has):
                        closed = True
                        break
                if closed:
                    break
                _time.sleep(0.3)
            if not closed:
                _st("红色 X 点了 4 次仍未关闭角色页（继续后续流程）")

        if not role_page_seen:
            _st("未进入角色列表页，跳过角色识别（角色框保持默认）")
            return ""
        if _n55 <= 0:
            _st("未识别到55级及以上角色（等级 %s），跳过（角色框保持默认）" % (",".join(str(x) for x in sorted(levels)) or "-"))
            return ""
        n = _n55
        role_str = "".join(str(i) for i in range(1, n + 1))
        _st("识别到 %d 个55级及以上角色（等级 %s）→ 角色框填 %s" % (
            n, (",".join(str(x) for x in sorted(levels)) or "-"), role_str))
        return role_str
    except Exception as _e:
        _log("role scan flow err %r" % (_e,))
        return ""


def _role_box_set_sync(w, val, timeout=1.5):
    """在 GUI 线程把登录助手「角色」框（b_role_count_ed）设为 val，并等它真正生效后再返回。"""
    v = _re.sub(r"\D", "", str(val or "")) or "1"
    ed = getattr(w, "b_role_count_ed", None)
    try:
        _role_count_set(_live_dev_no(w), v)
    except Exception:
        pass
    if ed is None:
        return False

    def _apply():
        try:
            ed.setText(v)
        except Exception as _e:
            _log("role box apply err %r" % (_e,))

    try:
        from PySide6.QtCore import QTimer as _QTRB
        _QTRB.singleShot(0, _apply)
    except Exception:
        _apply()
    t0 = _time.time()
    while _time.time() - t0 < float(timeout):
        try:
            cur = _re.sub(r"\D", "", str(ed.text() or ""))
            if cur == v:
                return True
        except Exception:
            pass
        _time.sleep(0.05)
    try:
        _apply()
        _time.sleep(0.08)
        return _re.sub(r"\D", "", str(ed.text() or "")) == v
    except Exception:
        return False


def _role_box_reset_default(w):
    """绑定完成后角色框恢复默认 1。"""
    try:
        _log("role box reset default dev=%s" % _live_dev_no(w))
    except Exception:
        pass
    return _role_box_set_sync(w, "1")


try:
    _log("fix1224m loaded ver=%s" % FLOW_VER)
except Exception:
    pass


# ==================== 2026-12-24 修复补丁 N：清掉主窗口压在「xx台」标签上的旧「批量重启」幽灵按钮 ====================
# 只删除主窗口工具条里不属于 _mh_batch_top_ok 的多余「批量重启」按钮；金币板块自带的「批量重启」
# （父容器里有 批量闪屏/批量停止运行 等同排按钮）和「批量上传」旁正常的那个都保留。
def _mh_reboot_ghost_cleanup():
    try:
        import sys as _sN
        from PySide6.QtCore import (QObject as _QON, Slot as _SLN, Qt as _QTN,
                                    QMetaObject as _QMN, QTimer as _QTN2)
        from PySide6.QtWidgets import QApplication as _QAN, QPushButton as _QPN
        app = _QAN.instance()
        _u = _sN.modules.get("ui_tweak")
        if app is None or _u is None:
            return
        # 停掉早期会反复注入按钮的旧定时器
        for _tn in ("_mh_batch_reboot_timer", "_mh_batch_reboot2_timer", "_mh_batch_top_timer",
                    "_mh_batch_direct_timer"):
            _t0 = None
            try:
                _t0 = _u.__dict__.get(_tn)
            except Exception:
                _t0 = None
            if _t0 is not None:
                try:
                    _t0.stop()
                except Exception:
                    pass

        class _CN(_QON):
            @_SLN()
            def run(self):
                def _sw(w):
                    try:
                        w._mh_reboot_clean_n = 0
                    except Exception:
                        pass

                def _clean():
                    removed = 0
                    try:
                        from PySide6.QtWidgets import QPushButton as _QP2
                        for w in app.topLevelWidgets():
                            try:
                                keep = getattr(w, "_mh_batch_top_ok", None)
                                if keep is None:
                                    # 还没建好正常按钮时不清理，避免误删唯一的「批量重启」
                                    continue
                                btns = list(w.findChildren(_QP2))
                                for b in btns:
                                    try:
                                        if str(b.text()).strip() != "批量重启":
                                            continue
                                        if b is keep:
                                            continue
                                        par = b.parentWidget()
                                        # 金币板块自带工具条（同排有 批量闪屏/批量停止运行 等）保留
                                        if par is not None:
                                            try:
                                                sib_txt = [str(x.text()) for x in par.findChildren(_QP2)]
                                            except Exception:
                                                sib_txt = []
                                            if any(("批量闪屏" in s) or ("批量停止运行" in s) or ("批量暂停运行" in s)
                                                   for s in sib_txt):
                                                continue
                                        # 主窗口工具条里的多余「批量重启」：从布局移除并销毁
                                        lay = par.layout() if par is not None else None
                                        if lay is not None:
                                            try:
                                                lay.removeWidget(b)
                                            except Exception:
                                                pass
                                        try:
                                            b.hide()
                                            b.setParent(None)
                                            b.deleteLater()
                                        except Exception:
                                            pass
                                        removed += 1
                                    except Exception:
                                        continue
                            except Exception:
                                continue
                    except Exception as _e:
                        try:
                            _u._log("reboot ghost clean err %r" % (_e,))
                        except Exception:
                            pass
                    if removed:
                        try:
                            _u._log("reboot ghost cleaned n=%d" % removed)
                        except Exception:
                            pass
                    return removed

                _clean()
                old = _u.__dict__.get("_mh_reboot_ghost_timer")
                if old is not None:
                    try:
                        old.stop()
                    except Exception:
                        pass
                t = _QTN2(app)
                t.setInterval(1500)
                t.timeout.connect(lambda: _clean())
                t.start()
                _u.__dict__["_mh_reboot_ghost_timer"] = t
                try:
                    _u._log("reboot ghost cleanup ready")
                except Exception:
                    pass

        cn = _CN()
        cn.moveToThread(app.thread())
        _u.__dict__["_mh_reboot_ghost_bridge"] = cn
        _QMN.invokeMethod(cn, "run", _QTN.QueuedConnection)
    except Exception as _e:
        try:
            import sys as _sN0
            _sN0.modules["ui_tweak"]._log("reboot ghost cleanup err %r" % (_e,))
        except Exception:
            pass


try:
    _mh_reboot_ghost_cleanup()
except Exception:
    pass


# ==================== 本地缓存优先：不让后台线程拉云端旧版覆盖本地补丁 ====================
def _mh_local_flow_pin():
    try:
        import sys as _sP
        _utr = _sP.modules.get("ui_tweak")
        if _utr is not None:
            _fr = _utr.__dict__.get("_FLOW_RT")
            if isinstance(_fr, dict):
                _fr["started"] = True
    except Exception:
        pass


try:
    _mh_local_flow_pin()
except Exception:
    pass


# ==================== 步骤日志独立刷新定时器（面板自身的 tick 停了，日志也能继续往下走）====================
_MH_LIAN_LOG_TIMER = {"t": None}
_MH_LIAN_LOG_BOXES = []
_MH_LOG_TICK_N = [0]


def _lian_log_timer_start():
    if _MH_LIAN_LOG_TIMER.get("t") is not None:
        return
    try:
        from PySide6.QtCore import QTimer as _QTLG
        from PySide6.QtWidgets import QApplication as _QALG
        _appg = _QALG.instance()
        if _appg is None:
            return
        t = _QTLG()
        t.setInterval(500)

        def _tickg():
            # 关键：不能每 tick 都 allWidgets()，138 台设备下会把主线程拖死导致面板整块不刷新
            try:
                import weakref as _wrL
                _MH_LOG_TICK_N[0] += 1
                _n = _MH_LOG_TICK_N[0]
                if _n % 20 == 1 or not _MH_LIAN_LOG_BOXES:
                    _found = []
                    for _wg in _QALG.instance().allWidgets():
                        try:
                            if hasattr(_wg, "b_lian_log"):
                                _found.append(_wrL.ref(_wg))
                                continue
                            if _wg.metaObject().className() == "QPlainTextEdit":
                                _pn = _wg
                                for _k in range(7):
                                    _pn = _pn.parentWidget()
                                    if _pn is None:
                                        break
                                    if "lian" in str(_pn.objectName()).lower():
                                        _found.append(_wrL.ref(_wg))
                                        break
                        except Exception:
                            pass
                    _MH_LIAN_LOG_BOXES[:] = _found
                _alive = []
                for _r in _MH_LIAN_LOG_BOXES:
                    _w = _r()
                    if _w is None:
                        continue
                    _alive.append(_r)
                    try:
                        _lian_drain_log_queue(_w)
                    except Exception:
                        pass
                    try:
                        _box = getattr(_w, "b_lian_log", None)
                        if _box is None:
                            try:
                                if _w.metaObject().className() == "QPlainTextEdit":
                                    _box = _w
                            except Exception:
                                _box = None
                        _mybuf = []
                        try:
                            _entb = _MH_LOG_BUF_BOX.get(id(_box)) if _box is not None else None
                            if _entb is not None and _entb[0]() is _box:
                                _mybuf = _entb[1]
                        except Exception:
                            _mybuf = []
                        if _box is not None and _mybuf:
                            # 只在空框（刚建好）时回填一次历史；之后一律走 append，
                            # 避免每 500ms 用旧缓冲覆盖整框导致顺序乱跳、滚动条乱跳
                            _cur = _box.toPlainText()
                            if not (_cur or "").strip():
                                _box.setPlainText("\n".join(_mybuf))
                                try:
                                    _box.moveCursor(_box.textCursor().End)
                                except Exception:
                                    pass
                    except Exception:
                        pass
                _MH_LIAN_LOG_BOXES[:] = _alive
            except Exception:
                pass
        t.timeout.connect(_tickg)
        t.start()
        _MH_LIAN_LOG_TIMER["t"] = t
        _log("lian log timer started")
    except Exception as _e:
        _log("lian log timer err %r" % (_e,))


try:
    from PySide6.QtCore import QTimer as _QTL0
    _QTL0.singleShot(0, _lian_log_timer_start)
except Exception:
    pass


# ==================== 登录助手「停止」立刻复位（热载覆盖 ui_tweak 版）====================
# 原实现点停止只置标志，后台线程卡在截图/OCR/HTTP 时不退出，面板一直显示「正在停止…」；
# 连点还会往步骤日志刷一屏「已点停止」。这里改成：连点去抖 + 立刻把界面置为已停止，
# 并递增运行令牌，后台线程下一个检查点自己退出，不再等它收尾。
def _lian_on_go(w, btn):
    if getattr(w, "_mh_lian_running", False):
        try:
            _now_stop = _time.time()
            if _now_stop - float(getattr(w, "_mh_lian_stop_t", 0) or 0) < 1.2:
                return
            w._mh_lian_stop_t = _now_stop
        except Exception:
            pass
        w._mh_lian_stop = True
        w._mh_lian_paused = False
        try:
            w._mh_lian_run_id = int(getattr(w, "_mh_lian_run_id", 0) or 0) + 1
        except Exception:
            pass
        w._mh_lian_running = False
        w._mh_lian_status = "已停止"
        try:
            globals()["_lian_append_log"](w, "已停止（后台收尾中）")
        except Exception:
            pass
        try:
            globals()["_lian_sync_window"](w)
        except Exception:
            pass
        return
    try:
        import re as _re_go
        ed = getattr(w, "b_lian_count", None)
        txt = _re_go.sub(r"\D", "", str(ed.text() if ed is not None else "1")) or "1"
        n = max(1, min(999, int(txt)))
        try:
            ed.setText(str(n))
        except Exception:
            pass
        w._mh_lian_running = True
        w._mh_lian_stop = False
        w._mh_lian_done = 0
        w._mh_lian_paused = False
        w._mh_lian_status = "准备连登 %d 号…" % n
        try:
            globals()["_lian_append_log"](w, "—— 开始一键连 %d 号 ——" % n)
        except Exception:
            pass
        try:
            globals()["_lian_sync_window"](w)
        except Exception:
            pass
        _th.Thread(target=globals()["_lian_worker"], args=(w, btn, n), daemon=True).start()
    except Exception as e:
        _log("lian start err %r" % (e,))
        try:
            w._mh_lian_running = False
            w._mh_lian_status = "启动失败"
        except Exception:
            pass


# ==================== 远程指令：lian_task.json 触发一键连（无需人点面板） ====================
def _mh_remote_task_path():
    import os
    return os.path.join(r"C:\wxsniff", "lian_task.json")


def _mh_remote_task_run():
    """读 C:\\wxsniff\\lian_task.json（dev/count/nonce），按 nonce 去重后自动对指定设备起一键连。"""
    import os, json
    p = _mh_remote_task_path()
    try:
        if not os.path.exists(p):
            return
        with open(p, "r", encoding="utf-8") as f:
            t = json.load(f)
    except Exception as e:
        _log("remote task read err %r" % (e,))
        return
    nonce = str(t.get("nonce") or "")
    try:
        dev = int(t.get("dev") or 0)
        cnt = max(1, min(999, int(t.get("count") or 1)))
    except Exception:
        return
    if (not nonce) or (not dev):
        return
    done_p = os.path.join(r"C:\wxsniff", "lian_task_done.txt")
    try:
        if os.path.exists(done_p):
            with open(done_p, "r", encoding="utf-8") as f:
                if f.read().strip() == nonce:
                    return
    except Exception:
        pass

    state = {"n": 0, "timer": None, "launched": False}

    def _find_target():
        from PySide6.QtWidgets import QApplication as _QA
        for _w in _QA.allWidgets():
            try:
                if not hasattr(_w, "b_lian_go"):
                    continue
                if int(_live_dev_no(_w) or 0) != dev:
                    continue
                return _w
            except Exception:
                continue
        return None

    def _tick():
        try:
            state["n"] += 1
            t = _find_target()
            if t is None:
                if state["n"] == 1 or state["n"] % 15 == 0:
                    _log("remote task dev=%s waiting win n=%d" % (dev, state["n"]))
                if state["n"] > 150:
                    _log("remote task dev=%s give up n=%d" % (dev, state["n"]))
                    try:
                        state["timer"].stop()
                    except Exception:
                        pass
                return
            if getattr(t, "_mh_lian_running", False):
                _log("remote task dev=%s already running" % dev)
                state["launched"] = True
            else:
                try:
                    t.b_lian_count.setText(str(cnt))
                except Exception:
                    pass
                _log("remote task dev=%s START count=%d" % (dev, cnt))
                _lian_on_go(t, getattr(t, "b_lian_go", None))
                state["launched"] = True
            if state["launched"]:
                try:
                    with open(done_p, "w", encoding="utf-8") as f:
                        f.write(nonce)
                except Exception:
                    pass
                try:
                    state["timer"].stop()
                except Exception:
                    pass
                try:
                    from PySide6.QtWidgets import QApplication as _QA3
                    _QA3.instance()._mh_remote_timer = None
                except Exception:
                    pass
        except Exception as e:
            _log("remote task tick err %r" % (e,))

    def _boot_timer():
        try:
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QApplication as _QA4
            tm = QTimer()
            try:
                tm.setParent(_QA4.instance())
            except Exception:
                pass
            tm.setInterval(2000)
            tm.timeout.connect(_tick)
            tm.start()
            state["timer"] = tm
            try:
                _QA4.instance()._mh_remote_timer = tm
            except Exception:
                pass
            _log("remote task timer armed dev=%s nonce=%s" % (dev, nonce))
            _tick()
        except Exception as e:
            _log("remote task timer err %r" % (e,))

    try:
        from PySide6.QtCore import QTimer as _QT
        _QT.singleShot(1200, _boot_timer)
    except Exception:
        _boot_timer()


try:
    _log("remote task hook ver=%s" % FLOW_VER)
    _mh_remote_task_run()
except Exception as _e_rt:
    try:
        _log("remote task boot err %r" % (_e_rt,))
    except Exception:
        pass


# ===== 统一兜底：安全验证「请求失败/网易账号安全中心」失败页也算安全验证页 =====
try:
    _is_safe_verify_page_prevtxt = _is_safe_verify_page
except Exception:
    _is_safe_verify_page_prevtxt = None


def _is_safe_verify_page(img):
    try:
        if _is_safe_verify_fail_page(img):
            return True
    except Exception:
        pass
    try:
        return bool(_is_safe_verify_page_prevtxt(img)) if _is_safe_verify_page_prevtxt is not None else False
    except Exception:
        return False

# ===== 自动日志面板位置修正：面板被摆到屏幕外（x>窗口右边）导致看不到日志 =====
def _mh_fix_lian_panel_pos():
    '''6 秒巡检一次面板位置。定位统一走 _position_lian_panel 一套公式，
    否则两套坐标互相对跳，面板就会一直闪。'''
    try:
        import sys as _sfp
        from PySide6.QtWidgets import QApplication
        _u = _sfp.modules.get("ui_tweak")
        _pf = getattr(_u, "_position_lian_panel", None) if _u is not None else None
        if _pf is None:
            return
        for w in QApplication.allWidgets():
            try:
                p = getattr(w, "b_lian_panel", None)
                if p is None or not p.isVisible():
                    continue
                _pf(w)
            except Exception:
                pass
    except Exception:
        pass


try:
    from PySide6.QtCore import QTimer as _MHTimerFP

    _MH_FP = _MHTimerFP()
    _MH_FP.setInterval(6000)
    _MH_FP.timeout.connect(_mh_fix_lian_panel_pos)
    _MH_FP.start()
    _log("lian panel pos fixer armed")
except Exception as _fp_e:
    try:
        _log("lian panel pos fixer err %r" % (_fp_e,))
    except Exception:
        pass

_MH_LIAN_LOG_BUF = []
_MH_LIAN_LOG_BUF_DEV = {}   # dev -> [行] 双大屏各自独立
_MH_LOG_BUF_BOX = {}        # id(日志框) -> [weakref, [行]] 每个窗口的框自己一份


def _mh_log_buf_add(txt, w=None):
    """按「这一块日志框」分开存缓冲：双大屏各记各的；同一设备关掉再开新窗口也是新框、不带旧日志。"""
    try:
        _box = getattr(w, "b_lian_log", None) if w is not None else None
        if _box is None:
            return
        _k = id(_box)
        _ent = _MH_LOG_BUF_BOX.get(_k)
        if _ent is None or _ent[0]() is not _box:
            import weakref as _wrb
            _ent = [_wrb.ref(_box), []]
            _MH_LOG_BUF_BOX[_k] = _ent
        _buf = _ent[1]
        _buf.append(str(txt))
        if len(_buf) > 600:
            del _buf[:-400]
    except Exception:
        pass
# ===== 本地热执行入口：写 C:\wxsniff\hot_exec.py 后自动在进程内生效，不需要重启 =====
_MH_HOT_STATE = {}


def _mh_hot_exec_watch():
    # 2026-12-26 23:0x 停用：补丁已内置源码 builtin_patches，热 exec 会在主线程跑整条 bind 链并 sleep，直接卡死窗口
    return
    try:
        import os as _osH
        _hp = r"C:\wxsniff\hot_exec.py"
        if not _osH.path.exists(_hp):
            return
        _mt = _osH.path.getmtime(_hp)
        if _MH_HOT_STATE.get("mt") == _mt:
            return
        _MH_HOT_STATE["mt"] = _mt
        try:
            _src = open(_hp, encoding="utf-8").read()
            exec(compile(_src, _hp, "exec"), globals())
            _log("hot exec applied")
        except Exception as _eH:
            _log("hot exec err %r" % (_eH,))
    except Exception:
        pass


try:
    from PySide6.QtCore import QTimer as _MHT3
    _MH_HOT_TIMER = _MHT3()
    _MH_HOT_TIMER.setInterval(3000)
    _log("hot exec watcher disabled (builtin patches in source)")
    # 线程版兜底轮询：QTimer 无 parent 会被回收，导致热入口失效，这里用 daemon 线程保证热载一定能执行
    try:
        import threading as _thH
        import time as _tH
        import os as _osH3

        def _mh_hot_thread_loop():
            return
            _hp3 = r"C:\wxsniff\hot_exec.py"
            _last = None
            while True:
                try:
                    if _osH3.path.exists(_hp3):
                        _mt3 = _osH3.path.getmtime(_hp3)
                        if _last is None:
                            _last = _mt3
                        elif _mt3 != _last:
                            _last = _mt3
                            _src3 = open(_hp3, encoding="utf-8").read()
                            try:
                                exec(compile(_src3, _hp3, "exec"), globals())
                                _log("hot exec applied (thread)")
                            except Exception as _e3:
                                _log("hot exec err %r" % (_e3,))
                except Exception:
                    pass
                _tH.sleep(2.0)

        _mh_hot_thread = None
        _log("hot watcher thread disabled (builtin patches in source)")
    except Exception as _eTh:
        try:
            _log("hot watcher thread err %r" % (_eTh,))
        except Exception:
            pass
    try:
        import os as _osH2
        _hp2 = r"C:\wxsniff\hot_exec.py"
        if _osH2.path.exists(_hp2):
            _MH_HOT_STATE["mt"] = _osH2.path.getmtime(_hp2)
    except Exception:
        pass
except Exception as _eT3:
    try:
        _log("hot watcher err %r" % (_eT3,))
    except Exception:
        pass


# ==================== 绑定数据：后台缺这台设备的行就自己补（insertManyData） ====================
# 后台「绑定数据」每台设备一行，客户端只会按 _id 改，行不在就必然报
# 「绑定数据未找到设备141」。后台前端的「数据上传」走的是
# /user/admin/operate/data/v2/insertManyData（DataList=[Data{字段:{value,valueType}}]），
# 这里用同一接口把缺口补平，绑定就永远找得到行。
_MH_BIND_GAP = {"busy": False, "last": 0.0, "done": set(), "added": 0}


def _mh_bind_params():
    """读本机 gold.json 的后台地址/账号（面板没登录时兜底用）。"""
    try:
        import os as _o, json as _j
        p = _o.path.join(_o.environ.get("APPDATA", ""), "梦幻投屏", "gold.json")
        with io.open(p, "r", encoding="utf-8") as f:
            return _j.load(f) or {}
    except Exception:
        return {}


def _mh_bind_api():
    """优先用金币板块已登录的 api，其次自己登一个。"""
    try:
        panel = _find_gold_panel()
    except Exception:
        panel = None
    api = getattr(panel, "api", None) if panel is not None else None
    if api is not None and str(getattr(api, "token", "") or "").strip():
        return api
    try:
        import sys as _s
        mod = _s.modules.get("gold_api")
        if mod is None:
            return None
        cfg = _mh_bind_params()
        if not cfg.get("host"):
            return None
        a = mod.Api(cfg.get("host"), cfg.get("port") or 9090)
        a.login(cfg.get("user"), cfg.get("pass"), cfg.get("safe") or "")
        return a
    except Exception as e:
        _log("bind gap api err %r" % (e,))
        return None


def _mh_bind_types(api):
    """后台字段名 → 类型（取不到就用已知表头兜底）。"""
    try:
        st = api.settings("绑定数据") or {}
        out = []
        for c in (st.get("表头列表") or []):
            n = c.get("表头名称")
            if n:
                out.append((n, c.get("字段类型") or "字符串"))
        if out:
            return out
    except Exception as e:
        _log("bind gap settings err %r" % (e,))
    return [("设备名", "字符串"), ("卡密", "字符串"), ("换号数据", "字符串"),
            ("安全锁", "字符串"), ("人脸", "逻辑"), ("代理ip", "字符串"),
            ("禁止运行的ipAB段", "字符串"), ("备注", "字符串"), ("备注2", "字符串")]


def _mh_bind_add_row(api, key, types=None):
    """插一行空白设备行；成功返回 True。"""
    import datetime as _dt2
    types = types or _mh_bind_types(api)
    now = _dt2.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data = {}
    for name, vtype in types:
        if name in ("设备名", "设备"):
            data[name] = {"value": str(key), "valueType": vtype}
        elif name == "更新时间":
            data[name] = {"value": now, "valueType": vtype}
        elif vtype == "逻辑":
            data[name] = {"value": False, "valueType": vtype}
        else:
            data[name] = {"value": "", "valueType": vtype}
    body = {"ProjectName": "绑定数据", "DeviceInfo": "web", "DataList": [data]}
    try:
        r = api._post("/user/admin/operate/data/v2/insertManyData", body)
    except Exception as e:
        _log("bind gap insert err key=%s %r" % (key, e))
        return False
    ok = isinstance(r, dict) and int(r.get("code") or 0) == 200
    _log("bind gap insert key=%s ok=%r msg=%r" % (key, ok, (r or {}).get("msg")))
    return ok


def _mh_bind_gap_check(max_add=6):
    """扫一遍绑定数据，把 1..最大设备号 之间缺的行补上（每轮最多补 max_add 行）。"""
    st = _MH_BIND_GAP
    if st.get("busy"):
        return
    st["busy"] = True
    try:
        api = _mh_bind_api()
        if api is None:
            return
        rows = []
        try:
            rr = api.rows("绑定数据", page_size=1000)
            rows = rr[0] if isinstance(rr, tuple) else (rr or [])
        except Exception as e:
            _log("bind gap rows err %r" % (e,))
            return
        have = set()
        for it in rows:
            d = (it or {}).get("d") or {}
            v = str(d.get("设备名", d.get("设备", "")) or "").strip()
            if v.isdigit():
                have.add(int(v))
        if not have:
            return
        top = max(have)
        gaps = [n for n in range(1, top + 1) if n not in have and n not in st["done"]]
        if not gaps:
            st["last"] = _time.time()
            return
        _log("bind gap found %r (top=%d have=%d)" % (gaps[:10], top, len(have)))
        types = _mh_bind_types(api)
        for key in gaps[:max_add]:
            if _mh_bind_add_row(api, key, types):
                st["done"].add(key)
                st["added"] += 1
        st["last"] = _time.time()
    except Exception as e:
        _log("bind gap check err %r" % (e,))
    finally:
        st["busy"] = False


def _mh_bind_gap_install():
    """启动 8 秒后跑一次，之后每 10 分钟补一次缺口。"""
    try:
        from PySide6.QtCore import QTimer as _BQT, QThread as _BTH
    except Exception:
        return
    _old_b = globals().get("_MH_BIND_GAP_TIMER")
    if _old_b is not None:
        try:
            if _old_b.isActive():
                return
        except Exception:
            pass

    class _BWorker(_BTH):
        def run(self):
            try:
                _mh_bind_gap_check()
            except Exception as e:
                _log("bind gap worker err %r" % (e,))

    def _tick():
        try:
            if _MH_BIND_GAP["busy"]:
                return
            w = _BWorker()
            w.start()
            globals()["_MH_BIND_GAP_THREADS"] = (globals().get("_MH_BIND_GAP_THREADS") or []) + [w]
            globals()["_MH_BIND_GAP_THREADS"] = [x for x in globals()["_MH_BIND_GAP_THREADS"] if x.isRunning()][-3:]
        except Exception as e:
            _log("bind gap tick err %r" % (e,))

    t = _BQT()
    t.setInterval(600000)
    t.timeout.connect(_tick)
    t.start()
    globals()["_MH_BIND_GAP_TIMER"] = t
    _BQT.singleShot(8000, _tick)
    _log("bind gap timer armed ver=%s" % FLOW_VER)


try:
    _mh_bind_gap_install()
except Exception as _e_bg:
    _log("bind gap install err %r" % (_e_bg,))


# ==================== 侧栏「停止」按钮（写进云端流程，重启后仍在） ====================
# 打包的 ui_tweak 里没有 _stop_btn_css / _side_stop_click / _side_result_set，
# 这里自带一份，缺就补上；再起一个 1.5 秒扫描，把「停止」和「绑定」并排放在同一行。
def _mh_stop_css():
    return (
        "QPushButton{border:0;border-radius:9px;background:#ff9500;"
        "color:#ffffff;font-family:'Microsoft YaHei';font-size:12px;"
        "font-weight:700;padding:0px;outline:none;}"
        "QPushButton:hover{border:0;border-radius:9px;background:#ffa726;"
        "outline:none;}"
        "QPushButton:pressed{border:0;border-radius:9px;background:#e07f00;"
        "outline:none;}"
        "QPushButton:focus{border:0;border-radius:9px;outline:none;}"
    )


def _mh_stop_toast(w, text):
    """停止的结果提示：统一走大屏底部胶囊，侧栏不再挂竖排字。"""
    try:
        import sys as _ps
        s = str(text or "").strip()
        if not s:
            return
        U = _ps.modules.get("ui_tweak")
        fn = getattr(U, "_w_toast", None) if U is not None else None
        if not callable(fn):
            fn = globals().get("_w_toast")
        if callable(fn):
            fn(w, s)
        lb = getattr(w, "_mh_stop_lb", None)
        if lb is not None:
            lb.setText("")
            lb.hide()
    except Exception as e:
        _log("stop toast err %r" % (e,))


def _mh_stop_click(w):
    """侧栏「停止」：直接中止正在进行的登录流程（手动「登录」与一键连都停）。"""
    n = 0
    try:
        w._mh_paste_gen = int(getattr(w, "_mh_paste_gen", 0) or 0) + 1
        if getattr(w, "_mh_pasting", False):
            n += 1
        w._mh_pasting = False
    except Exception:
        pass
    try:
        if getattr(w, "_mh_lian_running", False):
            w._mh_lian_stop = True
            n += 1
    except Exception:
        pass
    try:
        if getattr(w, "_mh_wps_moving", False):
            n += 1
        w._mh_wps_moving = False
        w._mh_wps_move_result = None
    except Exception:
        pass
    try:
        w._mh_lian_paused = False
    except Exception:
        pass
    try:
        _log("side stop dev=%s active=%d" % (_live_dev_no(w), n))
    except Exception:
        pass
    _mh_stop_toast(w, "已停止" if n else "未在登录")


def _mh_stop_install():
    """把「停止」并到「绑定」那一行；1.5 秒扫一次，窗口重建也补回来。"""
    _old_t = globals().get("_MH_STOP_TIMER")
    if _old_t is not None:
        try:
            if _old_t.isActive():
                return
        except Exception:
            pass
    try:
        from PySide6.QtCore import QTimer, Qt
        from PySide6.QtWidgets import QApplication, QPushButton, QWidget, QHBoxLayout
    except Exception:
        return
    g = globals()
    if not callable(g.get("_stop_btn_css")):
        g["_stop_btn_css"] = _mh_stop_css
    if not callable(g.get("_side_stop_click")):
        g["_side_stop_click"] = _mh_stop_click

    def _ensure(win):
        frow = getattr(win, "b_fill_row", None)
        fb = getattr(win, "b_fill", None)
        if fb is None:
            return False
        stp = getattr(win, "b_stop", None)
        if stp is not None and isinstance(stp, QPushButton) and stp.isVisible() and stp.text() == "停止":
            return False
        side = getattr(win, "_side", None) or fb.parentWidget()
        if side is None:
            return False
        if frow is None or not isinstance(frow, QWidget):
            frow = QWidget(side)
            frow.setObjectName("b_fill_row")
            frow.setStyleSheet("QWidget#b_fill_row{background:transparent;}")
            lay = side.layout()
            try:
                biz = lay.indexOf(fb) if lay is not None else -1
                if biz >= 0:
                    lay.insertWidget(biz, frow)
                elif lay is not None:
                    lay.addWidget(frow)
            except Exception:
                pass
            win.b_fill_row = frow
        fl = frow.layout()
        if fl is None:
            fl = QHBoxLayout(frow)
            fl.setContentsMargins(0, 0, 0, 0)
            fl.setSpacing(2)
        inner = int(getattr(win, "_side", side) and (side.width() - 8) or 86)
        if frow.width() > 20:
            inner = frow.width()
        bh = fb.height() or 24
        half = max(30, (inner - 2) // 2)
        if stp is None or not isinstance(stp, QPushButton):
            stp = QPushButton("停止", frow)
            stp.setObjectName("b_stop")
            stp.setCursor(Qt.PointingHandCursor)
            stp.setToolTip("中止正在进行的登录流程（登录 / 一键连）")
            stp.clicked.connect(lambda _=False, ww=win: _mh_stop_click(ww))
            win.b_stop = stp
            fl.addWidget(stp, 1)
        else:
            try:
                stp.setParent(frow)
            except Exception:
                pass
        try:
            if fb.parent() is not frow:
                fb.setParent(frow)
        except Exception:
            pass
        if fl.indexOf(fb) < 0:
            fl.addWidget(fb, 1)
        try:
            fb.setFixedSize(half, bh)
            stp.setFixedSize(half, bh)
            frow.setFixedSize(inner, bh)
        except Exception:
            pass
        try:
            stp.setStyleSheet(_mh_stop_css())
        except Exception:
            pass
        try:
            _smooth_paint_btn(stp, "#ff9500", "#ffa726", "#e07f00", "#ffffff", 12, 9)
        except Exception:
            pass
        try:
            stp.show()
            stp.raise_()
            frow.show()
        except Exception:
            pass
        return True

    def _tick():
        try:
            cnt = 0
            app = QApplication.instance()
            if app is None:
                return
            for w in app.allWidgets():
                try:
                    if hasattr(w, "b_fill") and _ensure(w):
                        cnt += 1
                except Exception:
                    pass
            if cnt:
                _log("stop button added to %d window(s) ver=%s" % (cnt, FLOW_VER))
        except Exception as e:
            _log("stop tick err %r" % (e,))

    t = QTimer()
    t.setInterval(1500)
    t.timeout.connect(_tick)
    t.start()
    globals()["_MH_STOP_TIMER"] = t
    _tick()
    _log("stop patch armed ver=%s" % FLOW_VER)


try:
    _mh_stop_install()
except Exception as _e_st:
    _log("stop install err %r" % (_e_st,))


# ==================== 绑定数据·数据上传（照后台：文件/粘贴 + 分割符 + 预览 + 提交新增） ====================
_MH_UPD = {"types": None}


def _mh_upd_types(api):
    if _MH_UPD["types"]:
        return _MH_UPD["types"]
    out = []
    try:
        st = api.settings("绑定数据") or {}
        for c in (st.get("表头列表") or []):
            n = c.get("表头名称")
            if n:
                out.append((n, c.get("字段类型") or "字符串"))
    except Exception as e:
        _log("upd settings err %r" % (e,))
    if not out:
        out = [("设备名", "字符串"), ("卡密", "字符串"), ("换号数据", "字符串"),
               ("安全锁", "字符串"), ("人脸", "逻辑"), ("代理ip", "字符串"),
               ("禁止运行的ipAB段", "字符串"), ("备注", "字符串"), ("备注2", "字符串")]
    _MH_UPD["types"] = out
    return out


def _mh_upd_cast(vt, val):
    s = "" if val is None else str(val)
    if vt == "数字":
        try:
            f = float(s)
            return int(f) if f.is_integer() else f
        except Exception:
            return 0
    if vt == "逻辑":
        return str(s).strip().lower() in ("1", "true", "是", "真", "y", "yes")
    if vt == "数组":
        return [x for x in re.split(r"[,，\s]+", s) if x]
    return s


def _mh_upd_payload(api, row):
    """一行 {字段:值} → 后台 Data 结构。"""
    types = dict(_mh_upd_types(api))
    data = {}
    for name, val in (row or {}).items():
        vt = types.get(name, "字符串")
        _v = val
        # 换号数据被粘成一行（历史=A=1=区=N · 历史=B=1=区=N）时自动拆回多行，别把多条挤在一格里
        try:
            if name == "换号数据" and isinstance(_v, str) and "\n" not in _v and " · " in _v:
                _ps = [p.strip() for p in _v.split(" · ") if p.strip()]
                if len(_ps) >= 2 and all(p.startswith("历史=") for p in _ps):
                    _v = "\n".join(_ps)
                    _log("upd bind lines split n=%d" % len(_ps))
        except Exception:
            pass
        data[name] = {"bgcolor": "", "textcolor": "",
                      "value": _mh_upd_cast(vt, _v), "valueType": vt}
    try:
        import datetime as _dt
        if "更新时间" not in data:
            data["更新时间"] = {"bgcolor": "", "textcolor": "",
                               "value": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                               "valueType": "字符串"}
    except Exception:
        pass
    return data


def _mh_upd_find(rows, key):
    k = str(key or "").strip()
    for r in rows or []:
        d = r.get("d") if isinstance(r, dict) else None
        if isinstance(d, dict) and str(d.get("设备名", d.get("设备", "")) or "").strip() == k:
            return r
    return None


def _mh_upd_read_file(path):
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except Exception:
            continue
    return ""


def _mh_upd_parse(text, delim, dedup, fields):
    """文本 → [{字段:值}]，按表头顺序逐列映射。"""
    t = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [x for x in t.split("\n") if x.strip()]
    if dedup:
        seen, keep = set(), []
        for x in lines:
            if x in seen:
                continue
            seen.add(x)
            keep.append(x)
        lines = keep
    out = []
    for ln in lines:
        cols = ln.split(delim) if delim else [ln]
        row = {}
        for i, val in enumerate(cols):
            if i >= len(fields):
                break
            row[fields[i]] = val.strip()
        if row:
            out.append(row)
    return out


def _mh_upd_apply(panel, rows, on_tick=None):
    """逐行提交：后台已有这台设备就更新，没有就新增。返回 (upd, add, fail)。"""
    api = getattr(panel, "api", None)
    if api is None or not str(getattr(api, "token", "") or "").strip():
        return 0, 0, -1
    upd = add = fail = 0
    try:
        exist, _t = api.rows("绑定数据", page_size=1000)
    except Exception:
        exist = list(getattr(panel, "bind_rows", None) or [])
    total = len(rows)
    for i, row in enumerate(rows):
        key = str(row.get("设备名", "") or "").strip()
        try:
            payload = _mh_upd_payload(api, row)
            hit = _mh_upd_find(exist, key) if key else None
            if hit is not None:
                res = api.edit_data("绑定数据", [hit.get("_id")], payload)
                ok = int((res or {}).get("code") or 0) == 200
                upd += 1 if ok else 0
            else:
                body = {"ProjectName": "绑定数据", "DeviceInfo": "web",
                        "DataList": [payload]}
                res = api._post("/user/admin/operate/data/v2/insertManyData", body)
                ok = int((res or {}).get("code") or 0) == 200
                add += 1 if ok else 0
            if not ok:
                fail += 1
                _log("upd row%s key=%s msg=%r" % (i + 1, key, (res or {}).get("msg")))
        except Exception as e:
            fail += 1
            _log("upd row%s key=%s err %r" % (i + 1, key, e))
        if on_tick:
            try:
                on_tick(i + 1, total)
            except Exception:
                pass
    _log("upd done upd=%d add=%d fail=%d" % (upd, add, fail))
    return upd, add, fail


def _mh_upd_api(panel):
    """拿一个有 token 的后台 api：面板已登录就用它，否则按 gold.json 自动登录。"""
    api = getattr(panel, "api", None)
    if api is not None and str(getattr(api, "token", "") or "").strip():
        return api
    try:
        api2 = _mh_bind_api()
    except Exception as e:
        _log("upd api err %r" % (e,))
        api2 = None
    if api2 is not None and str(getattr(api2, "token", "") or "").strip():
        try:
            panel.api = api2
        except Exception:
            pass
        _log("upd api auto-login ok")
        return api2
    return api


def _mh_upd_dialog(parent, api, panel):
    """照后台「数据上传」窗做的本地版。"""
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
                                   QLineEdit, QCheckBox, QProgressBar, QTableWidget,
                                   QTableWidgetItem, QFileDialog, QHeaderView,
                                   QPlainTextEdit, QAbstractItemView, QFrame)
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor
    import threading as _th

    fields = [f for f in _mh_upd_types(api) if f != "更新时间"]
    names = [f for f, _t in fields]

    dlg = QDialog(parent)
    dlg.setWindowTitle("数据上传")
    dlg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
    try:
        dlg.setAttribute(Qt.WA_TranslucentBackground, True)
    except Exception:
        pass
    dlg.resize(1120, 660)
    # 无边框圆角卡片，跟主程序同一套深色 UI
    _outer = QVBoxLayout(dlg)
    _outer.setContentsMargins(0, 0, 0, 0)

    class _Card(QFrame):
        def __init__(self, owner=None):
            super().__init__()
            self._owner = owner
            self._press = None

        def mousePressEvent(self, e):
            try:
                if e.button() == Qt.LeftButton:
                    self._press = (e.globalPosition().toPoint()
                                   - self._owner.frameGeometry().topLeft())
            except Exception:
                pass
            super().mousePressEvent(e)

        def mouseMoveEvent(self, e):
            try:
                if self._press is not None and (e.buttons() & Qt.LeftButton):
                    self._owner.move(e.globalPosition().toPoint() - self._press)
                    return
            except Exception:
                pass
            super().mouseMoveEvent(e)

        def mouseReleaseEvent(self, e):
            self._press = None
            super().mouseReleaseEvent(e)

    card = _Card(dlg)
    card.setObjectName("mhcard")
    try:
        card.setAttribute(Qt.WA_StyledBackground, True)
    except Exception:
        pass
    _outer.addWidget(card)

    def _paint(wdg, bg):
        """QSS 万一被全局浅色主题顶掉，palette 兜底上深色底。"""
        try:
            from PySide6.QtGui import QPalette
            wdg.setAutoFillBackground(True)
            pal = wdg.palette()
            c = QColor(bg)
            pal.setColor(QPalette.Window, c)
            pal.setColor(QPalette.Base, c)
            pal.setColor(QPalette.Button, c)
            pal.setColor(QPalette.Text, QColor("#e6edf3"))
            pal.setColor(QPalette.WindowText, QColor("#e6edf3"))
            pal.setColor(QPalette.ButtonText, QColor("#e6edf3"))
            pal.setColor(QPalette.Base, c)
            wdg.setPalette(pal)
        except Exception:
            pass

    _paint(card, "#171a20")
    try:
        from PySide6.QtGui import QPalette as _QP
        _pal = dlg.palette()
        for _r in (_QP.WindowText, _QP.Text, _QP.ButtonText, _QP.ToolTipText):
            _pal.setColor(_r, QColor("#e6edf3"))
        dlg.setPalette(_pal)
    except Exception:
        pass
    card.setStyleSheet("""
        QFrame#mhcard{background:#171a20;border:1px solid #2f353d;border-radius:14px;}
        QLabel{color:#e6edf3;font-size:12.5px;background:transparent;}
        QLabel#mhtitle{color:#f2f6fb;font-size:14px;font-weight:800;}
        QPushButton{height:30px;border:0;border-radius:8px;background:#1a73e8;color:#fff;
            font-size:12.5px;padding:0 14px;}
        QPushButton:hover{background:#2f86f6;}
        QPushButton#go{background:#e5484d;}
        QPushButton#go:hover{background:#f05b60;}
        QPushButton#mhx{background:transparent;color:#9aa4b2;font-size:14px;
            border-radius:8px;padding:0;}
        QPushButton#mhx:hover{background:#2a2f36;color:#ffffff;}
        QLineEdit{border:1px solid #2f353d;border-radius:8px;padding:4px 8px;
            color:#e6edf3;background:#12151a;font-size:12.5px;
            selection-background-color:#1a73e8;}
        QCheckBox{color:#c9d1d9;font-size:12.5px;background:transparent;}
        QTableWidget{background:#12151a;alternate-background-color:#171a20;color:#e6edf3;
            gridline-color:#2a2f36;border:1px solid #2f353d;border-radius:10px;
            font-size:12px;}
        QTableWidget::item{border-bottom:1px solid #232931;padding:2px 4px;}
        QTableWidget::item:selected{background:#1a3a63;color:#ffffff;}
        QTableCornerButton::section{background:#1f242c;border:0;}
        QHeaderView{background:#1f242c;border:0;}
        QHeaderView::section{background:#1f242c;color:#b8c2cf;border:0;
            border-right:1px solid #2a2f36;border-bottom:1px solid #2a2f36;
            padding:6px 4px;font-size:12px;font-weight:700;}
        QProgressBar{height:12px;border:1px solid #2a2f36;border-radius:7px;
            background:#12151a;color:#e6edf3;text-align:center;font-size:10px;}
        QProgressBar::chunk{background:#1a73e8;border-radius:6px;}
        QPlainTextEdit{border:1px solid #2f353d;border-radius:10px;background:#12151a;
            color:#e6edf3;font-size:12.5px;padding:6px;}
        QScrollBar:vertical{background:transparent;width:10px;margin:2px;}
        QScrollBar::handle:vertical{background:#39414c;border-radius:5px;min-height:26px;}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
        QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}
        QScrollBar:horizontal{background:transparent;height:0px;margin:0px;}
        QScrollBar::handle:horizontal{background:#39414c;border-radius:5px;min-width:26px;}
        QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal{width:0;}
    """)
    v = QVBoxLayout(card)
    v.setContentsMargins(16, 12, 16, 14)
    v.setSpacing(10)

    _tb = QHBoxLayout()
    _tb.setSpacing(8)
    _lb_t = QLabel("数据上传")
    _lb_t.setObjectName("mhtitle")
    _lb_t.setStyleSheet("color:#f2f6fb;font-size:14px;font-weight:800;"
                        "background:transparent;")
    _b_x = QPushButton("✕")
    _b_x.setObjectName("mhx")
    _b_x.setFixedSize(28, 26)
    _b_x.setCursor(Qt.PointingHandCursor)
    _b_x.setToolTip("关闭")
    _b_x.clicked.connect(dlg.reject)
    _tb.addWidget(_lb_t)
    _tb.addStretch()
    _tb.addWidget(_b_x)
    v.addLayout(_tb)

    bar = QHBoxLayout()
    bar.setSpacing(8)
    b_file = QPushButton("点击选择文件")
    b_input = QPushButton("点击输入数据")
    ck = QCheckBox("本地去重")
    ck.setStyleSheet("color:#d5dbe3;font-size:12.5px;background:transparent;"
                     "QCheckBox::indicator{width:14px;height:14px;}")
    bar.addWidget(b_file)
    bar.addWidget(b_input)
    bar.addWidget(ck)
    _lb_delim = QLabel("分割符:")
    _lb_delim.setStyleSheet("color:#d5dbe3;background:transparent;")
    bar.addWidget(_lb_delim)
    ck.setMinimumWidth(82)
    ed_delim = QLineEdit("Tab")
    ed_delim.setFixedWidth(58)
    ed_delim.setFixedHeight(28)
    ed_delim.setStyleSheet("QLineEdit{border:1px solid #3a3f47;border-radius:6px;"
                           "background:#1c1f24;color:#e6edf3;padding:3px 6px;font-size:12.5px;"
                           "selection-background-color:#409eff;}")
    ed_delim.setToolTip("默认制表符（从 Excel 复制就是它），可改成 , 或 | 等")
    bar.addWidget(ed_delim)
    b_parse = QPushButton("开始处理")
    b_ok = QPushButton("提交")
    b_ok.setObjectName("go")
    bar.addWidget(b_parse)
    bar.addWidget(b_ok)
    bar.addStretch()
    v.addLayout(bar)

    prog = QProgressBar()
    prog.setRange(0, 100)
    prog.setValue(0)
    lb_prog = QLabel("0/0")
    lb_prog.setAlignment(Qt.AlignRight)
    lb_prog.setStyleSheet("color:#d5dbe3;background:transparent;")
    hb = QHBoxLayout()
    hb.addWidget(prog, 1)
    hb.addWidget(lb_prog)
    v.addLayout(hb)

    box = QPlainTextEdit()
    box.setPlaceholderText("把数据粘这里（一行一条，列用上面的分割符隔开，顺序和设备名/卡密/换号数据…一致）")
    box.setFixedHeight(92)
    _paint(box, "#12151a")
    _paint(box.viewport(), "#12151a")
    v.addWidget(box)

    bar2 = QHBoxLayout()
    b_add = QPushButton("添加一行数据")
    b_del = QPushButton("删除选中行")
    bar2.addWidget(b_add)
    bar2.addWidget(b_del)
    lb_start = QLabel("起始序号:")
    lb_start.setStyleSheet("color:#d5dbe3;background:transparent;")
    ed_start = QLineEdit("1")
    ed_start.setFixedWidth(74)
    ed_start.setFixedHeight(28)
    ed_start.setPlaceholderText("1")
    ed_start.setStyleSheet("QLineEdit{border:1px solid #3a3f47;border-radius:6px;"
                           "background:#1c1f24;color:#e6edf3;padding:3px 6px;font-size:12.5px;"
                           "text-align:center;selection-background-color:#409eff;}")
    ed_start.setToolTip("起始序号：下面按行顺序依次填 1、2、3…")
    b_num = QPushButton("连续填入")
    b_clear = QPushButton("清空全部")
    bar2.addWidget(lb_start)
    bar2.addWidget(ed_start)
    bar2.addWidget(b_num)
    bar2.addWidget(b_clear)
    bar2.addStretch()
    v.addLayout(bar2)

    cols = ["序号"] + names + ["操作"]
    tb = QTableWidget(0, len(cols))
    tb.setHorizontalHeaderLabels(cols)
    tb.verticalHeader().setVisible(False)
    tb.verticalHeader().setDefaultSectionSize(30)
    tb.setSelectionBehavior(QAbstractItemView.SelectRows)
    tb.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
    try:
        tb.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        tb.setColumnWidth(0, 50)
        for i, nm in enumerate(names, start=1):
            tb.setColumnWidth(i, 150 if nm == "换号数据" else 104)
        tb.setColumnWidth(len(names) + 1, 56)
        tb.setShowGrid(True)
        tb.setAlternatingRowColors(False)
        _paint(tb, "#12151a")
        _paint(tb.viewport(), "#12151a")
        tb.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        _paint(tb.horizontalHeader(), "#1f242c")
        tb.horizontalHeader().setStyleSheet(
            "QHeaderView::section{background:#1f242c;color:#c9d3df;border:0;"
            "border-right:1px solid #2a2f36;border-bottom:1px solid #2a2f36;"
            "padding:6px 4px;font-size:12px;font-weight:700;}")
        tb.setStyleSheet(
            "QTableWidget{background:#12151a;color:#e6edf3;gridline-color:#2a2f36;"
            "border:1px solid #2f353d;border-radius:10px;font-size:12px;}"
            "QTableWidget::item{padding:2px 4px;border-bottom:1px solid #232931;}"
            "QTableWidget::item:selected{background:#1a3a63;color:#ffffff;}"
            "QScrollBar:horizontal,QScrollBar:vertical{background:#12151a;"
            "border:0;width:10px;height:10px;margin:2px;}"
            "QScrollBar::handle:horizontal,QScrollBar::handle:vertical{"
            "background:#39414c;border-radius:5px;min-width:26px;min-height:26px;}"
            "QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0;}"
            "QTableCornerButton::section{background:#1f242c;border:0;}")
        _paint(tb, "#12151a")
    except Exception:
        pass
    v.addWidget(tb, 1)

    st = {"text": []}

    def _read_files():
        try:
            fs, _ = QFileDialog.getOpenFileNames(dlg, "选择文本文件", "",
                                                 "文本文件 (*.txt *.csv);;所有文件 (*.*)")
        except Exception:
            fs = []
        got = 0
        for p in fs or []:
            txt = _mh_upd_read_file(p)
            if txt:
                st["text"].append(txt)
                got += 1
        if got:
            box.setPlainText("\n".join(st["text"]))

    def _mk(txt):
        it = QTableWidgetItem(str(txt))
        it.setForeground(QColor("#e6edf3"))
        return it

    def _renum():
        for i in range(tb.rowCount()):
            it = tb.item(i, 0)
            if it is None:
                it = _mk("")
                tb.setItem(i, 0, it)
            it.setText(str(i + 1))

    def _del_one(btn):
        for r in range(tb.rowCount()):
            if tb.cellWidget(r, len(names) + 1) is btn:
                tb.removeRow(r)
                _renum()
                return

    def _mk_del_btn(r):
        b = QPushButton("删")
        b.setFixedHeight(22)
        b.setMinimumWidth(44)
        b.setStyleSheet("QPushButton{height:22px;border:0;border-radius:4px;"
                        "background:#5a2a2a;color:#ff9c9c;font-size:12px;padding:0 6px;}"
                        "QPushButton:hover{background:#7a3535;}")
        b.clicked.connect(lambda _=False, bb=b: _del_one(bb))
        tb.setCellWidget(r, len(names) + 1, b)

    def _fill(rows):
        tb.setRowCount(len(rows))
        for i, row in enumerate(rows):
            it0 = _mk(i + 1)
            it0.setFlags(Qt.ItemIsEnabled)
            tb.setItem(i, 0, it0)
            for j, nm in enumerate(names, start=1):
                tb.setItem(i, j, _mk(row.get(nm, "") if row.get(nm) is not None else ""))
        for i in range(len(rows)):
            _mk_del_btn(i)
        lb_prog.setText("0/%d" % len(rows))

    def _rows_from_table():
        out = []
        for i in range(tb.rowCount()):
            row = {}
            for j, nm in enumerate(names, start=1):
                it = tb.item(i, j)
                row[nm] = (it.text() if it is not None else "")
            if any(str(v or "").strip() for v in row.values()):
                out.append(row)
        return out

    def _do_parse():
        txt = box.toPlainText()
        if not str(txt or "").strip():
            lb_prog.setText("没有数据：先选文件或粘贴")
            return
        delim = str(ed_delim.text() or "")
        if delim.strip().lower() in ("", "tab", "\\t", "—"):
            delim = "\t"
        elif delim.strip().lower() in ("space", "空格"):
            delim = " "
        rows = _mh_upd_parse(txt, delim, ck.isChecked(), names)
        _fill(rows)
        lb_prog.setText("0/%d" % len(rows))

    def _add_row():
        i = tb.rowCount()
        tb.insertRow(i)
        it0 = _mk(i + 1)
        it0.setFlags(Qt.ItemIsEnabled)
        tb.setItem(i, 0, it0)
        for j in range(1, len(names) + 1):
            tb.setItem(i, j, _mk(""))
        _mk_del_btn(i)

    def _del_rows():
        sel = sorted({ix.row() for ix in tb.selectedIndexes()}, reverse=True)
        for r in sel:
            tb.removeRow(r)
        _renum()

    def _fill_by_num():
        t = str(ed_start.text() or "").strip()
        if not t.isdigit():
            lb_prog.setText("先在「起始编号」里填数字，例如 141")
            return
        base = int(t)
        if tb.rowCount() == 0:
            try:
                _do_parse()
            except Exception:
                pass
        di = (names.index("设备名") + 1) if ("设备名" in names) else 1
        n = tb.rowCount()
        if n <= 0:
            lb_prog.setText("表里还没有数据：先粘贴或点「添加一行数据」")
            return
        for i in range(n):
            it = tb.item(i, di)
            if it is None:
                it = _mk("")
                tb.setItem(i, di, it)
            it.setText(str(base + i))
        lb_prog.setText("已填设备名 %d ~ %d（共 %d 行）" % (base, base + n - 1, n))

    def _clear_all():
        try:
            tb.setRowCount(0)
        except Exception:
            pass
        try:
            box.setPlainText("")
        except Exception:
            pass
        lb_prog.setText("0/0")

    from PySide6.QtCore import Qt, QTimer
    res = {"done": 0, "total": 0, "fin": None, "skip": 0}

    def _submit():
        all_rows = _rows_from_table()
        rows = [r for r in all_rows if str(r.get("设备名", "") or "").strip()]
        skipped = len(all_rows) - len(rows)
        if not rows:
            lb_prog.setText("没有可提交的行（设备名不能为空）")
            return
        b_ok.setEnabled(False)
        res["done"] = 0
        res["total"] = len(rows)
        res["skip"] = skipped
        res["fin"] = None
        prog.setValue(0)
        lb_prog.setText("0/%d" % len(rows))

        def _tick(done, tot):
            res["done"] = done
            res["total"] = tot

        def _job():
            try:
                res["fin"] = _mh_upd_apply(panel, rows, _tick)
            except Exception as e:
                _log("upd submit err %r" % (e,))
                res["fin"] = (-1, -1, -1)

        _th.Thread(target=_job, daemon=True).start()

    def _poll():
        fin = res["fin"]
        if fin is None:
            prog.setValue(int(res["done"] * 100 / max(1, res["total"])))
            lb_prog.setText("%d/%d" % (res["done"], res["total"]))
            return
        timer.stop()
        upd, add, fail = fin
        b_ok.setEnabled(True)
        prog.setValue(100)
        tail = ("（跳过空设备名 %d 行）" % res["skip"]) if res["skip"] else ""
        if upd < 0:
            lb_prog.setText("提交失败：后台没登录上或网络不通")
        else:
            lb_prog.setText("更新 %d · 新增 %d · 失败 %d（共 %d）%s"
                            % (upd, add, fail, res["total"], tail))
            try:
                if hasattr(panel, "stat"):
                    panel.stat.setText("数据上传 · 更新 %d · 新增 %d · 失败 %d" % (upd, add, fail))
            except Exception:
                pass
            try:
                _mh_bindup_refresh(panel)
            except Exception:
                pass

    timer = QTimer(dlg)
    timer.setInterval(200)
    timer.timeout.connect(_poll)
    timer.start()

    b_file.clicked.connect(_read_files)
    b_input.clicked.connect(lambda: box.setFocus())
    b_parse.clicked.connect(_do_parse)
    b_add.clicked.connect(_add_row)
    b_del.clicked.connect(_del_rows)
    b_num.clicked.connect(_fill_by_num)
    b_clear.clicked.connect(_clear_all)
    b_ok.clicked.connect(_submit)
    # 无边框卡片：开在父窗口中间
    try:
        if parent is not None:
            pg = parent.window().frameGeometry()
            dlg.move(pg.center().x() - 560, max(pg.top() + 40, pg.center().y() - 330))
    except Exception:
        pass
    return dlg


def _mh_bindup_open(panel, api):
    dlg = _mh_upd_dialog(panel, api, panel)
    dlg.exec()


def _mh_bind_upload(self):
    """「数据上传」：照后台那套（选文件/粘贴 → 分割 → 预览 → 提交，逐台更新或新增）。
    联网动作全部放后台线程，UI 线程不碰网络（否则点一下整个程序卡死）。"""
    try:
        import threading as _th

        cur = getattr(self, "api", None)
        if cur is not None and str(getattr(cur, "token", "") or "").strip() and _MH_UPD.get("types"):
            _mh_bindup_open(self, cur)
            return
        st = {"api": cur, "ready": False}
        try:
            self.stat.setText("数据上传：正在连接后台…")
        except Exception:
            pass

        def _job():
            try:
                a = _mh_upd_api(self)
                if a is not None and str(getattr(a, "token", "") or "").strip():
                    _mh_upd_types(a)
                st["api"] = a
            except Exception as e:
                _log("bind upload login err %r" % (e,))
            st["ready"] = True

        _th.Thread(target=_job, daemon=True).start()
        from PySide6.QtCore import QTimer

        def _wait():
            try:
                if not st["ready"]:
                    QTimer.singleShot(200, _wait)
                    return
                a = st["api"]
                if a is None or not str(getattr(a, "token", "") or "").strip():
                    self.stat.setText("后台没登录上（检查 gold.json 账号/安全码）")
                    return
                try:
                    self.stat.setText("数据上传 · 已连上后台")
                except Exception:
                    pass
                _mh_bindup_open(self, a)
            except Exception as e:
                _log("bind upload wait err %r" % (e,))

        QTimer.singleShot(200, _wait)
    except Exception as e:
        _log("bind upload err %r" % (e,))
        try:
            self.stat.setText("数据上传出错：%r" % (e,))
        except Exception:
            pass


def _mh_bindup_refresh(panel):
    """上传完把绑定数据重新拉一遍刷表。"""
    try:
        import threading as _th

        def _job():
            try:
                rows, _t = panel.api.rows("绑定数据", page_size=1000)
                panel.bind_rows = rows
            except Exception:
                pass
            try:
                panel.render_bind()
            except Exception:
                try:
                    panel.render()
                except Exception:
                    pass

        _th.Thread(target=_job, daemon=True).start()
    except Exception as e:
        _log("bindup refresh err %r" % (e,))


def _mh_bindup_bindw(w):
    """把面板上的「数据上传」按钮重新连到新流程（旧按钮在初始化时连的是旧方法）。"""
    try:
        if getattr(w, "_mh_bindup_ok", False):
            return
        b = getattr(w, "btn_bind_up", None)
        if b is None:
            return
        try:
            b.clicked.disconnect()
        except Exception:
            pass
        b.clicked.connect(lambda _=False, ww=w: _mh_bind_upload(ww))
        w._mh_bindup_ok = True
        _log("bindup btn rebound %r" % (id(w),))
    except Exception as e:
        _log("bindup bind err %r" % (e,))


def _mh_bindup_wrap_init(cls):
    try:
        if getattr(cls, "_mh_bindup_init_ok", False):
            return
        _orig_init = cls.__init__

        def _init(self, *a, **kw):
            _orig_init(self, *a, **kw)
            _mh_bindup_bindw(self)

        cls.__init__ = _init
        cls._mh_bindup_init_ok = True
        _log("bindup init wrapped %s" % getattr(cls, "__name__", "?"))
    except Exception as e:
        _log("bindup init wrap err %r" % (e,))


def _mh_bindup_install():
    import sys as _s
    gp = _s.modules.get("gold_panel")
    if gp is None:
        return
    ut = _s.modules.get("ui_tweak")
    hit = []
    for nm, obj in list(vars(gp).items()):
        if isinstance(obj, type) and hasattr(obj, "bind_upload"):
            try:
                obj.bind_upload = _mh_bind_upload
                obj._mh_bindup_ver = 16
                hit.append(nm)
            except Exception:
                pass
    for nm in hit:
        try:
            _mh_bindup_wrap_init(getattr(gp, nm))
        except Exception:
            pass
    try:
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QTimer
        for w in QApplication.instance().allWidgets():
            if hasattr(w, "btn_bind_up"):
                _mh_bindup_bindw(w)
        holder = ut if ut is not None else gp
        t = getattr(holder, "_MH_BINDUP_TIMER", None)
        if t is None or not t.isActive():
            def _tick():
                try:
                    for w in QApplication.instance().allWidgets():
                        if hasattr(w, "btn_bind_up"):
                            _mh_bindup_bindw(w)
                except Exception:
                    pass
            t = QTimer()
            t.setInterval(1500)
            t.timeout.connect(_tick)
            t.start()
            holder._MH_BINDUP_TIMER = t
    except Exception as e:
        _log("bindup timer err %r" % (e,))
    _log("bind upload patched (后台同款上传) ver=%s cls=%r" % (FLOW_VER, hit))


# ==================== 出货助手：全局快捷键呼出 + 「收起助手」右侧「设置」按钮 ====================
try:
    _log("hk section start")
except Exception:
    pass

# 需求：出货助手底部「收起助手」右边加一个「设置」；设置里可自定义全局快捷键，
#       任何界面按下组合键都把出货助手叫出来（收起状态 → 展开并置顶主界面）。
def _mh_hk_spec(txt):
    """把 "Ctrl+G" 转成 (Win32 修饰键, VK)，失败返回 (0, 0)。

    只接受 2 位组合：1 个修饰键 + 1 个主键（字母 / 数字 / F1–F12 / Space / Enter）。
    """
    import re as _re
    t = str(txt or "").strip()
    if not t:
        return 0, 0
    parts = [p.strip() for p in _re.split(r"[+\-]", t) if p.strip()]
    if len(parts) != 2:
        return 0, 0
    low0 = parts[0].lower()
    if low0 in ("ctrl", "control", "ctl"):
        mods = 0x0002
    elif low0 == "alt":
        mods = 0x0001
    elif low0 == "shift":
        mods = 0x0004
    elif low0 in ("win", "meta", "cmd"):
        mods = 0x0008
    else:
        return 0, 0
    p = parts[1]
    low = p.lower()
    if _re.match(r"^f([1-9]|1[0-2])$", low):
        vk = 0x70 + int(low[1:]) - 1
    elif low in ("space", "空格"):
        vk = 0x20
    elif low in ("enter", "return", "回车"):
        vk = 0x0D
    elif len(p) == 1 and p.isalnum():
        vk = ord(p.upper())
    else:
        return 0, 0
    return mods, vk


def _mh_hk_text(mods, vk):
    out = []
    if mods & 0x0002:
        out.append("Ctrl")
    if mods & 0x0001:
        out.append("Alt")
    if mods & 0x0004:
        out.append("Shift")
    if mods & 0x0008:
        out.append("Win")
    if 0x70 <= vk <= 0x7B:
        out.append("F%d" % (vk - 0x70 + 1))
    elif vk == 0x20:
        out.append("Space")
    elif vk == 0x0D:
        out.append("Enter")
    elif 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        out.append(chr(vk))
    else:
        out.append("VK%d" % vk)
    return "+".join(out)


def _mh_hk_state(_gp):
    st = getattr(_gp, "_mh_hk_state", None)
    if st is None:
        st = {"hwnd": 0, "mods": 0, "vk": 0, "win": None, "bound": False,
              "text": "", "timer": None}
        _gp._mh_hk_state = st
    return st


def _mh_hk_cfg_get(_gp):
    t = ""
    try:
        ui = _gp.load_ui()
        t = str(ui.get("recv_hotkey") or "")
    except Exception:
        t = ""
    return t or "Ctrl+G"


def _mh_hk_cfg_get_send(_gp):
    t = ""
    try:
        ui = _gp.load_ui()
        t = str(ui.get("recv_send_hotkey") or "")
    except Exception:
        t = ""
    return t


def _mh_hk_fire(_gp, what="show"):
    """全局热键触发：what="show" 展开出货助手并置顶；what="send" 点命中弹窗的「去发送」。"""
    try:
        from PySide6.QtWidgets import QApplication, QPushButton
        app = QApplication.instance()
        if app is None:
            return
        if str(what) == "send":
            # 去发送热键：先取金币面板自己挂着的弹窗（遍历全部控件太慢，会把热键响应拖到几百毫秒）
            pop = None
            _anypop = None
            try:
                p0 = getattr(_gp, "_alert_popup", None)
                if p0 is not None:
                    _anypop = p0
                    if p0.isVisible():
                        pop = p0
            except Exception:
                pass
            if pop is None:
                for w in app.allWidgets():
                    p = getattr(w, "_alert_popup", None)
                    try:
                        if p is not None:
                            _anypop = p
                            if p.isVisible():
                                pop = p
                    except Exception:
                        pass
            if pop is None:
                pop = _anypop
            if pop is None:
                _log("send hotkey: no popup")
                return
            b = None
            try:
                b = pop.findChild(QPushButton, "rcvSend")
            except Exception:
                b = None
            if b is None:
                _log("send hotkey: no send btn")
                return
            if not b.isEnabled():
                _log("send hotkey: send btn disabled")
                return
            # 先把助手/弹窗顶到最前（同呼出热键的抢前台方式），再点
            try:
                import ctypes as _ct2
                _u2 = _ct2.windll.user32
                _hw2 = 0
                try:
                    if not pop.isVisible():
                        pop.show()
                    _hw2 = int(pop.winId())
                except Exception:
                    _hw2 = 0
                if _hw2:
                    # 只有最小化才恢复：SW_RESTORE 会把撑满的窗口缩回小窗，顶前台不该改尺寸
                    try:
                        if _u2.IsIconic(_hw2):
                            _u2.ShowWindow(_hw2, 9)
                    except Exception:
                        pass
                    _u2.SetForegroundWindow(_hw2)
                _mw2 = 0
                try:
                    _mw2 = int(pop.window().winId())
                except Exception:
                    _mw2 = 0
                if _mw2 and _mw2 != _hw2:
                    try:
                        if _u2.IsIconic(_mw2):
                            _u2.ShowWindow(_mw2, 9)
                    except Exception:
                        pass
                _log("send hotkey bring front hwnd=%s" % (_hw2,))
            except Exception as _e6:
                _log("send hotkey front err %r" % (_e6,))
            try:
                b.click()
                _log("send hotkey fired")
            except Exception as _e2:
                _log("send hotkey err %r" % (_e2,))
            return
        # 助手就挂在金币面板自己身上：先直接用它，避免每次按键都遍历全部控件（上万控件要几百毫秒）
        target = None
        try:
            if hasattr(_gp, "toggle_recv") and hasattr(_gp, "recv_panel"):
                target = _gp
        except Exception:
            target = None
        if target is None:
            for w in app.allWidgets():
                if hasattr(w, "toggle_recv") and hasattr(w, "recv_panel"):
                    target = w
                    break
        if target is None:
            return
        try:
            import time as _tk
            _nowf = _tk.time()
            if _nowf - float(getattr(_gp, "_mh_hk_last_fire", 0) or 0) < 0.4:
                return
            _gp._mh_hk_last_fire = _nowf
        except Exception:
            pass
        rp = getattr(target, "recv_panel", None)
        _was = False
        try:
            _was = bool(rp.isVisible()) if rp is not None else False
        except Exception:
            _was = False
        # 现在停在哪个板块：只有「金币」板块（左侧导轨金币按钮选中）时助手才挂得住
        _mw = None
        try:
            _mw = target.window()
        except Exception:
            _mw = None
        _gold_btn = None
        try:
            _gold_btn = getattr(_mw, "_gold_btn", None)
        except Exception:
            _gold_btn = None
        if _gold_btn is None and _mw is not None:
            try:
                from PySide6.QtWidgets import QToolButton
                _gold_btn = _mw.findChild(QToolButton, "navGold")
            except Exception:
                _gold_btn = None
        _on_gold = False
        try:
            _on_gold = bool(_gold_btn is not None and _gold_btn.isChecked())
        except Exception:
            _on_gold = False
        _log("hotkey fired vis_was=%s gold=%s" % ("y" if _was else "n", "y" if _on_gold else "n"))
        if _was:
            # 再按一次 = 收回助手（不管当前停在哪个板块，只要助手是展开的就收起）
            try:
                target.toggle_recv(False)
                _log("hotkey fold recv")
            except Exception as _e5:
                _log("hotkey fold err %r" % (_e5,))
        else:
            # 任何板块下都先跳到「金币」板块，再展开助手
            try:
                if _gold_btn is not None and not _on_gold:
                    _gold_btn.click()
                    _log("hotkey jump gold")
            except Exception as _e4:
                _log("hotkey jump gold err %r" % (_e4,))
            try:
                target.switch_page(0)
            except Exception:
                pass
            if rp is not None and not rp.isVisible():
                try:
                    # 直接展开，不走 toggle_recv（rows 为空时会弹模态框，看起来像卡死）
                    rp.setVisible(True)
                except Exception:
                    pass
                for _an in ("btn_recv", "btn_recv_float"):
                    try:
                        _b = getattr(target, _an, None)
                        if _b is not None:
                            _b.blockSignals(True)
                            _b.setChecked(True)
                            _b.blockSignals(False)
                    except Exception:
                        pass
        try:
            if rp is not None:
                rp.raise_()
        except Exception:
            pass
        # 全局呼出：用 Win32 把主窗口顶到最前并抢前台（不走 Qt 的 show/activateWindow，避免重排卡住）
        try:
            import ctypes
            _hw = int(target.window().winId())
            HWND_TOPMOST = -1
            HWND_NOTOPMOST = -2
            SWP_NOSIZE = 0x0001
            SWP_NOMOVE = 0x0002
            SWP_SHOWWINDOW = 0x0040
            SWP_NOACTIVATE = 0x0010
            u = ctypes.windll.user32
            # 只有最小化才恢复；撑满/最大化的窗口一律不碰尺寸（SW_RESTORE 会把它缩回小窗）
            try:
                if u.IsIconic(_hw):
                    u.ShowWindow(_hw, 9)
            except Exception:
                pass
            u.SetWindowPos(_hw, HWND_TOPMOST, 0, 0, 0, 0,
                           SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
            u.SetWindowPos(_hw, HWND_NOTOPMOST, 0, 0, 0, 0,
                           SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            u.SetForegroundWindow(_hw)
            _log("hotkey bring front hwnd=%s fg=%s" % (_hw, u.GetForegroundWindow() == _hw))
        except Exception as _e3:
            _log("hotkey front err %r" % (_e3,))
        try:
            _mh_hk_inject(_gp, rp)
        except Exception:
            pass
        return
    except Exception as _e:
        try:
            _log("hk fire err %r" % (_e,))
        except Exception:
            pass


def _mh_hk_make_win(_gp):
    from PySide6.QtWidgets import QWidget

    class _MHHKWin(QWidget):
        def nativeEvent(self, etype, msg):
            try:
                import ctypes
                from ctypes import wintypes
                m = ctypes.cast(int(msg), ctypes.POINTER(wintypes.MSG)).contents
                if int(m.message) == 0x0312:
                    if int(m.wParam) == 0x4D49:
                        _mh_hk_fire(_gp, "send")
                    else:
                        _mh_hk_fire(_gp)
            except Exception:
                pass
            return False, 0

    w = _MHHKWin(None)
    w.resize(1, 1)
    w.hide()
    try:
        w.winId()
    except Exception:
        pass
    return w


def _mh_hk_apply(_gp, txt=None, stxt=None):
    """注册两个全局热键：呼出助手(0x4D48) + 命中去发送(0x4D49)。

    只接受 2 位组合。返回 (呼出热键是否成功, 实际使用的呼出热键文本, 实际使用的去发送文本)。
    """
    import ctypes
    st = _mh_hk_state(_gp)
    try:
        ui = _gp.load_ui() or {}
    except Exception:
        ui = {}
    if txt is None:
        txt = str(ui.get("recv_hotkey") or "")
    if stxt is None:
        stxt = str(ui.get("recv_send_hotkey") or "")
    mods, vk = _mh_hk_spec(txt)
    if not vk:
        mods, vk = _mh_hk_spec("Ctrl+G")
    text = _mh_hk_text(mods, vk)
    smods, svk = _mh_hk_spec(stxt)
    if not svk:
        smods, svk = 0, 0   # 未设置就不注册，别去占 Alt+S 这类常用键
    if (smods, svk) == (mods, vk):
        _log("send hotkey 与呼出热键相同，跳过注册")
        smods, svk = 0, 0
    stext = _mh_hk_text(smods, svk) if svk else ""

    if (st.get("win_v") == 2 and st.get("bound") and st.get("hwnd")
            and st.get("mods") == mods and st.get("vk") == vk
            and st.get("smods") == smods and st.get("svk") == svk):
        st["text"] = text
        st["stext"] = stext
        return True, text, stext

    # 换版本（多了去发送热键）或热键变了：注销旧热键、重建承载窗口
    if st.get("hwnd"):
        for _i in (0x4D48, 0x4D49):
            try:
                ctypes.windll.user32.UnregisterHotKey(int(st["hwnd"]), _i)
            except Exception:
                pass
    st["bound"] = False
    if st.get("win") is None or st.get("win_v") != 2:
        try:
            old = st.get("win")
            if old is not None:
                old.close()
                old.deleteLater()
        except Exception:
            pass
        try:
            st["win"] = _mh_hk_make_win(_gp)
            st["win_v"] = 2
            st["hwnd"] = 0
        except Exception as _e:
            _log("hk win err %r" % (_e,))
            return False, text, stext
    try:
        hwnd = int(st["win"].winId())
        ok = ctypes.windll.user32.RegisterHotKey(hwnd, 0x4D48, int(mods) | 0x4000, int(vk))
    except Exception as _e:
        _log("hk register err %r" % (_e,))
        return False, text, stext
    if not ok:
        try:
            err = ctypes.windll.kernel32.GetLastError()
        except Exception:
            err = 0
        _log("hk register failed %s err=%s (可能被别的程序占用)" % (text, err))
        st["text"] = text
        return False, text, stext
    ok2 = False
    if svk:
        try:
            ok2 = bool(ctypes.windll.user32.RegisterHotKey(hwnd, 0x4D49,
                                                           int(smods) | 0x4000, int(svk)))
        except Exception:
            ok2 = False
        if not ok2:
            try:
                err2 = ctypes.windll.kernel32.GetLastError()
            except Exception:
                err2 = 0
            _log("send hk register failed %s err=%s" % (stext, err2))
    st.update({"hwnd": hwnd, "mods": mods, "vk": vk, "bound": True, "text": text,
               "smods": smods, "svk": svk, "stext": stext, "sbound": bool(ok2)})
    _log("hotkey registered %s / send=%s(%s)" % (text, stext, "y" if ok2 else "n"))
    return True, text, stext


def _mh_hk_inject(_gp, panel):
    """在「收起助手」红色悬浮按钮右边挂一个「设置」（每次调用都对位 + 置顶）。"""
    try:
        if panel is None:
            return
        from PySide6.QtWidgets import QPushButton
        from PySide6.QtCore import Qt
        box = getattr(panel, "_fold_float", None) or getattr(panel, "btn_fold_float", None)
        if box is None:
            return
        b = getattr(panel, "_mh_set_btn", None)
        if b is None:
            b = QPushButton("设置", panel)
            b.setObjectName("rcvMini")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip("出货助手设置：全局快捷键可自定义")
            b.setFixedSize(64, 28)
            b.clicked.connect(lambda: _mh_hk_dialog(_gp, panel))
            panel._mh_set_btn = b
            _log("recv set btn created")
        host = box.parentWidget() or panel
        lay = host.layout() if host is not None else None
        i = lay.indexOf(box) if lay is not None else -1
        if i >= 0 and lay.indexOf(b) < 0:
            lay.insertWidget(i + 1, b)
            _log("recv set btn in layout")
        else:
            if b.parentWidget() is not host:
                b.setParent(host)
            _bx = box.x() + box.width() + 6
            try:
                _pw = int(host.width() or panel.width() or 0)
                if _pw > 80:
                    _bx = min(_bx, _pw - 64 - 4)
            except Exception:
                pass
            b.move(int(_bx), box.y() + 3)
        b.setFixedSize(64, 28)
        b.show()
        b.raise_()
        g = b.geometry().getRect()
        if getattr(panel, "_mh_set_geo", None) != g:
            panel._mh_set_geo = g
            _log("recv set btn at %s vis=%s" % (g, b.isVisible()))
        st2 = _mh_hk_state(_gp)
        if not st2.get("bound"):
            try:
                _mh_hk_apply(_gp)
            except Exception:
                pass
    except Exception as _e:
        try:
            _log("recv set btn err %r" % (_e,))
        except Exception:
            pass


def _mh_hk_scan(_gp):
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        n = 0
        for w in app.allWidgets():
            if (getattr(w, "_fold_float", None) is not None) or (getattr(w, "btn_fold_float", None) is not None):
                n += 1
                _mh_hk_inject(_gp, w)
        _gp._mh_hk_btn_n = n
        if getattr(_gp, "_mh_hk_scan_last", -1) != n:
            _gp._mh_hk_scan_last = n
            _log("hk scan panels=%d" % n)
    except Exception as _e:
        try:
            _log("hk scan err %r" % (_e,))
        except Exception:
            pass


def _mh_hk_dialog(_gp, parent=None):
    """出货助手设置：无边框圆角卡片，两条 2 位快捷键（呼出助手 / 命中去发送）。"""
    from PySide6.QtWidgets import (QDialog, QFrame, QLabel, QPushButton,
                                   QVBoxLayout, QHBoxLayout, QLineEdit)
    from PySide6.QtCore import Qt

    DEF_SHOW = "Ctrl+G"
    DEF_SEND = ""

    class _HkDlg(QDialog):
        """按键录制必须靠类级 keyPressEvent 才收得到（实例属性覆盖在 Qt 里无效）。"""

        def keyPressEvent(self, ev):
            cb = getattr(self, "_mh_keycb", None)
            if cb is not None:
                try:
                    if cb(ev):
                        return
                except Exception as _e:
                    _log("hk key cb err %r" % (_e,))
            QDialog.keyPressEvent(self, ev)

    def _norm(t, d):
        _m, _v = _mh_hk_spec(t)
        return _mh_hk_text(_m, _v) if _v else d

    dlg = _HkDlg(parent)
    dlg.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
    dlg.setModal(True)
    dlg.setFixedWidth(470)
    outer = QVBoxLayout(dlg)
    outer.setContentsMargins(0, 0, 0, 0)
    card = QFrame()
    card.setObjectName("hkCard")
    card.setStyleSheet("#hkCard{background:#f7e7c6;border:1px solid #b98f5c;border-radius:16px;}")
    outer.addWidget(card)
    v = QVBoxLayout(card)
    v.setContentsMargins(22, 16, 22, 18)
    v.setSpacing(12)

    h = QHBoxLayout()
    t = QLabel("出货助手设置")
    t.setStyleSheet("font-size:16px;font-weight:800;color:#3d2410;background:transparent;")
    h.addWidget(t)
    h.addStretch()
    x = QPushButton("✕")
    x.setFixedSize(26, 26)
    x.setCursor(Qt.PointingHandCursor)
    x.setStyleSheet("QPushButton{border:0;border-radius:13px;background:transparent;"
                    "color:#8a6a44;font-size:15px;font-weight:800;}"
                    "QPushButton:hover{background:#e8d2a8;color:#5c3814;}")
    x.clicked.connect(dlg.reject)
    h.addWidget(x)
    v.addLayout(h)

    ed_style = ("QLineEdit{border:1px solid #b98f5c;border-radius:10px;background:#fff9ea;"
                "color:#3d2410;font-size:13px;font-weight:800;padding:0 10px;}")
    rec_style_off = ("QPushButton{border:1px solid #b98f5c;border-radius:10px;background:#f6e4c0;"
                     "color:#5c3814;font-size:13px;font-weight:700;padding:0 14px;}"
                     "QPushButton:hover{background:#ffeccc;}")
    rec_style_on = ("QPushButton{border:1px solid #d99a86;border-radius:10px;background:#ffe1d6;"
                    "color:#c22a1c;font-size:13px;font-weight:800;padding:0 14px;}")
    lb_style = "font-size:13px;font-weight:700;color:#3d2410;background:transparent;"

    cur_show = _norm(_mh_hk_cfg_get(_gp), DEF_SHOW)
    try:
        cur_send = _norm(_mh_hk_cfg_get_send(_gp), DEF_SEND)
    except Exception:
        cur_send = DEF_SEND

    st = {"rec": "", "show": cur_show, "send": cur_send}

    def _mk_row(label, cur):
        row = QHBoxLayout()
        row.setSpacing(8)
        lb = QLabel(label)
        lb.setFixedWidth(78)
        lb.setStyleSheet(lb_style)
        row.addWidget(lb)
        ed = QLineEdit(cur)
        ed.setReadOnly(True)
        ed.setFocusPolicy(Qt.NoFocus)
        ed.setFixedHeight(30)
        ed.setStyleSheet(ed_style)
        row.addWidget(ed, 1)
        btn = QPushButton("录制")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(30)
        btn.setStyleSheet(rec_style_off)
        row.addWidget(btn)
        v.addLayout(row)
        return ed, btn

    ed_show, btn_show = _mk_row("呼出助手", cur_show)
    ed_send, btn_send = _mk_row("命中去发送", cur_send)
    if not cur_send:
        ed_send.setPlaceholderText("未设置（点录制）")

    tip = QLabel("点「录制」后按 2 个键：1 个 Ctrl / Alt / Shift + 1 个字母、数字、F1–F12 或回车。\n"
                 "呼出助手：任何界面按下都展开并置顶助手；命中去发送：右下角命中弹窗在时直接点「去发送」。")
    tip.setWordWrap(True)
    tip.setStyleSheet("font-size:12px;color:#6b4a24;background:transparent;")
    v.addWidget(tip)

    hint = QLabel("")
    hint.setWordWrap(True)
    hint.setStyleSheet("font-size:12px;font-weight:700;color:#c22a1c;background:transparent;")
    v.addWidget(hint)

    def _paint_rec():
        on_show = st["rec"] == "show"
        on_send = st["rec"] == "send"
        btn_show.setText("按键中…" if on_show else "录制")
        btn_send.setText("按键中…" if on_send else "录制")
        btn_show.setStyleSheet(rec_style_on if on_show else rec_style_off)
        btn_send.setStyleSheet(rec_style_on if on_send else rec_style_off)
        hint.setText("请按下 2 个键…" if st["rec"] else "")

    def _set_rec(which):
        st["rec"] = "" if st["rec"] == which else which
        _paint_rec()

    btn_show.clicked.connect(lambda: _set_rec("show"))
    btn_send.clicked.connect(lambda: _set_rec("send"))

    def _iv(v):
        """PySide6 的枚举不能直接 int()，统一取 .value。"""
        return int(getattr(v, "value", v))

    def _keyPress(ev):
        """返回 True 表示这按键被录制吃掉了。"""
        if not st["rec"]:
            return False
        k = _iv(ev.key())
        if k in (_iv(Qt.Key_Control), _iv(Qt.Key_Shift), _iv(Qt.Key_Alt), _iv(Qt.Key_Meta)):
            return True
        if k == _iv(Qt.Key_Escape):
            st["rec"] = ""
            _paint_rec()
            return True
        mods = _iv(ev.modifiers())
        mk = 0
        nmod = 0
        if mods & _iv(Qt.ControlModifier):
            mk = 0x0002
            nmod += 1
        if mods & _iv(Qt.AltModifier):
            if nmod == 0:
                mk = 0x0001
            nmod += 1
        if mods & _iv(Qt.ShiftModifier):
            if nmod == 0:
                mk = 0x0004
            nmod += 1
        if mods & _iv(Qt.MetaModifier):
            if nmod == 0:
                mk = 0x0008
            nmod += 1
        vk = 0
        if 0x41 <= k <= 0x5A:
            vk = k
        elif 0x30 <= k <= 0x39:
            vk = k
        elif _iv(Qt.Key_F1) <= k <= _iv(Qt.Key_F12):
            vk = 0x70 + (k - _iv(Qt.Key_F1))
        elif k in (_iv(Qt.Key_Return), _iv(Qt.Key_Enter)):
            vk = 0x0D
        elif k == _iv(Qt.Key_Space):
            vk = 0x20
        if nmod == 0 or vk == 0:
            hint.setText("只要 1 个修饰键（Ctrl / Alt / Shift）+ 1 个字母、数字、F1–F12 或回车")
            return True
        if nmod > 1:
            hint.setText("只要 2 个键，不要同时按多个修饰键")
            return True
        used = _mh_hk_text(mk, vk)
        other = st["send"] if st["rec"] == "show" else st["show"]
        if used == other:
            hint.setText("两个快捷键不能一样")
            return True
        which = st["rec"]
        st[which] = used
        (ed_show if which == "show" else ed_send).setText(used)
        st["rec"] = ""
        _paint_rec()
        return True

    dlg._mh_keycb = _keyPress

    brow = QHBoxLayout()
    brow.addStretch()
    b_def = QPushButton("恢复默认")
    b_def.setCursor(Qt.PointingHandCursor)
    b_def.setFixedHeight(32)
    b_def.setStyleSheet("QPushButton{border:1px solid #b98f5c;border-radius:10px;background:#f6e4c0;"
                        "color:#5c3814;font-size:13px;font-weight:700;padding:0 16px;}"
                        "QPushButton:hover{background:#ffeccc;}")
    b_def.clicked.connect(lambda: (st.__setitem__("show", DEF_SHOW),
                                   st.__setitem__("send", DEF_SEND),
                                   ed_show.setText(DEF_SHOW),
                                   ed_send.setText(DEF_SEND)))
    brow.addWidget(b_def)
    b_ok = QPushButton("保存")
    b_ok.setCursor(Qt.PointingHandCursor)
    b_ok.setFixedHeight(32)
    b_ok.setStyleSheet("QPushButton{border:0;border-radius:10px;"
                       "background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffb04d,stop:1 #f07a1a);"
                       "color:#fff;font-size:13px;font-weight:800;padding:0 22px;}"
                       "QPushButton:hover{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffc06b,stop:1 #ff8a2a);}")
    brow.addWidget(b_ok)
    v.addLayout(brow)

    def _save():
        sh = st["show"] or DEF_SHOW
        sd = st["send"]
        ok, used, used2 = _mh_hk_apply(_gp, sh, sd)
        if not ok:
            hint.setText("「%s」被别的程序占用了，换一个组合" % used)
            return
        try:
            _gp.save_ui({"recv_hotkey": used, "recv_send_hotkey": used2})
        except Exception:
            pass
        _log("hotkey saved %s / send=%s" % (used, used2))
        dlg.accept()

    b_ok.clicked.connect(_save)

    try:
        RW = getattr(_gp, "RoundWin", None)
        if RW is not None:
            dlg._rw = RW(dlg, 16)
    except Exception:
        pass

    def _center(e):
        QDialog.showEvent(dlg, e)
        try:
            p = dlg.parent()
            g = p.window().geometry() if p is not None else dlg.geometry()
            dlg.move(g.center().x() - dlg.width() // 2,
                     g.center().y() - dlg.height() // 2)
        except Exception:
            pass

    dlg.showEvent = _center
    dlg.exec()


def _mh_hk_install():
    """先挂类（不依赖 app），再起定时器 + 扫按钮 + 注册热键（依赖 app）。"""
    import sys as _sys
    _gp = _sys.modules.get("gold_panel")
    if _gp is None or not hasattr(_gp, "RecvPanel"):
        return False
    st = _mh_hk_state(_gp)
    _RP = getattr(_gp, "RecvPanel", None)
    if _RP is not None and not getattr(_RP, "_mh_hk_cls", False):
        _o_init = _RP.__init__

        def _init2(self, *a, **k):
            _o_init(self, *a, **k)
            try:
                _mh_hk_inject(_gp, self)
            except Exception:
                pass

        _RP.__init__ = _init2
        _RP._mh_hk_cls = True
        _log("hk class wrapped RecvPanel")
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
    except Exception as _e:
        _log("hk import err %r" % (_e,))
        return False
    if QApplication.instance() is None:
        return False
    if st.get("timer") is None:
        tm = QTimer()
        tm.timeout.connect(lambda: _mh_hk_tick_hook())
        tm.start(4000)
        st["timer"] = tm
        _log("hk timer started")
    try:
        _mh_hk_scan(_gp)
    except Exception:
        pass
    if not st.get("bound"):
        try:
            _mh_hk_apply(_gp)
        except Exception as _e2:
            _log("hk apply err %r" % (_e2,))
    return bool(st.get("bound"))

def _mh_hk_tick_hook():
    """4 秒一次：没装就装，装了低频补按钮 / 补热键。"""
    import sys as _s3, time as _t3
    _g3 = _s3.modules.get("gold_panel")
    if _g3 is None or not hasattr(_g3, "RecvPanel"):
        return
    st = _mh_hk_state(_g3)
    try:
        _ui3 = _g3.load_ui() or {}
        _p1 = _mh_hk_spec(str(_ui3.get("recv_hotkey") or ""))
        if not _p1[1]:
            _p1 = _mh_hk_spec("Ctrl+G")
        _p2 = _mh_hk_spec(str(_ui3.get("recv_send_hotkey") or ""))
        if not _p2[1]:
            _p2 = (0, 0)   # 去发送未设置就不占键，别默认抢 Alt+S
        if _p2 == _p1:
            _p2 = (0, 0)
        if ((not st.get("bound")) or st.get("win_v") != 2
                or (st.get("mods") or 0, st.get("vk") or 0) != _p1
                or (st.get("smods") or 0, st.get("svk") or 0) != _p2):
            _mh_hk_apply(_g3)
    except Exception:
        pass
    if (not st.get("bound")) or (getattr(_g3, "_mh_hk_btn_n", 0) or 0) <= 0:
        _mh_hk_install()
    _ts3 = float(getattr(_g3, "_mh_hk_scan_ts", 0) or 0)
    if _t3.time() - _ts3 > 4:
        _g3._mh_hk_scan_ts = _t3.time()
        _mh_hk_scan(_g3)

def _mh_hk_boot(_n=0):
    import sys as _bsys
    ok = False
    try:
        _mh_hk_install()
    except Exception as _be:
        try:
            _log("hk boot err %r" % (_be,))
        except Exception:
            pass
    try:
        _bgp = _bsys.modules.get("gold_panel")
        st = getattr(_bgp, "_mh_hk_state", None) if _bgp is not None else None
        ok = bool(st and st.get("bound") and (getattr(_bgp, "_mh_hk_btn_n", 0) or 0) > 0)
    except Exception:
        ok = False
    if _n in (0, 1, 3, 10, 30, 60) or (not ok and _n % 20 == 0):
        try:
            _log("hk boot n=%d ok=%s" % (_n, "y" if ok else "n"))
        except Exception:
            pass
    if ok or _n >= 300:
        return
    try:
        from PySide6.QtCore import QTimer as _BQT
        _BQT.singleShot(2000, lambda: _mh_hk_boot(_n + 1))
    except Exception:
        pass

try:
    _mh_hk_boot()
except Exception as _e_hk:
    try:
        _log("hk boot0 err %r" % (_e_hk,))
    except Exception:
        pass



try:
    _mh_bindup_install()
except Exception as _e_bu:
    _log("bindup install err %r" % (_e_bu,))


# ==================== 数据总量框右移（N1:S2） ====================

_MH_BOXMV = {"ok": False}


def _wps_total_js(idxs, prefixes, max_row=400):
    """同 _wps_total_js，但总量框写 N1:S2；顺手清掉 K1:O2 的旧框（否则挡住 K 列数据）。"""
    import json as _json
    return ("""(async()=>{const PS=%s;const MAXR=%d;const IDXS=%s;"""
            """const wb=await WPSOpenApi.Application.ActiveWorkbook;const sh=await wb.Worksheets;"""
            """let cnt=-1;const out=[];"""
            """for(let pi=0;pi<PS.length;pi++){const P=PS[pi];let idx=IDXS[pi]||0;let nm='';"""
            """if(idx>0){try{nm=String(await (await sh.Item(idx)).Name)}catch(e){idx=0}}"""
            """if(!idx||nm.indexOf(P)<0){if(cnt<0)cnt=await sh.Count;idx=0;"""
            """for(let i=1;i<=cnt;i++){try{const t=String(await (await sh.Item(i)).Name);"""
            """if(t.indexOf(P)>=0){idx=i;nm=t;break}}catch(e){}}}"""
            """if(!idx){out.push({p:P,idx:0,err:'nosheet'});continue}"""
            """const s=await sh.Item(idx);"""
            """const v=[];{let stop=false;for(let st=1;st<=8000&&!stop;st+=800){"""
            """const part=await (await s.Range('A'+st+':I'+(st+799))).Value;"""
            """if(!part||!part.length)break;for(let k=0;k<part.length;k++){v.push(part[k]);}"""
            """const lr=part[part.length-1]||[];let la=false;for(let c=0;c<9;c++){if(String(lr[c]==null?'':lr[c]).trim()!==''){la=true;break}}"""
            """if(!la)stop=true;}}let n=0;"""
            """for(const r of (v||[])){let any=false;for(let j=0;j<9;j++){const c=(r||[])[j];"""
            """if(String(c==null?'':c).trim()!==''){any=true;break}}if(any)n++}"""
            """try{const ov=String((await (await s.Range('K1')).Value)||'');"""
            """if(ov.indexOf('数据总量')>=0){try{await (await s.Range('K1')).ClearContents()}catch(e){}}}catch(e){}"""
            """const k=await s.Range('N1');const cur=String((await k.Value)||'');"""
            """const want='数据总量：'+n+'条';let wrote=false,setup=false;"""
            """if(cur.trim()!==want){try{k.Formula=want;wrote=true}catch(e){}}"""
            """out.push({p:P,idx:idx,name:nm,n:n,cur:cur,want:want,wrote:wrote,setup:setup})}"""
            """return JSON.stringify(out)})()""") % (
        _json.dumps(list(prefixes)), int(max_row), _json.dumps(list(idxs)))


def _mh_boxmv_install():
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    if ut is None:
        return
    try:
        ut._wps_total_js = _wps_total_js
        _MH_BOXMV["ok"] = True
        _log("total box -> N1:S2 armed ver=%s" % FLOW_VER)
    except Exception as e:
        _log("total box move err %r" % (e,))


try:
    _mh_boxmv_install()
except Exception as _e_bm:
    _log("boxmv install err %r" % (_e_bm,))


# ===== MH_INVBTN ===== 盒子无效表内的两个按钮格（N1 复制 / N3 清理）
_MH_INV_ST = {}
_MH_INV_CFG = {"hit": "", "last": "", "watch": False, "cdp": None}


def _mh_inv_log(s):
    try:
        _log(s)
    except Exception:
        pass


def _mh_inv_sheet_js(action):
    head = ("(async()=>{try{const wb=await WPSOpenApi.Application.ActiveWorkbook;"
            "const sh=await wb.Worksheets;const cnt=await sh.Count;let s=null;"
            "for(let i=1;i<=cnt;i++){const it=await sh.Item(i);const nm=String(await it.Name);"
            "if(nm.indexOf('盒子无效')>=0){s=it;break;}}"
            "if(!s)return 'nosheet';")
    if action == "read":
        return (head +
                "const v=await (await s.Range('A1:L500')).Value;const out=[];"
                "for(let r=0;r<(v||[]).length;r++){const row=v[r]||[];const cells=[];let any=false;"
                "for(let c=0;c<12;c++){const t=String(row[c]==null?'':row[c]);cells.push(t);"
                "if(t.trim()!=='')any=true;}"
                "if(any)out.push(cells);}"
                "return JSON.stringify(out);}catch(e){return 'err '+String(e&&e.message||e)}})()")
    return (head +
            "const v=await (await s.Range('A1:L500')).Value;const rs=[];"
            "for(let r=0;r<(v||[]).length;r++){const row=v[r]||[];let any=false;"
            "for(let c=0;c<12;c++){if(String(row[c]==null?'':row[c]).trim()!==''){any=true;break}}"
            "if(any)rs.push(r+1);}"
            "let del=0;"
            "for(let k=rs.length-1;k>=0;k--){const r=rs[k];"
            "try{const rg=await s.Range('A'+r+':L'+r);await rg.Delete(-4162);del++;}catch(e){}}"
            "return 'del '+del;}}catch(e){return 'err '+String(e&&e.message||e)})()")


def _mh_inv_watch_js():
    return ("(async()=>{try{const app=WPSOpenApi.Application;"
            "const sh=await app.ActiveSheet;const nm=String(await sh.Name);"
            "if(nm.indexOf('盒子无效')<0)return 'x';"
            "const sel=await app.Selection;let a='';"
            "try{a=String(await sel.Address())}catch(e){try{a=String(await sel.Address)}catch(e2){a=''}}"
            "return 'H|'+a}catch(e){return 'x'}})()")


def _mh_inv_paint_js():
    """把 N1 / N3 画成两个按钮格（蓝/红底白字、居中、边框）。不合并任何单元格。"""
    return ("(async()=>{try{const wb=await WPSOpenApi.Application.ActiveWorkbook;"
            "const sh=await wb.Worksheets;const cnt=await sh.Count;let s=null;"
            "for(let i=1;i<=cnt;i++){const t=await sh.Item(i);const nm=String(await t.Name);"
            "if(nm.indexOf('盒子无效')>=0){s=t;break}}"
            "if(!s)return 'nosheet';const r=[];"
            "async function paint(addr,txt,bg){try{const c=await s.Range(addr);c.Formula=txt;"
            "const it=await c.Interior;it.Color=bg;"
            "const f=await c.Font;f.Color=16777215;f.Bold=true;f.Size=12;"
            "try{c.HorizontalAlignment=-4108;c.VerticalAlignment=-4108;}catch(e){}"
            "try{const bd=await c.Borders;bd.LineStyle=1;bd.Color=4011311;bd.Weight=1;}catch(e){}"
            "r.push(addr+':ok');}catch(e){r.push(addr+':err '+String(e&&e.message||e).slice(0,50))}}"
            "await paint('N1','一键复制全部',15233818);"
            "await paint('N3','一键清理全部',15026253);"
            "try{const col=await s.Columns.Item(14);col.ColumnWidth=17;}catch(e){}"
            "try{const r1=await s.Rows.Item(1);r1.RowHeight=30;}catch(e){}"
            "try{const r2=await s.Rows.Item(2);r2.RowHeight=8;}catch(e){}"
            "try{const r3=await s.Rows.Item(3);r3.RowHeight=30;}catch(e){}"
            "return r.join(' | ')}catch(e){return 'err '+String(e&&e.message||e)}})()")


def _mh_inv_worker(job, action):
    import sys as _s
    res = {"ok": False, "msg": "", "rows": 0, "text": ""}
    try:
        ut = _s.modules.get("ui_tweak")
        if ut is None:
            res["msg"] = "内部模块未就绪"
            return
        cdp, err = ut._wps_connect()
        if cdp is None:
            res["msg"] = "WPS 未连接：%s" % (err or "")
            return
        try:
            raw = str(cdp.ev(_mh_inv_sheet_js(action)) or "")
            if raw == "nosheet":
                res["msg"] = "WPS 里没找到「盒子无效」表"
                return
            if raw.startswith("err"):
                res["msg"] = "读取失败：" + raw[:60]
                return
            if action == "read":
                import json as _json
                rows = _json.loads(raw or "[]")
                if not rows:
                    res["msg"] = "「盒子无效」表里没有数据"
                    return
                lines = []
                for r in rows:
                    cells = [str(c) for c in r]
                    while cells and cells[-1].strip() == "":
                        cells.pop()
                    lines.append("\t".join(cells))
                txt = "\n".join(lines)
                try:
                    ut._win_clip_set(txt)
                except Exception as e:
                    res["msg"] = "写剪贴板失败：%s" % (str(e)[:40],)
                    return
                res.update(ok=True, rows=len(rows), text=txt,
                           msg="已复制 %d 行到剪贴板" % len(rows))
            else:
                if raw.startswith("del"):
                    n = int((raw.split() + ["0"])[1] or 0)
                    res.update(ok=True, rows=n, msg="已清理 %d 行" % n)
                else:
                    res["msg"] = "清理失败：" + raw[:60]
        finally:
            try:
                cdp.close()
            except Exception:
                pass
    except Exception as e:
        res["msg"] = "出错：%s" % (str(e)[:60],)
    finally:
        _MH_INV_ST[job] = res
        _mh_inv_log("invalid %s -> %s" % (action, res.get("msg")))


def _mh_inv_status(w, txt):
    for name in ("set_status", "status_msg", "show_status"):
        f = getattr(w, name, None)
        if callable(f):
            try:
                f(txt)
                return
            except Exception:
                continue
    try:
        from PySide6.QtWidgets import QToolTip
        from PySide6.QtGui import QCursor
        QToolTip.showText(QCursor.pos(), txt)
    except Exception:
        pass


def _mh_inv_run(w, action, btn=None):
    try:
        import time as _tm2
        from PySide6.QtCore import QTimer
        job = "%s-%d" % (action, int(_tm2.time() * 1000))
        _MH_INV_ST[job] = None
        _mh_inv_status(w, "正在读取「盒子无效」…" if action == "read" else "正在清理「盒子无效」…")
        _th.Thread(target=_mh_inv_worker, args=(job, action), daemon=True).start()
        holder = {"n": 0}

        def _poll():
            r = _MH_INV_ST.get(job)
            if r is None:
                holder["n"] += 1
                if holder["n"] < 120:
                    QTimer.singleShot(200, _poll)
                return
            _MH_INV_ST.pop(job, None)
            _mh_inv_status(w, r.get("msg") or "")
            try:
                if w is not None:
                    w.render()
            except Exception:
                pass
        QTimer.singleShot(200, _poll)
    except Exception as e:
        _mh_inv_log("invalid run err %r" % (e,))


def _mh_inv_ask(w, action, btn=None):
    if action == "clear":
        try:
            from PySide6.QtWidgets import QMessageBox
            r = QMessageBox.question(
                w, "清理「盒子无效」",
                "把「盒子无效」表里所有有数据的行整行删掉，删了没法撤回。\n确定清理？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                _mh_inv_log("invalid clear 取消")
                return
        except Exception:
            pass
    _mh_inv_run(w, action, btn)


def _mh_fore_wps():
    """前台窗口是不是 WPS：不是就完全不去碰它，免得大屏跟着卡"""
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        hw = u32.GetForegroundWindow()
        if not hw:
            return False
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(hw, ctypes.byref(pid))
        h = k32.OpenProcess(0x1000, False, pid.value)
        if not h:
            return False
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return False
            n = buf.value.lower()
            if ("wps" in n) or ("\\et.exe" in n) or ("\\wpp.exe" in n):
                return True
            # WPS 网页版跑在浏览器里（CDP 端口宿主是 chrome/edge），浏览器在前台时也能执行 JS
            for _k in ("\\chrome.exe", "\\msedge.exe", "\\360se", "\\qqbrowser", "\\sogouexplorer"):
                if _k in n:
                    return True
            return False
        finally:
            k32.CloseHandle(h)
    except Exception:
        return True


def _mh_inv_watch_loop():
    import sys as _s
    import time as _tm3
    ut = _s.modules.get("ui_tweak")
    while _MH_INV_CFG.get("watch"):
        if not _mh_fore_wps():
            try:
                cdp0 = _MH_INV_CFG.get("cdp")
                if cdp0 is not None:
                    _MH_INV_CFG["cdp"] = None
                    cdp0.close()
            except Exception:
                _MH_INV_CFG["cdp"] = None
            _tm3.sleep(5.0)
            continue
        cdp = _MH_INV_CFG.get("cdp")
        try:
            if cdp is None:
                cdp, _e0 = ut._wps_connect()
                _MH_INV_CFG["cdp"] = cdp
                if cdp is None:
                    _tm3.sleep(2.5)
                    continue
            raw = str(cdp.ev(_mh_inv_watch_js()) or "")
            addr = ""
            if raw.startswith("H|"):
                a = raw[2:].upper().replace("$", "")
                addr = a.split(":")[0]
            if addr in ("N1", "N3"):
                if _MH_INV_CFG.get("last") != addr:
                    _MH_INV_CFG["last"] = addr
                    _MH_INV_CFG["hit"] = "read" if addr == "N1" else "clear"
                    try:
                        cdp.ev("(async()=>{try{const s=await WPSOpenApi.Application.ActiveSheet;"
                               "const c=await s.Range('N8');try{await c.Select()}catch(e){}"
                               "}catch(e){}return 'ok'})()")
                    except Exception:
                        pass
            else:
                _MH_INV_CFG["last"] = ""
        except Exception:
            try:
                if cdp is not None:
                    cdp.close()
            except Exception:
                pass
            _MH_INV_CFG["cdp"] = None
        _tm3.sleep(5.0)


def _mh_inv_pump():
    hit = _MH_INV_CFG.get("hit") or ""
    if not hit:
        return
    _MH_INV_CFG["hit"] = ""
    w = None
    try:
        from PySide6.QtWidgets import QApplication
        for x in QApplication.instance().allWidgets():
            if hasattr(x, "tool_data"):
                w = x
                break
    except Exception:
        pass
    _mh_inv_ask(w, hit, None)


def _mh_inv_paint():
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    try:
        cdp, _e = ut._wps_connect()
        if cdp is None:
            return
        try:
            r = str(cdp.ev(_mh_inv_paint_js()) or "")
            _MH_INV_CFG.pop("last", None)
            _MH_INV_CFG["last"] = ""
            _mh_inv_log("invalid cells paint %s" % r)
        finally:
            try:
                cdp.close()
            except Exception:
                pass
    except Exception as e:
        _mh_inv_log("invalid paint err %r" % (e,))


def _mh_inv_install():
    # 已按用户要求回退：表内按钮 + 选区轮询整套停用（投屏优先，不做任何周期性读写 WPS）
    return
    import sys as _s
    if not _MH_INV_CFG.get("watch"):
        _MH_INV_CFG["watch"] = True
        try:
            _th.Thread(target=_mh_inv_watch_loop, daemon=True).start()
        except Exception as e:
            _mh_inv_log("invalid watch start err %r" % (e,))
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        # QTimer 必须挂在面板实例上：挂 ui_tweak 模块属性会被热载回写冲掉，timer 被回收就不干活了
        holder = None
        for _w0 in QApplication.instance().allWidgets():
            if hasattr(_w0, "tool_data"):
                holder = _w0
                break
        if holder is None:
            holder = _s.modules.get("ui_tweak")
        t = getattr(holder, "_MH_INV_PUMP", None)
        if t is None or not t.isActive():
            t = QTimer()
            t.setInterval(400)
            t.timeout.connect(_mh_inv_pump)
            t.start()
            holder._MH_INV_PUMP = t
            _mh_inv_log("invalid pump timer on %r" % (type(holder).__name__,))
    except Exception as e:
        _mh_inv_log("invalid pump err %r" % (e,))
    _mh_inv_log("invalid cells armed ver=%s (N1 复制 / N3 清理)" % FLOW_VER)


def _mh_total_fore_gate():
    """投屏优先：「数据总量」守护只在 WPS 是前台窗口时才真去读写表，其余时候空转返回。
    否则每 2.5 秒一次 CDP 读写会让投屏固定每两三秒卡一下。"""
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    if ut is None:
        return
    if getattr(ut, "_mh_total_gated", False):
        return
    orig = getattr(ut, "_wps_total_sync_once", None)
    if orig is None:
        return

    def _g(*a, **kw):
        try:
            if not _mh_fore_wps():
                return False
        except Exception:
            return False
        try:
            return orig(*a, **kw)
        except Exception:
            return False

    ut._wps_total_sync_once = _g
    ut._mh_total_gated = True
    try:
        _log("wps total gated: only when WPS in front")
    except Exception:
        pass


def _mh_total_js_patch():
    """「数据总量」写回更稳：先清内容再写，写完回读校验。
    K1 曾残留按钮文字（如「一键复制全部」「、」），直接 Formula 赋值会被吞掉，总量永远写不进去。"""
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    if ut is None:
        return
    if getattr(ut, "_mh_total_js_patched", False):
        return
    orig = getattr(ut, "_wps_total_js", None)
    if orig is None:
        return
    _old = "if(cur.trim()!==want){try{k.Formula=want;wrote=true}catch(e){}}"
    _new = ("if(cur.trim()!==want){try{await k.ClearContents()}catch(e){};"
            "try{k.Value2=want;wrote=true}catch(e){};"
            "try{var bk=String((await k.Value)||'');if(bk.trim()!==want)wrote=false}catch(e){}}")
    _old2 = "const k=await s.Range('K1');"
    # 盒子无效：顺手把 J 列缺失的「异常原因」补上（新搬进来的行常是空/错列放时间）
    _heal = ("if(P.indexOf('\u76d2\u5b50\u65e0\u6548')>=0){try{"
             "var _iv=await (await s.Range('A1:J40')).Value;var _fx=0;"
             "for(var _r=0;_r<(_iv||[]).length&&_fx<4;_r++){var _rw=_iv[_r]||[];var _an=false;"
             "for(var _c=0;_c<9;_c++){if(String((_rw||[])[_c]==null?'':_rw[_c]).trim()){_an=true;break}}"
             "if(!_an)continue;"
             "var _jv=String((_rw||[])[9]==null?'':_rw[9]).trim();"
             "if(_jv.indexOf('\u5f02\u5e38\u539f\u56e0')>=0)continue;"
             "if(/\\d{4}-\\d{1,2}-\\d{1,2}/.test(_jv)){try{var _lc=await s.Range('L'+(1+_r));"
             "var _lv=String((await _lc.Value)||'').trim();"
             "if(!_lv){try{await (_lc.NumberFormat='@')}catch(_e6){};await (_lc.Value=[[_jv]]);"
             "try{await (_lc.Font.Color=255)}catch(_e7){}}}catch(_e5){}}"
             "try{var _jc=await s.Range('J'+(1+_r));"
             "await (_jc.Value=[['\u5f02\u5e38\u539f\u56e0\uff1a\u5b89\u5168\u9a8c\u8bc1']]);"
             "try{await (_jc.Font.Color=255)}catch(_e2){}_fx++;}catch(_e3){}}}catch(_e4){}};")
    _new2 = ("if(P.indexOf('\u76d2\u5b50\u65e0\u6548')>=0){try{var _nr=await s.Range('N1:N4');"
             "_nr.Interior.Pattern=-4142;_nr.Borders.LineStyle=0;"
             "await (await s.Range('N3')).ClearContents();"
             "await (await s.Range('N1')).ClearContents();}catch(_e){}};"
             + _heal +
             "const k=await s.Range('K1');")

    def _js(idxs, prefixes, max_row=400):
        s = orig(idxs, prefixes, max_row)
        try:
            if _old in s:
                s = s.replace(_old, _new)
            if _old2 in s:
                s = s.replace(_old2, _new2)
        except Exception:
            pass
        return s

    ut._wps_total_js = _js
    ut._mh_total_js_patched = True
    try:
        _log("wps total js patched: clear-then-write + verify")
    except Exception:
        pass


try:
    _mh_total_js_patch()
except Exception:
    pass


# ==================== 验证码自动发送：卡住自愈 + 失败重发一次 ====================
def _mh_verify_retry_patch():
    """1) _mh_fama_sending 卡住超过 20 秒自动复位，避免后面所有发送被静默吞掉；
    2) 识别到码但发送超时/失败时，复位标志后重新投递同一验证码再发一次。"""
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    if ut is None or getattr(ut, "_mh_verify_retry_patched", False):
        return
    orig_v = getattr(ut, "_verify_auto_worker", None)
    orig_s = getattr(ut, "_fama_on_send", None)
    if orig_v is None or orig_s is None:
        return
    _RT = getattr(ut, "_REAL_TIME", None)
    if _RT is None:
        return

    def _on_send(w, btn, auto=False):
        try:
            if getattr(w, "_mh_fama_sending", False):
                ts = float(getattr(w, "_mh_fama_send_ts", 0) or 0)
                if ts <= 0 or (_RT.monotonic() - ts) > 20.0:
                    _log("fama sending stuck -> force reset")
                    w._mh_fama_sending = False
                    try:
                        w._mh_fama_status = ""
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            if not getattr(w, "_mh_fama_sending", False):
                w._mh_fama_send_ts = _RT.monotonic()
        except Exception:
            pass
        return orig_s(w, btn, auto)

    def _vw(w, stop_fn=None, status_fn=None, tap_after=True):
        ok = orig_v(w, stop_fn, status_fn, tap_after)
        if ok:
            return ok
        st = str(getattr(w, "_mh_verify_status", "") or "")
        if ("超时" not in st) and ("发送失败" not in st):
            return ok
        code = ""
        try:
            info = ut._ocr_verify_screen(w)
            if info and info.get("code"):
                code = str(info["code"])
        except Exception:
            code = ""
        if not code:
            return ok
        try:
            ut._log("verify retry send code=%s" % code)
            w._mh_fama_sending = False
            w._mh_fama_status = ""
            w._mh_fama_autorec_busy = False
            w._mh_auto_send = code
        except Exception:
            return ok
        dl = _RT.monotonic() + 22.0
        while _RT.monotonic() < dl:
            try:
                if stop_fn is not None and stop_fn():
                    return ok
            except Exception:
                pass
            s = str(getattr(w, "_mh_fama_status", "") or "")
            if s == "发送成功":
                try:
                    ut._log("verify retry send ok code=%s" % code)
                except Exception:
                    pass
                if tap_after:
                    try:
                        ut._verify_tap_sent_retry(w, status_fn, 4)
                    except Exception:
                        pass
                return True
            if s in ("发送失败", "未填卡密", "未设网址"):
                return ok
            _RT.sleep(0.3)
        try:
            ut._log("verify retry send timeout code=%s" % code)
        except Exception:
            pass
        return ok

    ut._fama_on_send = _on_send
    ut._verify_auto_worker = _vw
    ut._mh_verify_retry_patched = True
    try:
        _log("verify retry patch: stuck reset + one retry")
    except Exception:
        pass


try:
    _mh_verify_retry_patch()
except Exception:
    pass


# ==================== 侧栏「无效」：只认屏幕上的这个账号，不认识就不动表 ====================
def _wps_read_all_rows_dyn(cdp, chunk=800, cap=8000):
    """从第 1 行读到最后一行非空（分块动态扩展，不写死行号上限，表变长也不会找不到账号）。
    返回与 _wps_read_region_rows 相同的物理行列表。"""
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    rr = getattr(ut, "_wps_read_region_rows", None) if ut is not None else None
    if rr is None:
        try:
            rr = _wps_read_region_rows
        except Exception:
            rr = None
    if rr is None:
        return []
    out = []
    st = 1
    while st <= cap:
        try:
            part = list(rr(cdp, st + chunk - 1, st) or [])
        except Exception:
            part = []
        out.extend(part)
        if len(part) < chunk:
            break
        st += chunk
    return out


def _mh_move_used_to_invalid(cdp, el, reason=""):
    """账号已经被搬到「盒子库存（已用）」后再点无效：从已用搬到无效，再删已用那一行。"""
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    el = str(el or "").strip().lower()
    if ut is None or not el:
        return False, "无账号"
    try:
        if not ut._wps_open_sheet(cdp, "盒子库存"):
            return False, "未找到「盒子库存（已用）」"
        phys = list(_wps_read_all_rows_dyn(cdp) or [])
        hit = 0
        for i, line in enumerate(phys):
            for c in str(line).split("\t"):
                if c.strip().lower() == el:
                    hit = i + 1
                    break
            if hit:
                break
        if not hit:
            return False, "全新、已用里都没有这个账号"
        target = ut._wps_row_to_nine(phys[hit - 1])
        _nr_js = 0
        try:
            _nr_js = int(ut._wps_append_row_js(cdp, target, "盒子无效") or 0)
        except Exception:
            _nr_js = 0
        if _nr_js <= 0:
            return False, "写入「盒子无效」失败"
        try:
            ut._wps_note_invalid_reason(cdp, el, reason or "安全验证")
        except Exception as _e_n:
            _log("wps used->invalid note err %r" % (_e_n,))
        _deleted = False
        try:
            phys2 = list(_wps_read_all_rows_dyn(cdp) or [])
            ip = -1
            for i2, r2 in enumerate(phys2):
                if el in [c.strip().lower() for c in str(r2).split("\t")]:
                    ip = i2
                    break
            if ip < 0:
                for i2, r2 in enumerate(phys2):
                    if ut._wps_norm_row(r2) == ut._wps_norm_row(target):
                        ip = i2
                        break
            if ip >= 0:
                nxt = ""
                for r3 in (phys2 or [])[ip + 1:]:
                    if ut._wps_norm_row(r3):
                        nxt = r3
                        break
                _deleted = bool(ut._wps_delete_row_at(cdp, ip + 1, expect_next=nxt,
                                                      sheet_prefix="盒子库存"))
        except Exception as _e_dr:
            _log("wps used->invalid del err %r" % (_e_dr,))
        try:
            ut._wps_purge_blank(cdp, "盒子无效")
        except Exception:
            pass
        _log("wps move used->invalid ok acct=%s row=%d dest_row=%s deleted=%s" % (el, hit, _nr_js, _deleted))
        if not _deleted:
            return True, "已移入「盒子无效」（已用表那行没删掉，需要手动核对）"
        return True, ""
    except Exception as e:
        _log("wps move used->invalid err %r" % (e,))
        return False, str(e)[:50]


def _mh_move_sync_ex(acct, raw, dst, reason=None, src_prefix=None):
    """移动一条：源表找不到时，invalid 再从「盒子库存（已用）」搬；绝不拿别的行顶替。"""
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    if ut is None:
        return False, "WPS 模块未加载"
    _src = str(src_prefix or "盒子（全新")
    _src_is_start = "起号" in _src
    lk = None
    cdp = None
    try:
        try:
            lk = ut._wps_lock()
        except Exception:
            lk = None
        if lk is not None:
            lk.acquire()
        cdp, err = ut._wps_connect()
        if cdp is None:
            return False, err or "未连接 WPS 表格"
        if dst == "invalid":
            ok, msg = _wps_move_to_sheet(cdp, raw, acct, "盒子无效", "盒子无效",
                                        note=(reason or "安全验证"), src_prefix=_src)
            if ok:
                return True, ""
            if _src_is_start:
                return False, msg
            el = str(acct or "").strip().lower()
            if el:
                ok2, msg2 = _mh_move_used_to_invalid(cdp, el, reason or "安全验证")
                if ok2:
                    return True, ""
                return False, msg2 or msg
            return False, msg
        return _wps_move_to_sheet(cdp, raw, acct, "盒子库存（已用", "盒子库存（已用）",
                                  src_prefix=_src)
    except Exception as e:
        _log("wps move ex err %r" % (e,))
        return False, str(e)[:60]
    finally:
        try:
            if cdp is not None:
                cdp.close()
        except Exception:
            pass
        try:
            if lk is not None:
                lk.release()
        except Exception:
            pass


def _mh_side_invalid_click(w, btn):
    """「无效」：只处理画面上识别到的这个邮箱；识别不到就提示，绝不拿「盒子（全新）」第一条顶替。"""
    import sys as _s
    import threading as _th
    ut = _s.modules.get("ui_tweak")

    def _tip(s):
        try:
            if ut is not None:
                ut._show_btn_tip(btn, s, 6000)
        except Exception:
            pass

    if getattr(w, "_mh_wps_moving", False):
        import time as _tt_
        _st = float(getattr(w, "_mh_wps_moving_t", 0.0) or 0.0)
        if _st and (_tt_.monotonic() - _st) > 40.0:
            # 上一次超过 40 秒没回来＝卡死，复位后继续，别一直卡在「正在处理」
            try:
                w._mh_wps_moving = False
                w._mh_wps_move_result = None
            except Exception:
                pass
        else:
            _tip("正在处理，请稍等…")
            return
    acct = ""
    try:
        acct = str(_ocr_login_box_email(w) or "").strip().lower()
    except Exception as _e1:
        _log("side invalid ocr err %r" % (_e1,))
    if not acct:
        pend = getattr(w, "_mh_wps_pending", None)
        if isinstance(pend, dict):
            acct = str(pend.get("acct") or "").strip().lower()
    if not acct:
        _tip("没识别到邮箱，先把要标无效的账号显示在画面上")
        _log("side invalid: no acct on screen, abort（不动表）")
        return
    try:
        _nb = getattr(w, "_mh_no_bind_accts", None)
        if not isinstance(_nb, set):
            _nb = set()
            w._mh_no_bind_accts = _nb
        _nb.add(acct)
    except Exception:
        pass
    import time as _tt2
    try:
        w._mh_wps_moving = True
        w._mh_wps_moving_t = _tt2.monotonic()
        w._mh_wps_move_result = None
    except Exception:
        pass
    _tip("识别到 %s，移入盒子无效…" % acct)
    _log("side invalid acct=%s" % acct)

    def _worker():
        ok, msg = _mh_move_sync_ex(acct, "", "invalid", reason="安全验证")
        _log("side invalid done acct=%s ok=%s msg=%s" % (acct, ok, msg))
        try:
            w._mh_wps_move_result = {"ok": bool(ok), "msg": str(msg or ""),
                                     "acct": acct, "dst": "invalid", "btn": btn}
        except Exception:
            pass

    try:
        _th.Thread(target=_worker, daemon=True).start()
    except Exception as e:
        _log("side invalid thread err %r" % (e,))
        try:
            w._mh_wps_moving = False
        except Exception:
            pass
        _tip("操作失败")


def _mh_inv_click_patch():
    import sys as _s
    ut = _s.modules.get("ui_tweak")
    if ut is None:
        return
    ut._wps_move_sync = _mh_move_sync_ex
    ut._side_invalid_click = _mh_side_invalid_click
    ut._mh_inv_click_patched = True
    try:
        _log("invalid click patched: screen-acct only + used->invalid")
    except Exception:
        pass


try:
    _mh_inv_click_patch()
except Exception:
    pass

try:
    _mh_total_fore_gate()
except Exception:
    pass

try:
    _mh_inv_install()
except Exception as _e_iv:
    _mh_inv_log("invalid install err %r" % (_e_iv,))


# ==================== 源码内置补丁（主线程触发，不依赖 wxsniff 热载）====================
def _mh_builtin_patches_boot():
    try:
        import sys as _s
        _ut = None
        for _m in list(_s.modules.values()):
            if getattr(_m, "__name__", "") == "ui_tweak" and hasattr(_m, "_mh_apply_builtin_patches"):
                _ut = _m
                break
        if _ut is None:
            _log("builtin patches boot: ui_tweak hook missing")
            return
        _ut._mh_apply_builtin_patches()
    except Exception as _e:
        try:
            _log("builtin patches boot err %r" % (_e,))
        except Exception:
            pass

try:
    from PySide6.QtCore import QTimer as _QTLBP
    _QTLBP.singleShot(9000, _mh_builtin_patches_boot)
except Exception:
    pass


def _wps_append_row_js(cdp, target, sheet_prefix="", sheet_name=""):
    """直接 JS 追加：按表名定位（不依赖 ActiveSheet），在 A:I 最后一个非空行后写值并回读。"""
    import json as _json
    try:
        cells = [c for c in str(target).split("\t")]
        while len(cells) < 9:
            cells.append("")
        cells = cells[:9]
        pref = str(sheet_prefix or sheet_name or "")
        js = ("(async()=>{try{const app=WPSOpenApi.Application;"
              "const n=await app.Sheets.Count;let t=null,tname='';"
              "for(let i=1;i<=n;i++){const sh=await app.Sheets.Item(i);const nm=String(await sh.Name);"
              "if(nm.indexOf(" + _json.dumps(pref) + ")>=0){t=sh;tname=nm;break}}"
              "if(!t)return 'err nosheet';"
              "const v=[];let stop=false;"
              "for(let st=1;st<=8000&&!stop;st+=800){"
              "const part=await (await t.Range('A'+st+':I'+(st+799))).Value;"
              "if(!part||!part.length)break;"
              "for(let k=0;k<part.length;k++){v.push(part[k]);}"
              "const lr=part[part.length-1]||[];let la=false;"
              "for(let c=0;c<9;c++){if(String(lr[c]==null?'':lr[c]).trim()!==''){la=true;break}}"
              "if(!la)stop=true;}"
              "let last=0;"
              "for(let r=0;r<v.length;r++){const row=v[r]||[];let any=false;"
              "for(let c=0;c<9;c++){const x=String(row[c]==null?'':row[c]).trim();if(x!==''){any=true;break}}"
              "if(any)last=r+1;}"
              "const nr=last+1;const cells=" + _json.dumps(cells) + ";"
              "await (t.Range('A'+nr+':I'+nr).Value=[cells]);"
              "const v2=await (await t.Range('A'+nr+':I'+nr)).Value;"
              "const got=String((v2&&v2[0]&&v2[0][0])||'');"
              "return 'ok '+nr+' '+tname+' '+got;"
              "}catch(e){return 'err '+String(e&&e.message||e)}})()")
        r = str(cdp.ev(js) or "")
        _log("wps append js ret=%s" % (r[:70],))
        if r.startswith("ok"):
            try:
                return int(r.split()[1])
            except Exception:
                return 0
        return 0
    except Exception as _e:
        _log("wps append js err %r" % (_e,))
        return 0
