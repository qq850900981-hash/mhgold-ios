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
    var x = new XMLHttpRequest();
    try {
      x.open('POST', window.__IOS_PROXY + path, false);
    } catch (e) {
      throw new Error('网络错误');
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
    } catch (e) {
      throw new Error('网络错误');
    }
    var t = x.responseText;
    if (!t) throw new Error('空响应');
    if (t.indexOf('##ERR##') === 0) throw new Error(t.slice(7) || '网络错误');
    return t;
  };

  /* 原生能力占位，避免 nat() 抛错 */
  window.proxyPost = window.iosPost;
  window.Native = {
    post: function (base, path, body, token, ctype) { return window.iosPost(path, body, ctype, base, token); },
    setLight: function () {},
    copy: function () { return false; },
    exitApp: function () {},
    ver: function () { return '1.0.17'; },
    statusBarHeight: function () { return 0; }
  };
})();
