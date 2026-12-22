# -*- coding: utf-8 -*-
"""梦幻投屏金币版 · 一键连流程远程脚本（云端热载入，改完推送 3 秒内生效，不用打包）

机制：本文件在 ui_tweak 模块命名空间里 exec。定义/覆盖同名函数即可接管一键连流程的识别与操作：
  - 识别类：_ocr_is_quick_login_page / _ocr_is_other_login_page / _ocr_login_state_q …
  - 流程类：_prepare_email_password_page / _ensure_login_email_page / _lian_worker …
推送：把本文件更新到 github qq850900981-hash/mhgold-ios main 分支的 pc_flow.py。
必须保留 FLOW_VER；载入只覆盖和上次不同的函数，出错自动保留旧版。
"""
import re as _flow_re

FLOW_VER = "2026-12-23a"

# 原始函数只备份一次（重复载入时不把自己套自己）
if not callable(globals().get("_flow_orig_quick_login_page")):
    _flow_orig_quick_login_page = _ocr_is_quick_login_page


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