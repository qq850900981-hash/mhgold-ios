/* iOS 壳：页面加载前注入标记、本机代理地址、同步请求实现 */
(function () {
  window.__IOS__ = true;
  if (!window.__IOS_PROXY) window.__IOS_PROXY = 'http://127.0.0.1:18080';

  /* 安全区顶部交给 CSS env()，不依赖原生 */
  try {
    document.documentElement.style.setProperty('--sat', 'env(safe-area-inset-top, 0px)');
  } catch (e) {}

  /* 同步 POST：打到本机代理，由代理按 X-Target 转发到设置里的后台地址；
     target/token 传了就用传入的（比如豆包接口 + Bearer Key），不传用设置里的后台 */
  window.iosPost = function (path, body, ctype, target, token) {
    var x = null, lastErr = null;
    for (var attempt = 0; attempt < 3; attempt++) {
      x = new XMLHttpRequest();
      try {
        var _base = (window.location && /^https?:$/.test(window.location.protocol)) ? '' : (window.__IOS_PROXY || 'http://127.0.0.1:18080');
        x.open('POST', _base + path, false);
      } catch (e) {
        lastErr = e;
        continue;
      }
      x.setRequestHeader('Content-Type', ctype || 'application/json');
      x.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
      try {
        var tg = target || (window.S && S.host) || '';
        if (tg) x.setRequestHeader('X-Target', tg);
        var tk = token || (window.S && S.token) || '';
        if (tk) x.setRequestHeader('token', tk);
      } catch (e) {}
      try {
        x.send(body == null ? '' : body);
        lastErr = null;
        break;
      } catch (e) {
        lastErr = e;
        /* 本机代理偶发断连，退一点再重试 */
        try { var t0 = Date.now(); while (Date.now() - t0 < 120) {} } catch (e2) {}
      }
    }
    if (lastErr) throw new Error('网络错误');
    var t = x.responseText;
    if (!t) throw new Error('空响应');
    if (t.indexOf('##ERR##') === 0) throw new Error(t.slice(7) || '网络错误');
    return t;
  };
  window.Native = {
    post: function (base, path, body, token, ctype) { return window.iosPost(path, body, ctype, base, token); },
    setLight: function () {},
    copy: function (s) {
      try {
        if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.copyTo) {
          window.webkit.messageHandlers.copyTo.postMessage(String(s == null ? '' : s));
          return true;
        }
      } catch (e) {}
      return false;
    },
    exitApp: function () {},
    ver: function () { return '1.0.87'; },
    statusBarHeight: function () { return 0; }
  };
})();

