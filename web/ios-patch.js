/* iOS 壳：补充兼容（同步请求已在 ios-prep.js 内实现，这里只做手感与兜底） */
(function () {
  if (!window.__IOS__) return;

  /* 覆盖一次，确保任何后置调用也走 iOS 通道 */
  window.postRaw = function (path, body, ctype) {
    return window.iosPost(path, body, ctype);
  };

  /* 关掉双击放大 / 长按菜单，保持 App 手感 */
  try {
    document.addEventListener('gesturestart', function (e) { e.preventDefault(); });
    document.addEventListener('dblclick', function (e) { e.preventDefault(); }, { passive: false });
  } catch (e) {}
})();

