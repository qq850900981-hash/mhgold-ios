/* 梦幻金币 · 手机版 */
'use strict';
var WEB_VER = '1.1.56';
/* RAL 提前声明：boot() 早于原定义位置执行，设置在启动页会读 RAL.url，不提前会白屏 */
var RAL = {
  url: localStorage.getItem('mg_ralurl') || 'http://router.hgjc.site:9098',
  on: localStorage.getItem('mg_ralon') !== '0',
  linkNotify: localStorage.getItem('mg_rallink') !== '0',
  seen: {}, items: [], ts: 0, timer: 0, unread: 0, err: '', first: true, lastOk: 0
};

var IS_ANDROID_APP = !!(window.Native && window.Native.ver) && !window.__IOS__;
/* 安卓壳：页面是 file:// 起的，直连 fetch 会被 CORS 挡掉，改走原生 HTTP（iOS 不受影响） */
function netFetch(u) {
  if (IS_ANDROID_APP && window.Native && window.Native.httpGetText) {
    return new Promise(function (res, rej) {
      setTimeout(function () {
        try {
          var t = String(window.Native.httpGetText(u, '') || '');
          if (t.indexOf('##ERR##') === 0) rej(new Error(t.slice(7) || '网络错误'));
          else res({ ok: true, status: 200, json: function () { return JSON.parse(t); } });
        } catch (e) { rej(e); }
      }, 0);
    });
  }
  return fetch(u, { cache: 'no-store' });
}

var LS = {
  host: 'mg_host', user: 'mg_user', pass: 'mg_pass', safe: 'mg_safe',
  theme: 'mg_theme', cache: 'mg_cache', adh: 'mg_adh', adt: 'mg_adt',
  filter: 'mg_filter', cols: 'mg_cols', eyes: 'mg_eyes', pick: 'mg_pick',
  rcvT: 'mg_rcvt', rcvW: 'mg_rcvw', rcvR: 'mg_rcvr', token: 'mg_token'
};

var S = {
  host: localStorage.getItem(LS.host) || 'http://192.25.102.45:9090',
  user: localStorage.getItem(LS.user) || '850900981',
  pass: localStorage.getItem(LS.pass) || '',
  safe: localStorage.getItem(LS.safe) || '850900981',
  theme: localStorage.getItem(LS.theme) || 'auto',
  token: localStorage.getItem(LS.token) || '',
  rows: [],
  zoneMap: {},
  stamp: 0,
  tab: 'gold',
  q: '',
  devQ: '',
  statQ: '',
  filter: localStorage.getItem(LS.filter) || '全部',
  limit: 120,
  statSort: 'gold',
  statDesc: 1,
  pickSort: localStorage.getItem('mg_picksort') || 'name',
  adHead: localStorage.getItem(LS.adh) || '',
  adTail: localStorage.getItem(LS.adt) || '',
  eyes: (function () {
    var d = { cfgHost: 1, cfgUser: 1, cfgPass: 1, cfgSafe: 1 };
    try {
      var o = JSON.parse(localStorage.getItem('mg_eyes') || 'null');
      if (o && typeof o === 'object') { for (var k in o) d[k] = o[k] ? 1 : 0; }
      if (!localStorage.getItem('mg_eyes_v2')) {
        d.cfgHost = 1; d.cfgUser = 1; d.cfgPass = 1; d.cfgSafe = 1;
        localStorage.setItem('mg_eyes_v2', '1');
        localStorage.setItem('mg_eyes', JSON.stringify(d));
      }
    } catch (e) {}
    return d;
  })(),
  /* 分区统计：null = 全部区；数组 = 只统计这些区 */
  pickSrv: (function () {
    try {
      var o = JSON.parse(localStorage.getItem('mg_pick') || 'null');
      if (o && o.length) return o;
    } catch (e) {}
    return null;
  })(),
  /* 设备台账（群控 WS 推 DeviceLists） */
  devs: null,
  devSel: {},
  devGrp: '全部',
  devOn: 'all',
  goldSort: localStorage.getItem('mg_gsort') || 'dev',
  goldDesc: localStorage.getItem('mg_gdesc') === '1',
  snap: null,
  devLogs: {},
  recvText: localStorage.getItem(LS.rcvT) || '',
  recvWho: localStorage.getItem(LS.rcvW) || '',
  recvRatio: localStorage.getItem(LS.rcvR) || '',
  ralRatio: localStorage.getItem('ms_ral_ratio') || '11000',
  ralSold: (function () { try { return JSON.parse(localStorage.getItem('mg_ral_sold') || '{}') || {}; } catch (e) { return {}; } })(),
  ralSent: (function () { try { return JSON.parse(localStorage.getItem('mg_ral_sent') || '{}') || {}; } catch (e) { return {}; } })(),
  ralDesc: (function () { return localStorage.getItem('mg_raldesc') === '0' ? 0 : 1; })(),
  recvWin: parseFloat(localStorage.getItem('mg_recvwin')) || 3,
  asstQ: '', asstText: '', asstActs: [],
  _recv: null
};

var FILTERS = ['全部', '运行中', '已完成', '异常'];
var TAB_META = {
  gold: ['金币', ''], stat: ['统计', ''], dev: ['设备', ''], recv: ['收货', ''], me: ['设置', '']
};

/* 详情字段（顺序即显示顺序，与后台表头一致） */
var FIELD_LIST = [
  { k: '设备', g: 'dev' }, { k: '账号', g: 'acct' }, { k: '跨服', g: 'cross' },
  { k: '服务器', g: 'srv' }, { k: 'id', g: 'id' }, { k: '昵称', g: 'nick' },
  { k: '形象', g: 'look' }, { k: '性别', g: 'gender' }, { k: '门派', g: 'school' }, { k: '等级', g: 'lv' },
  { k: '评分', g: 'score' }, { k: '金币', g: 'gold', kind: 'w' },
  { k: '被锁金币', g: 'locked', kind: 'w' }, { k: '银币', g: 'silver', kind: 'w' },
  { k: '活跃', g: 'active' }, { k: '收益', g: 'profit', kind: 'w' },
  { k: '仓库', g: 'bag', kind: 'bag' }, { k: '宠物', g: 'pet' },
  { k: '备注', g: 'note' }, { k: '状态', g: 'status' },
  { k: '隔离时间', g: 'iso' },
  { k: '配置', g: 'cfg' }, { k: 'ip', g: 'ip' }, { k: '更新时间', g: 'upd' }
];
var DEFAULT_OFF = ['id', '银币'];

/* 明暗码眼睛图标 */
var EYE_OPEN_SVG = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M2.6 12S6.4 5.8 12 5.8 21.4 12 21.4 12 17.6 18.2 12 18.2 2.6 12 2.6 12Z"/><circle cx="12" cy="12" r="2.9"/></svg>';
var EYE_OFF_SVG = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M2.6 12S6.4 5.8 12 5.8c1.4 0 2.6.4 3.7 1"/><path d="M20.1 9.4c.9 1.2 1.3 2.6 1.3 2.6s-3.8 6.2-9.4 6.2c-1.3 0-2.5-.4-3.6-.9"/><path d="M9.9 9.9a2.9 2.9 0 0 0 4.1 4.1"/><path d="M3.5 3.5l17 17"/></svg>';

/* ---------------- 预览用 mock（APK 内不会触发） ---------------- */
if (!window.Native && location.search.indexOf('mock') >= 0) {
  window.Native = {
    post: function (base, path, body, token, ctype) {
      if (path.indexOf('/login') >= 0) return '{"code":200,"token":"mock","msg":"ok"}';
      if (path.indexOf('/getProjectData') >= 0) return JSON.stringify(window.MOCK || { code: 200, count: 0, list: [] });
      return '{"code":200}';
    },
    setLight: function () { },
    copy: function () { return true; },
    exitApp: function () { },
    ver: function () { return '1.0.0-mock'; },
    statusBarHeight: function () { return 84; }
  };
  if (!localStorage.getItem('mg_pass')) localStorage.setItem('mg_pass', 'mock');
  if (!S.pass) S.pass = 'mock';
  var dm = location.search.match(/th=(light|dark)/);
  if (dm) S.theme = dm[1];
}

/* ---------------- 基础工具 ---------------- */
function $(id) { return document.getElementById(id); }
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
  });
}
function w(v) {
  var n = Number(v);
  if (!isFinite(n)) return '—';
  return (n / 10000).toFixed(2);
}
function toast(msg) {
  var t = $('toast');
  t.textContent = msg;
  t.classList.add('on');
  clearTimeout(t._t);
  t._t = setTimeout(function () { t.classList.remove('on'); }, 1900);
}
function loading(on, txt) {
  $('loadingText').textContent = txt || '加载中';
  $('loading').classList.toggle('on', !!on);
}
function nat(method, a, b, c, d, e) {
  /* 网络一律走原生或 iOS 代理，别让 WebView 的 CORS 拦住 */
  if (method === 'post') {
    if (window.iosPost) return window.iosPost(b, c, e, a, d);
    if (window.proxyPost) return window.proxyPost(a, b, c);
  }
  try {
    if (typeof Native !== 'undefined' && Native && Native[method]) return Native[method](a, b, c, d, e);
  } catch (err) {
    throw new Error('原生接口不可用(' + method + ')：' + (err && err.message ? err.message : err));
  }
  if (method === 'copy') return fallbackCopy(a);
  throw new Error('原生接口不可用(' + method + ')：这台设备没有该能力');
}
/* 复制：先走原生（主线程），失败再用 WebView 兜底 */
function fallbackCopy(txt) {
  try {
    var ta = document.createElement('textarea');
    ta.value = txt;
    ta.setAttribute('readonly', '');
    /* 放在视口内但不可见，避免 focus 时把页面滚走 */
    ta.style.cssText = 'position:fixed;top:0;left:0;width:2px;height:2px;padding:0;border:0;margin:0;opacity:0;z-index:-1;';
    document.body.appendChild(ta);
    ta.focus({ preventScroll: true });
    ta.select();
    ta.setSelectionRange(0, txt.length);
    var ok = document.execCommand('copy');
    ta.blur();
    document.body.removeChild(ta);
    return !!ok;
  } catch (e) { return false; }
}
function copyText(txt) {
  var s = String(txt == null ? '' : txt);
  if (!s) return false;
  var ok = false;
  try { ok = nat('copy', s) === true; } catch (e) { ok = false; }
  if (!ok) ok = fallbackCopy(s);
  return ok;
}
/* 唤起系统分享面板（iOS 原生 share / 安卓 Intent / 浏览器 navigator.share） */
/* iOS（WKWebView）里系统分享对纯文本会报「无法分享的类型」，所以 iOS 只走复制，不调分享 */
var NO_SHARE = (function () {
  try { if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.share) return true; } catch (e) { }
  return /iPhone|iPad|iPod/i.test(navigator.userAgent || '');
})();
function shareText(txt) {
  if (NO_SHARE) return;
  var s = String(txt == null ? '' : txt);
  if (!s) return;
  try {
    if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.share) {
      window.webkit.messageHandlers.share.postMessage(s);
      return;
    }
  } catch (e) {}
  try {
    if (typeof Native !== 'undefined' && Native && Native.share) { Native.share(s); return; }
  } catch (e) {}
  try { if (navigator.share) { navigator.share({ text: s }).catch(function () {}); } } catch (e) {}
}

/* ---------------- 网络（走原生 HTTP，避开 CORS） ---------------- */
function postRaw(path, body, ctype) {
  var raw = nat('post', S.host, path, body, S.token || '', ctype || 'application/json');
  if (raw == null) throw new Error('空响应');
  if (raw.indexOf('##ERR##') === 0) throw new Error(raw.slice(7) || '网络错误');
  return raw;
}
function postJSON(path, obj) {
  var txt = postRaw(path, JSON.stringify(obj || {}), 'application/json');
  try { return JSON.parse(txt); } catch (e) { throw new Error('返回不是 JSON'); }
}
function login() {
  if (!S.user || !S.pass) throw new Error('请先在设置里填账号密码');
  var body = 'UserName=' + encodeURIComponent(S.user) +
    '&PassWord=' + encodeURIComponent(S.pass) +
    '&Security=' + encodeURIComponent(S.safe || S.user);
  var txt = postRaw('/user/admin/login', body, 'application/x-www-form-urlencoded');
  var r = JSON.parse(txt);
  if (r.code !== 200 || !r.token) throw new Error(r.msg || '登录失败');
  mgToken(r.token);
  return true;
}
/* token 持久化：启动先拿缓存 token 直接拉数据，省掉一次登录往返 */
function mgToken(v) {
  S.token = v || '';
  try { if (v) localStorage.setItem(LS.token, v); else localStorage.removeItem(LS.token); } catch (e) {}
}

function fetchAll() {
  var out = [], page = 1, count = 0;
  while (page <= 20) {
    var r = postJSON('/user/admin/operate/data/v2/getProjectData', {
      ProjectName: '梦幻西游手游', cdkeyIndex: -1, pageNo: page, pageSize: 1000,
      sortType: 1, sortField: 'Data.设备.value', queryOptionList: { '梦幻西游手游': [] },
      queryOptionList2: {}, queryOptions: [], statsList: []
    });
    if (r.code !== 200) throw new Error(r.msg || ('读取失败 code=' + r.code));
    var lst = r.list || [];
    count = r.count || 0;
    out = out.concat(lst.map(norm));
    if (lst.length < 1000 || out.length >= count) break;
    page++;
  }
  out = dedupeRoles(out);
  out = out.filter(function (r) { return !isEmptyShell(r); });
  return { rows: out, total: count || out.length };
}

/* 绑定数据里的「换号数据」历史：历史=账号=1=区名=1，用来给后台服务器字段为空的号补真实区名 */
function fetchZoneMap() {
  var known = {}, i0;
  for (i0 = 0; i0 < S.rows.length; i0++) {
    var s0 = String((S.rows[i0] || {}).srv || '').trim();
    if (s0) known[s0] = 1;
  }
  var map = {}, page = 1;
  while (page <= 10) {
    var r = postJSON('/user/admin/operate/data/v2/getProjectData', {
      ProjectName: '绑定数据', cdkeyIndex: -1, pageNo: page, pageSize: 1000,
      sortType: 1, sortField: 'Data.设备名.value', queryOptionList: { '绑定数据': [] },
      queryOptionList2: {}, queryOptions: [], statsList: []
    });
    if (r.code !== 200) break;
    var lst = r.list || [];
    for (var i = 0; i < lst.length; i++) {
      var txt = String(((lst[i].Data || {})['换号数据'] || {}).value || '');
      var lines = txt.split(/\r?\n/);
      for (var j = 0; j < lines.length; j++) {
        var p = String(lines[j]).trim().split('=');
        if (p[0] !== '历史' || p.length < 4) continue;
        var acct = String(p[1] || '').trim(), srv = String(p[3] || '').trim();
        /* 只认真实区名（必须在已出现的区名里），「已有角色」这类页面文字直接丢弃 */
        if (acct && srv && known[srv]) map[acct] = srv;
      }
    }
    if (lst.length < 1000) break;
    page++;
  }
  return map;
}

/* 同一账号/同一设备在后台常有多行，只有部分行带区名：用同账号（或同设备）已知的区名补齐 */
function zoneIdx() {
  if (_zvIdx && _zvIdx.ref === S.rows && _zvIdx.n === S.rows.length) return _zvIdx;
  var byAcct = {}, byDev = {}, multi = {}, i, r, s, a, d, k;
  for (i = 0; i < S.rows.length; i++) {
    r = S.rows[i];
    s = String((r && r.srv) || '').trim();
    if (!s) continue;
    a = String((r && r.acct) || '').trim();
    if (a && !byAcct[a]) byAcct[a] = s;
    d = String((r && r.dev) || '').trim();
    if (d) {
      if (byDev[d] && byDev[d] !== s) multi[d] = 1; else byDev[d] = s;
    }
  }
  for (k in multi) delete byDev[k];
  _zvIdx = { ref: S.rows, n: S.rows.length, byAcct: byAcct, byDev: byDev };
  return _zvIdx;
}
var _zvIdx = null;

/* 真实区名：服务器字段 → 同账号/同设备已知区名 → 绑定数据换号历史；都没有就返回空，不编造 */
function zoneOf(r) {
  var s = String((r && r.srv) || '').trim();
  if (s) return s;
  var a = String((r && r.acct) || '').trim();
  try {
    var zx = zoneIdx();
    if (a && zx.byAcct[a]) return zx.byAcct[a];
    var dv = String((r && r.dev) || '').trim();
    if (dv && zx.byDev[dv]) return zx.byDev[dv];
  } catch (e) {}
  var m = S.zoneMap || {};
  if (a && m[a]) return m[a];
  return '';
}

function norm(row) {  var d = row.Data || {};
  function v(k) {
    var o = d[k];
    if (!o) return '';
    var x = o.value;
    if (x == null) return '';
    return x;
  }
  var bag = [];
  try {
    var b = d['仓库'] && d['仓库'].value;
    if (b && b.length) {
      for (var i = 0; i < b.length; i++) {
        var it = b[i] || {};
        bag.push({
          n: (it['名称'] || {}).value || '',
          img: (it['图片'] || {}).value || '',
          q: (it['数量'] || {}).value || 0,
          info: (it['详细信息'] || {}).value || ''
        });
      }
    }
  } catch (e) { }
  var dev = v('设备');
  if (dev === '' || dev == null) dev = v('设备名称');
  var upd = v('更新时间') || row['更新时间'] || '';
  return {
    id: v('id') || row._id, _id: row._id,
    dev: dev, acct: v('账号'), srv: v('服务器'), cross: v('跨服'),
    nick: v('昵称'), look: v('形象'), gender: goldGender(v('形象')), school: v('门派'),
    lv: v('等级'), score: v('评分'), gold: num(v('金币')), locked: num(v('被锁金币')),
    silver: num(v('银币')), active: v('活跃'), profit: num(v('收益')),
    status: v('状态'), safe: v('安全锁'), cfg: v('配置'), ip: v('ip'),
    iso: v('隔离时间'), note: v('备注'), pet: v('宠物'), bag: bag, upd: upd
  };
}
function num(x) { var n = Number(x); return isFinite(n) ? n : 0; }
function badDate(r) {
  var d = String((r && r.iso) || (r && r.upd) || '');
  var m = d.match(/(\d{4})\s*[年\-\/.]\s*(\d{1,2})\s*[月\-\/.]\s*(\d{1,2})/);
  if (!m) return '';
  return m[2] + '-' + ('0' + m[3]).slice(-2);
}
function isBad(r) {
  var s = String(r.status || '') + String(r.iso || '');
  return /人脸|隔离|失效|被顶/.test(s);
}

/* 同一角色分组：相同业务 id，或相同(账号+区服+昵称)都算同一角色（并查集合并） */
function roleGroups(rows) {
  var n = rows.length, par = [];
  for (var i = 0; i < n; i++) par.push(i);
  function find(x) { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; }
  function union(a, b) { var ra = find(a), rb = find(b); if (ra !== rb) par[rb] = ra; }
  var byId = {}, byRole = {}, i, r, key;
  for (i = 0; i < n; i++) {
    r = rows[i];
    var rid = String(r.id || '').trim();
    if (rid) { if (byId[rid] != null) union(i, byId[rid]); else byId[rid] = i; }
    var a = String(r.acct || '').trim(), sv = String(r.srv || '').trim(), nk = String(r.nick || '').trim();
    if (a && sv && nk) { key = a + '|' + sv + '|' + nk; if (byRole[key] != null) union(i, byRole[key]); else byRole[key] = i; }
  }
  var groups = {};
  for (i = 0; i < n; i++) { var g = find(i); (groups[g] = groups[g] || []).push(rows[i]); }
  var list = [];
  for (var k in groups) list.push(groups[k]);
  return list;
}

/* 按角色去重：每组只留更新时间最新一条；旧记录缺的字段用历史记录补齐 */
function dedupeRoles(rows) {
  var groups = roleGroups(rows), out = [];
  for (var gi = 0; gi < groups.length; gi++) {
    var arr = groups[gi].slice();
    arr.sort(function (a, b) { return String(a.upd || '') < String(b.upd || '') ? -1 : (String(a.upd || '') > String(b.upd || '') ? 1 : 0); });
    var src = arr[arr.length - 1], cur = {};
    for (var f in src) cur[f] = src[f];
    for (var oi = arr.length - 2; oi >= 0; oi--) {
      var old = arr[oi];
      for (var f2 in old) {
        if (cur[f2] == null || cur[f2] === '') { if (old[f2] != null && old[f2] !== '') cur[f2] = old[f2]; }
      }
    }
    out.push(cur);
  }
  return out;
}

/* 空壳：非异常且区服/昵称/形象/等级/评分/门派 全空的未识别记录，不进台账 */
function isEmptyShell(r) {
  if (isBad(r)) return false;
  var fields = [r.srv, r.nick, r.look, r.lv, r.score, r.school];
  for (var i = 0; i < fields.length; i++) { if (String(fields[i] == null ? '' : fields[i]).trim()) return false; }
  return true;
}

/* 梦幻西游手游官方角色性别（按形象角色判定） */
var GENDER_M = {
  '剑侠客': '男', '逍遥生': '男', '漠少君': '男', '越星河': '男',
  '龙太子': '男', '神天兵': '男', '羽灵神': '男',
  '杀破狼': '男', '巨魔王': '男', '虎头怪': '男',
  '飞燕女': '女', '英女侠': '女', '巫蛮儿': '女', '长孙靖': '女',
  '玄彩娥': '女', '舞天姬': '女', '梦灵珑': '女', '梦玲珑': '女',
  '狐美人': '女', '骨精灵': '女', '喵千岁': '女'
};
function goldGender(look) { return GENDER_M[String(look || '').trim()] || ''; }

/* ---------------- 缓存 ---------------- */
function saveCache() {
  try {
    var slim = S.rows.map(function (r) {
      return { id: r.id, dev: r.dev, acct: r.acct, srv: r.srv, cross: r.cross, nick: r.nick,
        look: r.look, gender: r.gender, school: r.school, lv: r.lv, score: r.score, gold: r.gold,
        locked: r.locked, silver: r.silver, active: r.active, profit: r.profit,
        status: r.status, safe: r.safe, cfg: r.cfg, ip: r.ip, iso: r.iso, note: r.note,
        upd: r.upd, nb: (r.bag && r.bag.length) ? 1 : 0 };
    });
    localStorage.setItem(LS.cache, JSON.stringify({ t: Date.now(), rows: slim }));
  } catch (e) { }
}
function loadCache() {
  try {
    var raw = localStorage.getItem(LS.cache);
    if (!raw) return false;
    var o = JSON.parse(raw);
    if (!o || !o.rows || !o.rows.length) return false;
    S.rows = o.rows;
    S.stamp = o.t || 0;
    return true;
  } catch (e) { return false; }
}

/* ---------------- 主题 ---------------- */
function applyTheme() {
  var sysDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  var dark = S.theme === 'dark' || (S.theme === 'auto' && sysDark);
  document.documentElement.classList.toggle('dark', dark);
  var mt = document.querySelector('meta[name=theme-color]');
  if (mt) mt.setAttribute('content', dark ? '#08090C' : '#EFF1F5');
  try { nat('setLight', !dark); } catch (e) { }
}

/* ---------------- 页面：金币 ---------------- */
function devNum(r) {
  var m = String(r.dev == null ? '' : r.dev).match(/\d+/);
  return m ? parseInt(m[0], 10) : Number.MAX_SAFE_INTEGER;
}

/* 从收货卡片点「设备N」跳过来：跟电脑版一样，列出这台设备下的所有号（金币取后台实时值） */
function snapRow(s) {
  var r = null, i;
  for (i = 0; i < S.rows.length; i++) {
    var x = S.rows[i];
    if (String(x.acct || '') === String(s.acct || '') && String(x.dev || '') === String(s.dev || '')) { r = x; break; }
  }
  var out = {};
  if (r) { for (var k in r) { if (Object.prototype.hasOwnProperty.call(r, k)) out[k] = r[k]; } }
  else { out.acct = s.acct; out.dev = s.dev; out.srv = s.srv; out.status = ''; }
  out.dev = s.dev;
  out.acct = s.acct;
  if (s.srv) out.srv = s.srv;
  /* 金币用后台实时值；后台还没拉到这个号就先用推送值顶着 */
  out.gold = r ? (r.gold || 0) : (s.gold || 0);
  out._live = !!r;
  return out;
}
function snapDevRows(d) {
  var q = String(d == null ? '' : d).trim();
  var qn = parseInt(q, 10);
  var arr = S.rows.filter(function (r) {
    var dv = String(r.dev == null ? '' : r.dev).trim();
    if (dv === q) return true;
    return isFinite(qn) && /^\d+$/.test(q) && devNum(r) === qn;
  });
  arr.sort(function (a, b) { return devNum(a) - devNum(b) || String(a.srv || '').localeCompare(String(b.srv || ''), 'zh'); });
  return arr;
}

function filtered() {
  if (S.snap) return snapDevRows(S.snap.dev);
  var q0 = S.q.trim();
  var _gc = goldCmp(q0);
  var qGold = _gc.min, qGoldMax = _gc.max;
  if (_gc.hit) q0 = _gc.rest.replace(/\s+/g, ' ').trim();
  var q = q0.toLowerCase();
  var isNum = /^\d+$/.test(q);
  var arr = S.rows.filter(function (r) {
    if (S.filter === '运行中' && String(r.status).indexOf('运行') < 0) return false;
    if (S.filter === '已完成' && String(r.status).indexOf('完成') < 0) return false;
    if (S.filter === '异常' && !isBad(r)) return false;
    if (qGold > 0 && (r.gold || 0) < qGold * 10000) return false;
    if (qGoldMax > 0 && (r.gold || 0) > qGoldMax * 10000) return false;
    return true;
  });
  if (q) {
    /* 完全一致命中优先：设备号 或 区服名（四位数字区名不能被当成设备号吃掉） */
    var devHit = [], srvHit = [], fuzzy = [];
    for (var i = 0; i < arr.length; i++) {
      var r0 = arr[i];
      var dv = String(r0.dev == null ? '' : r0.dev).trim().toLowerCase();
      var sv = String(r0.srv == null ? '' : r0.srv).trim().toLowerCase();
      var isDev = dv === q || (isNum && devNum(r0) === parseInt(q, 10));
      var isSrv = sv && sv === q;
      if (isDev) devHit.push(r0);
      if (isSrv) srvHit.push(r0);
      if (isDev || isSrv) continue;
      var hay = [r0.acct, r0.srv, r0.nick, r0.look, r0.school, r0.ip, r0.cross, r0.status].join(' ').toLowerCase();
      if (hay.indexOf(q) >= 0) fuzzy.push(r0);
    }
    if (devHit.length || srvHit.length) arr = devHit.concat(srvHit);
    else arr = fuzzy;
  }
  var dir = S.goldDesc ? -1 : 1;
  arr.sort(function (a, b) {
    if (S.goldSort === 'gold') {
      var g = ((a.gold || 0) - (b.gold || 0)) * dir;
      if (g) return g;
    } else if (S.goldSort === 'srv') {
      var s0 = String(a.srv || a.cross || '').localeCompare(String(b.srv || b.cross || ''), 'zh') * dir;
      if (s0) return s0;
      var d0 = devNum(a) - devNum(b);
      if (d0) return d0;
    } else {
      var d1 = (devNum(a) - devNum(b)) * dir;
      if (d1) return d1;
      var s1 = String(a.srv || '').localeCompare(String(b.srv || ''), 'zh');
      if (s1) return s1;
    }
    return String(a.acct || '').localeCompare(String(b.acct || ''));
  });
  return arr;
}

function viewGold() {
  var rows = S.rows;
  var totalGold = 0, run = 0, profit = 0, bad = 0, badGold = 0;
  for (var i = 0; i < rows.length; i++) {
    totalGold += rows[i].gold || 0;
    profit += rows[i].profit || 0;
    if (String(rows[i].status).indexOf('运行') >= 0) run++;
    if (isBad(rows[i])) { bad++; badGold += rows[i].gold || 0; }
  }
  var list = filtered();
  var show = list.slice(0, S.limit);

  var h = '';
  h += '<section class="hero hero-gold">';
  h += '<img class="hero-art" src="gd_hutou.jpg" alt="">';
  h += '<div class="h-head"><div><div class="h-cap">总金币' + eyeHtml('hp_total') + '</div>';
  h += '<div class="h-big">' + (masked('hp_total') ? '＊＊＊＊' : w(totalGold) + '<small>w</small>') + '</div></div>';
  h += '<div class="h-badge' + (profit < 0 ? ' neg' : '') + '">收益 ' + (profit >= 0 ? '+' : '-') + w(Math.abs(profit)) + 'w</div>';
  h += '</div>';
  h += '<div class="hero-row">';
  h += '<div class="hero-cell"><div class="hc-num"><b>' + (masked('hp_acct') ? '＊＊＊' : rows.length) + '</b>' + eyeHtml('hp_acct') + '</div><span>账号</span></div>';
  h += '<div class="hero-cell"><div class="hc-num"><b>' + (masked('hp_run') ? '＊＊＊' : run) + '</b>' + eyeHtml('hp_run') + '</div><span>运行中</span></div>';
  h += '<div class="hero-cell tap' + (S.filter === '异常' ? ' on' : '') + '" data-gofilter="异常">' +
    '<div class="hc-top"><b style="' + (bad ? 'color:var(--red)' : '') + '">' + bad + '</b>' +
    '<span class="hc-g">' + (masked('hp_bad') ? '＊＊＊' : w(badGold) + 'w') + eyeHtml('hp_bad') + '</span></div><span>异常 · 金币</span></div>';
  h += '</div></section>';

  h += '<div class="searchwrap">' +
    '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M16.5 16.5 20 20"/></svg>' +
    '<input id="search" enterkeyhint="search" autocomplete="off" placeholder="搜服务器 / 账号 / 昵称，设备填完整号" value="' + esc(S.q) + '"></div>';

  h += '<div class="chips">';
  for (var f = 0; f < FILTERS.length; f++) {
    h += '<button class="chip' + (S.filter === FILTERS[f] ? ' active' : '') + '" data-filter="' + FILTERS[f] + '">' + FILTERS[f] + '</button>';
  }
  h += '</div>';

  if (S.snap) {
    var _dr = snapDevRows(S.snap.dev);
    var _dg = 0, _lackN = 0;
    for (var _di = 0; _di < _dr.length; _di++) {
      _dg += _dr[_di].gold || 0;
      if (S.snap.price != null && (_dr[_di].gold || 0) < Number(S.snap.price || 0) * 10000) _lackN++;
    }
    h += '<div class="snapbar"><span class="snap-k">设备 ' + esc(String(S.snap.dev == null ? '?' : S.snap.dev)) + '</span>' +
      '<span class="snap-v">' + (_dr.length ? _dr.length + ' 个号 · 合计 <b>' + (Math.round(_dg / 100) / 100) + 'w</b>' + (_lackN ? ' <span class="snap-bad">' + _lackN + ' 个已低于收 ' + esc(String(S.snap.price)) + 'w</span>' : '') : '后台正拉这台设备…') +
      '</span>' +
      '<button class="snap-x" data-snapclear="1" type="button">显示全部</button></div>';
  }

  h += '<div class="lsort">';
  var LS = [['dev', '设备名'], ['srv', '同区'], ['gold', '金币']];
  for (var gs = 0; gs < LS.length; gs++) {
    var on = S.goldSort === LS[gs][0];
    h += '<button class="lsb' + (on ? ' on' : '') + '" data-gsort="' + LS[gs][0] + '">' + LS[gs][1] +
      '<i>' + (on ? (S.goldDesc ? '▼' : '▲') : '⇅') + '</i></button>';
  }
  h += '</div>';

  h += '<div id="listWrap">' + goldListHTML(list, show) + '</div>';
  return h;
}

function goldListHTML(list, show) {
  if (!S.snap && !S.rows.length) return '<div class="empty"><b>🈳</b>还没有数据<br>下拉刷新或点右上角刷新</div>';
  if (!list.length) return '<div class="empty"><b>🔍</b>没有匹配的账号</div>';
  var h = '<div id="list">' + show.map(itemHTML).join('') + '</div>';
  if (list.length > show.length) {
    h += '<div id="more" data-n="' + (list.length - show.length) + '">加载更多（还有 ' + (list.length - show.length) + ' 个）</div>';
  }
  return h;
}

function itemHTML(r) {
  var dev = String(r.dev || '?');
  var srv = zoneOf(r);
  var meta = [];
  if (r.gender) meta.push(esc(r.gender));
  if (r.lv) meta.push(esc(r.lv) + '级');
  if (r.school) meta.push(esc(r.school));
  var stc = 'st';
  var stxt = r.status || '—';
  if (isBad(r)) { var _bd = badDate(r); if (_bd) stxt += ' ' + _bd; }
  if (/运行/.test(stxt)) stc += ' run';
  else if (/完成/.test(stxt)) stc += ' done';
  if (isBad(r)) stc += ' bad';
  return '<div class="item' + (isBad(r) ? ' bad' : '') + '" data-id="' + esc(r.id) + '">' +
    '<div class="g-dev">' + esc(dev) + '</div>' +
    '<div class="g-mid">' +
    '<div class="g-l1"><span class="g-srv">' + esc(srv) + '</span>' +
    (r.nick ? '<span class="g-nick">' + esc(r.nick) + '</span>' : '') +
    (meta.length ? '<span class="g-meta">' + meta.join(' ') + '</span>' : '') + '</div>' +
    '<div class="g-l2">' + (r.acct ? esc(r.acct) : '—') + (r.note ? ' <span class="g-note">' + esc(r.note) + '</span>' : '') + '</div>' +
    '</div>' +
    '<div class="item-r"><div class="gold-num" data-goldrow="' + esc(r.id) + '">' + w(r.gold) + '<i>w</i></div>' +
    '<div class="' + stc + '">' + esc(stxt) + '</div></div>' +
    '</div>';
}

/* ---------------- 页面：统计 ---------------- */
function groupStat() {
  var m = {};
  for (var i = 0; i < S.rows.length; i++) {
    var r = S.rows[i];
    var k = zoneOf(r);
    if (!k) continue;   /* 没有真实区名的号不参与按区汇总，不生成「未知区」 */
    if (!m[k]) m[k] = { name: k, n: 0, gold: 0, profit: 0, run: 0, bad: 0, max: 0 };
    var g = m[k];
    g.n++;
    g.gold += r.gold || 0;
    g.profit += r.profit || 0;
    if (g.gold > g.max) g.max = r.gold || 0;
    if (String(r.status).indexOf('运行') >= 0) g.run++;
    if (isBad(r)) g.bad++;
  }
  var arr = [];
  for (var k2 in m) arr.push(m[k2]);
  arr.sort(function (a, b) {
    var dir = S.statDesc ? 1 : -1;
    if (S.statSort === 'num') return (b.n - a.n) * dir;
    if (S.statSort === 'avg') return ((b.gold / (b.n || 1)) - (a.gold / (a.n || 1))) * dir;
    if (S.statSort === 'name') return String(a.name).localeCompare(String(b.name), 'zh') * (S.statDesc ? -1 : 1);
    return (b.gold - a.gold) * dir;
  });
  return arr;
}

function viewStat() {
  var all = groupStat();
  var total = 0, n = S.rows.length;
  for (var i0 = 0; i0 < S.rows.length; i0++) total += S.rows[i0].gold || 0;

  var sq = (S.statQ || '').trim().toLowerCase();
  var gs = sq ? all.filter(function (g) { return String(g.name).toLowerCase().indexOf(sq) >= 0; }) : all;
  var max = 1;
  for (var mi = 0; mi < gs.length; mi++) { if (gs[mi].gold > max) max = gs[mi].gold; }

  var h = '';
  h += '<section class="hero hero-stat"><img class="hero-art" src="gd_longtai.jpg" alt=""><div class="h-cap">全区总金币</div>';
  h += '<div class="h-big">' + w(total) + '<small>w</small></div>';
  h += '<div class="hero-row">';
  h += '<div class="hero-cell"><b>' + all.length + '</b><span>区服</span></div>';
  h += '<div class="hero-cell"><b>' + n + '</b><span>账号</span></div>';
  h += '<div class="hero-cell"><b>' + (n ? w(total / n) + 'w' : '—') + '</b><span>单号均值</span></div>';
  h += '</div></section>';

  h += '<div class="searchwrap">' +
    '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M16.5 16.5 20 20"/></svg>' +
    '<input id="statSearch" enterkeyhint="search" autocomplete="off" placeholder="搜区服名" value="' + esc(S.statQ || '') + '"></div>';

  h += '<div class="chips">';
  var sorts = [['gold', '按金币'], ['num', '按账号'], ['avg', '按均值'], ['name', '按区名']];
  for (var s = 0; s < sorts.length; s++) {
    var mk = S.statSort === sorts[s][0] ? (S.statDesc ? ' ▼' : ' ▲') : '';
    h += '<button class="chip' + (S.statSort === sorts[s][0] ? ' active' : '') + '" data-sort="' + sorts[s][0] + '">' + sorts[s][1] + mk + '</button>';
  }
  h += '</div>';

  if (!gs.length) {
    h += '<div class="empty"><b>' + (S.rows.length ? '🔍' : '📊') + '</b>' +
      (S.rows.length ? '没有匹配的区服' : '还没有数据') + '</div>';
    return h;
  }
  h += gs.map(function (g) {
    var pct = max ? Math.max(2, Math.round(g.gold / max * 100)) : 0;
    return '<div class="stat-line" data-srv="' + esc(g.name) + '">' +
      '<div class="sl-top"><span class="sl-name">' + esc(g.name) + '</span>' +
      '<span class="sl-val">' + w(g.gold) + '<i>w</i></span></div>' +
      '<div class="sl-bar"><i style="width:' + pct + '%"></i></div>' +
      '<div class="sl-sub"><span>账号 <b>' + g.n + '</b></span>' +
      '<span>单号 <b>' + w(g.gold / g.n) + 'w</b></span>' +
      '<span>收益 <b>' + (g.profit >= 0 ? '' : '-') + w(Math.abs(g.profit)) + 'w</b></span>' +
      (g.bad ? '<span style="color:var(--red)">异常 <b style="color:var(--red)">' + g.bad + '</b></span>' : '') +
      '</div></div>';
  }).join('');
  return h;
}

/* ---------------- 广告（分区统计） ---------------- */
function adGroups() {
  var gs = groupStat();
  if (S.pickSrv) {
    var set = {};
    for (var i = 0; i < S.pickSrv.length; i++) set[String(S.pickSrv[i]).trim()] = 1;
    gs = gs.filter(function (g) { return set[String(g.name).trim()]; });
  }
  return gs.slice().sort(function (a, b) { return b.gold - a.gold; });
}
function dw(s) {
  var n = 0;
  for (var i = 0; i < s.length; i++) n += (s.charCodeAt(i) > 255 ? 2 : 1);
  return n;
}
function padR(s, w) {
  var d = w - dw(s);
  return d > 0 ? s + new Array(d + 1).join(' ') : s;
}
function padL(s, w) {
  var d = w - dw(s);
  return d > 0 ? new Array(d + 1).join(' ') + s : s;
}
function adBody() {
  var gs = adGroups();
  if (!gs.length) return '';
  var rows = [], nw = 0, sw = 0, tw = 0;
  for (var i = 0; i < gs.length; i++) {
    var g = gs[i];
    var one = g.n > 0 ? String(Math.round(g.gold / g.n / 10000)) : '0';
    var tot = String(Math.round(g.gold / 10000));
    var nm = String(g.name == null ? '' : g.name);
    if (dw(nm) > nw) nw = dw(nm);
    if (one.length > sw) sw = one.length;
    if (tot.length > tw) tw = tot.length;
    rows.push([nm, one, tot]);
  }
  var lines = [];
  for (var j = 0; j < rows.length; j++) {
    lines.push(padR(rows[j][0], nw) + '　单💰' + padL(rows[j][1], sw) + 'w　总💰' + padL(rows[j][2], tw) + 'w');
  }
  return lines.join('\n');
}
function adText(withDate) {
  var parts = [];
  if (withDate) {
    var d = new Date();
    parts.push(d.getFullYear() + '/' + (d.getMonth() + 1) + '/' + d.getDate());
  }
  if (S.adHead.trim()) parts.push(S.adHead.trim());
  var body = adBody();
  if (body) { parts.push(''); parts.push(body); }
  if (S.adTail.trim()) { parts.push(''); parts.push(S.adTail.trim()); }
  return parts.join('\n');
}
function adBlock() {
  var all = groupStat().length;
  var pickN = S.pickSrv ? S.pickSrv.length : all;
  var body = adBody();
  var h = '';
  h += '<div class="sec-title">广告模板</div>';

  h += '<div class="group">';
  h += '<div class="row"><span class="k">统计范围</span><span class="v pickinfo" id="pickInfo">' +
    (S.pickSrv === null ? '全部 ' + all + ' 区' : '已选 ' + pickN + ' / ' + all + ' 区') +
    '</span>' +
    '<button class="mini-btn" id="btnPick">选择区服</button>' +
    '<button class="mini-btn red" id="btnAllGen">全服生成</button></div>';
  h += '</div>';

  h += '<div class="panel"><h3>开头（自动记忆）</h3>' +
    '<textarea id="adHead" placeholder="例：2026年长期收金币，量大量小都收，秒结算">' + esc(S.adHead) + '</textarea></div>';

  h += '<div class="panel"><h3>收尾（自动记忆）</h3>' +
    '<textarea id="adTail" placeholder="例：好梦成双　联系微信：xxxx">' + esc(S.adTail) + '</textarea></div>';

  h += '<div class="panel"><h3>预览（' + (body ? body.split('\n').length : 0) + ' 个区）</h3>' +
    '<pre class="pre" id="adPreview">' + esc(adText(false) || '（先刷新数据，或选择区服）') + '</pre></div>';

  h += '<button class="btn gold" id="adGen">生成并复制</button>';
  h += '<button class="btn ghost" id="adCopy">只复制预览</button>';
  return h;
}
function savePick() {
  try {
    if (S.pickSrv === null) localStorage.removeItem(LS.pick);
    else localStorage.setItem(LS.pick, JSON.stringify(S.pickSrv));
  } catch (e) {}
}
function openSrvPick(q) {
  var gs = groupStat();
  var allOn = S.pickSrv === null;
  var chosen = allOn ? gs.length : S.pickSrv.length;

  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-bar"><div class="sh-title">选择区服 <span>' + chosen + '/' + gs.length + '</span></div>' +
    '<button class="lnk" id="srvDone">完成</button></div>';
  h += '<div class="searchwrap"><svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M16.5 16.5 20 20"/></svg>' +
    '<input id="srvQ" placeholder="搜区服名" value="' + esc(q || '') + '"></div>';
  h += '<div class="pickbar">' +
    '<button class="chip sm" data-pick="all">全选</button>' +
    '<button class="chip sm" data-pick="none">全不选</button>' +
    '<button class="chip sm" data-pick="inv">反选</button></div>';
  h += '<div class="pickbar">' +
    '<button class="chip sm' + (S.pickSort === 'gold' ? '' : ' active') + '" data-pick="sortName">按名称</button>' +
    '<button class="chip sm' + (S.pickSort === 'gold' ? ' active' : '') + '" data-pick="sortGold">按金币</button></div>';
  h += '<div class="srvlist">' + srvListHtml(q) + '</div></div>';
  $('sheet').innerHTML = h;
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
}
function srvListHtml(q) {
  var gs = groupStat();
  var allOn = S.pickSrv === null;
  var on = {};
  if (!allOn) for (var i = 0; i < S.pickSrv.length; i++) on[S.pickSrv[i]] = 1;
  var qq = (q || '').trim().toLowerCase();
  var list = gs.slice();
  if (S.pickSort === 'gold') list.sort(function (a, b) { return (b.gold || 0) - (a.gold || 0); });
  else list.sort(function (a, b) { return a.name.localeCompare(b.name, 'zh'); });
  if (qq) list = list.filter(function (g) { return String(g.name).toLowerCase().indexOf(qq) >= 0; });
  if (!list.length) return '<div class="empty" style="padding:30px 0">没有匹配的区服</div>';
  var h = '';
  for (var j = 0; j < list.length; j++) {
    var g = list[j];
    h += '<button class="srvitem' + (allOn || on[g.name] ? ' on' : '') + '" data-srvpick="' + esc(g.name) + '">' +
      '<i></i><span>' + esc(g.name) + '</span><em>' + g.n + ' 号 · ' + w(g.gold) + 'w</em></button>';
  }
  return h;
}

function repaintSrvList() {
  var box = $('sheet').querySelector('.srvlist');
  var i2 = $('srvQ');
  if (box) box.innerHTML = srvListHtml(i2 ? i2.value : '');
  var gs = groupStat();
  var st = $('sheet').querySelector('.sh-title span');
  if (st) st.textContent = (S.pickSrv === null ? gs.length : S.pickSrv.length) + '/' + gs.length;
}

/* ---------------- 页面：设备 ---------------- */
function devGroups() {
  var map = {}, order = [];
  for (var i = 0; i < S.rows.length; i++) {
    var r = S.rows[i];
    var key = String(r.dev == null ? '' : r.dev).trim() || '—';
    if (!map[key]) {
      map[key] = { dev: key, n: 0, gold: 0, profit: 0, run: 0, bad: 0, srvs: {}, srvN: 0, upd: '', rows: [] };
      order.push(key);
    }
    var g = map[key];
    g.n++;
    g.gold += r.gold || 0;
    g.profit += r.profit || 0;
    if (String(r.status).indexOf('运行') >= 0) g.run++;
    if (isBad(r)) g.bad++;
    if (r.srv && !g.srvs[r.srv]) { g.srvs[r.srv] = 1; g.srvN++; }
    if (r.upd && String(r.upd) > String(g.upd)) g.upd = r.upd;
    g.rows.push(r);
  }
  var arr = order.map(function (k) { return map[k]; });
  arr.sort(function (a, b) { return devNum(a) - devNum(b); });
  return arr;
}
/* ---------------- 设备台账（群控 WS /UserAdminControl） ---------------- */
var WSC = { sock: null, ok: false, timer: 0, tick: 0 };

function devWsUrl() {
  var m = String(S.host || '').match(/^https?:\/\/([^\/:]+)/);
  if (!m) return '';
  return 'ws://' + m[1] + ':9000/UserAdminControl';
}
function nowStr() {
  var d = new Date(), p = function (n) { return (n < 10 ? '0' : '') + n; };
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' +
    p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
}
function dec(s) { try { return decodeURIComponent(String(s == null ? '' : s)); } catch (e) { return String(s == null ? '' : s); } }

function mockDevSetup() {
  var out = {};
  var logs = ['人物属性重置', '界面清理', '识别到已完成特征,不进行活跃识别', '自动登录=>重启',
    '返回长安城完成', '隔离检测重置', '领取福利_福利重置', '召唤灵_召唤灵放生重置'];
  var names = ['58', '50', '46', '44', '40', '36', '28', '26', '22', '18', '14', '10', '8', '4'];
  for (var i = 0; i < names.length; i++) {
    var k = 'mock-' + i;
    out[k] = {
      key: k, id: k, dev: names[i], online: i < 11,
      grp: (i % 3) ? '苹果' : '未分组',
      log: logs[i % logs.length], logTime: nowStr(), run: i % 4 !== 0
    };
    S.devLogs[k] = [{ t: logs[i % logs.length], ts: nowStr() }, { t: logs[(i + 3) % logs.length], ts: nowStr() }];
  }
  S.devs = out;
}

function devWsConnect() {
  if (window.MOCK) {
    if (!S.devs) { mockDevSetup(); setTimeout(function () { if (S.tab === 'dev') render(); }, 10); }
    WSC.ok = true;
    return;
  }
  if (WSC.sock || !S.token) return;
  if (!window.WebSocket) { toast('这台安卓不支持 WebSocket'); return; }
  var url = devWsUrl();
  if (!url) return;
  var sk;
  try { sk = new WebSocket(url); } catch (e) { return; }
  WSC.sock = sk;
  sk.onopen = function () {
    WSC.ok = true;
    try { sk.send(JSON.stringify({ op: 200001, Token: S.token })); } catch (e) {}
  };
  sk.onmessage = function (ev) {
    var o = null;
    try { o = JSON.parse(ev.data); } catch (e) { return; }
    try { devWsMsg(o); } catch (e) {}
  };
  sk.onclose = function () {
    WSC.ok = false; WSC.sock = null;
    clearTimeout(WSC.timer);
    WSC.timer = setTimeout(function () { if (S.token) devWsConnect(); }, 6000);
  };
  sk.onerror = function () { WSC.ok = false; };
}
function devWsSend(obj) {
  if (!WSC.sock || WSC.sock.readyState !== 1) { toast('设备通道未连接'); return false; }
  try { WSC.sock.send(JSON.stringify(obj)); return true; }
  catch (e) { toast('发送失败'); return false; }
}
function pushDevLog(key, txt) {
  var a = S.devLogs[key] || (S.devLogs[key] = []);
  if (a.length && a[a.length - 1].t === txt) { a[a.length - 1].ts = nowStr(); return; }
  a.push({ t: txt, ts: nowStr() });
  if (a.length > 80) a.shift();
}
/* 日志流只改这一行文本，不整页重绘（避免闪） */
function devPatchRow(key) {
  if (S.tab !== 'dev') return;
  var d = S.devs && S.devs[key];
  if (!d) return;
  var node = document.querySelector('[data-dvkey="' + key + '"]');
  if (!node) return;
  var lg = node.querySelector('.dv-log');
  var tm = node.querySelector('.dv-time');
  if (lg) { lg.textContent = d.log || '—'; lg.classList.toggle('hot', false); }
  if (tm) tm.textContent = d.logTime || '—';
}

function devWsMsg(m) {
  var cmd = m.Cmd;
  if (cmd === 'DeviceLists') {
    var list = m.List || [], out = {};
    for (var i = 0; i < list.length; i++) {
      var d = list[i];
      var key = String(d.DeviceInfo || d.Id || '');
      if (!key) continue;
      out[key] = {
        key: key, id: d.Id,
        dev: String(d.DeviceName || d.Id || key),
        online: (String(d.Online) === '1' || String(d.Online) === 'true'),
        grp: d.UserAdminGroupName || '未分组',
        log: dec(d.RunInfo),
        logTime: String(d.RunInfoUpdateTime || ''),
        run: String(d.RunState) === '1'
      };
    }
    /* 保住在途的本地勾选 */
    S.devs = out;
    WSC.ok = true;
    if (S.tab === 'dev') { var y = $('view').scrollTop; render(); $('view').scrollTop = y; }
    return;
  }
  if (cmd === 'Settings') { WSC.ok = true; return; }
  if (cmd === 'GroupLists') return;

  var op = Number(m.op || 0);
  var k = String(m.DeviceInfo || m.DeviceName || m.Id || '');
  if (!k) return;
  if (!S.devs) return;
  var cur = S.devs[k];
  if (op === 100 || op === 100000) {
    if (!cur) { cur = { key: k, id: k, dev: String(m.DeviceName || k), online: true, grp: '未分组', log: '', logTime: '', run: false }; S.devs[k] = cur; }
    cur.online = true;
    if (m.DeviceName) cur.dev = String(m.DeviceName);
    if (m.RunState != null) cur.run = String(m.RunState) === '1';
    if (m.RunInfo) { cur.log = dec(m.RunInfo); cur.logTime = nowStr(); pushDevLog(k, cur.log); devPatchRow(k); }
  } else if (op === 101) {
    if (cur) { cur.online = false; devPatchRow(k); }
  } else if (op === 10006) {
    if (cur && m.State != null) cur.run = String(m.State) === '1';
  } else if (op === 10016) {
    if (!cur) { cur = { key: k, id: k, dev: k, online: true, grp: '未分组', log: '', logTime: '', run: false }; S.devs[k] = cur; }
    var txt = dec(m.data);
    cur.log = txt;
    cur.logTime = nowStr();
    pushDevLog(k, txt);
    devPatchRow(k);
  }
}

/* 设备号 -> 金币数据汇总 */
function devGoldMap() {
  var m = {};
  for (var i = 0; i < S.rows.length; i++) {
    var r = S.rows[i];
    var k = String(r.dev == null ? '' : r.dev).trim();
    if (!k) continue;
    if (!m[k]) m[k] = { n: 0, gold: 0, run: 0, bad: 0 };
    m[k].n++;
    m[k].gold += r.gold || 0;
    if (String(r.status).indexOf('运行') >= 0) m[k].run++;
    if (isBad(r)) m[k].bad++;
  }
  return m;
}
function devList() {
  var arr = [], k;
  for (k in (S.devs || {})) arr.push(S.devs[k]);
  arr.sort(function (a, b) {
    var x = parseFloat(String(a.dev).replace(/[^\d.]/g, '')), y = parseFloat(String(b.dev).replace(/[^\d.]/g, ''));
    if (isFinite(x) && isFinite(y) && x !== y) return x - y;
    return String(a.dev).localeCompare(String(b.dev));
  });
  return arr;
}
function devStat() {
  var n = 0, on = 0, run = 0;
  for (var k in (S.devs || {})) { n++; if (S.devs[k].online) on++; if (S.devs[k].run) run++; }
  return { n: n, on: on, run: run };
}

function viewDev() {
  var h = '';
  var st = devStat();
  var gm = devGoldMap();

  /* WS 没连上：尝试连 */
  if (!S.devs && S.token) setTimeout(devWsConnect, 30);

  h += '<section class="hero hero-dev"><img class="hero-art" src="gd_jianxia.jpg" alt=""><div class="h-head"><div><div class="h-cap">设备台账' +
    (WSC.ok ? '' : ' · <span style="color:var(--red)">未连接</span>') + '</div>';
  h += '<div class="h-big">' + st.n + '<small>台</small></div></div>';
  h += '<div class="h-badge">在线 ' + st.on + ' / ' + st.n + '</div></div>';
  h += '<div class="hero-row">';
  h += '<div class="hero-cell tap dc' + (S.devOn === 'run' ? ' on' : '') + '" data-dvon="run"><b>' + st.run + '</b><span>运行中</span></div>';
  h += '<div class="hero-cell tap dc' + (S.devOn === 'online' ? ' on' : '') + '" data-dvon="online"><b>' + st.on + '</b><span>在线</span></div>';
  h += '<div class="hero-cell tap dc' + (S.devOn === 'offline' ? ' on' : '') + '" data-dvon="offline"><b>' + (st.n - st.on) + '</b><span>离线</span></div>';
  h += '</div></section>';

  if (!S.devs) {
    h += '<div class="empty"><b>📡</b>正在取设备清单…<br><span style="font-size:13px;color:var(--ink-3)">几秒后自动出现，取不到就点右上角刷新</span></div>';
    return h;
  }

  /* 分组筛选 */
  var gc = {}, gl = [];
  for (var i = 0; i < devList().length; i++) {
    var g = devList()[i].grp || '未分组';
    if (!gc[g]) { gc[g] = 0; gl.push(g); }
    gc[g]++;
  }
  h += '<div class="chips">';
  h += '<button class="chip' + (S.devGrp === '全部' ? ' active' : '') + '" data-devgrp="全部">全部 ' + st.n + '</button>';
  for (var j = 0; j < gl.length; j++) {
    h += '<button class="chip' + (S.devGrp === gl[j] ? ' active' : '') + '" data-devgrp="' + esc(gl[j]) + '">' + esc(gl[j]) + ' ' + gc[gl[j]] + '</button>';
  }
  h += '</div>';

  /* 搜索 */
  h += '<div class="searchwrap"><svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M16.5 16.5 20 20"/></svg>' +
    '<input id="devSearch" enterkeyhint="search" autocomplete="off" placeholder="搜设备号（完整号精准）" value="' + esc(S.devQ || '') + '"></div>';

  /* 批量工具栏 */
  var selN = Object.keys(S.devSel).length;
  h += '<div class="dv-bar">';
  h += '<button class="dv-b" id="dvAll">' + (selN ? '取消全选' : '全选') + '</button>';
  h += '<button class="dv-b del" id="dvDel">删除</button>';
  h += '<button class="dv-b" id="dvReload">刷新</button>';
  h += '<button class="dv-b go" id="dvStart">▶ 启动</button>';
  h += '<button class="dv-b stop" id="dvStop">■ 停止</button>';
  h += '<button class="dv-b" id="dvRestart">↻ 重启</button>';
  h += '<button class="dv-b" id="dvGrp">分组</button>';
  h += '</div>';

  var q = (S.devQ || '').trim();
  var list = devList().filter(function (d) {
    if (S.devGrp !== '全部' && (d.grp || '未分组') !== S.devGrp) return false;
    if (S.devOn === 'online' && !d.online) return false;
    if (S.devOn === 'offline' && d.online) return false;
    if (S.devOn === 'run' && !d.run) return false;
    if (q && String(d.dev) !== q) return false;
    return true;
  });
  if (!list.length) return h + '<div class="empty"><b>🔍</b>没有匹配的设备</div>';

  h += '<div class="dv-list">';
  for (var p = 0; p < list.length; p++) {
    var d = list[p];
    var gd = gm[String(d.dev)] || null;
    var on = d.online;
    h += '<div class="dv-row' + (S.devSel[d.key] ? ' sel' : '') + '" data-dvkey="' + esc(d.key) + '">';
    h += '<div class="dv-top">';
    h += '<span class="dv-chk' + (S.devSel[d.key] ? ' on' : '') + '" data-dvsel="' + esc(d.key) + '"></span>';
    h += '<span class="dv-name">' + esc(d.dev) + '</span>';
    h += '<span class="dv-dot' + (on ? ' on' : '') + '"></span>';
    h += '<span class="dv-st">' + (on ? '在线' : '离线') + '</span>';
    h += '<span class="tag">' + esc(d.grp || '未分组') + '</span>';
    if (gd) h += '<span class="tag">' + gd.n + ' 号 · ' + w(gd.gold) + 'w</span>';
    h += '</div>';
    h += '<div class="dv-log">' + esc(d.log || '—') + '</div>';
    h += '<div class="dv-bot"><span class="dv-time">' + esc(d.logTime || '—') + '</span>';
    h += '<span class="dv-ops">';
    h += '<button class="dv-op go" data-dvop="2000010" data-key="' + esc(d.key) + '">▶</button>';
    h += '<button class="dv-op stop" data-dvop="200009" data-key="' + esc(d.key) + '">■</button>';
    h += '<button class="dv-op" data-dvop="10013" data-key="' + esc(d.key) + '">↻</button>';
    h += '<button class="dv-op more" data-dvopen="' + esc(d.key) + '">⋯</button>';
    h += '</span></div>';
    h += '</div>';
  }
  h += '</div>';
  return h;
}

/* 设备明细 sheet */
function openDevDetail(key) {
  var d = S.devs && S.devs[key];
  if (!d) return;
  var gm = devGoldMap();
  var gd = gm[String(d.dev)] || { n: 0, gold: 0 };
  var logs = (S.devLogs[key] || []).slice(-40).reverse();
  var rows = S.rows.filter(function (r) { return String(r.dev).trim() === String(d.dev); });
  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-bar"><div class="sh-title">设备 ' + esc(d.dev) + ' <span>' + (d.online ? '在线' : '离线') + '</span></div>' +
    '<div class="dev-sum">' + w(gd.gold) + 'w</div></div>';
  h += '<div class="dev-meta">' + esc(d.grp || '未分组') + ' · ' + (d.run ? '运行中' : '未运行') +
    ' · ' + gd.n + ' 号 · 最近 ' + esc(d.logTime || '—') + '</div>';
  h += '<div class="btn-row" style="padding:0 4px 8px">' +
    '<button class="btn go" data-dvop="2000010" data-key="' + esc(key) + '">启动</button>' +
    '<button class="btn" data-dvop="200009" data-key="' + esc(key) + '">停止</button>' +
    '<button class="btn" data-dvop="10013" data-key="' + esc(key) + '">重启</button></div>';
  h += '<div class="sh-sub">运行日志</div>';
  if (!logs.length) h += '<div class="kv"><span class="kk">暂无推送日志</span></div>';
  for (var i = 0; i < logs.length; i++) {
    h += '<div class="kv"><span class="kk">' + esc(logs[i].t) + '</span><span class="vv" style="font-size:12px;color:var(--ink-3)">' + esc(logs[i].ts) + '</span></div>';
  }
  if (rows.length) {
    h += '<div class="sh-sub">该设备账号 ' + rows.length + '</div>';
    for (var j = 0; j < rows.length; j++) {
      var r = rows[j];
      h += '<div class="kv drakv" data-id="' + esc(r.id) + '">' +
        '<span class="kk">' + (zoneOf(r) ? esc(zoneOf(r)) + ' · ' : '') + esc(r.acct || '') + '</span>' +
        '<span class="vv">' + w(r.gold) + 'w <em style="font-style:normal;color:var(--ink-3);font-weight:500">' + esc(r.status || '') + '</em></span></div>';
    }
  }
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
}

/* 单台指令 */
var DV_OPNAME = { '2000010': '启动脚本', '200009': '停止脚本', '10013': '重启脚本' };
function devSendOp(op, key) {
  var d = S.devs && S.devs[key];
  if (!d) return;
  if (!d.online) { toast('设备离线'); return; }
  if (devWsSend({ op: Number(op), DeviceInfo: key })) toast((DV_OPNAME[op] || '指令') + ' · 设备 ' + d.dev);
}
function devSelKeys(onlyOnline) {
  var out = [];
  for (var k in S.devSel) {
    if (!S.devSel[k]) continue;
    var d = S.devs && S.devs[k];
    if (onlyOnline && (!d || !d.online)) continue;
    out.push(k);
  }
  return out;
}
function devBatch(op, name) {
  var ids = devSelKeys(true);
  if (!ids.length) { toast('先勾选在线设备'); return; }
  var ok = 0;
  for (var i = 0; i < ids.length; i++) if (devWsSend({ op: Number(op), DeviceInfo: ids[i] })) ok++;
  toast(name + ' · 下发 ' + ok + ' 台');
}
/* 危险操作：要输登录密码才放行 */
var PW_PENDING = null;
function askPassword(title, desc, okText, cb) {
  PW_PENDING = cb;
  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-title">' + esc(title) + '</div>';
  h += '<div class="dev-meta" style="margin:2px 0 14px;line-height:1.5">' + esc(desc) + '</div>';
  h += '<div class="pw-box">' +
    '<input id="pwInput" type="password" placeholder="输入登录密码" autocomplete="off" autocapitalize="off" spellcheck="false">' +
    '<button class="eye" type="button" data-pwwatch="1">' + EYE_OPEN_SVG + '</button>' +
    '</div>';
  h += '<div class="pw-tip" id="pwTip"></div>';
  h += '<div class="btn-row" style="padding-top:4px"><button class="btn ghost" id="pwCancel">取消</button>' +
    '<button class="btn del" id="pwOk">' + esc(okText || '确认') + '</button></div>';
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
  setTimeout(function () { var i = $('pwInput'); if (i) i.focus(); }, 260);
}
function pwSubmit() {
  var i = $('pwInput');
  var v = i ? i.value : '';
  if (!String(v).length) { $('pwTip').textContent = '密码不能为空'; return; }
  if (!S.pass || String(v) !== String(S.pass)) {
    $('pwTip').textContent = '密码不对';
    if (i) { i.value = ''; i.focus(); }
    return;
  }
  var cb = PW_PENDING;
  PW_PENDING = null;
  closeSheet();
  if (cb) setTimeout(cb, 120);
}

function devWsReload() {  try { if (WSC.sock) WSC.sock.close(); } catch (e) {}
  WSC.sock = null;
  S.devs = null;
  toast('正在重新取设备清单');
  render();
  setTimeout(devWsConnect, 300);
}
function showSampSheet() {
  var a = rcvDescList(), R = rcvRules(), sampN = rcvSamples().length;
  var nRule = 0;
  for (var q = 0; q < a.length; q++) if (a[q].k) nRule++;
  var NAME = { pre: '前缀', sep: '分隔符', unit: '单位', skip: '忽略', qty: '数量' };
  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-bar"><div class="sh-title">教我识别 <span>' + nRule + ' 条规则</span></div>' +
    (a.length ? '<button class="lnk" id="sampClear">清空</button>' : '') + '</div>';
  h += '<div class="samp-meta">本地识别：一行说一条，例「+ 号是分隔符」「2w*3 的 * 是数量」「要求开头的整条忽略」</div>';
  h += '<textarea id="ruleTa" class="rcv-ta" style="min-height:84px" placeholder="例如：3+3+3 里的 + 是分隔符"></textarea>';
  h += '<button class="btn" id="ruleSave" style="margin-top:8px">保存并记住</button>';
  for (var i = 0; i < a.length; i++) {
    var it = a[i], lab = NAME[it.k] || '未识别';
    h += '<div class="samp-row" style="margin-top:8px">';
    h += '<div class="samp-top"><span class="samp-when">' + esc(lab) + (it.v ? ' · ' + esc(String(it.v)) : '') + '</span>' +
      '<button class="samp-del" data-ruledel="' + i + '">删除</button></div>';
    h += '<div class="samp-txt">' + esc(String(it.t || '')) + '</div>';
    h += '</div>';
  }
  if (sampN) h += '<div class="samp-meta" style="margin-top:10px">另有 ' + sampN + ' 条解析过的原文自动记在本机</div>';
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
}
function showTextSheet(title, txt) {
  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-bar"><div class="sh-title">' + esc(title) + '</div>' +
    '<button class="lnk" id="selAll">全选</button></div>';
  h += '<textarea class="pre selbox" id="selText" readonly>' + esc(txt) + '</textarea>';
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
}
function openDevSheet(dev) {  var ds = devGroups();
  var d = null;
  for (var i = 0; i < ds.length; i++) if (ds[i].dev === dev) { d = ds[i]; break; }
  if (!d) return;
  var rows = d.rows.slice().sort(function (a, b) {
    var s = String(a.srv || '').localeCompare(String(b.srv || ''), 'zh');
    return s || a.gold - b.gold;
  });
  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-bar"><div class="sh-title">设备 ' + esc(dev) + ' <span>' + d.n + ' 号</span></div>' +
    '<div class="dev-sum">' + w(d.gold) + 'w</div></div>';
  h += '<div class="dev-meta">运行中 ' + d.run + ' · 异常 ' + d.bad + ' · 收益 ' + (d.profit >= 0 ? '+' : '-') + w(Math.abs(d.profit)) + 'w</div>';
  for (var j = 0; j < rows.length; j++) {
    var r = rows[j];
    h += '<div class="kv drakv" data-id="' + esc(r.id) + '">' +
      '<span class="kk">' + (zoneOf(r) ? esc(zoneOf(r)) + ' · ' : '') + esc(r.acct || '') + '</span>' +
      '<span class="vv">' + w(r.gold) + 'w <em style="font-style:normal;color:var(--ink-3);font-weight:500">' + esc(r.status || '') + '</em></span></div>';
  }
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
}

function masked(id) { return !!S.eyes[id]; }
function eyeHtml(id) {
  var on = masked(id);
  return '<button class="eye' + (on ? ' on' : '') + '" type="button" data-eye="' + id + '" aria-label="明暗切换">' +
    (on ? EYE_OFF_SVG : EYE_OPEN_SVG) + '</button>';
}
function cipher(id, val, ph) {
  return '<input id="' + id + '" type="' + (masked(id) ? 'password' : 'text') + '" value="' + esc(val) + '" placeholder="' + esc(ph || '') + '">' + eyeHtml(id);
}

/* ---------------- 在线更新（手机端热更新 web 资源） ---------------- */
var UPD_REPO = 'qq850900981-hash/mhgold-mobile';
var UPD_API = 'https://api.github.com/repos/' + UPD_REPO + '/releases?per_page=30';
var UPD_ASSET = 'mobile-web-bundle.json';
var UPD_STATE = { checking: false, info: null, installing: false, autoChecking: false, dismissed: false };

function updNativeAvailable() {
  return !!(window.Native && window.Native.httpGet && window.Native.installWebBundle) ||
    !!(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.upd);
}
function updToken() {
  try { if (window.Native && window.Native.updateToken) return String(window.Native.updateToken() || ''); } catch (e) {}
  return String(window.__IOS_UPDATE_TOKEN || '');
}
function updAppVer() {
  try { if (window.Native && window.Native.getVersion) return String(window.Native.getVersion() || '1.0.0'); } catch (e) {}
  return String(window.__IOS_VERSION || '1.0.90');
}
function updCmp(a, b) {
  var x = String(a || '').replace(/^v/i, '').split(/[^0-9]+/), y = String(b || '').replace(/^v/i, '').split(/[^0-9]+/), i, n;
  for (i = 0; i < 4; i++) {
    n = (parseInt(x[i], 10) || 0) - (parseInt(y[i], 10) || 0);
    if (n) return n > 0 ? 1 : -1;
  }
  return 0;
}
function updLocalVer() {
  var a = updAppVer(), w = '';
  try { w = localStorage.getItem('mg_webver') || ''; } catch (e) {}
  if (w && updCmp(w, a) > 0) return w;
  return a;
}
function updIosCall(op, payload) {
  return new Promise(function (resolve, reject) {
    var mh = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.upd;
    if (!mh) { reject(new Error('当前版本不支持在线更新')); return; }
    var id = 'u' + Date.now() + String(Math.floor(Math.random() * 10000));
    var timer = setTimeout(function () {
      if (window.__updPending && window.__updPending[id]) {
        delete window.__updPending[id];
        reject(new Error('请求超时'));
      }
    }, 180000);
    window.__updPending = window.__updPending || {};
    window.__updPending[id] = { resolve: resolve, reject: reject, timer: timer };
    payload = payload || {};
    payload.id = id;
    payload.op = op;
    mh.postMessage(payload);
  });
}
window.__updRes = function (id, ok, data) {
  var p = window.__updPending && window.__updPending[id];
  if (!p) return;
  clearTimeout(p.timer);
  delete window.__updPending[id];
  if (ok) p.resolve(String(data || ''));
  else p.reject(new Error(String(data || '操作失败')));
};
function updHttpGet(url) {
  var tk = updToken();
  if (window.Native && window.Native.httpGet) {
    return new Promise(function (resolve, reject) {
      setTimeout(function () {
        try {
          var r = String(window.Native.httpGet(url, tk) || '');
          if (r.indexOf('##ERR##') === 0) reject(new Error(r.slice(7)));
          else resolve(r);
        } catch (e) { reject(e); }
      }, 20);
    });
  }
  return updIosCall('httpGet', { url: url, token: tk });
}
function updInstallNative(url) {
  var tk = updToken();
  if (window.Native && window.Native.installWebBundle) {
    return new Promise(function (resolve, reject) {
      setTimeout(function () {
        try {
          var r = String(window.Native.installWebBundle(url, tk) || '');
          if (r.indexOf('##ERR##') === 0) reject(new Error(r.slice(7)));
          else resolve(r);
        } catch (e) { reject(e); }
      }, 20);
    });
  }
  return updIosCall('install', { url: url, token: tk });
}
function updReloadNative() {
  if (window.Native && window.Native.reloadWeb) { window.Native.reloadWeb(); return; }
  if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.upd) {
    window.webkit.messageHandlers.upd.postMessage({ op: 'reload' });
    return;
  }
  location.reload();
}
function updStatus(msg, color) {
  var el = $('updStatus');
  if (el) { el.textContent = msg; el.style.color = color || ''; }
}
function updSetBtn(id, show, text) {
  var b = $(id);
  if (!b) return;
  b.style.display = show ? 'block' : 'none';
  if (text != null) b.textContent = text;
}
function updPickRelease(list) {
  var i, j, rel, tag, ver, asset, best = null;
  if (!list || !list.length) return null;
  for (i = 0; i < list.length; i++) {
    rel = list[i] || {};
    if (rel.draft || rel.prerelease) continue;
    tag = String(rel.tag_name || '').trim();
    ver = tag.replace(/^mobile[-_]?v?/i, '').replace(/^v/i, '');
    if (!ver) continue;
    asset = null;
    for (j = 0; j < (rel.assets || []).length; j++) {
      var a = rel.assets[j] || {};
      if (String(a.name || '') === UPD_ASSET) { asset = a; break; }
    }
    if (!asset) continue;
    if (!best || updCmp(ver, best.version) > 0) {
      best = { version: ver, notes: String(rel.body || '').trim(), url: String(asset.url || asset.browser_download_url || '') };
    }
  }
  return best;
}
function updCheck() {
  if (UPD_STATE.checking) return;
  if (!updNativeAvailable()) { updStatus('当前版本不支持在线更新', '#c62828'); return; }
  UPD_STATE.checking = true;
  UPD_STATE.info = null;
  var b = $('btnCheckUpdate');
  if (b) { b.disabled = true; b.textContent = '检查中…'; }
  updSetBtn('btnDoUpdate', false);
  updStatus('正在检查更新…');
  updHttpGet(UPD_API).then(function (txt) {
    var list = JSON.parse(txt || '[]');
    var info = updPickRelease(list);
    UPD_STATE.checking = false;
    if (b) { b.disabled = false; b.textContent = '检查更新'; }
    if (!info) { updStatus('暂未发布更新包（当前 v' + updLocalVer() + '）'); return; }
    var lv = updLocalVer();
    var cur = updCmp(WEB_VER, lv) > 0 ? WEB_VER : lv;
    if (updCmp(info.version, cur) <= 0) { updStatus('当前已是最新版本 v' + cur, '#2e7d32'); return; }
    UPD_STATE.info = info;
    updStatus('发现新版本 v' + info.version + (info.notes ? '：' + info.notes.slice(0, 120) : ''), '#1565c0');
    updSetBtn('btnDoUpdate', true, '立即更新到 v' + info.version);
  }).catch(function (e) {
    UPD_STATE.checking = false;
    if (b) { b.disabled = false; b.textContent = '检查更新'; }
    updStatus('检查失败：' + (e && e.message ? e.message : e), '#c62828');
  });
}
function updDo() {
  var info = UPD_STATE.info;
  if (!info) { toast('请先检查更新'); return; }
  updInstallStart(info);
}
function updForce() {
  if (!updNativeAvailable()) { toast('当前版本不支持在线更新'); return; }
  if (UPD_STATE.installing) { toast('正在更新中'); return; }
  updStatus('正在获取最新包…');
  updHttpGet(UPD_API).then(function (txt) {
    var info = updPickRelease(JSON.parse(txt || '[]'));
    if (!info) { updStatus('没有可用更新包', '#c62828'); return; }
    updInstallStart(info);
  }).catch(function (e) {
    updStatus('获取失败：' + (e && e.message ? e.message : e), '#c62828');
  });
}

function updMask(title, msg, sub, buttons, extra) {
  var m = document.getElementById('updMask');
  if (!m) {
    m = document.createElement('div');
    m.id = 'updMask';
    m.style.cssText = 'position:fixed;left:0;top:0;right:0;bottom:0;z-index:99999;background:rgba(0,0,0,.62);display:flex;align-items:center;justify-content:center;padding:24px;';
    document.body.appendChild(m);
  }
  m.style.display = 'flex';
  var h = '<div style="width:100%;max-width:330px;background:#fff;color:#111;border-radius:18px;padding:22px 20px 18px;text-align:center;box-shadow:0 18px 50px rgba(0,0,0,.35);font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif">';
  h += '<div style="font-size:17px;font-weight:700;margin-bottom:10px">' + esc(title || '软件更新') + '</div>';
  h += '<div style="font-size:14px;line-height:1.65;color:#333;word-break:break-word">' + esc(msg || '') + '</div>';
  if (sub) h += '<div style="font-size:12px;color:#888;margin-top:8px">' + esc(sub) + '</div>';
  if (extra) h += extra;
  h += '<div style="display:flex;gap:10px;margin-top:18px">';
  for (var i = 0; i < buttons.length; i++) {
    var b = buttons[i] || {};
    var bg = b.primary ? '#ff3b30' : '#f1f1f3', col = b.primary ? '#fff' : '#333';
    h += '<button data-updact="' + esc(String(b.act || '')) + '" style="flex:1;border:0;border-radius:12px;padding:11px 10px;background:' + bg + ';color:' + col + ';font-size:15px;font-weight:600">' + esc(b.text || '') + '</button>';
  }
  h += '</div></div>';
  m.innerHTML = h;
  var bs = m.querySelectorAll('[data-updact]');
  for (var j = 0; j < bs.length; j++) {
    (function (el) {
      el.onclick = function () {
        var act = el.getAttribute('data-updact');
        for (var k = 0; k < buttons.length; k++) {
          if (String(buttons[k].act || '') === act && buttons[k].fn) { buttons[k].fn(); return; }
        }
      };
    })(bs[j]);
  }
  return m;
}
function updMaskClose() {
  var m = document.getElementById('updMask');
  if (m && m.parentNode) m.parentNode.removeChild(m);
}
function updNoRemindChecked() {
  var cb = document.getElementById('updNoRemind');
  if (cb && cb.checked) {
    try { localStorage.setItem('mg_upd_no_prompt', '1'); } catch (e) {}
    return true;
  }
  return false;
}
function updPrompt(info) {
  var notes = info.notes ? '\n' + info.notes.slice(0, 160) : '';
  var chk = '<label style="display:flex;align-items:center;justify-content:center;gap:6px;margin-top:12px;font-size:13px;color:#666;user-select:none"><input id="updNoRemind" type="checkbox" style="width:16px;height:16px;accent-color:#ff3b30">以后不再提醒</label>';
  updMask('发现新版本 v' + info.version, '当前版本 v' + updLocalVer() + notes, '是否现在更新？', [
    { text: '忽略', act: 'ignore', fn: function () { updNoRemindChecked(); UPD_STATE.dismissed = true; updMaskClose(); } },
    { text: '更新', act: 'update', primary: true, fn: function () { updNoRemindChecked(); updInstallStart(info); } }
  ], chk);
}
window.__updProgress = function (pct) {
  pct = Number(pct);
  if (!isFinite(pct)) return;
  pct = Math.max(0, Math.min(100, pct));
  var bar = document.getElementById('updProgBar');
  if (bar) bar.style.width = pct.toFixed(0) + '%';
  var txt = document.getElementById('updProgTxt');
  if (txt) txt.textContent = pct >= 100 ? '下载完成，正在安装…' : ('下载进度 ' + pct.toFixed(0) + '%');
};
function updInstallStart(info) {
  if (!info || UPD_STATE.installing) return;
  UPD_STATE.installing = true;
  UPD_STATE.info = info;
  var prog = '<div style="margin-top:14px"><div style="height:8px;background:#ececef;border-radius:4px;overflow:hidden"><div id="updProgBar" style="height:100%;width:0%;background:#ff3b30;border-radius:4px;transition:width .12s linear"></div></div><div id="updProgTxt" style="font-size:12px;color:#888;margin-top:7px">下载进度 0%</div></div>';
  updMask('软件更新', '正在下载并更新到 v' + info.version + '，请稍候…', '更新完成后会自动重启', [], prog);
  window.__updProgress(0);
  updInstallNative(info.url).then(function () {
    try { localStorage.setItem('mg_webver', info.version); } catch (e) {}
    window.__updProgress(100);
    UPD_STATE.installing = false;
    updMask('更新完成', '正在重启到 v' + info.version + '…', '', []);
    setTimeout(function () { updReloadNative(); }, 600);
  }).catch(function (e) {
    UPD_STATE.installing = false;
    updMask('更新失败', '更新到 v' + info.version + ' 失败：' + (e && e.message ? e.message : e), '请检查网络后重试', [
      { text: '忽略', act: 'ignore', fn: function () { updMaskClose(); } },
      { text: '重试', act: 'retry', primary: true, fn: function () { updInstallStart(info); } }
    ]);
  });
}
function updAutoCheck() {
  if (UPD_STATE.autoChecking || UPD_STATE.installing || UPD_STATE.dismissed) return;
  try { if (localStorage.getItem('mg_upd_no_prompt') === '1') return; } catch (e) {}
  if (!updNativeAvailable()) return;
  UPD_STATE.autoChecking = true;
  updHttpGet(UPD_API).then(function (txt) {
    UPD_STATE.autoChecking = false;
    if (UPD_STATE.installing || UPD_STATE.dismissed) return;
    var list = JSON.parse(txt || '[]');
    var info = updPickRelease(list);
    if (!info) return;
    var lv = updLocalVer();
    if (updCmp(info.version, lv) > 0) updPrompt(info);
  }).catch(function () { UPD_STATE.autoChecking = false; });
}
setTimeout(function () { try { updAutoCheck(); } catch (e) {} }, 900);
document.addEventListener('visibilitychange', function () { if (!document.hidden) setTimeout(function () { try { updAutoCheck(); } catch (e) {} }, 500); });

/* ---------------- 页面：设置 ---------------- */
function viewMe() {
  var h = '';
  h += '<div class="group">';
  h += '<div class="row"><span class="k">服务器</span>' + cipher('cfgHost', S.host, 'http://ip:端口') + '</div>';
  h += '<div class="row"><span class="k">账号</span>' + cipher('cfgUser', S.user, '登录账号') + '</div>';
  h += '<div class="row"><span class="k">密码</span>' + cipher('cfgPass', S.pass, '登录密码') + '</div>';
  h += '<div class="row"><span class="k">安全码</span>' + cipher('cfgSafe', S.safe, '通常同账号') + '</div>';
  h += '</div>';

  h += '<div class="group"><div class="row" style="padding-bottom:9px"><span class="k" style="min-width:0">外观</span>' +
    '<div style="flex:1;display:flex;justify-content:flex-end"><div class="seg" id="segTheme">' +
    ['auto:跟随系统', 'light:浅色', 'dark:深色'].map(function (x) {
      var p = x.split(':');
      return '<button data-th="' + p[0] + '" class="' + (S.theme === p[0] ? 'on' : '') + '">' + p[1] + '</button>';
    }).join('') + '</div></div></div></div>';

  h += '<div class="group">';
  h += '<div class="row"><span class="k">数据</span><span class="v" id="cfgData">' + (S.rows.length ? S.rows.length + ' 条' : '未加载') + '</span></div>';
  h += '<div class="row"><span class="k">更新</span><span class="v">' + (S.stamp ? new Date(S.stamp).toLocaleString() : '—') + '</span></div>';
  h += '<div class="row"><span class="k">版本</span><span class="v" id="updVer">' + esc(updLocalVer()) + '</span></div>';
  h += '<div class="row"><span class="k">网页版本</span><span class="v" style="color:#D9302A;font-weight:700">' + esc(WEB_VER) + '</span></div>';
  h += '</div>';

  h += '<div class="group" id="updGroup">';
  h += '<div class="row"><span class="k">软件更新</span><span class="v" id="updStatus" style="max-width:66%;white-space:normal;text-align:right">' + (updNativeAvailable() ? '点击检查是否有新版本' : '当前版本不支持') + '</span></div>';
  h += '</div>';
  if (updNativeAvailable()) {
    h += '<button class="btn ghost" id="btnCheckUpdate">检查更新</button>';
    h += '<button class="btn ghost" id="btnForceUpdate" style="margin-top:8px">强制重装网页</button>';
    h += '<button class="btn" id="btnDoUpdate" style="display:none;margin-top:8px">立即更新</button>';
  }


  h += '<div class="group">';
  h += '<div class="row"><span class="k">收货规则地址</span><input id="cfgRuleUrl" class="rcv-in" placeholder="rules.json 地址" value="' + esc(ruleUrl()) + '"></div>';
  h += '<div class="row"><span class="k">收货规则</span><span class="v" id="cfgRuleInfo">' + esc(ruleInfo()) + '</span></div>';
  h += '</div>';
  h += '<div class="group">';
  h += '<div class="row"><span class="k">提醒地址</span><input id="cfgRalUrl" class="rcv-in" placeholder="http://域名:9098" value="' + esc(RAL.url) + '"></div>';
  h += '<div class="row"><span class="k">收货提醒</span><span class="v" id="cfgRalSt">' + esc(ralStatus()) + '</span></div>';
  h += '</div>';
  h += '<div class="group">';
  h += '<div class="row"><span class="k">通知</span><span class="v" style="flex:1;text-align:right;font-size:13px">后台状态栏 + 锁屏提醒</span>' + ralSwHtml(RAL.notify) + '</div>';
  h += '<div class="row"><span class="k">链路断了提醒</span><span class="v" style="flex:1;text-align:right;font-size:13px">读群/比对停了会推通知</span>' + ralSwHtml(RAL.linkNotify, 'ral-link', 'cfgRalLink', 'data-rallink') + '</div>';
  h += '</div>';
  h += '<button class="btn ghost" id="cfgRalTest">测试提醒</button>';
  h += '<button class="btn ghost" id="cfgSyncRules">立即同步收货规则</button>';
  if (!IS_ANDROID_APP) {
  h += '<div class="group">';
  h += '<div class="row"><span class="k">语音规则地址</span><input id="cfgVRuleUrl" class="rcv-in" placeholder="voice_rules.json 地址" value="' + esc(vRuleUrl()) + '"></div>';
  h += '<div class="row"><span class="k">语音规则</span><span class="v" id="cfgVRuleInfo">' + esc(vRuleInfo()) + '</span></div>';
  h += '</div>';
  h += '<button class="btn ghost" id="cfgSyncVRules">立即同步语音规则</button>';
  }
  h += '<button class="btn" id="cfgSave">保存并连接</button>';
  h += '<button class="btn ghost" id="cfgClear">清除缓存</button>';
  h += adBlock();
  return h;
}

/* ---------------- 收货比对 ---------------- */
/* 本地样本学习：把用过的收货文本存下来，归纳出「前缀 / 分隔符 / 单位」并回灌到解析规则 */
var LSAMP = { s: 'mg_rcvsamp', r: 'mg_rcvrule' };
function rcvSamples() {
  try { var a = JSON.parse(localStorage.getItem(LSAMP.s) || '[]'); return (a && a.length) ? a : []; }
  catch (e) { return []; }
}
/* —— 内建出货规则：用户此前口述的全部口径，装进 App 默认生效 —— */
var RCV_BUILTIN = [
  { k: 'pre',  v: '收购', t: '「收购」是前缀，剥掉' },
  { k: 'pre',  v: '收',   t: '「收」是前缀，剥掉' },
  { k: 'skip', v: '出',   t: '「出」开头的不是收货，忽略' },
  { k: 'skip', v: '接',   t: '「接」开头的忽略' },
  { k: 'skip', v: '出售', t: '「出售」开头的忽略' },
  { k: 'skip', v: '代卖', t: '「代卖」开头的忽略' },
  { k: 'skip', v: '代秒', t: '「代秒」开头的忽略' },
  { k: 'skip', v: '跨服', t: '「跨服」开头的忽略' },
  { k: 'skip', v: '渠道', t: '「渠道」开头的忽略' },
  { k: 'skip', v: '服务', t: '「服务」广告忽略' },
  { k: 'skip', v: '要求', t: '带「要求…」的是有条件收货，整条忽略' },
  { k: 'unit', v: '万',   t: '金额单位是万' },
  { k: 'unit', v: 'w',    t: 'w 也算万' },
  { k: 'sep',  v: '+',    t: '金额之间的 + 只是分隔符，不做运算' },
  { k: 'sep',  v: '-',    t: '金额之间的 - 只是分隔符' },
  { k: 'qty',  v: '*',    t: '* 后面是数量：2w*3 就是 2万 收 3 个' },
  { k: 'qty',  v: '×',    t: '× 后面也是数量' },
  { k: 'sep',  v: 'x',    t: 'x 只是分隔符' },
  { k: 'sep',  v: 'X',    t: 'X 只是分隔符' },

  { k: 'sep',  v: '/',    t: '/ 只是分隔符' },
  { k: 'sep',  v: '~',    t: '~ 只是分隔符' },
  { k: 'sep',  v: '、',   t: '、只是分隔符' }
];
function rcvSeedBuiltin() {
  var a = rcvDescList(), keys = {}, i, need = false, out = [];
  for (i = 0; i < a.length; i++) { if (a[i] && a[i].src === 'cloud') return; }
  for (i = 0; i < a.length; i++) { if (a[i] && a[i].src === 'builtin') { keys[a[i].k + '|' + a[i].v] = 1; } }
  for (i = 0; i < RCV_BUILTIN.length; i++) {
    var b = RCV_BUILTIN[i];
    if (!keys[b.k + '|' + b.v]) need = true;
  }
  if (!need) return;
  for (i = 0; i < a.length; i++) { if (!a[i] || a[i].src !== 'builtin') out.push(a[i]); }
  for (i = 0; i < RCV_BUILTIN.length; i++) {
    var b2 = RCV_BUILTIN[i];
    out.unshift({ t: b2.t, k: b2.k, v: b2.v, at: Date.now(), src: 'builtin' });
  }
  try { localStorage.setItem(LSDESC, JSON.stringify(out.slice(0, 120))); } catch (e) {}
}
/* —— 云端规则：设置页填地址，启动/刷新时拉一份写进本地，不用重装 —— */
var LSRURL = 'mg_rulesurl', LSRVER = 'mg_rulesver';
var RULE_URLS = [
  'https://cdn.jsdelivr.net/gh/qq850900981-hash/mhgold-ios@main/rules.json',
  'https://raw.githubusercontent.com/qq850900981-hash/mhgold-ios/main/rules.json'
];
function ruleUrl() { try { return localStorage.getItem(LSRURL) || RULE_URLS[0]; } catch (e) { return RULE_URLS[0]; } }
function ruleUrls() {
  var a = [], u = '';
  try { u = (localStorage.getItem(LSRURL) || '').trim(); } catch (e) {}
  /* 第一优先：电脑版出货助手本机/公网桥接，规则与电脑版完全同一份 */
  try {
    if (typeof ralCandidates === 'function') {
      var bl = ralCandidates() || [];
      for (var b = 0; b < bl.length; b++) {
        var base = String(bl[b] || '').replace(/[?#].*$/, '').replace(/\/(rcv|live)\/?$/i, '').replace(/\/+$/, '');
        if (!base) continue;
        var u2 = base + '/rules?k=' + RAL_TK + '&d=' + encodeURIComponent(ralDev());
        if (a.indexOf(u2) < 0) a.push(u2);
      }
    }
  } catch (e) {}
  if (u) a.push(u);
  for (var i = 0; i < RULE_URLS.length; i++) if (a.indexOf(RULE_URLS[i]) < 0) a.push(RULE_URLS[i]);
  return a;
}
function ruleInfo() {
  var n = 0, d = rcvDescList();
  for (var i = 0; i < d.length; i++) if (d[i] && d[i].src === 'cloud') n++;
  var v = '';
  try { v = localStorage.getItem(LSRVER) || ''; } catch (e) {}
  return (n ? n + ' 条云端规则' : '用内置规则') + (v ? ' · ' + v : '');
}
function rcvApplyCloud(arr) {
  var keep = [], d = rcvDescList();
  for (var i = 0; i < d.length; i++) {
    var x = d[i];
    if (!x || x.src === 'cloud' || x.src === 'builtin') continue;
    keep.push(x);
  }
  var out = [];
  for (var j = 0; j < arr.length; j++) {
    var it = arr[j] || {};
    var k = String(it.k || ''), v = String(it.v || '');
    if (!k || !v) continue;
    out.push({ t: String(it.t || (k + ' ' + v)), k: k, v: v, at: Date.now(), src: 'cloud' });
  }
  if (!out.length) return 0;
  out = out.concat(keep);
  try { localStorage.setItem(LSDESC, JSON.stringify(out.slice(0, 180))); } catch (e) {}
  try { localStorage.setItem(LSRVER, new Date().toLocaleString()); } catch (e) {}
  return out.length - keep.length;
}
function rcvSyncRules(silent) {
  var urls = ruleUrls(), idx = 0;
  function done(n, ver) {
    if (n > 0) {
      var nv = String(ver || ''), ov = '';
      try { ov = localStorage.getItem('mg_rcv_cloud_v') || ''; } catch (e) {}
      if (nv) { try { localStorage.setItem('mg_rcv_cloud_v', nv); } catch (e) {} }
      if (!silent || (nv && nv !== ov)) toast('规则已自动同步 ' + n + ' 条' + (nv ? ' · ' + nv : ''));
      if (S.tab === 'me') render();
    } else if (!silent) toast('同步失败，继续用本地规则');
  }
  function next() {
    if (idx >= urls.length) { done(0); return; }
    var u = urls[idx++];
    var sep = u.indexOf('?') >= 0 ? '&' : '?';
    try {
      netFetch(u + sep + 't=' + Date.now()).then(function (r) {
        if (!r.ok) throw new Error('http ' + r.status);
        return r.json();
      }).then(function (j) {
        var arr = (j && j.rules) || [];
        if (j && j.opts && typeof j.opts === 'object') {
          try { localStorage.setItem(LSROPT, JSON.stringify(j.opts)); } catch (e) { }
        }
        /* 电脑版运行时实际在用的前缀/分隔/单位/忽略表，直接接管，保证与电脑版一字不差 */
        if (j && j.rt && typeof j.rt === 'object' && j.rt.pre) {
          try { localStorage.setItem('mg_rt', JSON.stringify(j.rt)); } catch (e) {}
        }
        var n = rcvApplyCloud(arr);
        if (!n) throw new Error('empty');
        done(n, (j && j.v) || '');
      }).catch(function () { next(); });
    } catch (e) { next(); }
  }
  next();
}
/* —— 语音助手云端规则：说法替换(alias) / 忽略(ignore)，跟收货规则分开存、分开同步 —— */
var LSVURL = 'mg_vrulesurl', LSVVER = 'mg_vrulesver', LSVLIST = 'mg_vrules';
var V_RULE_URLS = [
  'https://cdn.jsdelivr.net/gh/qq850900981-hash/mhgold-ios@main/voice_rules.json',
  'https://raw.githubusercontent.com/qq850900981-hash/mhgold-ios/main/voice_rules.json'
];
function vRuleUrl() { try { return localStorage.getItem(LSVURL) || V_RULE_URLS[0]; } catch (e) { return V_RULE_URLS[0]; } }
function vRuleUrls() {
  var a = [], u = '';
  try { u = (localStorage.getItem(LSVURL) || '').trim(); } catch (e) {}
  if (u) a.push(u);
  for (var i = 0; i < V_RULE_URLS.length; i++) if (a.indexOf(V_RULE_URLS[i]) < 0) a.push(V_RULE_URLS[i]);
  return a;
}
function vOpts() {
  var o = { minLv: 0, maxLv: 0, onlineOnly: false, hideZero: true, sort: 'gold', listLimit: 20 };
  try {
    var c = JSON.parse(localStorage.getItem('mg_vopts') || 'null');
    if (c && typeof c === 'object') {
      for (var k in o) { if (c[k] !== undefined && c[k] !== null) o[k] = c[k]; }
    }
  } catch (e) { }
  return o;
}
function vRuleList() {
  try { var a = JSON.parse(localStorage.getItem(LSVLIST) || '[]'); return (a && a.length) ? a : []; }
  catch (e) { return []; }
}
function vRuleInfo() {
  var n = vRuleList().length, v = '';
  try { v = localStorage.getItem(LSVVER) || ''; } catch (e) {}
  return (n ? n + ' 条语音规则' : '未同步') + (v ? ' · ' + v : '');
}
function vRuleApply(t) {
  var s = String(t || ''), L = vRuleList();
  for (var i = 0; i < L.length; i++) {
    var it = L[i] || {}, v = String(it.v || '');
    if (!v) continue;
    if (it.k === 'ignore') s = s.split(v).join('');
    else if (it.k === 'alias') s = s.split(v).join(String(it.t || ''));
  }
  return s;
}
function vSyncRules(silent) {
  var urls = vRuleUrls(), idx = 0;
  function done(n) {
    if (n > 0) { toast('语音规则已同步 ' + n + ' 条'); if (S.tab === 'me') render(); }
    else if (!silent) toast('语音规则同步失败');
  }
  function next() {
    if (idx >= urls.length) { done(0); return; }
    var u = urls[idx++], sep = u.indexOf('?') >= 0 ? '&' : '?';
    try {
      netFetch(u + sep + 't=' + Date.now()).then(function (r) {
        if (!r.ok) throw new Error('http ' + r.status);
        return r.json();
      }).then(function (j) {
        var arr = (j && j.rules) || [], out = [], i;
        for (i = 0; i < arr.length; i++) {
          var it = arr[i] || {}, k = String(it.k || ''), v = String(it.v || '');
          if (!k || !v) continue;
          out.push({ k: k, v: v, t: String(it.t || '') });
        }
        if (!out.length) throw new Error('empty');
        if (j && j.opts && typeof j.opts === 'object') localStorage.setItem('mg_vopts', JSON.stringify(j.opts));
        localStorage.setItem(LSVLIST, JSON.stringify(out));
        localStorage.setItem(LSVVER, new Date().toLocaleString());
        done(out.length);
      }).catch(function () { next(); });
    } catch (e) { next(); }
  }
  next();
}
var LSROPT = 'mg_ropts';
function rcvOpts() {
  var o = {
    midPrefix: true,    /* 区名在前、收在中间（纵横天下收20w）时保留前半段当区名 */
    dotLead: true,      /* .8 识别成 0.8 */
    slotMode: 'slot',   /* slot=每个价一个名额；all=所有达标号都出（老行为） */
    pickMode: 'min',    /* min=配金币刚好够的最小号；max=配最大的号 */
    strictPrice: true,  /* 金币必须大于报价；false 则大于等于 */
    skipCond: true,     /* 带 男女/等级/门派 条件的行整条忽略 */
    mergeDup: true,     /* 同区多行合并名额 */
    hashStrip: false,   /* #18 去掉 # 再匹配区名 */
    zoneSuffix: true,   /* 区名带·三线/二区这类后缀时，按主名统一匹配 */
    minPrice: 0, maxPrice: 0,
    blockNotes: ['强制解锁', '非常用']   /* 备注含这些词的账号所在设备整台不参加对比 */
  };
  try {
    var c = JSON.parse(localStorage.getItem(LSROPT) || 'null');
    if (c && typeof c === 'object') { for (var k in o) if (c[k] !== undefined && c[k] !== null) o[k] = c[k]; }
  } catch (e) { }
  return o;
}
function rcvRules() {
  /* 电脑版运行时规则优先（bridge /rules 的 rt），与电脑版完全一致 */
  try {
    var rt = JSON.parse(localStorage.getItem('mg_rt') || 'null');
    if (rt && rt.pre && rt.pre.length) {
      return { pre: rt.pre || [], sep: rt.sep || [], unit: rt.unit || [], skip: rt.skip || [], qty: rt.qty || [] };
    }
  } catch (e) {}
  var d = rcvDescList();
  if (d.length) {
    var R = { pre: [], sep: [], unit: [], skip: [], qty: [] };
    for (var i = 0; i < d.length; i++) {
      var it = d[i];
      if (!it || !it.k) continue;
      var k = it.k, v = String(it.v || '');
      if (!v) continue;
      if (!R[k]) continue;   /* 云端新增的 zoneYear/zoneExact 等选项规则不参与前缀表，避免 R[k] undefined 报错 */
      if (R[k].indexOf(v) < 0) R[k].push(v);
    }
    return R;
  }
  try { return JSON.parse(localStorage.getItem(LSAMP.r) || '{}') || {}; }
  catch (e) { return {}; }
}
/* —— 教它规则：用户用大白话描述，这里拆成「前缀 / 分隔符 / 单位 / 忽略」记下来 —— */
var LSDESC = 'mg_rcvdesc';
function rcvDescList() {
  try { var a = JSON.parse(localStorage.getItem(LSDESC) || '[]'); return (a && a.length) ? a : []; }
  catch (e) { return []; }
}
function rcvDescText() {
  var a = rcvDescList(), L = [];
  for (var i = 0; i < a.length; i++) L.push(a[i].t);
  return L.join('\n');
}
function _rcvTokens(s) {
  s = String(s || '').replace(/[「」『』"'“”‘’]/g, ' ');
  s = s.replace(/(这个|那个|中的|里面|中间|时候|字符|符号|标记|叫做|叫|的|号)/g, ' ');
  var arr = s.split(/[、,，\/\s+|；;]+/);
  var out = [];
  for (var i = 0; i < arr.length; i++) {
    var x = String(arr[i] || '').replace(/^\s+|\s+$/g, '');
    if (!x) continue;
    if (/^(和|及|或|还有|等|是|为|也|都|把|当|作|算|表示|就|就按|按|这个|那个)$/.test(x)) continue;
    x = x.replace(/(开头|前面|前缀|结尾|后面|词|行)$/g, '');
    if (!x) continue;
    if (out.indexOf(x) < 0) out.push(x);
  }
  return out;
}
function rcvKind(t) {
  t = String(t || '');
  if (/分隔符|隔开|分割|分开|断开/.test(t)) return 'sep';
  if (/数量|个数|几个|多少个|相乘|乘/.test(t)) return 'qty';
  if (/\d\s*[-+*×xX~\/]\s*\d/.test(t) && /个/.test(t)) return 'qty';
  if (/单位/.test(t)) return 'unit';
  if (/忽略|不要|跳过|排除|不算/.test(t)) return 'skip';
  if (/前缀|开头|前面/.test(t)) return 'pre';
  return '';
}
/* 一句话 → 一条规则；返回新增条数 */
function rcvLearnDesc(desc) {
  desc = String(desc || '').replace(/^\s+|\s+$/g, '');
  if (!desc) return 0;
  var list = rcvDescList(), added = 0;
  var lines = desc.split(/\r?\n|；|;|。/);
  for (var i = 0; i < lines.length; i++) {
    var t = String(lines[i] || '').replace(/^\s+|\s+$/g, '');
    if (!t) continue;
    var k = rcvKind(t);
    if (!k) continue;
    var body = '';
    var m2 = t.match(/^(.+?)\s*(?:是|为|算|表示|当作|作为)\s*(前缀|分隔符|单位|数量|忽略词|忽略|跳过)/);
    if (m2) body = m2[1];
    else {
      var m3 = t.match(/(前缀|分隔符|单位|数量|忽略词|忽略|跳过)[\s是为：:、]*([\s\S]+)$/);
      body = m3 ? m3[2] : t;
    }
    var vals = [];
    if (k === 'sep' || k === 'qty') {
      var sy = body.match(/[+\-*×·\/|~≠＝=]/g);
      if (sy) vals = vals.concat(sy);
      var sx = body.match(/\d\s*([xX])\s*\d/);
      if (sx) vals.push(sx[1]);
      if (/空格/.test(body)) vals.push(' ');
      if (/逗号/.test(body)) vals.push('，');
      if (/顿号/.test(body)) vals.push('、');
      if (/tab|制表/i.test(body)) vals.push('\t');
    } else {
      vals = _rcvTokens(body);
    }
    var got = 0;
    for (var v = 0; v < vals.length; v++) {
      var val = String(vals[v] || '');
      if (!val) continue;
      if (k === 'sep' && /[\d]/.test(val)) continue;
      var rec = { t: t, k: k, v: val, at: Date.now() };
      var dup = false;
      for (var j = 0; j < list.length; j++) if (list[j].k === k && String(list[j].v) === val) { dup = true; break; }
      if (!dup) { list.push(rec); got++; }
    }
    if (!got) {
      /* 这句话没拆出东西也记住原文，方便回看 */
      var dup2 = false;
      for (var j2 = 0; j2 < list.length; j2++) if (String(list[j2].t) === t) { dup2 = true; break; }
      if (!dup2) list.push({ t: t, k: '', v: '', at: Date.now() });
    }
    added += got;
  }
  list = list.slice(-60);
  try { localStorage.setItem(LSDESC, JSON.stringify(list)); } catch (e) {}
  try { localStorage.setItem(LSAMP.r, JSON.stringify(rcvRules())); } catch (e) {}
  return added;
}
function rcvDescDrop(i) {
  var a = rcvDescList();
  if (i < 0 || i >= a.length) return;
  a.splice(i, 1);
  try { localStorage.setItem(LSDESC, JSON.stringify(a)); } catch (e) {}
}
function rcvDescClear() {
  try { localStorage.removeItem(LSDESC); localStorage.removeItem(LSAMP.r); } catch (e) {}
}
/* —— 接豆包（火山方舟，OpenAI 兼容 /chat/completions）：把大白话交给模型翻成规则 —— */
var LSAI = { base: 'mg_arkbase', key: 'mg_arkkey', model: 'mg_arkmodel' };
function aiCfg() {
  return {
    base: (localStorage.getItem(LSAI.base) || 'https://ark.cn-beijing.volces.com').replace(/\/+$/, ''),
    key: localStorage.getItem(LSAI.key) || '',
    model: localStorage.getItem(LSAI.model) || ''
  };
}
function aiReady() { var c = aiCfg(); return !!(c.key && c.model); }
function aiPost(url, key, obj) {
  var m = String(url).match(/^(https?:\/\/[^\/]+)(\/.*)$/);
  if (!m) throw new Error('接口地址要写成 https://域名/路径');
  var base = m[1], path = m[2], body = JSON.stringify(obj || {});
  var raw;
  if (window.__IOS__ && window.iosPost) raw = window.iosPost(path, body, 'application/json', base, 'Bearer ' + key);
  else raw = nat('post', base, path, body, 'Bearer ' + key, 'application/json');
  if (raw == null) throw new Error('空响应');
  if (raw.indexOf('##ERR##') === 0) throw new Error(raw.slice(7) || '网络错误');
  return raw;
}
function rcvAiLearn(desc) {
  var c = aiCfg();
  var sys = '你是《梦幻西游手游》收货广告规则解析器。把用户的中文描述翻成结构化规则，只输出 JSON，不要解释。\n' +
    '格式：{"pre":[],"sep":[],"unit":[],"qty":[],"skip":[]}\n' +
    'pre=出现在区名或金额前面的修饰词（大量、高价…）；\n' +
    'sep=区名与金额之间、多个金额之间用来分隔的字符（空格、、+ / *…）；\n' +
    'unit=金额后面的单位字符（w 万 千 亿 个 m…）；\n' +
    'qty=表示数量的符号，例如「12*3 是收 3 个 12」里的 *；\n' +
    'skip=整行要忽略的开头词（出 出售 代秒 服务…）。\n' +
    '只写用户描述里明确说到的，不要猜。每个元素是单个字符或短词。';
  var usr = '我的描述：\n' + desc + '\n\n现在已经记住的规则：' + JSON.stringify(rcvRules()) +
    '\n当前收货文本（参考）：\n' + String(S.recvText || '').slice(0, 400);
  var raw = aiPost(c.base + '/api/v3/chat/completions', c.key, {
    model: c.model, temperature: 0,
    messages: [{ role: 'system', content: sys }, { role: 'user', content: usr }]
  });
  var o = JSON.parse(raw);
  var txt = o && o.choices && o.choices[0] && o.choices[0].message && o.choices[0].message.content;
  if (!txt) throw new Error((o && o.error && o.error.message) || '模型没返回内容');
  var mm = String(txt).match(/\{[\s\S]*\}/);
  if (!mm) throw new Error('模型返回的不是 JSON');
  var R = JSON.parse(mm[0]);
  var list = rcvDescList(), added = 0;
  var keys = ['pre', 'sep', 'unit', 'qty', 'skip'];
  for (var q = 0; q < keys.length; q++) {
    var k = keys[q], arr = R[k] || [];
    for (var i = 0; i < arr.length; i++) {
      var v = String(arr[i] == null ? '' : arr[i]).replace(/^\s+|\s+$/g, '');
      if (!v) continue;
      if (k === 'sep' && /\d/.test(v)) continue;
      var dup = false;
      for (var j = 0; j < list.length; j++) if (list[j].k === k && String(list[j].v) === v) { dup = true; break; }
      if (dup) continue;
      list.push({ t: desc, k: k, v: v, at: Date.now(), src: 'ai' });
      added++;
    }
  }
  try { localStorage.setItem(LSDESC, JSON.stringify(list.slice(-80))); } catch (e) {}
  return added;
}
function rcvDerive(a) {
  var pre = {}, sep = {}, unit = {};
  for (var i = 0; i < a.length; i++) {
    var lines = String(a[i].t || '').split(/\r?\n/);
    for (var j = 0; j < lines.length; j++) {
      var s = lines[j].replace(/^\s+|\s+$/g, '');
      if (!s || /^\d{1,2}:\d{2}$/.test(s)) continue;
      if (/^(出|接|出售|代卖|代秒|跨服|渠道|服务|卖)/.test(s)) continue;
      var pm = s.match(/^([一-龥]{1,6})(?:收购|收货|收)/);
      if (pm && pm[1]) pre[pm[1]] = 1;
      var gaps = s.match(/[一-龥]{2,10}[^\d一-龥]{1,4}\d/g) || [];
      for (var g = 0; g < gaps.length; g++) {
        var gap = gaps[g].replace(/^[一-龥]{2,10}/, '').replace(/\d$/, '');
        for (var c = 0; c < gap.length; c++) sep[gap[c]] = 1;
      }
      var us = s.match(/\d+(?:\.\d+)?\s*[wW万mM亿千个]/g) || [];
      for (var u = 0; u < us.length; u++) unit[us[u].replace(/[\d.\s]/g, '')] = 1;
    }
  }
  return { pre: Object.keys(pre), sep: Object.keys(sep), unit: Object.keys(unit) };
}
function rcvLearn(text, who) {
  text = String(text || '').replace(/^\s+|\s+$/g, '');
  if (!text) return null;
  var a = rcvSamples(), norm = text.replace(/\s+/g, ' ');
  var dup = false;
  for (var i = 0; i < a.length; i++) if (String(a[i].t || '').replace(/\s+/g, ' ') === norm) { dup = true; break; }
  if (!dup) {
    a.unshift({ t: text, at: Date.now(), who: String(who || '').trim() });
    a = a.slice(0, 30);
    try { localStorage.setItem(LSAMP.s, JSON.stringify(a)); } catch (e) {}
  }
  return { n: a.length, added: !dup };
}
/* 记忆：单条删除 / 全部清空，删完立刻重算规则（规则跟着记忆走，重启也在） */
function rcvSampDrop(i) {
  var a = rcvSamples();
  if (i < 0 || i >= a.length) return;
  a.splice(i, 1);
  try { localStorage.setItem(LSAMP.s, JSON.stringify(a)); } catch (e) {}
}
function rcvSampClear() {
  try { localStorage.removeItem(LSAMP.s); localStorage.removeItem(LSAMP.r); } catch (e) {}
}
function rcvSamplesText() {
  var a = rcvSamples(), r = rcvRules(), L = [];
  L.push('已学样本 ' + a.length + ' 条（最多存 30 条，最近的在最前）');
  L.push('');
  L.push('学到的前缀：' + ((r.pre || []).join(' / ') || '无'));
  L.push('学到的分隔符：' + ((r.sep || []).join(' ') || '无'));
  L.push('学到的单位：' + ((r.unit || []).join(' / ') || '无'));
  L.push('');
  L.push('———— 样本 ————');
  for (var i = 0; i < a.length; i++) {
    L.push((i + 1) + '. ' + String(a[i].t || '').replace(/\r?\n/g, ' ⏎ '));
  }
  return L.join('\n');
}
function rcvClean(s) {
  s = String(s || '').replace(/^\s+|\s+$/g, '');
  s = s.replace(/^[【\[（(]\s*(收购|收货|收)\s*[】\]）)]\s*/, '');
  return s.replace(/^(收购|收货|收)[\s，,、。:：.]*/, '');
}
/* 区名主名：去掉 ·/・ 与尾部「三线/二区/一服」这类番号，2026·三线 → 2026 */
function rcvZkey(n) {
  var x = String(n == null ? '' : n).replace(/[\s·•・]/g, '');
  /* 2026 这类年度数字区：无论后面带什么后缀（2026区/2026三线/2026服…），统一认作「2026服务器」 */
  var ym = x.match(/^(20\d{2})(?!\d)/);
  if (ym) return ym[1] + '服务器';
  return x.replace(/([0-9]{1,2}|[一二三四五六七八九十]{1,2})(战区|区|线|服)$/, '');
}
/* 在整行里认区名，返回 { n: 表内全名, len: 该行占用的字符数 } */
/* 区名边界校验：匹配到区名后，后面必须是分隔符 / 收货动作 / 区服番号（如 二区、三线、服），
   否则像「盛世」会把「盛世华年 / 盛世丰年 / 盛世XX」截断误认成 盛世，必须判为不匹配 */
function rcvZoneBoundary(rem) {
  if (!rem) return true;
  if (/^[\s，,。、;；:：|·•・\/\\\-—~～]/.test(rem)) return true;
  if (/^\d{2,3}\s*级/.test(rem)) return true;
  if (/^(?:收购|收货|收)(?=$|[\s\d.．，,：:])/.test(rem)) return true;
  if (/^(?:[0-9０-９]{1,3}|[一二三四五六七八九十]{1,2})?(?:战区|服务器|区|线|服)(?=$|[\s，,。、;；:：|]|(?:收购|收货|收)(?=$|[\s\d.．，,：:]))/.test(rem)) return true;
  return false;
}
function rcvZonePick(s) {
  var rows = S.rows || [], hit = null, seen = {}, O = rcvOpts();
  var exact = O.zoneExact !== false;
  for (var i = 0; i < rows.length; i++) {
    var n = String(rows[i].srv == null ? '' : rows[i].srv).trim();
    if (!n || n.length < 2 || seen[n]) continue;
    seen[n] = 1;
    if (s.indexOf(n) !== 0) continue;
    if (exact && !rcvZoneBoundary(s.slice(n.length))) continue;
    if (n.length > (hit ? hit.n.length : 0)) hit = { n: n, len: n.length };
  }
  if (hit) return hit;
  if (!O.zoneSuffix) return null;
  var head = String(s).split(/[\s，,。、;；:：|]+/)[0] || '';
  if (head.length < 2) return null;
  var hk = rcvZkey(head);
  if (!hk) return null;
  var cands = [];
  for (var j = 0; j < rows.length; j++) {
    var m = String(rows[j].srv == null ? '' : rows[j].srv).trim();
    if (!m || m.length < 2) continue;
    if (rcvZkey(m) !== hk) continue;
    if (cands.indexOf(m) < 0) cands.push(m);
  }
  if (!cands.length) return null;
  if (cands.indexOf(head) >= 0) return { n: head, len: head.length };
  if (exact) {
    /* 归一化后撞出多个不同区名（如 盛世一区 / 盛世二区）不猜，避免错配 */
    if (cands.length > 1) return null;
  }
  var best = '';
  for (var k = 0; k < cands.length; k++) if (cands[k].length > best.length) best = cands[k];
  return best ? { n: best, len: head.length } : null;
}
function rcvZoneHit(s) {
  var h = rcvZonePick(s);
  return h ? h.n : '';
}
/* 梦幻西游手游官方角色性别（按形象判定） */
var RCV_SEX_BY_LOOK = {
  "剑侠客": "男", "逍遥生": "男", "漠少君": "男", "越星河": "男", "龙太子": "男", "神天兵": "男", "羽灵神": "男",
  "杀破狼": "男", "巨魔王": "男", "虎头怪": "男",
  "飞燕女": "女", "英女侠": "女", "巫蛮儿": "女", "长孙靖": "女", "玄彩娥": "女", "舞天姬": "女",
  "梦灵珑": "女", "梦玲珑": "女", "狐美人": "女", "骨精灵": "女", "喵千岁": "女"
};
function rcvSexOfLook(look) {
  var s = String(look == null ? '' : look).trim();
  return RCV_SEX_BY_LOOK[s] || '';
}
/* 从一行收货信息里认性别：具体角色形象 → 对应性别；金额后带 男/女 → 该金额限定性别；单独写 精锐男/女 等 → 整行限定 */
function rcvLineSexInfo(rest) {
  var r = String(rest || ''), set = {};
  for (var k in RCV_SEX_BY_LOOK) { if (r.indexOf(k) >= 0) set[RCV_SEX_BY_LOOK[k]] = 1; }
  /* 数字后的 男/女 不算整行条件（由每个报价自己带） */
  var r2 = r.replace(/(\d+(?:\.\d+)?)\s*([wW万mM亿千个])?\s*(?:[\*×xX]\s*\d+)?\s*[男女]/g, ' ');
  if (/男/.test(r2)) set['男'] = 1;
  if (/女/.test(r2)) set['女'] = 1;
  var keys = [];
  for (var x in set) keys.push(x);
  var sex = keys.length === 1 ? keys[0] : (keys.length > 1 ? '!' : '');
  return { sex: sex, clean: r2.replace(/[男女]/g, '') };
}
function rcvParse(text) {
  var lines = String(text || '').split(/\r?\n/);
  var items = [], time = '', R = rcvRules(), pres = R.pre || [], O = rcvOpts();
  for (var i = 0; i < lines.length; i++) {
    var raw = lines[i].replace(/^\s+|\s+$/g, '');
    if (!raw) continue;
    var tm = raw.match(/^(\d{1,2}:\d{2})$/);
    if (tm) { time = tm[1]; continue; }
    if (/^(出|接|出售|代卖|代秒|跨服|渠道|服务|卖)/.test(raw)) continue;
    if (/要求/.test(raw)) continue;   /* 「要求封系」这种带条件的，整条不算 */
    var _sk = R.skip || [], _skipped = false;
    for (var _s = 0; _s < _sk.length; _s++) {
      var _sw = String(_sk[_s] || '');
      if (_sw && raw.indexOf(_sw) === 0) { _skipped = true; break; }
    }
    if (_skipped) continue;
    var s = rcvClean(raw);
    if (!s) continue;
    var ci = s.search(/(?:收购|收货|收)/);
    if (ci > 0) {
      /* 区名在前、收在中间（纵横天下收20w）：前半段是区名，不能丢；由 rcvOpts.midPrefix 控制 */
      var _head = s.slice(0, ci).replace(/[\s，,、:：|]+$/, '');
      var _tail = rcvClean(s.slice(ci));
      if (O.midPrefix && _head && _tail) s = _head + ' ' + _tail;
      else if (_tail) s = _tail;
    }
    if (!s) continue;
    /* 等级要求：69级 / 80以上 / 80及以上 / 80以下 / 80+ / 80男 都算；超过69级整行无视不参与匹配 */
    var _lvReq = 0, _lm = s.match(/(\d{2,3})\s*(?:级\s*(?:及以上|以上|以下)?|及以上|以上|以下|\+(?!\d)|＋(?!\d)|级|(?=[男女]|法系|物理|封系|辅助|神威|精锐|勇武))/);
    if (_lm) _lvReq = parseInt(_lm[1], 10) || 0;
    if (_lvReq > 69) continue;
    /* 学过的前缀（比如「大量收」「高价收」前面那截）一并剥掉；等级词不当前缀剥 */
    for (var _p = 0; _p < pres.length; _p++) {
      var _tk = String(pres[_p] || '');
      if (!_tk || /^\d+\s*级$/.test(_tk)) continue;
      var _at = s.indexOf(_tk);
      if (_at === 0) { s = rcvClean(s.slice(_tk.length)); }
      else if (_at > 0) { s = rcvClean(s.slice(_at + _tk.length)); }
      if (!s) break;
    }
    if (!s) continue;
    if (O.hashStrip && /^[#＃]\s*\d{1,4}/.test(s)) s = s.replace(/^[#＃]\s*/, '');
    var name = '', rest = '';
    var hm = s.match(/^[#＃]\s*(\d{1,4})/), _zp = null;
    if (hm) { name = '#' + hm[1]; rest = s.slice(hm[0].length); }
    else if ((_zp = rcvZonePick(s))) { name = _zp.n; rest = s.slice(_zp.len); }
    else if (/^[^\s：:，,。、]{2,12}[：:]/.test(s)) {
      var mc = s.match(/^([^\s：:，,。、]{2,12})[：:]\s*([\s\S]*)$/);
      name = mc[1]; rest = mc[2];
    }
    else {
      var mz = s.match(/^(\d{1,4}区)/);
      var m = s.match(/^([一-龥]{2,10})/);
      if (mz) { name = mz[1]; rest = s.slice(name.length); }
      else if (m) { name = m[1]; rest = s.slice(name.length); }
      else {
        var m2 = s.match(/^(\d{4})(?=[\s，,。、;；]|$)/);
        if (!m2) { var m3 = s.match(/^([^，,。、;；\s]{1,12})/); if (!m3) continue; name = m3[1]; rest = s.slice(name.length); }
        else { name = m2[1]; rest = s.slice(name.length); }
      }
    }
    rest = rest.replace(/\d{2,3}\s*(?:级\s*(?:及以上|以上|以下)?|及以上|以上|以下|\+(?!\d)|＋(?!\d)|级|(?=[男女]|法系|物理|封系|辅助|神威|精锐|勇武))/g, ' ');
    /* 性别条件：具体角色名 → 自动对应男女；单独写的 男/女（如 精锐男）→ 整行限定；金额后的 男/女 → 该金额限定 */
    var _lsi = rcvLineSexInfo(rest), _lineSex = _lsi.sex;
    if (O.skipCond) {
      if (/要求|封系|神威|门派|飞升|转生/.test(_lsi.clean)) continue;
    }
    /* 学过的数量写法：12*3 = 收 3 个 12（把价展开成 3 条同价） */
    var qsy = R.qty || [];
    for (var _q = 0; _q < qsy.length; _q++) {
      var _sym = String(qsy[_q] || '');
      if (!_sym || /\d/.test(_sym)) continue;
      var _esc = _sym.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      if ((R.sep || []).indexOf(_sym) >= 0) continue;   /* 已当分隔符的符号不再按数量算 */
      var _rx = new RegExp('(\\d+(?:\\.\\d+)?)\\s*([wW万mM亿千个])?\\s*' + _esc + '\\s*(\\d+)(?!\\d)', 'g');
      rest = rest.replace(_rx, function (_all, _p, _u, _n) {
        var k = Math.min(parseInt(_n, 10) || 1, 20), arr = [];
        for (var z = 0; z < k; z++) arr.push(_p + (_u || ''));
        return ' ' + arr.join(' ') + ' ';
      });
    }
    var nums = [], slots = [], mm;
    var re = O.dotLead ? /(\d+(?:\.\d+)?|\.\d+)\s*([wW万mM亿千个])?\s*(?:[\*×xX]\s*(\d+))?\s*([男女])?/g
                       : /(\d+(?:\.\d+)?)\s*([wW万mM亿千个])?\s*(?:[\*×xX]\s*(\d+))?\s*([男女])?/g;
    while ((mm = re.exec(rest))) {
      var v = parseFloat(mm[1]);
      var u = mm[2] || '';
      if (u === '亿') v = v * 10000;
      else if (u === '千') v = v * 0.1;
      else if (!u && v >= 1000) v = v / 10000;   /* 直接写个数的，折成万 */
      if (!(v > 0 && v <= 1000)) continue;
      if (O.minPrice > 0 && v < O.minPrice) continue;
      if (O.maxPrice > 0 && v > O.maxPrice) continue;
      v = Math.round(v * 100) / 100;
      var qn = O.slotMode === 'all' ? 0 : (mm[3] ? Math.min(parseInt(mm[3], 10) || 1, 50) : 1);  /* slot=每价一个名额；2w*3 = 2万要 3 个 */
      var _qs = mm[4] || (_lineSex && _lineSex !== '!' ? _lineSex : '!');
      if (_qs !== '男' && _qs !== '女') _qs = '';
      nums.push(v);
      slots.push({ p: v, q: qn, sex: _qs });
    }
    var _same = false;   /* 「可一号多秒」是口头要求，直接忽略，仍按一价配一个号 */
    items.push({ srv: name, prices: nums, slots: slots, same: _same, lv: _lvReq, raw: raw });
  }
  return { items: items, time: time };
}
function rcvMatch(items, who, at) {
  var rows = S.rows || [], out = [], merged = {}, order = [], O = rcvOpts();
  var _blockNotes = (O.blockNotes && O.blockNotes.length) ? O.blockNotes : ['强制解锁', '非常用'];
  var _blockedDevs = {};
  for (var _bj = 0; _bj < rows.length; _bj++) {
    var _br = rows[_bj], _bn = String(_br.note == null ? '' : _br.note), _bhit = false;
    for (var _bk = 0; _bk < _blockNotes.length; _bk++) if (_bn.indexOf(_blockNotes[_bk]) >= 0) { _bhit = true; break; }
    if (_bhit) { var _bd = String(_br.dev == null ? '' : _br.dev).trim(); if (_bd) _blockedDevs[_bd] = 1; }
  }
  for (var i = 0; i < items.length; i++) {
    var s0 = String(items[i].srv || '').trim();
    if (!s0) continue;
    var _key = O.mergeDup ? s0 : (s0 + '\u0001' + i);   /* mergeDup=false：同区多行各算各的 */
    if (!merged[_key]) { merged[_key] = { srv: s0, slots: [] }; order.push(_key); }
    var sl = items[i].slots || [];
    if (!sl.length && items[i].prices) {
      for (var t = 0; t < items[i].prices.length; t++) sl.push({ p: items[i].prices[t], q: 0 });
    }
    for (var q = 0; q < sl.length; q++) merged[_key].slots.push({ p: sl[q].p, q: sl[q].q || 0, sex: sl[q].sex || '' });
    if (items[i].same) merged[_key].same = true;
    if (items[i].lv > 69) { merged[_key].skip = true; continue; }
    if (items[i].lv > 0) merged[_key].lv = Math.max(merged[_key].lv || 0, items[i].lv);
  }
  for (var n = 0; n < order.length; n++) {
    var it = merged[order[n]], srv = it.srv, slots = it.slots.filter(function (_x) { return _x.p > 0; });
    if (it.skip || (it.lv || 0) > 69) continue;
    if (!slots.length) continue;
    var quotes = [];
    for (var a = 0; a < slots.length; a++) {
      if (slots[a].q > 0) { for (var c = 0; c < slots[a].q; c++) quotes.push({ p: slots[a].p, q: 1, sex: slots[a].sex || '' }); }
      else quotes.push({ p: slots[a].p, q: 0, sex: slots[a].sex || '' });
    }
    quotes.sort(function (x, y) { return y.p - x.p; });
    var pool = [];
    for (var j = 0; j < rows.length; j++) {
      var r = rows[j];
      if (String(r.srv == null ? '' : r.srv).trim() !== srv) continue;
      if (_blockedDevs[String(r.dev == null ? '' : r.dev).trim()]) continue;   /* 备注含强制解锁/非常用的设备整台不参加对比 */
      var _note0 = String(r.note == null ? '' : r.note), _nb0 = false;
      for (var _nk = 0; _nk < _blockNotes.length; _nk++) if (_note0.indexOf(_blockNotes[_nk]) >= 0) { _nb0 = true; break; }
      if (_nb0) continue;   /* 备注含强制解锁/非常用不参加筛选 */
      if (/人脸|隔离|失效|被顶/.test(String(r.status == null ? '' : r.status) + String(r.iso == null ? '' : r.iso))) continue;   /* 异常账号不参加出货筛选 */
      if (it.lv > 0) { var _alv = parseInt(r.lv, 10); if (!isFinite(_alv)) _alv = 69; if (_alv > it.lv) continue; }   /* 等级要求：超过要求不匹配，无等级按69级算 */
      var _sf0 = String(r.safe == null ? '' : r.safe);
      if (_sf0.indexOf('自己解锁') >= 0 || _sf0.indexOf('无锁非常用') >= 0) continue;   /* 安全锁 自己解锁/无锁非常用 不参加出货筛选 */
      var g = Number(r.gold) || 0;
      if (g <= 0) continue;
      pool.push({ r: r, g: g, rem: g, used: false, sex: rcvSexOfLook(r.look) });
    }
    if (!pool.length) continue;
    pool.sort(function (x, y) { return x.g - y.g; });
    var hit = {};
    /* 第一步：写了数量的报价，按价从高到低各配够个数，一个号只配一次 */
    var _sameMode = !!it.same;
    for (var k = 0; k < quotes.length; k++) {
      if (quotes[k].q <= 0) continue;
      var need = quotes[k].p * 10000, pick = null;
      var _pl = pool.slice();
      _pl.sort(function (x, y) { return _sameMode ? ((x.rem || 0) - (y.rem || 0)) : (x.g - y.g); });
      if (O.pickMode === 'max') _pl.reverse();   /* max=先配最大的号 */
      for (var m = 0; m < _pl.length; m++) {
        var _av = _sameMode ? (_pl[m].rem || 0) : _pl[m].g;
        if (!_sameMode && _pl[m].used) continue;
        var _pass = O.strictPrice ? (_av > need) : (_av >= need);
        if (!_pass) continue;
        if (quotes[k].sex && _pl[m].sex !== quotes[k].sex) continue;   /* 精准：指定男女只配对应性别 */
        pick = _pl[m]; break;                        /* min：够用就行，取最小的，把大号留给高价 */
      }
      if (!pick) continue;
      if (_sameMode) pick.rem = (pick.rem || 0) - need;   /* 一号多秒：同一号可接多单，金币按名额累扣 */
      else pick.used = true;
      hit[String(pick.r.acct) + '|' + String(pick.r.dev)] = 1;
      out.push({ id: pick.r.id, dev: pick.r.dev, acct: pick.r.acct, srv: srv, gold: pick.g, best: quotes[k].p, sex: quotes[k].sex || '',
        rn: (pick.r.nick || ''), nick: (who || ''), look: pick.r.look, lv: pick.r.lv, reqLv: (it.lv || 0), at: at || '', need: quotes.length, same: _sameMode, raw: (it.raw || '') });
    }
    /* slotMode=all：名额不限量，剩下达标的号全部出（老行为） */
    if (O.slotMode === 'all') {
      for (var z = 0; z < pool.length; z++) {
        if (pool[z].used) continue;
        var _best = 0;
        var _bsex = '';
        for (var y = 0; y < quotes.length; y++) {
          var _need = quotes[y].p * 10000;
          if (!(O.strictPrice ? (pool[z].g > _need) : (pool[z].g >= _need))) continue;
          if (quotes[y].sex && pool[z].sex !== quotes[y].sex) continue;
          _best = quotes[y].p; _bsex = quotes[y].sex || ''; break;
        }
        if (!_best) continue;
        pool[z].used = true;
        out.push({ id: pool[z].r.id, dev: pool[z].r.dev, acct: pool[z].r.acct, srv: srv, gold: pool[z].g, best: _best, sex: _bsex, rn: (pool[z].r.nick || ''),
          nick: (who || ''), look: pool[z].r.look, lv: pool[z].r.lv, reqLv: (it.lv || 0), at: at || '', need: quotes.length, same: !!it.same, raw: (it.raw || '') });
      }
    }
    /* slot 模式：每个价都是一个名额（qn 默认 1），上面已一价配一个号；没配到的名额不出，其余号不再补出 */
  }
  out.sort(function (a, b) { return b.gold - a.gold; });
  return out;
}
function nowHM() {
  var d = new Date();
  return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
}
function sp(n) {
  var o = '', f = Math.floor(n / 2), h = n - f * 2, i;
  for (i = 0; i < f; i++) o += '\u3000';
  if (h > 0) o += ' ';
  return o;
}
function padR2(s, w) { var d = w - dw(s); return d > 0 ? s + sp(d) : s; }
function padL2(s, w) { var d = w - dw(s); return d > 0 ? sp(d) + s : s; }
function nickMask(n) {
  n = String(n == null ? '' : n);
  if (!n) return '';
  if (n.length <= 1) return n;
  var keep = Math.ceil(n.length / 2), o = '', i;
  for (i = 0; i < n.length; i++) o += i < keep ? n.charAt(i) : '*';
  return o;
}
function acctMask(a) {
  a = String(a == null ? '' : a);
  if (a.length <= 5) return a;
  return a.slice(0, 5) + '****';
}
function rcvHeadLine(res) {
  var head = '可出货 ' + res.hits.length + ' 条';
  if (res.who) head += ' · ' + res.who;
  if (res.time) head += ' · ' + res.time;
  if (res.ratio) head += ' · 比例：' + res.ratio;
  return head;
}
function rcvTextOut(res) {
  var L = [], head = '以下区有货 ' + res.hits.length + ' 条';
  if (res.who) head += ' · ' + res.who;
  L.push(head);
  if (res.time) L.push('时间：' + res.time);
  if (res.ratio) L.push('比例：' + res.ratio);
  L.push('');
  if (!res.hits.length) { L.push('没有达标的账号'); return L.join('\n'); }
  var H = res.hits;
  for (var i = 0; i < H.length; i++) {
    var h = H[i];
    var gw = Math.round((h.gold || 0) / 10000 * 100) / 100;
    L.push((i + 1) + '. ' + String(h.srv) + '　收货' + h.best + 'w' + ((h.sex === '男' || h.sex === '女') ? ' ' + h.sex : '') + (h.reqLv > 0 ? ' ' + h.reqLv + '级' : ''));
    L.push('   金币库存 ' + gw + 'w');
    if (i < H.length - 1) L.push('');
  }
  return L.join('\n');
}
/* 按收购人聚合：一个人一张卡，卡上有独立复制按钮 */
var RCV_WX_SVG = '<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path fill="currentColor" d="M9.1 3.6C5 3.6 1.7 6.4 1.7 9.8c0 1.9 1.1 3.6 2.9 4.7l-.8 2.5 2.9-1.4c.7.2 1.5.3 2.3.3h.5c-.15-.45-.23-.93-.23-1.43 0-3.02 2.98-5.47 6.66-5.47h.5C15.8 6.05 12.75 3.6 9.1 3.6zM6.5 6.4a1.05 1.05 0 110 2.1 1.05 1.05 0 010-2.1zm5.2 0a1.05 1.05 0 110 2.1 1.05 1.05 0 010-2.1z"/><path fill="currentColor" d="M16.1 8.9c-3.4 0-6.15 2.25-6.15 5.02 0 2.77 2.75 5.02 6.15 5.02.72 0 1.42-.1 2.05-.3l2.35 1.16-.65-2.1c1.55-.9 2.5-2.32 2.5-3.78 0-2.77-2.75-5.02-6.25-5.02zm-2.2 2.7a.95.95 0 110 1.9.95.95 0 010-1.9zm4.5 0a.95.95 0 110 1.9.95.95 0 010-1.9z"/></svg>';
function rcvWxOf(s) {
  s = String(s || '');
  var m = s.match(/(?:微信号|微信|weixin|wx号|wx|vx|v信|薇信|威信)\s*[:：]?\s*([A-Za-z0-9_\-]{4,25})/i);
  if (m) return m[1];
  m = s.match(/[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}/);
  if (m) return m[0];
  m = s.match(/(?:^|[\s，,、:：|])([A-Za-z][A-Za-z0-9_\-]{4,19})(?=$|[\s，,。、;；|])/);
  if (m && /[0-9_]/.test(m[1])) return m[1];
  return '';
}
function rcvGroups(res) {
  var H = (res.hits || []).slice();
  var map = {}, order = [], i;
  for (i = 0; i < H.length; i++) {
    var k = String(H[i].nick || res.who || '未署名');
    if (!map[k]) { map[k] = { who: k, items: [], tot: 0, wx: '' }; order.push(k); }
    map[k].items.push(H[i]);
    map[k].tot += (H[i].best || 0);
    if (!map[k].wx) map[k].wx = rcvWxOf(H[i].raw);
  }
  var arr = [];
  for (i = 0; i < order.length; i++) arr.push(map[order[i]]);
  var sm = S._rcvSort || '';
  if (sm === 'desc') arr.sort(function (a, b) { return b.tot - a.tot; });
  else if (sm === 'asc') arr.sort(function (a, b) { return a.tot - b.tot; });
  for (i = 0; i < arr.length; i++) {
    arr[i].items.sort(function (a, b) { return (b.gold || 0) - (a.gold || 0); });
    arr[i].n = arr[i].items.length;
  }
  return arr;
}
function rcvGroupText(res, g) {
  var L = [], i;
  L.push(g.who + (g.wx ? ' 微信 ' + g.wx : '') + ' 可出 ' + g.n + ' 条 · 合计 ' + (Math.round(g.tot * 100) / 100) + 'w');
  if (res.time) L.push('时间：' + res.time);
  if (res.ratio) L.push('比例：' + res.ratio);
  L.push('');
  for (i = 0; i < g.items.length; i++) {
    var h = g.items[i];
    var gw = Math.round((h.gold || 0) / 10000 * 100) / 100;
    L.push((i + 1) + '. ' + String(h.srv) + '　收货' + h.best + 'w' + ((h.sex === '男' || h.sex === '女') ? ' ' + h.sex : '') + (h.reqLv > 0 ? ' ' + h.reqLv + '级' : ''));
    L.push('   金币库存 ' + gw + 'w');
    if (i < g.items.length - 1) L.push('');
  }
  return L.join('\n');
}
function rcvHTML(res) {
  var G = rcvGroups(res), tot = 0, cnt = 0, i, j;
  for (i = 0; i < G.length; i++) { tot += G[i].tot; cnt += G[i].n; }
  var sm = S._rcvSort || '';
  var st = sm === 'desc' ? '合计金额：从高到低 ↓' : (sm === 'asc' ? '合计金额：从低到高 ↑' : '合计金额排序');
  var h = '<div class="rcv-res rcvx-card">';
  h += '<div class="rcvx-head">';
  h += '<span class="rcvx-name">' + esc(res.who || '收货比对') + '</span>';
  if (res.time) h += '<span class="rcvx-time">' + esc(res.time) + '</span>';
  h += '<span class="rcvx-tot">可出 ' + cnt + ' 条 · ' + G.length + ' 人 · 合计 ' + (Math.round(tot * 100) / 100) + 'w</span>';
  h += '</div>';
  h += '<div class="rcvx-sortrow"><span class="rcvx-sort" data-rcvsort="1">' + st + '</span></div>';
  if (!cnt) { h += '<div class="rcv-empty">没有达标的账号</div></div>'; return h; }
  for (i = 0; i < G.length; i++) {
    var g = G[i];
    h += '<div class="rcvx-grp">';
    h += '<div class="rcvx-grp-hd">' +
      '<span class="rcvx-grp-name">' + esc(g.who) + '</span>' +
      (g.wx ? '<span class="rcvx-grp-wx">' + esc(g.wx) + '</span>' : '') +
      '<button class="rcvx-grp-cp" data-rcvcopy="' + i + '" type="button">复制</button>' +
      '<button class="rcvx-wxico" data-rcvwx="' + i + '" type="button" title="复制微信号">' + RCV_WX_SVG + '</button>' +
      '<span class="rcvx-grp-n">' + g.n + ' 条 · ' + (Math.round(g.tot * 100) / 100) + 'w</span>' +
      '</div>';
    for (j = 0; j < g.items.length; j++) {
      var o = g.items[j];
      var gw = Math.round((o.gold || 0) / 10000 * 100) / 100;
      h += '<div class="rcv-it rcvx-hit">';
      h += '<span class="rcvx-idx">' + (j + 1) + '.</span>';
      h += '<span class="rcvx-srv">' + esc(o.srv) + '</span>';
      h += '<span class="rcvx-amt">收货' + esc(o.best) + 'w' + ((o.sex === '男' || o.sex === '女') ? ' ' + esc(o.sex) : '') + (o.reqLv > 0 ? ' ' + esc(o.reqLv) + '级' : '') + '</span>';
      h += '<span class="rcvx-dev">设备 ' + esc(o.dev == null ? '?' : o.dev) + '</span>';
      h += '<span class="rcvx-gold">金币 ' + esc(gw) + 'w</span>';
      h += '<button class="rcv-a rcvx-acct" data-recvopen="' + esc(o.id) + '">' + esc(acctMask(o.acct)) + '</button>';
      var _gsex = goldGender(o.look);
      if (_gsex) h += '<span class="rcvx-sex">' + esc(_gsex) + '</span>';
      h += '</div>';
    }
    h += '</div>';
  }
  h += '</div>';
  return h;
}

/* ---------------- 双击金币改数值 ---------------- */
function findRow(id) {
  for (var i = 0; i < S.rows.length; i++) if (String(S.rows[i].id) === String(id)) return S.rows[i];
  return null;
}
function showGoldEdit(id) {
  var r = findRow(id);
  if (!r) return;
  var old = document.getElementById('ged');
  if (old) old.remove();
  var cur = (Math.round((r.gold || 0) / 100) / 100).toFixed(2);
  var d = document.createElement('div');
  d.id = 'ged';
  d.className = 'cfm';
  d.innerHTML = '<div class="cfm-card">' +
    '<div class="cfm-t">修改金币</div>' +
    '<div class="cfm-m">' + (zoneOf(r) ? esc(zoneOf(r)) + ' · ' : '') + '#' + esc(r.dev) + '\n' + esc(r.acct || '') + '</div>' +
    '<div class="ged-row"><input id="gedIn" class="ged-in" type="number" step="0.01" inputmode="decimal" value="' + cur + '"><span class="ged-u">万</span></div>' +
    '<div class="cfm-btns"><button class="cfm-b cancel" id="gedNo">取消</button>' +
    '<button class="cfm-b" id="gedYes">保存</button></div></div>';
  document.body.appendChild(d);
  requestAnimationFrame(function () { d.classList.add('on'); });
  var inp = d.querySelector('#gedIn');
  setTimeout(function () { try { inp.focus(); inp.select(); } catch (e) {} }, 120);
  d.addEventListener('click', function (ev) {
    var t = ev.target;
    if (t.id === 'gedNo' || t === d) { d.remove(); return; }
    if (t.id === 'gedYes') {
      var v = parseFloat(inp.value);
      if (!isFinite(v) || v < 0) { toast('填个数字'); return; }
      d.remove();
      saveGold(id, v);
    }
  });
}
function saveGold(id, wan) {
  loading(true, '正在保存金币…');
  setTimeout(function () {
    try {
      if (!S.token) login();
      var path = '/user/admin/operate/data/v2/editData';
      var body = { ProjectName: '梦幻西游手游', Ids: [String(id)],
        Data: { '金币': { value: Math.round(wan * 10000), valueType: '数字' } } };
      var r;
      try { r = postJSON(path, body); }
      catch (e1) {
        if (/token|登录|401|403|失效/i.test(String(e1.message))) {
          mgToken(''); login(); r = postJSON(path, body);
        } else { throw e1; }
      }
      if (r.code !== 200) throw new Error(r.msg || ('code=' + r.code));
      var row = findRow(id);
      if (row) row.gold = Math.round(wan * 10000);
      saveCache();
      render();
      if ($('sheet') && $('sheet').classList.contains('on') && $('sheet').getAttribute('data-sid') === String(id)) openSheet(id);
      if ($('vOut') && VQ.txt) { try { vRun(VQ.txt); } catch (e2) {} }
      toast('金币已改为 ' + w(Math.round(wan * 10000)) + 'w');
    } catch (e) {
      toast('保存失败：' + e.message);
    } finally { loading(false); }
  }, 50);
}

function viewRecv() {
  var h = '<div class="rcvx">';
  h += ralBlock();
  h += '<div class="rcvx-banner"><img class="rcvx-caishen" src="caishen.png" alt="">' +
       '<span class="j1">八</span><span class="j2">方</span><span class="j3">来</span><span class="j4">财</span></div>';
  h += '<div class="rcvx-box">';
  h += '<div class="rcv-bar"><span class="rcvx-title">出货助手</span>' +
    '<span class="rcv-tools"><button class="mini-btn rcvx-mini" id="rcvLearn">学习</button>' +
    '<button class="mini-btn rcvx-mini" id="rcvPaste">粘贴</button>' +
    '<button class="mini-btn rcvx-mini red" id="rcvClear">清空</button></span></div>';
  h += '<textarea id="rcvText" class="rcv-ta" placeholder="把群里的收货消息整段粘进来">' + esc(S.recvText || '') + '</textarea>';
  h += '</div>';
  h += '<div class="rcvx-box rcvx-line"><span class="rcvx-k">收购人</span>' +
    '<input id="rcvWho" class="rcv-in rcvx-in" placeholder="昵称（选填）" value="' + esc(S.recvWho || '') + '"></div>';
  h += '<button class="btn rcvx-go" id="rcvRun">解析并比对</button>';
  h += '<div class="rcvx-box rcvx-line"><span class="rcvx-k">比例</span>' +
    '<input id="rcvRatio" class="rcv-in rcvx-in" placeholder="自定义，跟在时间后面" value="' + esc(S.recvRatio || '') + '"></div>';
  var _totw = 0;
  if (S._recv && S._recv.hits) for (var _ti = 0; _ti < S._recv.hits.length; _ti++) _totw += (S._recv.hits[_ti].best || 0);
  h += '<div class="rcvx-box rcvx-line rcvx-totrow"><span class="rcvx-k">可出货总额</span>' +
    '<b class="rcvx-total">' + (S._recv ? (Math.round(_totw * 100) / 100) + 'w' : '') + '</b></div>';
  var _rr = rcvRules(), _rl = [];
  if ((_rr.pre || []).length) _rl.push('前缀 ' + (_rr.pre || []).length);
  if ((_rr.sep || []).length) _rl.push('分隔符 ' + (_rr.sep || []).length);
  if ((_rr.unit || []).length) _rl.push('单位 ' + (_rr.unit || []).length);
  if ((_rr.qty || []).length) _rl.push('数量 ' + (_rr.qty || []).length);
  if ((_rr.skip || []).length) _rl.push('忽略 ' + (_rr.skip || []).length);
  h += '<div class="rcv-samp rcvx-samp" data-rcvsamp="1">已记住规则 ' + _rl.length + ' 类' +
    (_rl.length ? ' · ' + _rl.join(' · ') : ' · 点这教我') + ' ›</div>';
  if (S._recv) {
    h += '<div class="rcvx-sec">解析 ' + (S._recv.zones || S._recv.items.length) + ' 个区 · 可出 ' + S._recv.hits.length + ' 条</div>';
    h += rcvHTML(S._recv);
    h += '<button class="btn rcvx-copy" id="rcvCopy">复制结果</button>';
  }
  h += '</div>';
  return h;
}
/* ---------------- 渲染 ---------------- */
function render() {
  var v = $('view');
  var top = v.scrollTop;
  if (S.tab === 'gold') v.innerHTML = viewGold();
  else if (S.tab === 'stat') v.innerHTML = viewStat();
  else if (S.tab === 'dev') v.innerHTML = viewDev();
  else if (S.tab === 'recv') v.innerHTML = viewRecv();
  else v.innerHTML = viewMe();
  try { if (typeof drawSheet === 'function') drawSheet(); } catch (e) { }

  document.body.classList.toggle('recv-skin', S.tab === 'recv');
  /* 时效筛选层只属于收货页：切到别的页立刻收掉，并保证遮罩与弹层状态一致 */
  if ($('sheet').getAttribute('data-kind') === 'recw' && S.tab !== 'recv') {
    $('sheet').classList.remove('on');
    $('sheet').removeAttribute('data-kind');
  }
  $('sheetMask').classList.toggle('on', $('sheet').classList.contains('on'));
  if (S.tab === 'recv' && Date.now() - (window.__ruleTs || 0) > 5000) {
    window.__ruleTs = Date.now();
    try { rcvSyncRules(true); } catch (e) {}
  }
  $('pageTitle').textContent = TAB_META[S.tab][0];
  var _rwEl = $('recvWin');
  if (_rwEl) {
    if (S.tab === 'recv') {
      if (!(document.activeElement && document.activeElement.id === 'ralRatio')) {
        _rwEl.innerHTML = ratioHtml();
      }
      _rwEl.style.display = '';
    } else { _rwEl.innerHTML = ''; _rwEl.style.display = 'none'; }
  }
  $('btnCols').style.display = (S.tab === 'gold' || S.tab === 'stat') ? '' : 'none';
  var subs = {
    gold: S.rows.length ? (S.rows.length + ' 个账号 · ' + (S.stamp ? new Date(S.stamp).toLocaleTimeString() : '')) : '未连接',
    stat: '按区服汇总',
    dev: (function () {
      var n = 0;
      for (var k in (S.devs || {})) n++;
      return n ? ('设备台账 · ' + n + ' 台 · ' + (WSC.ok ? '已连接' : '重连中')) : (WSC.ok ? '取设备清单…' : '设备通道未连接');
    })(),
    recv: (S._recv ? ('解析 ' + (S._recv.zones || S._recv.items.length) + ' 区 · 可出 ' + S._recv.hits.length + ' 条') : '粘贴收货广告后比对'),
    me: '账号 · 外观 · 广告'
  };
  if (S.tab === 'gold' && S.rows.length) {
    $('pageSub').innerHTML = (masked('hp_acct') ? '＊＊＊' : S.rows.length) + ' 个账号 · ' +
      (S.stamp ? new Date(S.stamp).toLocaleTimeString() : '') + eyeHtml('hp_acct');
  } else {
    $('pageSub').textContent = subs[S.tab] || '';
  }
  if (S.tab === 'gold' && top) v.scrollTop = Math.min(top, v.scrollHeight);
  var _bar = document.querySelector('.dv-bar');
  if (_bar && S.dvBarX) _bar.scrollLeft = S.dvBarX;
  document.querySelectorAll('.tab').forEach(function (t) {
    t.classList.toggle('active', t.dataset.tab === S.tab);
  });
}

/* ---------------- 刷新数据 ---------------- */
var busy = false;
function refresh(silent) {
  if (busy) return;
  busy = true;
  $('btnRefresh').classList.add('spin');
  if (!silent) loading(true, '连接后台…');
  setTimeout(function () {
    try {
      if (!S.token) login();
      loading(true, '拉取账号数据…');
      var res;
      try { res = fetchAll(); }
      catch (e1) {
        if (/token|登录|401|403|失效/i.test(String(e1.message))) {
          mgToken('');
          login();
          res = fetchAll();
        } else if (/网络错误|空响应|请求超时/.test(String(e1.message || ''))) {
          /* 偶发网络抖动：重新登录再拉一次 */
          mgToken('');
          login();
          res = fetchAll();
        } else { throw e1; }
      }
      S.rows = res.rows;
      S.stamp = Date.now();
      saveCache();
      if (SHEET && S.tab === 'recv') { try { drawSheet(); } catch (e) {} } else { render(); }
      /* 区名补全放到首屏之后，不再挡着列表出来 */
      if (!S.zoneMap || !Object.keys(S.zoneMap).length) {
        setTimeout(function () {
          try { S.zoneMap = fetchZoneMap(); saveCache(); render(); } catch (e) {}
        }, 1200);
      }
      if (S.token) setTimeout(devWsConnect, 200);
      if (!silent) toast('已更新 ' + S.rows.length + ' 条');
    } catch (e) {
      toast('失败：' + e.message);
    } finally {
      loading(false);
      $('btnRefresh').classList.remove('spin');
      busy = false;
    }
  }, 0);
}

/* ---------------- 列显示设置 ---------------- */
function colInit() {
  var m = {};
  FIELD_LIST.forEach(function (f) { m[f.k] = DEFAULT_OFF.indexOf(f.k) < 0; });
  try {
    var raw = localStorage.getItem(LS.cols);
    if (raw) {
      var list = JSON.parse(raw);
      if (list && list.length) {
        m = {};
        FIELD_LIST.forEach(function (f) { m[f.k] = list.indexOf(f.k) >= 0; });
      }
    }
  } catch (e) { }
  S.cols = m;
}
function saveCols() {
  var arr = FIELD_LIST.filter(function (f) { return S.cols[f.k]; }).map(function (f) { return f.k; });
  try { localStorage.setItem(LS.cols, JSON.stringify(arr)); } catch (e) { }
}
function openCols() {
  var TICK = '<svg viewBox="0 0 24 24"><path d="M5 12.5 10 17.5 19 7"/></svg>';
  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-title">显示字段 <span>' + FIELD_LIST.filter(function (f) { return S.cols[f.k]; }).length + '/' + FIELD_LIST.length + '</span></div>';
  h += FIELD_LIST.map(function (f) {
    return '<div class="colrow' + (S.cols[f.k] ? ' on' : '') + '" data-k="' + esc(f.k) + '">' +
      '<span class="cbox">' + TICK + '</span><span class="cname">' + esc(f.k) + '</span></div>';
  }).join('');
  h += '<div class="btn-row"><button class="btn ghost" id="colAll">全选</button>' +
    '<button class="btn ghost" id="colDef">恢复默认</button></div>';
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
}

/* ---------------- 详情 Sheet ---------------- */
function openSheet(id) {
  var _vp = document.querySelector('.vpanel'); if (_vp) { _vp.setAttribute('data-keep','1'); _vp.style.display = 'none'; }
  var r = null;
  for (var i = 0; i < S.rows.length; i++) if (String(S.rows[i].id) === String(id)) { r = S.rows[i]; break; }
  if (!r) return;
  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-bar"><div class="sh-title">' + (zoneOf(r) ? esc(zoneOf(r)) + ' ' : '') + '<span>#' + esc(r.dev) + '</span></div>' +
    '<span class="sh-act">' +
    '<button class="x-btn" data-sheetclose="1" aria-label="关闭">' +
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12"/><path d="M18 6L6 18"/></svg>' +
    '</button>' +
    '<button class="del-btn" data-del="' + esc(r.id) + '" aria-label="删除">' +
    '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M4 7h16"/><path d="M9.5 7V4.8h5V7"/><path d="M6.5 7l.9 12.2h9.2L17.5 7"/><path d="M10.2 10.6v5.8"/><path d="M13.8 10.6v5.8"/></svg>' +
    '</button></span></div>';
  FIELD_LIST.forEach(function (f) {
    if (!S.cols[f.k]) return;
    if (f.kind === 'bag') {
      if (r.bag && r.bag.length) {
        h += '<div class="kv" style="display:block"><span class="kk">仓库（' + r.bag.length + '）</span>';
        h += '<div class="bag">';
        for (var b = 0; b < r.bag.length; b++) {
          var it = r.bag[b];
          h += '<div class="bagcell"><div class="imgbox">' +
            (it.img ? '<img src="' + esc(it.img) + '" onerror="this.style.display=\'none\'">' : '') +
            '</div><div class="nm">' + esc(it.n || '物品') + '</div>' +
            '<div class="qt">×' + esc(it.q) + '</div></div>';
        }
        h += '</div></div>';
      } else if (r.nb) {
        h += '<div class="kv"><span class="kk">仓库</span><span class="vv">有道具（刷新后查看）</span></div>';
      }
      return;
    }
    var val = r[f.g];
    if (f.kind === 'w') val = w(val) + ' w';
    if (val == null || val === '' || val === 'None') return;
    var hi = (f.g === 'dev' || f.g === 'srv' || f.g === 'nick' || f.g === 'gold');
    if (f.g === 'gold') {
      h += '<div class="kv"><span class="kk">' + esc(f.k) + '</span><span class="vv hi" data-goldrow="' + esc(r.id) + '">' + esc(val) + '</span></div>';
      return;
    }
    h += '<div class="kv"><span class="kk">' + esc(f.k) + '</span><span class="vv' + (hi ? ' hi' : '') + '">' + esc(val) + '</span></div>';
  });
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').setAttribute('data-sid', String(r.id));
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
}
function closeSheet() {
  $('sheet').classList.remove('on');
  $('sheetMask').classList.remove('on');
  /* 从语音助手结果点进来的二级卡片，关掉后把语音面板原样还回来 */
  var vp = document.getElementById('vPanel');
  if (vp && vp.getAttribute('data-keep')) { vp.removeAttribute('data-keep'); vp.style.display = ''; }
}

/* ---------------- 确认框 ---------------- */
function showConfirm(title, msg, okText, cb) {
  var old = document.getElementById('cfm');
  if (old) old.remove();
  var d = document.createElement('div');
  d.id = 'cfm';
  d.className = 'cfm';
  d.innerHTML = '<div class="cfm-card">' +
    '<div class="cfm-t">' + esc(title) + '</div>' +
    '<div class="cfm-m">' + esc(msg) + '</div>' +
    '<div class="cfm-btns">' +
    '<button class="cfm-b cancel" id="cfmNo">取消</button>' +
    '<button class="cfm-b danger" id="cfmYes">' + esc(okText) + '</button>' +
    '</div></div>';
  document.body.appendChild(d);
  requestAnimationFrame(function () { d.classList.add('on'); });
  d.addEventListener('click', function (ev) {
    var t = ev.target;
    if (t.id === 'cfmYes') { d.remove(); cb(); return; }
    if (t.id === 'cfmNo' || t === d) { d.remove(); }
  });
}

/* ---------------- 删除（同步云控后台） ---------------- */
function doDelete(id) {
  loading(true, '正在删除…');
  setTimeout(function () {
    try {
      if (!S.token) login();
      var path = '/user/admin/operate/data/v2/deleteProjectDataByIds';
      var body = { ids: [String(id)], ProjectName: '梦幻西游手游' };
      var r;
      try {
        r = postJSON(path, body);
      } catch (e1) {
        if (/token|登录|401|403|失效/i.test(String(e1.message))) {
          mgToken('');
          login();
          r = postJSON(path, body);
        } else { throw e1; }
      }
      if (r.code !== 200) throw new Error(r.msg || ('code=' + r.code));
      S.rows = S.rows.filter(function (x) { return String(x.id) !== String(id); });
      saveCache();
      closeSheet();
      render();
      toast('已删除，已同步后台');
    } catch (e) {
      toast('删除失败：' + e.message);
    } finally {
      loading(false);
    }
  }, 50);
}



/* ---------------- 事件 ---------------- */
function bindEvents() {
  document.querySelectorAll('.tab').forEach(function (t) {
    t.addEventListener('click', function () {
      var tab = t.dataset.tab;
      if (tab === S.tab) { $('view').scrollTop = 0; return; }
      try { closeSheet(); } catch (e) {}
      S.tab = tab;
      $('view').scrollTop = 0;
      if (tab === 'dev') { devWsConnect(); if (!S.devs) toast('正在取设备清单…'); }
      render();
    });
  });

  $('btnRefresh').addEventListener('click', function () { refresh(false); });
  $('btnCols').addEventListener('click', openCols);
  $('sheetMask').addEventListener('click', closeSheet);

  $('sheet').addEventListener('click', function (ev) {
    var t = ev.target;
    var sgn = t.closest ? t.closest('[data-goldrow]') : null;
    if (sgn) {
      var sgid = sgn.dataset.goldrow, snow = Date.now();
      if (S._gsId === sgid && snow - (S._gsT || 0) < 650) {
        S._gsT = 0; S._gsId = '';
        showGoldEdit(sgid);
      } else {
        S._gsT = snow; S._gsId = sgid;
        toast('再点一下修改金币');
      }
      return;
    }
    if (t.id === 'asstMic') {
      asstHoldStart();
      var _mb = t;
      var _up = function () {
        document.removeEventListener('pointerup', _up);
        document.removeEventListener('pointercancel', _up);
        document.removeEventListener('touchend', _up);
        asstHoldStop();
      };
      document.addEventListener('pointerup', _up);
      document.addEventListener('pointercancel', _up);
      document.addEventListener('touchend', _up);
      return;
    }
    if (t.id === 'asstGo') {
      var _ai0 = $('asstIn');
      asstAsk(_ai0 ? _ai0.value : '');
      return;
    }
    var _aq = t.closest ? t.closest('[data-asstq]') : null;
    if (_aq) {
      var _av = _aq.dataset.asstq;
      var _ain = $('asstIn');
      if (_ain) _ain.value = _av;
      asstAsk(_av);
      return;
    }
    var _aa = t.closest ? t.closest('[data-asstact]') : null;
    if (_aa) {
      asstAct(_aa.dataset.asstact);
      return;
    }
    if (t.id === 'ruleSave') {
      ev.stopPropagation();
      var ta0 = $('ruleTa');
      var txt0 = ta0 ? ta0.value : '';
      if (!String(txt0).trim()) { toast('先写一句规则'); return; }
      if (aiReady()) {
        loading(true, '豆包正在读你的描述…');
        setTimeout(function () {
          var got = 0, ok = true;
          try { got = rcvAiLearn(txt0); }
          catch (e) { ok = false; got = rcvLearnDesc(txt0); }
          loading(false);
          showSampSheet();
          render();
          if (!ok) toast('豆包没连上，先按本地规则记了 ' + got + ' 条');
          else toast(got ? ('豆包记住了 ' + got + ' 条') : '豆包没提炼出新规则');
        }, 50);
        return;
      }
      var added0 = rcvLearnDesc(txt0);
      showSampSheet();
      render();
      toast(added0 ? ('记住了 ' + added0 + ' 条') : '没看懂，换个说法试试');
      return;
    }
    var rdel = t.closest ? t.closest('[data-ruledel]') : null;
    if (rdel) {
      ev.stopPropagation();
      rcvDescDrop(parseInt(rdel.dataset.ruledel, 10));
      showSampSheet();
      render();
      toast('已删除该条');
      return;
    }
    if (t.id === 'sampClear') {
      rcvDescClear();
      closeSheet();
      render();
      toast('规则已清空');
      return;
    }
    var dops = t.closest ? t.closest('[data-dvop]') : null;
    if (dops) { devSendOp(dops.dataset.dvop, dops.dataset.key); return; }
    if (t.id === 'pwOk') { pwSubmit(); return; }
    if (t.id === 'pwCancel') { PW_PENDING = null; closeSheet(); return; }
    var pww = t.closest ? t.closest('[data-pwwatch]') : null;
    if (pww) {
      var pi = $('pwInput');
      if (pi) {
        var showNow = pi.type === 'password';
        pi.type = showNow ? 'text' : 'password';
        pww.innerHTML = showNow ? EYE_OFF_SVG : EYE_OPEN_SVG;
      }
      return;
    }
    var scl = t.closest ? t.closest('[data-sheetclose]') : null;
    if (scl) { closeSheet(); return; }
    var del = t.closest ? t.closest('[data-del]') : null;
    if (del) {
      var did = del.dataset.del;
      var row = null;
      for (var i = 0; i < S.rows.length; i++) if (String(S.rows[i].id) === String(did)) { row = S.rows[i]; break; }
      if (!row) return;
      showConfirm('删除这条数据？',
        (zoneOf(row) ? zoneOf(row) + ' ' : '') + '#' + row.dev + '\n' + (row.acct || '') +
        '\n\n会同时从云控后台删除，删掉就找不回来了', '删除', function () { doDelete(did); });
      return;
    }
    var cr = t.closest ? t.closest('.colrow') : null;
    if (cr) {
      var k = cr.dataset.k;
      S.cols[k] = !S.cols[k];
      cr.classList.toggle('on', !!S.cols[k]);
      saveCols();
      var st = $('sheet').querySelector('.sh-title span');
      if (st) st.textContent = FIELD_LIST.filter(function (f) { return S.cols[f.k]; }).length + '/' + FIELD_LIST.length;
      return;
    }
    if (t.id === 'colAll') {
      FIELD_LIST.forEach(function (f) { S.cols[f.k] = true; });
      saveCols(); openCols(); return;
    }
    if (t.id === 'colDef') {
      FIELD_LIST.forEach(function (f) { S.cols[f.k] = DEFAULT_OFF.indexOf(f.k) < 0; });
      saveCols(); openCols(); return;
    }
    /* ---- 分区统计：区服选择 ---- */
    var sp = t.closest ? t.closest('[data-srvpick]') : null;
    if (sp) {
      var nm = sp.dataset.srvpick;
      var names = groupStat().map(function (g) { return g.name; });
      if (S.pickSrv === null) {
        S.pickSrv = names.filter(function (x) { return x !== nm; });
      } else {
        var idx = S.pickSrv.indexOf(nm);
        if (idx >= 0) S.pickSrv.splice(idx, 1); else S.pickSrv.push(nm);
      }
      savePick();
      repaintSrvList();
      return;
    }
    var pk = t.closest ? t.closest('[data-pick]') : null;
    if (pk) {
      var names2 = groupStat().map(function (g) { return g.name; });
      var mode = pk.dataset.pick;
      if (mode === 'sortName' || mode === 'sortGold') {
        S.pickSort = (mode === 'sortGold') ? 'gold' : 'name';
        localStorage.setItem('mg_picksort', S.pickSort);
        var bs = $('sheet').querySelectorAll('[data-pick="sortName"],[data-pick="sortGold"]');
        for (var bi = 0; bi < bs.length; bi++) {
          var isG = bs[bi].dataset.pick === 'sortGold';
          bs[bi].classList.toggle('active', isG === (S.pickSort === 'gold'));
        }
        repaintSrvList();
        return;
      }
      if (mode === 'all') S.pickSrv = null;
      else if (mode === 'none') S.pickSrv = [];
      else {
        var on = {};
        if (S.pickSrv === null) S.pickSrv = names2.slice();
        for (var q1 = 0; q1 < S.pickSrv.length; q1++) on[S.pickSrv[q1]] = 1;
        S.pickSrv = names2.filter(function (x) { return !on[x]; });
      }
      savePick();
      repaintSrvList();
      return;
    }
    if (t.id === 'srvDone') { closeSheet(); render(); return; }
    var dk = t.closest ? t.closest('.drakv') : null;
    if (dk) { openSheet(dk.dataset.id); return; }
  });

  $('sheet').addEventListener('input', function (ev) {
    if (ev.target.id === 'srvQ') {
      clearTimeout(window._sqT);
      window._sqT = setTimeout(function () {
        var box = $('sheet').querySelector('.srvlist');
        var i2 = $('srvQ');
        if (box) box.innerHTML = srvListHtml(i2 ? i2.value : '');
      }, 150);
    }
    if (ev.target.id === 'pwInput') { var tp = $('pwTip'); if (tp) tp.textContent = ''; }
  });

  $('sheet').addEventListener('keydown', function (ev) {
    if (ev.target.id === 'pwInput' && (ev.key === 'Enter' || ev.keyCode === 13)) { pwSubmit(); }
  });

  var view = $('view');
  var inputTimer = null;

  /* 记住设备工具栏的横向滚动位置（重渲染后不跳回最左） */
  document.addEventListener('scroll', function (ev) {
    var el = ev.target;
    if (el && el.classList && el.classList.contains('dv-bar')) S.dvBarX = el.scrollLeft;
  }, true);

  view.addEventListener('click', function (ev) {
    var t = ev.target;
    var act0 = document.activeElement;
    if (act0 && act0.tagName === 'INPUT' && act0 !== t) { try { act0.blur(); } catch (e0) {} }
    /* 收货结果里点账号 → 打开这个号的详情（方便出货后改金币） */
    var ra = t.closest ? t.closest('[data-recvopen]') : null;
    if (ra) { openSheet(ra.dataset.recvopen); return; }
    /* 金币数字：双击改数值（单击提示一下，不打开详情） */
    var gn = t.closest ? t.closest('[data-goldrow]') : null;
    if (gn) {
      var gid = gn.dataset.goldrow, now = Date.now();
      if (S._gtId === gid && now - (S._gtT || 0) < 650) {
        S._gtT = 0; S._gtId = '';
        showGoldEdit(gid);
      } else {
        S._gtT = now; S._gtId = gid;
        toast('再点一下修改金币');
      }
      return;
    }
    var item = t.closest ? t.closest('.item') : null;
    if (item) { openSheet(item.dataset.id); return; }

    /* ---- 设备台账 ---- */
    var dvn = t.closest ? t.closest('[data-dvon]') : null;
    if (dvn) {
      var want = dvn.dataset.dvon;
      S.devOn = (S.devOn === want) ? 'all' : want;
      render();
      return;
    }
    var dgb = t.closest ? t.closest('[data-devgrp]') : null;
    if (dgb) { S.devGrp = dgb.dataset.devgrp; render(); return; }
    var dsk = t.closest ? t.closest('[data-dvsel]') : null;
    if (dsk) {
      var sk = dsk.dataset.dvsel;
      if (S.devSel[sk]) delete S.devSel[sk]; else S.devSel[sk] = 1;
      dsk.classList.toggle('on', !!S.devSel[sk]);
      var rowEl = dsk.closest('.dv-row');
      if (rowEl) rowEl.classList.toggle('sel', !!S.devSel[sk]);
      var cell = document.querySelector('.hero-cell b');
      render();
      return;
    }
    var dopB = t.closest ? t.closest('[data-dvop]') : null;
    if (dopB) { ev.stopPropagation(); devSendOp(dopB.dataset.dvop, dopB.dataset.key); return; }
    var dopO = t.closest ? t.closest('[data-dvopen]') : null;
    if (dopO) { openDevDetail(dopO.dataset.dvopen); return; }
    if (t.id === 'dvAll') {
      var all = devList().filter(function (d) {
        if (S.devGrp !== '全部' && (d.grp || '未分组') !== S.devGrp) return false;
        if (S.devQ && String(d.dev) !== S.devQ) return false;
        return true;
      });
      var selN = Object.keys(S.devSel).length;
      S.devSel = {};
      if (!selN) for (var ai = 0; ai < all.length; ai++) S.devSel[all[ai].key] = 1;
      render();
      return;
    }
    if (t.id === 'dvReload') { devWsReload(); return; }
    if (t.id === 'dvStart') { devBatch(2000010, '启动脚本'); return; }
    if (t.id === 'dvStop') { devBatch(200009, '停止脚本'); return; }
    if (t.id === 'dvRestart') { devBatch(10013, '重启脚本'); return; }
    if (t.id === 'dvGrp') {
      var gids = devSelKeys(false);
      if (!gids.length) { toast('先勾选设备'); return; }
      var gn = '';
      try { gn = window.prompt('分到哪个分组？（例：苹果 / 未分组）', ''); } catch (e) { gn = ''; }
      if (gn == null) return;
      gn = String(gn).trim();
      if (!gn) { toast('分组名不能为空'); return; }
      if (devWsSend({ op: 200003, DeviceInfoList: gids, GroupName: gn })) {
        for (var gi = 0; gi < gids.length; gi++) if (S.devs[gids[gi]]) S.devs[gids[gi]].grp = gn;
        toast('已改到分组「' + gn + '」· ' + gids.length + ' 台');
        render();
      }
      return;
    }
    if (t.id === 'dvDel') {
      var dids = devSelKeys(false);
      if (!dids.length) { toast('先勾选设备'); return; }
      showConfirm('批量删除设备？',
        '将从云控后台删除勾选的 ' + dids.length + ' 台设备，删掉不可恢复', '继续', function () {
          askPassword('输入登录密码', '删除 ' + dids.length + ' 台设备属于不可恢复操作，需要验证登录密码。', '确认删除', function () {
            if (devWsSend({ op: 200007, DeviceInfoList: dids })) {
              for (var di = 0; di < dids.length; di++) { delete S.devs[dids[di]]; delete S.devSel[dids[di]]; }
              toast('已下发删除 ' + dids.length + ' 台');
              render();
            }
          });
        });
      return;
    }
    var drow = t.closest ? t.closest('.dv-row') : null;
    if (drow) { openDevDetail(drow.dataset.dvkey); return; }

    var chip = t.closest ? t.closest('.chip, .lsb') : null;
    if (chip) {
      if (chip.dataset.gsort) {
        var k = chip.dataset.gsort;
        if (S.goldSort === k) S.goldDesc = !S.goldDesc;
        else { S.goldSort = k; S.goldDesc = (k === 'gold'); }
        localStorage.setItem('mg_gsort', S.goldSort);
        localStorage.setItem('mg_gdesc', S.goldDesc ? '1' : '0');
        S.limit = 120;
        render();
        return;
      }
      if (chip.dataset.filter) {
        S.filter = chip.dataset.filter;
        localStorage.setItem(LS.filter, S.filter);
        S.limit = 120;
        render();
      } else if (chip.dataset.sort) {
        var sk = chip.dataset.sort;
        if (S.statSort === sk) S.statDesc = S.statDesc ? 0 : 1;
        else { S.statSort = sk; S.statDesc = (sk === 'name') ? 0 : 1; }
        render();
      }
      return;
    }
    var eye = t.closest ? t.closest('[data-eye]') : null;
    if (eye) {
      var eid = eye.dataset.eye;
      var einp = $(eid);
      var nowMask = !masked(eid);
      S.eyes[eid] = nowMask ? 1 : 0;
      localStorage.setItem(LS.eyes, JSON.stringify(S.eyes));
      if (einp) {
        einp.type = nowMask ? 'password' : 'text';
        eye.className = 'eye' + (nowMask ? ' on' : '');
        eye.innerHTML = nowMask ? EYE_OFF_SVG : EYE_OPEN_SVG;
      } else {
        render();
      }
      return;
    }
    var gc = t.closest ? t.closest('.hero-cell[data-gofilter]') : null;
    if (gc) {
      var f = gc.dataset.gofilter;
      S.filter = (S.filter === f) ? '全部' : f;
      localStorage.setItem(LS.filter, S.filter);
      S.limit = 120;
      render();
      if ($('view').scrollTop > 240) $('view').scrollTop = 240;
      return;
    }
    var more = t.closest ? t.closest('#more') : null;
    if (more) { S.limit += 120; render(); return; }

    var st = t.closest ? t.closest('.stat-line') : null;
    if (st) { S.snap = null; S.q = st.dataset.srv; S.tab = 'gold'; render(); return; }

    /* 收货页卡片：点区服 / 设备 跳到金币列表筛选 */
    var sa = t.closest ? t.closest('[data-ralzone]') : null;
    if (sa) { ralOpenSheet('srv', sa.getAttribute('data-ralzone'), Number(sa.getAttribute('data-ralprice') || 0)); return; }
    var sd = t.closest ? t.closest('[data-raldev]') : null;
    if (sd) { ralOpenSheet('dev', sd.getAttribute('data-raldev'), Number(sd.getAttribute('data-ralprice') || 0)); return; }
    if (t.closest ? t.closest('[data-ralclose]') : null) { ralCloseSheet(); return; }
    if (t.closest ? t.closest('[data-snapclear]') : null) { S.snap = null; S.q = ''; render(); return; }

    if (t.id === 'rcvRun') {
      var rta = $('rcvText'), rwb = $('rcvWho'), rrt = $('rcvRatio');
      S.recvText = rta ? rta.value : '';
      S.recvWho = rwb ? rwb.value : '';
      S.recvRatio = rrt ? rrt.value : '';
      localStorage.setItem(LS.rcvT, S.recvText);
      localStorage.setItem(LS.rcvW, S.recvWho);
      localStorage.setItem(LS.rcvR, S.recvRatio);
      var pr = rcvParse(S.recvText);
      if (!pr.items.length) { toast('没解析到收货条目'); return; }
      var _hit = rcvMatch(pr.items, S.recvWho, (pr.time || '')), _zn = {}, _zc = 0; for (var _i = 0; _i < pr.items.length; _i++) { var _s = String(pr.items[_i].srv || ''); if (!_zn[_s]) { _zn[_s] = 1; _zc++; } }
      S._recv = { items: pr.items, zones: _zc, hits: _hit, who: S.recvWho, time: pr.time || nowHM(), ratio: S.recvRatio };
      rcvLearn(S.recvText, S.recvWho);   /* 每解析成功一次就记一条，规则跟着更新 */
      render();
      toast('解析 ' + _zc + ' 个区 · 可出 ' + S._recv.hits.length + ' 条');
      return;
    }
    if (t.id === 'rcvClear') {
      var _ta0 = $('rcvText');
      if (_ta0) _ta0.value = '';
      S.recvText = '';
      localStorage.setItem(LS.rcvT, '');
      toast('已清空');
      return;
    }
    if (t.id === 'rcvPaste') { doPaste(); return; }
    if (t.id === 'rcvLearn') {
      var lt = $('rcvText');
      if (lt && String(lt.value).trim()) {
        S.recvText = lt.value;
        localStorage.setItem(LS.rcvT, S.recvText);
        rcvLearn(S.recvText, S.recvWho);
      }
      showSampSheet();
      return;
    }
    var rso = t.closest ? t.closest('[data-rcvsort]') : null;
    if (rso) { S._rcvSort = (S._rcvSort === 'desc') ? 'asc' : 'desc'; render(); return; }
    var rsp = t.closest ? t.closest('[data-rcvsamp]') : null;
    if (rsp) { showSampSheet(); return; }
    var gcp = t.closest ? t.closest('[data-rcvcopy]') : null;
    if (gcp) {
      if (!S._recv) return;
      var _gi = parseInt(gcp.dataset.rcvcopy, 10) || 0;
      var _G = rcvGroups(S._recv), _g = _G[_gi];
      if (!_g) return;
      var _gt = rcvGroupText(S._recv, _g);
      if (copyText(_gt)) toast('已复制 · ' + _g.who + ' ' + _g.n + ' 条');
      else showTextSheet('复制失败 · 手动复制', _gt);
      shareText(_gt);
      return;
    }
    var _rwb = t.closest ? t.closest('[data-rcvwx]') : null;
    if (_rwb) {
      if (!S._recv) return;
      var _wi = parseInt(_rwb.dataset.rcvwx, 10) || 0;
      var _WG = rcvGroups(S._recv), _wg = _WG[_wi];
      if (!_wg) return;
      var _wtxt = _wg.wx || _wg.who;
      if (copyText(_wtxt)) toast(_wg.wx ? ('已复制微信号 · ' + _wg.wx) : '没收货人微信号，已复制昵称');
      else showTextSheet('手动复制', _wtxt);
      shareText(_wtxt);
      return;
    }
    if (t.closest && t.closest('[data-recwclose]')) { closeSheet(); return; }
    var _rwb2 = t.closest ? t.closest('[data-recwin]') : null;
    if (_rwb2) { if (S.tab === 'recv') showRecvWinSheet(); return; }
    var _rws = t.closest ? t.closest('[data-recwset]') : null;
    if (_rws) {
      var _v1 = parseFloat(_rws.dataset.recwset) || 3;
      S.recvWin = _v1;
      try { localStorage.setItem('mg_recvwin', String(_v1)); } catch (e) {}
      closeSheet(); render(); return;
    }
    if (t.id === 'rwOk') {
      var _v2 = parseFloat(($('rwIn') || {}).value);
      if (_v2 > 0) { S.recvWin = _v2; try { localStorage.setItem('mg_recvwin', String(_v2)); } catch (e) {} }
      closeSheet(); render(); return;
    }
    if (t.id === 'rcvCopy') {
      if (!S._recv) return;
      var ro = rcvTextOut(S._recv);
      if (copyText(ro)) toast('已复制');
      else showTextSheet('复制失败 · 手动复制', ro);
      shareText(ro);
      return;
    }
    if (t.id === 'adGen') {
      var txt = adText(true);
      if (!txt || !adBody()) { toast('没有统计数据'); return; }
      S.adHead = $('adHead').value;
      S.adTail = $('adTail').value;
      localStorage.setItem(LS.adh, S.adHead);
      localStorage.setItem(LS.adt, S.adTail);
      var nLine = adGroups().length;
      if (copyText(txt)) toast('已生成并复制 · ' + nLine + ' 个区');
      else showTextSheet('复制失败 · 手动复制', txt);
      return;
    }
    if (t.id === 'btnAllGen') {
      var keep = S.pickSrv;
      S.pickSrv = null;
      var allTxt = adText(true);
      var allN = adGroups().length;
      var allHas = !!adBody();
      S.pickSrv = keep;
      if (!allHas) { toast('没有统计数据'); return; }
      if (copyText(allTxt)) toast('全服已生成并复制 · ' + allN + ' 个区');
      else showTextSheet('复制失败 · 手动复制', allTxt);
      return;
    }
    if (t.id === 'adCopy') {
      if (copyText(adText(false))) toast('已复制');
      else showTextSheet('复制失败 · 手动复制', adText(false));
      return;
    }
    if (t.id === 'selAll') {
      var ta = $('selText');
      if (ta) { ta.focus(); ta.select(); ta.setSelectionRange(0, ta.value.length); toast('已全选，长按点复制'); }
      return;
    }
    if (t.id === 'btnPick') { openSrvPick(''); return; }
    var dc = t.closest ? t.closest('.dev-card') : null;
    if (dc) { openDevSheet(dc.dataset.dev); return; }
    if (t.id === 'cfgSyncVRules') {
      var vu = $('cfgVRuleUrl');
      if (vu) localStorage.setItem(LSVURL, (vu.value || '').trim());
      vSyncRules(false);
      return;
    }
    if (t.id === 'cfgSyncRules') {
      var ru = $('cfgRuleUrl');
      if (ru) localStorage.setItem(LSRURL, (ru.value || '').trim());
      rcvSyncRules(false);
      return;
    }
    if (t.id === 'cfgSave') {
      var ru2 = $('cfgRuleUrl');
      if (ru2) localStorage.setItem(LSRURL, (ru2.value || '').trim());
      var vu2 = $('cfgVRuleUrl');
      if (vu2) localStorage.setItem(LSVURL, (vu2.value || '').trim());
      S.host = ($('cfgHost').value || '').trim().replace(/\/+$/, '');
      if (S.host && !/^https?:\/\//.test(S.host)) S.host = 'http://' + S.host;
      S.user = $('cfgUser').value.trim();
      S.pass = $('cfgPass').value;
      S.safe = $('cfgSafe').value.trim();
      localStorage.setItem(LS.host, S.host);
      localStorage.setItem(LS.user, S.user);
      localStorage.setItem(LS.pass, S.pass);
      localStorage.setItem(LS.safe, S.safe);
      var _ab = $('cfgArkBase'), _ak = $('cfgArkKey'), _am = $('cfgArkModel');
      if (_ab) localStorage.setItem(LSAI.base, (_ab.value || '').trim());
      if (_ak) localStorage.setItem(LSAI.key, (_ak.value || '').trim());
      if (_am) localStorage.setItem(LSAI.model, (_am.value || '').trim());
      mgToken('');
      toast('已保存，开始连接');
      refresh(false);
      return;
    }
    if (t.id === 'btnCheckUpdate') { updCheck(); return; }
    if (t.id === 'btnDoUpdate') { updDo(); return; }
    if (t.id === 'btnForceUpdate') { updForce(); return; }
    if (t.id === 'cfgClear') {
      localStorage.removeItem(LS.cache);
      S.rows = []; S.stamp = 0;
      toast('缓存已清除');
      render();
      return;
    }
    var seg = t.closest ? t.closest('#segTheme button') : null;
    if (seg) {
      S.theme = seg.dataset.th;
      localStorage.setItem(LS.theme, S.theme);
      applyTheme();
      render();
      return;
    }
  });


  view.addEventListener('input', function (ev) {
    var t = ev.target;
    if (t.id === 'rcvText') { S.recvText = t.value; localStorage.setItem(LS.rcvT, t.value); return; }
    if (t.id === 'rcvWho') { S.recvWho = t.value; localStorage.setItem(LS.rcvW, t.value); return; }
    if (t.id === 'rcvRatio') { S.recvRatio = t.value; localStorage.setItem(LS.rcvR, t.value); return; }
    if (t.id === 'search') {
      clearTimeout(inputTimer);
      inputTimer = setTimeout(function () {
        S.q = t.value; S.snap = null;
        S.limit = 120;
        var y = view.scrollTop;
        var ls = filtered();
        var lw = $('listWrap');
        if (lw) lw.innerHTML = goldListHTML(ls, ls.slice(0, S.limit));
        else view.innerHTML = viewGold();
        view.scrollTop = y;
      }, 220);
      return;
    }
    if (t.id === 'statSearch') {
      clearTimeout(inputTimer);
      inputTimer = setTimeout(function () {
        S.statQ = t.value;
        var y = view.scrollTop;
        view.innerHTML = viewStat();
        view.scrollTop = y;
        var el = $('statSearch');
        if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
      }, 200);
      return;
    }
    if (t.id === 'devSearch') {
      clearTimeout(inputTimer);
      inputTimer = setTimeout(function () {
        S.devQ = t.value;
        var y = view.scrollTop;
        view.innerHTML = viewDev();
        view.scrollTop = y;
        var el = $('devSearch');
        if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
      }, 200);
      return;
    }
    if (t.id === 'adHead') { S.adHead = t.value; localStorage.setItem(LS.adh, t.value); }
    if (t.id === 'adTail') { S.adTail = t.value; localStorage.setItem(LS.adt, t.value); }
  });

  view.addEventListener('scroll', function () {
    if (S.tab !== 'gold') return;
    var more = $('more');
    if (more && view.scrollTop + view.clientHeight > view.scrollHeight - 300) {
      S.limit += 120;
      var y = view.scrollTop;
      view.innerHTML = viewGold();
      view.scrollTop = y;
    }
  });

  // 广告实时预览
  view.addEventListener('change', function (ev) {
    if (ev.target.id === 'adHead' || ev.target.id === 'adTail') {
      var pv = $('adPreview');
      if (pv) pv.textContent = adText();
    }
  });

  if (window.matchMedia) {
    var mq = window.matchMedia('(prefers-color-scheme: dark)');
    var fn = function () { if (S.theme === 'auto') { applyTheme(); render(); } };
    if (mq.addEventListener) mq.addEventListener('change', fn);
    else if (mq.addListener) mq.addListener(fn);
  }
}

/* 收货文本粘贴 */
function doPaste() {
  if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.clip) {
    try { window.webkit.messageHandlers.clip.postMessage(1); } catch (e) { toast('读取剪贴板失败'); }
    return;
  }
  if (navigator.clipboard && navigator.clipboard.readText) {
    navigator.clipboard.readText().then(doPastePut).catch(function () { toast('无法读取剪贴板'); });
    return;
  }
  toast('当前环境不支持粘贴');
}
window.__clip = function (txt) { doPastePut(txt); };
function doPastePut(txt) {
  txt = String(txt == null ? '' : txt);
  if (!txt) { toast('剪贴板没有文字'); return; }
  var ta = $('rcvText');
  if (ta) ta.value = txt;
  S.recvText = txt;
  localStorage.setItem(LS.rcvT, txt);
  toast('已粘贴');
}

/* 返回键 */
window.__onBack = function () {
  if ($('sheet').classList.contains('on')) { closeSheet(); return; }
  if (S.tab !== 'gold') { S.tab = 'gold'; render(); return; }
  var now = Date.now();
  if (window.__lastBack && now - window.__lastBack < 1800) {
    try { nat('exitApp'); } catch (e) { }
  } else {
    window.__lastBack = now;
    toast('再按一次退出');
  }
};

/* ---------------- 启动 ---------------- */
(function boot() {
  try {
    var h = nat('statusBarHeight');
    if (h > 0) document.documentElement.style.setProperty('--sat', (h / (window.devicePixelRatio || 2)) + 'px');
  } catch (e) { }
  applyTheme();
  try { rcvSeedBuiltin(); } catch (e) {}
  colInit();
  var tm = location.search.match(/tab=(\w+)/);
  if (tm && TAB_META[tm[1]]) S.tab = tm[1];
  /* 没登录过（重装/首装）直接落在设置页，免得打开一片连不上 */
  if (!tm && !S.user && !S.pass) S.tab = 'me';
  var hadCache = loadCache();
  bindEvents();
  render();
  setTimeout(function () { try { rcvSyncRules(true); } catch (e) {} if (!IS_ANDROID_APP) try { vSyncRules(true); } catch (e) {} }, 1800);
  /* 规则自动同步：每 30 秒拉一次 + 每次回到前台再拉一次（和电脑端实时同步） */
  setInterval(function () { try { rcvSyncRules(true); } catch (e) {} if (!IS_ANDROID_APP) try { vSyncRules(true); } catch (e) {} }, 10000);
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) { try { rcvSyncRules(true); } catch (e) {} if (!IS_ANDROID_APP) try { vSyncRules(true); } catch (e) {} }
  });
  window.addEventListener('focus', function () { try { rcvSyncRules(true); } catch (e) {} });
  try { vFabInit(); } catch (e) {}
  if (hadCache) {
    refresh(true);
  } else if (S.pass) {
    refresh(false);
    if (location.search.indexOf('sheet') >= 0) {
      var tryOpen = setInterval(function () {
        if (S.rows.length) {
          clearInterval(tryOpen);
          openSheet(S.rows[0].id);
        }
      }, 300);
    }
    if (location.search.indexOf('cols') >= 0) setTimeout(openCols, 1200);
  } else {
    S.tab = 'me';
    render();
    toast('先填账号密码再连接');
  }
})();






/* 把「3w以下 / 5w以上 / 2-4w」解析成金币上下限（单位万） */
function goldCmp(text) {
  var t = String(text || '');
  var out = { min: 0, max: 0, hit: '', rest: t };
  var m = t.match(/(\d+(?:\.\d+)?)\s*(?:w|W|万)?\s*[-~到至]\s*(\d+(?:\.\d+)?)\s*(?:w|W|万)/);
  if (m) {
    out.min = parseFloat(m[1]); out.max = parseFloat(m[2]); out.hit = m[0];
    out.rest = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length));
    return out;
  }
  m = t.match(/(\d+(?:\.\d+)?)\s*(?:w|W|万)?\s*(?:以下|以内|之下|往上没有|内)/);
  if (m) {
    out.max = parseFloat(m[1]); out.hit = m[0];
    out.rest = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length));
    return out;
  }
  m = t.match(/(?:以下|以内|低于|小于|不到|不超过|少于)\s*(\d+(?:\.\d+)?)\s*(?:w|W|万)?/);
  if (m) {
    out.max = parseFloat(m[1]); out.hit = m[0];
    out.rest = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length));
    return out;
  }
  m = t.match(/(\d+(?:\.\d+)?)\s*(?:w|W|万)\s*(?:以上|往上)/);
  if (m) {
    out.min = parseFloat(m[1]); out.hit = m[0];
    out.rest = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length));
    return out;
  }
  m = t.match(/(?:以上|高于|大于|超过|不低于|至少)\s*(\d+(?:\.\d+)?)\s*(?:w|W|万)?/);
  if (m) {
    out.min = parseFloat(m[1]); out.hit = m[0];
    out.rest = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length));
    return out;
  }
  m = t.match(/(\d+(?:\.\d+)?)\s*(?:w|W|万)/);
  if (m) {
    out.min = parseFloat(m[1]); out.hit = m[0];
    out.rest = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length));
  }
  return out;
}
function goldCmpText(c) {
  if (c.min > 0 && c.max > 0) return c.min + '-' + c.max + 'w';
  if (c.max > 0) return c.max + 'w以下';
  if (c.min > 0) return c.min + 'w以上';
  return '';
}

/* ---------------- 语音：说一句直接出结果 ---------------- */
function asstMicOn(tx) {
  var b = document.getElementById('asstMic');
  if (!b) return;
  b.classList.add('on');
  b.textContent = tx || '听着…松手出结果';
}
function asstMicOff() {
  var b = document.getElementById('asstMic');
  if (!b) return;
  b.classList.remove('on');
  b.textContent = '🎤 按住说话，松手出结果';
}
/* 按住说话 */
function asstHoldStart() {
  asstMicOn();
  try {
    if (window.Native && window.Native.voiceStart) { window.Native.voiceStart(); return; }
    if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.voiceStart) {
      window.webkit.messageHandlers.voiceStart.postMessage(1);
      return;
    }
    asstMicOff();
    toast('这台设备不支持按住说话，直接打字问');
  } catch (e) {
    asstMicOff();
    toast('语音起不来：' + e.message);
  }
}
function asstHoldStop() {
  try {
    if (window.Native && window.Native.voiceStop) { window.Native.voiceStop(); return; }
    if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.voiceStop) {
      window.webkit.messageHandlers.voiceStop.postMessage(1);
      return;
    }
  } catch (e) {}
}
window.voicePartial = function (t) {
  var tx = '🎤 ' + String(t || '').slice(-24);
  var vb = document.getElementById('vMic'); if (vb) { vb.textContent = tx; return; }
  var b = document.getElementById('asstMic');
  if (b) b.textContent = tx;
};
function asstListen() {
  asstMicOn();
  try {
    if (window.Native && window.Native.voice) { window.Native.voice(); return; }
    if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.voice) {
      window.webkit.messageHandlers.voice.postMessage(1);
      return;
    }
  } catch (e) {
    asstMicOff();
    toast('语音起不来：' + e.message);
    return;
  }
  asstMicOff();
  toast('这台设备没有语音识别，直接打字问');
}
window.voiceCb = function (t, e) {
  if (document.getElementById('vPanel')) {
    vHoldEnd();
    t = String(t || '').replace(/[。，,.]$/, '').trim();
    if (t) vRun(t); else if (e) toast(String(e));
    return;
  }
  asstMicOff();
  t = String(t || '').replace(/[。，,.]$/, '').trim();
  if (!t) {
    if (e) toast(String(e));
    return;
  }
  var inp = document.getElementById('asstIn');
  if (inp) inp.value = t;
  asstAsk(t);
};

/* ---------------- 语音助手：独立搜索，按住说话，不碰左上搜索框 ---------------- */
var VQ = { txt: '', rows: [], cond: '' };
function vFabInit() {
  if (IS_ANDROID_APP) return;
  if (document.getElementById('vFab')) return;
  var b = document.createElement('button');
  b.id = 'vFab';
  b.className = 'vfab';
  b.type = 'button';
  b.textContent = '🎤';
  b.addEventListener('click', function () { vOpen(); });
  document.body.appendChild(b);
}
function vOpen() {
  if (IS_ANDROID_APP) return;
  var _ex = document.getElementById('vPanel'); if (_ex) { if (_ex.getAttribute('data-keep')) { _ex.removeAttribute('data-keep'); _ex.style.display = ''; } var _ei = document.getElementById('vIn'); if (_ei) _ei.focus(); return; }
  var h = '<div class="vpanel" id="vPanel"><div class="vcard">';
  h += '<div class="vhd">语音助手 <span>按住说话</span><button class="vx" id="vClose">×</button></div>';
  h += '<button class="asst-mic" id="vMic">🎤 按住说话，松手出结果</button>';
  h += '<input id="vIn" class="rcv-in vin" placeholder="也能打字：峰图 5万以下 找3个" value="' + esc(VQ.txt) + '">';
  h += '<div class="vbody"><div class="vcond" id="vCond">' + esc(VQ.cond) + '</div><div id="vOut" class="asst-out">' + vListHTML() + '</div></div>';
  h += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
  $('vClose').addEventListener('click', function () { var p = $('vPanel'); if (p) p.remove(); });
  var mic = $('vMic');
  var down = function (ev) { ev.preventDefault(); vHoldStart(); };
  var up = function (ev) { if (ev) ev.preventDefault(); vHoldStop(); };
  mic.addEventListener('pointerdown', down);
  mic.addEventListener('pointerup', up);
  mic.addEventListener('pointercancel', up);
  mic.addEventListener('touchend', up);
  var inp = $('vIn');
  inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { vRun(inp.value); } });
  /* 结果条目：点开二级详情卡片；金币数字双击直接改 */
  $('vOut').addEventListener('click', function (ev) {
    var t = ev.target;
    var gd = t.closest ? t.closest('[data-vgold]') : null;
    if (gd) {
      var gid = gd.dataset.vgold, now = Date.now();
      if (VQ._gId === gid && now - (VQ._gT || 0) < 650) {
        VQ._gT = 0; VQ._gId = '';
        showGoldEdit(gid);
      } else {
        VQ._gT = now; VQ._gId = gid;
        toast('再点一下修改金币');
      }
      return;
    }
    var rw = t.closest ? t.closest('[data-vrow]') : null;
    if (rw) {
      var pid = rw.dataset.vrow, pn = $('vPanel');
      if (pn) { pn.setAttribute('data-keep', '1'); pn.style.display = 'none'; }
      openSheet(pid);
      return;
    }
  });
  inp.addEventListener('change', function () { });
}
function vHoldStart() {
  var b = $('vMic'), f = $('vFab');
  if (b) { b.classList.add('on'); b.textContent = '🎤 听着…'; }
  if (f) f.classList.add('on');
  try {
    if (window.Native && window.Native.voiceStart) { window.Native.voiceStart(); return; }
    if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.voiceStart) {
      window.webkit.messageHandlers.voiceStart.postMessage(1);
      return;
    }
  } catch (e) { }
  vHoldEnd('这台设备没有语音识别，直接打字');
}
function vHoldStop() {
  try {
    if (window.Native && window.Native.voiceStop) { window.Native.voiceStop(); return; }
    if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.voiceStop) {
      window.webkit.messageHandlers.voiceStop.postMessage(1);
      return;
    }
  } catch (e) { }
}
function vHoldEnd(msg) {
  var b = $('vMic'), f = $('vFab');
  if (b) { b.classList.remove('on'); b.textContent = '🎤 按住说话，松手出结果'; }
  if (f) f.classList.remove('on');
  if (msg) toast(msg);
}
function vRun(text) {
  var t = vRuleApply(String(text || '')).replace(/\s+/g, '');
  if (!t) return;
  VQ.txt = text;
  var inp = $('vIn'); if (inp) inp.value = text;
  var all = S.rows || [];
  var zone = asstFindZone(t), zoneExact = !!zone;
  if (!zone) zone = asstFindZoneLoose(t);
  /* 设备号：说「设备79」或直接说 1~3 位数字，只出这一台设备自己的号，不带 179/790 这种包含关系 */
  var devQ = null, mdv = t.match(/设备(\d{1,4})/);
  if (mdv) devQ = mdv[1];
  else if (/^\d{1,3}$/.test(t)) devQ = t;
  var cmp = goldCmp(t);
  /* 可调默认值来自云端规则文件的 opts，这里再用说话内容覆盖 */
  var vo = vOpts();
  var minLv = Number(vo.minLv) || 0, maxLv = Number(vo.maxLv) || 0;
  var sortBy = String(vo.sort || 'gold');
  var hideZero = vo.hideZero !== false;
  var onlyOn = vo.onlineOnly === true ? 'on' : (vo.onlineOnly === 'off' ? 'off' : '');
  var listLimit = Number(vo.listLimit) || 20;
  var lt = t.replace(/按等级|等级排|按金币|金币排|按区|按服务器|按服/g, '');
  var mlv;
  if ((mlv = lt.match(/等级(\d+)[到\-~至](\d+)/)) || (mlv = lt.match(/(\d+)[到\-~至](\d+)级/))) {
    minLv = parseInt(mlv[1], 10); maxLv = parseInt(mlv[2], 10);
  } else if ((mlv = lt.match(/等级(\d+)(以上|往上|起)/)) || (mlv = lt.match(/(\d+)级以上/))) {
    minLv = parseInt(mlv[1], 10);
  } else if ((mlv = lt.match(/等级(\d+)(以下|以内)/)) || (mlv = lt.match(/(\d+)级以下/))) {
    maxLv = parseInt(mlv[1], 10);
  } else if ((mlv = lt.match(/等级(\d+)/)) || (mlv = lt.match(/(\d+)级/))) {
    minLv = parseInt(mlv[1], 10); maxLv = minLv;
  }
  if (devQ !== null && zone && t.indexOf(zone) < 0) zone = '';   /* 报设备号时别被模糊区名带跑 */
  if (/离线/.test(t)) onlyOn = 'off';
  else if (/在线/.test(t)) onlyOn = 'on';
  if (/按等级|等级排/.test(t)) sortBy = 'lv';
  else if (/按区|按服务器|按服/.test(t)) sortBy = 'srv';
  else if (/按金币|金币排/.test(t)) sortBy = 'gold';
  if (/0金币|零金币|0也出|含0/.test(t)) hideZero = false;
  var cnt = 0, m = t.match(/(\d+)\s*(?:个|只|条|张)/);
  if (m) cnt = Math.min(parseInt(m[1], 10) || 0, 60);
  var lo = (cmp.hit && cmp.min ? cmp.min : 0) * 10000;
  var hi = (cmp.hit && cmp.max ? cmp.max : 0) * 10000;
  var hit = [];
  for (var i = 0; i < all.length; i++) {
    var r = all[i];
    if (zone && String(r.srv || '') !== zone) continue;
    if (devQ !== null && String(r.dev == null ? '' : r.dev) !== String(devQ)) continue;
    var g = Number(r.gold) || 0;
    if (lo > 0 && g < lo) continue;
    if (hi > 0 && g > hi) continue;
    var lvN = Number(r.lv) || 0;
    if (minLv && lvN < minLv) continue;
    if (maxLv && lvN > maxLv) continue;
    if (onlyOn) {
      var dvr = (S.devs || {})[String(r.dev)];
      var isOn = !!(dvr && dvr.online);
      if (onlyOn === 'on' && !isOn) continue;
      if (onlyOn === 'off' && isOn) continue;
    }
    if (hideZero && g <= 0 && devQ === null) continue;
    hit.push(r);
  }
  if (sortBy === 'lv') hit.sort(function (a, b) { return (Number(b.lv) || 0) - (Number(a.lv) || 0) || (b.gold || 0) - (a.gold || 0); });
  else if (sortBy === 'srv') hit.sort(function (a, b) { return String(a.srv || '').localeCompare(String(b.srv || '')) || (b.gold || 0) - (a.gold || 0); });
  else hit.sort(function (a, b) { return (b.gold || 0) - (a.gold || 0); });
  var parts = [];
  if (zone) parts.push(zone); else if (devQ === null) parts.push('全区');
  if (devQ !== null) parts.push('设备 ' + devQ);
  if (cmp.hit) parts.push(goldCmpText(cmp));
  if (minLv || maxLv) parts.push('等级 ' + (!minLv ? '≤' + maxLv : (minLv === maxLv ? String(minLv) : minLv + '-' + maxLv)));
  if (onlyOn) parts.push(onlyOn === 'on' ? '在线' : '离线');
  if (!hideZero) parts.push('含0金币');
  if (sortBy === 'lv') parts.push('按等级');
  else if (sortBy === 'srv') parts.push('按区');
  if (cnt) parts.push(cnt + ' 个');
  var cond = parts.join(' · ');
  VQ.rows = cnt > 0 ? hit.slice(0, cnt) : (devQ !== null ? hit : hit.slice(0, listLimit));
  VQ.cond = cond + ' · 命中 ' + hit.length + ' 个号';
  var c = $('vCond'); if (c) c.textContent = VQ.cond;
  var o = $('vOut'); if (o) o.innerHTML = vListHTML();
}
function vListHTML() {
  if (!VQ.rows || !VQ.rows.length) return (VQ.cond ? '<div class="vcond">没有符合条件的号</div>' : '');
  var h = '';
  for (var i = 0; i < VQ.rows.length; i++) {
    var r = VQ.rows[i];
    h += '<div class="vrow" data-vrow="' + esc(r.id) + '"><span class="vgold" data-vgold="' + esc(r.id) + '">' + w(r.gold) + 'w</span><b>设备 ' + esc(r.dev == null ? '?' : r.dev) + '</b>' +
      '<i>' + esc(zoneOf(r) || '—') + '</i><br><i>账号 ' + esc(acctMask(r.acct)) + (r.nick ? ' · ' + esc(r.nick) : '') + '</i>' + ((r.look || r.lv) ? '<br><i>形象 ' + esc(r.look || '-') + (r.gender ? '（' + esc(r.gender) + '）' : '') + ' · 等级 ' + esc(r.lv || '-') + '</i>' : '') + '</div>';
  }
  return h;
}

/* ---------------- 豆包助手（全局接管：能查、能跳、能改） ---------------- */
function asstZoneList() { return groupStat(); }
function asstFindZone(q) {
  var all = asstZoneList(), best = '';
  for (var i = 0; i < all.length; i++) {
    var nm = String(all[i].name || '');
    if (!nm) continue;
    if (q.indexOf(nm) >= 0 && nm.length > best.length) best = nm;
  }
  return best;
}
/* 语音识别会有错字、形近字、音近字：按编辑距离算相似度，不要求逐字一样 */
function levSim(a, b) {
  var m = a.length, n = b.length;
  if (!m || !n) return 0;
  var prev = [], cur = [], i, j;
  for (j = 0; j <= n; j++) prev[j] = j;
  for (i = 1; i <= m; i++) {
    cur[0] = i;
    for (j = 1; j <= n; j++) {
      var c = a.charAt(i - 1) === b.charAt(j - 1) ? 0 : 1;
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + c);
    }
    for (j = 0; j <= n; j++) prev[j] = cur[j];
  }
  return 1 - prev[n] / Math.max(m, n);
}
function zoneHit(q, nm) {
  nm = String(nm || ''); q = String(q || '');
  if (!nm || !q) return 0;
  var L = nm.length, best = 0, s;
  for (s = 0; s <= Math.max(0, q.length - L); s++) {
    var sc = levSim(q.substr(s, L), nm);
    if (sc > best) best = sc;
  }
  return best;
}
function asstFindZoneLoose(q) {
  var all = asstZoneList(), i, nm, sc, b1 = '', s1 = 0, s2 = 0;
  for (i = 0; i < all.length; i++) {
    nm = String(all[i].name || '');
    if (nm.length < 2 || /^\d+$/.test(nm)) continue;
    sc = zoneHit(q, nm);
    if (sc > s1) { s2 = s1; s1 = sc; b1 = nm; }
    else if (sc > s2) s2 = sc;
  }
  if (s1 < 0.5) return '';
  if (s2 >= 0.5 && (s1 - s2) < 0.2) return '';
  return b1;
}
function asstRowsOf(zone) {
  var out = [];
  for (var i = 0; i < S.rows.length; i++) if (String(S.rows[i].srv || '') === zone) out.push(S.rows[i]);
  out.sort(function (a, b) { return (b.gold || 0) - (a.gold || 0); });
  return out;
}
function asstFmt(g) {
  return g.name + '：金币 ' + w(g.gold) + 'w · ' + g.n + ' 个号 · 单号 ' + w(g.gold / (g.n || 1)) + 'w' +
    (g.profit ? ' · 收益 ' + (g.profit < 0 ? '-' : '') + w(Math.abs(g.profit)) + 'w' : '') +
    (g.bad ? ' · 异常 ' + g.bad : '');
}
function asstLocal(q) {
  var t = String(q || '').replace(/\s+/g, '');
  var all = asstZoneList(), zone = asstFindZone(t), R = { text: '', acts: [] };
  var total = 0, i;
  for (i = 0; i < all.length; i++) total += all[i].gold;
  if (!zone && /总金币|全区|全服|一共|总量/.test(t)) {
    R.text = '全服 ' + all.length + ' 个区 · ' + S.rows.length + ' 个号 · 总金币 ' + w(total) + 'w · 单号均值 ' +
      w(total / (S.rows.length || 1)) + 'w';
    R.acts = [{ t: '看统计', a: 'tab:stat' }];
    return R;
  }
  if (!zone && /最多|最高|第一大|排名|前几|top/i.test(t)) {
    var arr = all.slice().sort(function (a, b) { return b.gold - a.gold; }).slice(0, 5);
    R.text = '金币最多 5 个区：\n' + arr.map(function (g, n) {
      return (n + 1) + '. ' + g.name + ' ' + w(g.gold) + 'w（' + g.n + ' 号）';
    }).join('\n');
    R.acts = arr.slice(0, 3).map(function (g) { return { t: g.name, a: 'zone:' + g.name }; });
    return R;
  }
  if (!zone && /异常/.test(t)) {
    var bad = [];
    for (i = 0; i < S.rows.length; i++) if (isBad(S.rows[i])) bad.push(S.rows[i]);
    R.text = '异常 ' + bad.length + ' 个号' + (bad.length ? '：\n' + bad.slice(0, 8).map(function (r) {
      return '设备 ' + r.dev + ' · ' + acctMask(r.acct) + (zoneOf(r) ? ' · ' + zoneOf(r) : '') + ' · ' + w(r.gold) + 'w';
    }).join('\n') : '');
    R.acts = [{ t: '看异常列表', a: 'filter:异常' }];
    return R;
  }
  if (zone) {
    var g = null;
    for (i = 0; i < all.length; i++) if (all[i].name === zone) g = all[i];
    var rs = asstRowsOf(zone);
    /* 区名 + 金额（3w以下 / 5w以上 / 2-4w）：直接把这区符合条件的号列出来 */
    var _cmp = goldCmp(t);
    if (_cmp.hit) {
      var lo = _cmp.min * 10000, hi = _cmp.max * 10000;
      var hit = rs.filter(function (r) {
        var g = r.gold || 0;
        if (lo > 0 && g < lo) return false;
        if (hi > 0 && g > hi) return false;
        return true;
      });
      var lbl = goldCmpText(_cmp);
      var lim = 12;
      R.text = zone + ' ' + lbl + '：' + hit.length + ' 个号';
      if (hit.length) {
        if (/设备/.test(t)) {
          var dm = {}, order = [];
          hit.forEach(function (r) {
            var d = String(r.dev || '?');
            if (!dm[d]) { dm[d] = { dev: d, n: 0, gold: 0 }; order.push(dm[d]); }
            dm[d].n++; dm[d].gold += r.gold || 0;
          });
          R.text += '，分布在 ' + order.length + ' 个设备\n' + order.map(function (x) {
            return '设备 ' + x.dev + ' · ' + x.n + ' 个号 · ' + w(x.gold) + 'w';
          }).join('\n');
        } else {
          R.text += '\n' + hit.slice(0, lim).map(function (r) {
            return '设备 ' + r.dev + ' · ' + acctMask(r.acct) + ' · ' + w(r.gold) + 'w · ' + (r.nick || '—');
          }).join('\n') + (hit.length > lim ? '\n…还有 ' + (hit.length - lim) + ' 个' : '');
        }
      }
      R.acts = [{ t: '在金币页筛出来', a: 'query:' + zone + ' ' + lbl }];
      if (hit.length) R.acts.push({ t: '打开第一个', a: 'acct:' + hit[0].id });
      return R;
    }
    if (/改金币|修改|改成|调到/.test(t)) {
      if (rs.length) {
        R.text = zone + ' 金币最多的号：设备 ' + rs[0].dev + ' · ' + acctMask(rs[0].acct) + ' · ' + w(rs[0].gold) + 'w\n点下面直接打开改';
        R.acts = [{ t: '打开这个号', a: 'acct:' + rs[0].id }];
      } else R.text = zone + ' 没有号';
      return R;
    }
    if (/哪些设备|哪几个设备|哪个设备|几个设备|哪个号|在哪台/.test(t)) {
      var dm2 = {}, ord2 = [];
      rs.forEach(function (r) {
        var d = String(r.dev || '?');
        if (!dm2[d]) { dm2[d] = { dev: d, n: 0, gold: 0 }; ord2.push(dm2[d]); }
        dm2[d].n++; dm2[d].gold += r.gold || 0;
      });
      ord2.sort(function (a, b) { return b.gold - a.gold; });
      R.text = zone + ' 共 ' + rs.length + ' 个号，在 ' + ord2.length + ' 个设备\n' + ord2.slice(0, 12).map(function (x) {
        return '设备 ' + x.dev + ' · ' + x.n + ' 个号 · ' + w(x.gold) + 'w';
      }).join('\n');
      R.acts = [{ t: '在金币页看这个区', a: 'zone:' + zone }];
      return R;
    }
    if (/几个号|多少个号|账号|哪些号|号数|号有/.test(t)) {
      R.text = zone + '：' + rs.length + ' 个号\n' + rs.slice(0, 8).map(function (r) {
        return '设备 ' + r.dev + ' · ' + acctMask(r.acct) + ' · ' + w(r.gold) + 'w';
      }).join('\n');
      R.acts = [{ t: '在金币页看', a: 'zone:' + zone }];
      return R;
    }
    R.text = g ? asstFmt(g) : ('没找到 ' + zone);
    R.acts = [{ t: '在金币页看', a: 'zone:' + zone }];
    return R;
  }
  if (/收货|收货比对/.test(t)) {
    R.text = '收货比对在收货页，粘广告文本点「解析并比对」就行';
    R.acts = [{ t: '去收货', a: 'tab:recv' }];
    return R;
  }
  return R;
}
function asstCtx() {
  var all = asstZoneList(), L = [];
  for (var i = 0; i < all.length; i++) L.push(all[i].name + '=' + w(all[i].gold) + 'w/' + all[i].n + '号');
  return '区服数据（区名=金币w/号数）：\n' + L.join('，') +
    '\n账号总数 ' + S.rows.length + '\n异常号 ' + (function () {
      var n = 0; for (var j = 0; j < S.rows.length; j++) if (isBad(S.rows[j])) n++;
      return n;
    })();
}
function asstAi(q) {
  var c = aiCfg();
  var sys = '你是《梦幻西游金币》App 的内置助手，拥有这个 App 的全局操作权。回答用简短中文，不要客套。\n' +
    '只输出 JSON：{"answer":"中文回答","action":{"type":"none|open_zone|set_query|open_tab|open_account|filter","zone":"","tab":"gold|stat|dev|recv|me","q":"","id":""}}\n' +
    'action 只在用户明确要「打开/切到/看/改」某个东西时才给；type=none 表示只回答。\n' +
    '数字一律用万（w）为单位，别编造数据，只用给到的区服数据。';
  var raw = aiPost(c.base + '/api/v3/chat/completions', c.key, {
    model: c.model, temperature: 0,
    messages: [{ role: 'system', content: sys },
      { role: 'user', content: asstCtx() + '\n\n用户问：' + q }]
  });
  var o = JSON.parse(raw);
  var txt = o && o.choices && o.choices[0] && o.choices[0].message && o.choices[0].message.content;
  if (!txt) throw new Error((o && o.error && o.error.message) || '模型没返回内容');
  var mm = String(txt).match(/\{[\s\S]*\}/);
  if (!mm) throw new Error('返回不是 JSON');
  var J = JSON.parse(mm[0]);
  var R = { text: String(J.answer || '').trim(), acts: [] };
  var ac = J.action || {};
  if (ac.type === 'open_zone' && ac.zone) R.acts.push({ t: '在金币页看 ' + ac.zone, a: 'zone:' + ac.zone });
  else if (ac.type === 'set_query' && ac.q) R.acts.push({ t: '搜 ' + ac.q, a: 'query:' + ac.q });
  else if (ac.type === 'open_tab' && ac.tab) R.acts.push({ t: '切到' + ac.tab, a: 'tab:' + ac.tab });
  else if (ac.type === 'open_account' && ac.id) R.acts.push({ t: '打开这个号', a: 'acct:' + ac.id });
  else if (ac.type === 'filter' && ac.q) R.acts.push({ t: '筛选 ' + ac.q, a: 'filter:' + ac.q });
  return R;
}
function paintAsst() {
  var box = document.getElementById('asstOut');
  if (!box) return;
  var h = '<div class="asst-tx">' + esc(S.asstText || '') + '</div>';
  var acts = S.asstActs || [];
  for (var i = 0; i < acts.length; i++) {
    h += '<button class="asst-act" data-asstact="' + esc(acts[i].a) + '">' + esc(acts[i].t) + ' ›</button>';
  }
  box.innerHTML = h;
}
function openAsst() { return; /* 豆包助手已下线 */

  var h = '<div class="grab"></div><div class="sh-body">';
  h += '<div class="sh-bar"><div class="sh-title">豆包助手 <span>全局接管</span></div></div>';
  h += '<button class="asst-mic" id="asstMic">🎤 按住说话，松手出结果</button>';
  h += '<div class="searchwrap"><input id="asstIn" placeholder="也能打字：纵横四海 5w" value="' + esc(S.asstQ || '') + '"></div>';
  h += '<div class="chips" style="margin:8px 0">' + ['全区总金币', '金币最多5个区', '异常号', '收货比对'].map(function (x) {
    return '<button class="chip" data-asstq="' + esc(x) + '">' + x + '</button>';
  }).join('') + '</div>';
  h += '<div id="asstOut" class="asst-out">' + '</div>';
  h += '<button class="btn" id="asstGo" style="margin-top:10px">问</button>';
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
  paintAsst();
}
function asstAsk(q) {
  q = String(q || '').replace(/^\s+|\s+$/g, '');
  if (!q) return;
  S.asstQ = q;
  S.asstText = '想一下…';
  S.asstActs = [];
  paintAsst();
  if (aiReady()) {
    setTimeout(function () {
      try { var r = asstAi(q); S.asstText = r.text || '（没答上来）'; S.asstActs = r.acts; }
      catch (e) {
        var l = asstLocal(q);
        S.asstText = (l.text || '没听明白，换个说法。') + '\n（豆包没连上：' + e.message + '）';
        S.asstActs = l.acts;
      }
      paintAsst();
    }, 30);
    return;
  }
  var L = asstLocal(q);
  S.asstText = L.text || '本地只能答：某个区有多少金币/几个号、全区总金币、金币最多的区、异常号。设置里填豆包 Key 后可以随便问。';
  S.asstActs = L.acts;
  paintAsst();
}
function asstAct(a) {
  a = String(a || '');
  var i = a.indexOf(':');
  var k = i > 0 ? a.slice(0, i) : a, v = i > 0 ? a.slice(i + 1) : '';
  if (k === 'tab' && v) { S.tab = v; closeSheet(); render(); return; }
  if (k === 'zone' && v) { S.snap = null; S.q = v; S.tab = 'gold'; closeSheet(); render(); return; }
  if (k === 'query' && v) { S.snap = null; S.q = v; S.tab = 'gold'; closeSheet(); render(); return; }
  if (k === 'filter' && v) { S.filter = v; S.tab = 'gold'; closeSheet(); render(); return; }
  if (k === 'acct' && v) { closeSheet(); openSheet(v); return; }
}

/* ===== RAL 收货实时提醒 =====
   电脑端 wxwatch 抓微信群收货广告 → 命中（区服/价/设备/账号）
   rcv_mobile_bridge.py 在 9098 端口对外提供 /rcv
   本模块每 20 秒拉一次，新命中弹顶部通知条 + 收货页角标 + 提醒列表 */
RAL = {
  url: localStorage.getItem('mg_ralurl') || 'http://router.hgjc.site:9098',
  on: localStorage.getItem('mg_ralon') !== '0',
  seen: {},
  items: [],
  ts: 0,
  timer: 0,
  unread: 0,
  err: '',
  first: true,
  lastOk: 0,
  sentPc: {},
  sentMb: {},
  notify: localStorage.getItem('mg_ralnotify') !== '0',
  _natSig: ''
};
try { RAL.seen = JSON.parse(localStorage.getItem('mg_ralseen') || '{}') || {}; } catch (e) { RAL.seen = {}; }

function ralKey(it) { return [it.who, it.srv, it.dev, it.acct].join('|'); }
/* ---------- 已复制 / 已出货 与电脑端互通 ---------- */
function ralSentKey(it) { return String(it.who || '').trim() + '|' + String(it.at || '').trim(); }
function ralGKey(g) { return String(g.who || '').trim() + '||' + String(g.price == null ? '' : g.price); }
function ralSentN(k) {
  var v = S.ralSent[k];
  if (!v) return 0;
  if (typeof v === 'number') return 1;
  return parseInt(v.n || 0, 10) || 0;
}
function ralSentBump(k) {
  var v = S.ralSent[k], n = 0;
  if (v) n = (typeof v === 'number') ? 1 : (parseInt(v.n || 0, 10) || 0);
  S.ralSent[k] = { n: n + 1, t: Date.now() };
  return n + 1;
}
function ralRoot() {
  var base = String(RAL.curBase || RAL.url || '');
  var m = base.match(/^(https?:\/\/[^\/]+)/i);
  return m ? m[1] : base.replace(/\/+$/, '');
}
function ralUrlQ(extra) {
  var base = ralRoot();
  if (!base) return '';
  return base + '/rcv?' + 'k=' + RAL_TK + '&d=' + encodeURIComponent(ralDev()) + extra;
}
/* 上报专用：根 + 指定路径，绝不落到 /rcv 上 */
function ralPostQ(path, extra) {
  var base = ralRoot();
  if (!base) return '';
  return base + path + '?k=' + RAL_TK + '&d=' + encodeURIComponent(ralDev()) + '&v=' + encodeURIComponent(WEB_VER) + extra;
}
function ralPing(url) {
  try { netFetch(url).catch(function () { }); } catch (e) { }
}
/* 上报兜底队列：单独打 /sent 万一没通，就挂在下一次 /rcv 轮询上带过去 */
RAL.pendSent = [];
RAL.pendSold = [];
RAL.pendT = 0;
function ralPendLoad() {
  try {
    var j = JSON.parse(localStorage.getItem('mg_ralpend') || '{}') || {};
    RAL.pendSent = j.s || [];
    RAL.pendSold = j.d || [];
    RAL.pendT = j.t || 0;
  } catch (e) { RAL.pendSent = []; RAL.pendSold = []; RAL.pendT = 0; }
}
function ralPendSave() {
  try {
    localStorage.setItem('mg_ralpend', JSON.stringify({
      s: (RAL.pendSent || []).slice(-120),
      d: (RAL.pendSold || []).slice(-120),
      t: RAL.pendT || 0
    }));
  } catch (e) { }
}
function ralPendAdd(kind, arr) {
  var cur = RAL[kind] || [], i, ch = false;
  for (i = 0; i < (arr || []).length; i++) {
    if (cur.indexOf(arr[i]) < 0) { cur.push(arr[i]); ch = true; }
  }
  RAL[kind] = cur.slice(-120);
  if (ch || !RAL.pendT) RAL.pendT = Date.now();
  ralPendSave();
}
ralPendLoad();

/* 手机端复制了这条：告诉电脑端「已发送」，次数记在自己这边 */
function ralReportSent(g) {
  var seen = {}, ks = [], i;
  for (i = 0; i < (g.items || []).length; i++) {
    var k = ralSentKey({ who: g.who || g.items[i].who, at: g.items[i].at });
    if (!String(g.items[i].at || '').trim() || seen[k]) continue;
    seen[k] = 1; ks.push(k);
  }
  if (!ks.length) return;
  ralPendAdd('pendSent', ks);            /* 一定会送到：下次 /rcv 带过去 */
  if (!RAL.on || !(RAL.url || RAL.curBase)) return;
  ralPing(ralPostQ('/sent', '&key=' + encodeURIComponent(ks.join(';')) + '&n=1'));
}
/* 手机端标了已出货：同步写进电脑版的已出货清单 */
function ralReportSold(g) {
  var arr = [], i;
  for (i = 0; i < (g.items || []).length; i++) {
    var it = g.items[i], at = String(it.at || '').trim(), acct = String(it.acct || '').trim();
    if (!at || !acct) continue;
    arr.push(String(g.who || it.who || '').trim() + '|' + at + '|' + acct);
  }
  if (!arr.length) return;
  ralPendAdd('pendSold', arr);
  ralPing(ralPostQ('/sold', '&row=' + encodeURIComponent(arr.join(';'))));
}
/* 已出货 / 已发送 状态持久化（只留最近 1500 条，免得无限涨） */
function saveRalState() {
  ['ralSold', 'ralSent'].forEach(function (k) {
    var m = S[k] || {}, ks = Object.keys(m);
    if (ks.length > 1500) {
      ks.sort(function (a, b) {
        var va = m[a], vb = m[b];
        var ta = (va && typeof va === 'object') ? (va.t || 0) : (va || 0);
        var tb = (vb && typeof vb === 'object') ? (vb.t || 0) : (vb || 0);
        return ta - tb;
      });
      for (var i = 0; i < ks.length - 1500; i++) delete m[ks[i]];
      S[k] = m;
    }
  });
  try {
    localStorage.setItem('mg_ral_sold', JSON.stringify(S.ralSold || {}));
    localStorage.setItem('mg_ral_sent', JSON.stringify(S.ralSent || {}));
  } catch (e) {}
}
function ralSaveCfg() {
  try {
    localStorage.setItem('mg_ralurl', RAL.url || '');
    localStorage.setItem('mg_ralon', RAL.on ? '1' : '0');
  } catch (e) {}
}
function ralSeenSave() {
  var ks = Object.keys(RAL.seen);
  if (ks.length > 1200) {
    var o = {};
    ks.slice(-600).forEach(function (k) { o[k] = 1; });
    RAL.seen = o;
  }
  try { localStorage.setItem('mg_ralseen', JSON.stringify(RAL.seen)); } catch (e) {}
}
function ralStatus() {
  if (!RAL.url) return '未设置';
  if (RAL.err) return '连接失败';
  if (!RAL.lastOk) return '等待连接';
  var s = Math.round((Date.now() - RAL.lastOk) / 1000);
  return '已连接 · ' + s + '秒前';
}
/* 电脑端这次拉取/比对是什么时候 → 手机端显示同一份数据的新鲜度 */
function ralPcAge() {
  if (!RAL.ts) return '';
  var a = Math.round(Date.now() / 1000 - RAL.ts);
  if (a < 0) a = 0;
  if (a < 5) return '电脑刚拉取';
  if (a < 60) return '电脑' + a + '秒前拉取';
  var m = Math.round(a / 60);
  if (m < 60) return '电脑' + m + '分钟前拉取';
  return '电脑' + Math.round(m / 60) + '小时前拉取';
}
function ralAge(s) {
  s = Number(s);
  if (!(s >= 0)) return '无';
  if (s < 60) return s + 's';
  if (s < 3600) return Math.round(s / 60) + '分';
  return Math.round(s / 3600) + '时';
}
/* 链路四灯：读群 / 读服务 / 发服务 / 比对 */
function ralLinkHtml() {
  var d = RAL.link;
  if (!d) return '';
  var r = Number(d.read), m = Number(d.match);
  return '<div class="ral-lk">' +
    '<b class="' + (r >= 0 && r <= 60 ? 'g' : (r >= 0 && r <= 120 ? 'w' : 'r')) + '">读群 ' + ralAge(r) + '</b>' +
    '<b class="' + (d.p20 ? 'g' : 'r') + '">读服务 ' + (d.p20 ? '通' : '断') + '</b>' +
    '<b class="' + (d.p30 ? 'g' : 'r') + '">发服务 ' + (d.p30 ? '通' : '断') + '</b>' +
    '<b class="' + (m >= 0 && m <= 300 ? 'g' : (m >= 0 && m <= 600 ? 'w' : 'r')) + '">比对 ' + ralAge(m) + '</b>' +
    '</div>';
}
function ralNorm(u) {
  u = String(u || '').trim().replace(/\/+$/, '');
  if (!u) return '';
  if (!/^https?:\/\//i.test(u)) u = 'http://' + u;
  if (!/\/rcv$/i.test(u) && !/\/live$/i.test(u)) u += '/rcv';
  return u;
}
var RAL_LAN = 'http://10.31.0.188:9098';
var RAL_WAN = 'http://router.hgjc.site:9098';
var RAL_TK = 'a0418cad98d4bc0868f70be10a5c770ec633815deb116b5e';
function ralDev() {
  var d = '';
  try { d = localStorage.getItem('mg_raldev') || ''; } catch (e) {}
  if (!d || d.length < 12) {
    var s = 'd';
    for (var i = 0; i < 24; i++) s += 'abcdef0123456789'.charAt(Math.floor(Math.random() * 16));
    d = s;
    try { localStorage.setItem('mg_raldev', d); } catch (e) {}
  }
  return d;
}
function ralCandidates() {
  var arr = String(RAL.url || '').split(/[\s,，]+/).filter(Boolean).map(ralNorm);
  var fb = ralNorm(RAL_LAN), fw = ralNorm(RAL_WAN);
  if (!arr.length) arr = [fw, fb];
  else {
    if (arr.indexOf(fw) < 0) arr.push(fw);
    if (arr.indexOf(fb) < 0) arr.push(fb);
  }
  return arr;
}
function ralTimeout(ms) {
  return new Promise(function (_, rej) { setTimeout(function () { rej(new Error('超时')); }, ms); });
}
function ralFetch(manual, idx) {
  if (!RAL.on && !manual) return;
  var list = ralCandidates();
  idx = idx || 0;
  if (idx >= list.length) {
    if (manual) toast('连不上：' + (RAL.err || '全部地址不通'));
    ralPaintCfg();
    return;
  }
  var base = list[idx];
  var u = base + (base.indexOf('?') < 0 ? '?' : '&') + 'k=' + RAL_TK + '&d=' + encodeURIComponent(ralDev()) + '&t=' + Date.now() + '&v=' + encodeURIComponent(WEB_VER);
  if ((RAL.pendSent || []).length) u += '&ps=' + encodeURIComponent(RAL.pendSent.join(';')) + '&pt=' + (RAL.pendT || 0);
  if ((RAL.pendSold || []).length) u += '&pd=' + encodeURIComponent(RAL.pendSold.join(';'));
  Promise.race([netFetch(u), ralTimeout(4500)])
    .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then(function (j) {
      RAL.err = '';
      RAL.lastOk = Date.now();
      if ((RAL.pendSent || []).length || (RAL.pendSold || []).length) {
        RAL.pendSent = []; RAL.pendSold = []; RAL.pendT = 0; ralPendSave();
      }
      RAL.curBase = base;   /* 上报就走这个真能通的地址 */
      var items = (j && j.items) || [];
      RAL.items = items;
      /* 电脑版已出货清单（recv_sold.json），手机端也按它剔除 */
      if (j && j.sold) {
        /* sold 行有两种：who|时间|账号[,账号]  和  hit|who|时间|账号[,账号]|区 */
        var _sk = {}, _sa = {};
        for (var _si = 0; _si < j.sold.length; _si++) {
          var _p = String(j.sold[_si] || '').split('|');
          var _who, _acs, _srv, _soldTs;
          if (_p.length >= 5 && String(_p[0]).trim() === 'hit') {
            _who = String(_p[1] || '').trim();
            _acs = String(_p[3] || '').split(',');
            _srv = String(_p[4] || '').trim();
            _soldTs = ralAtTs(String(_p[2] || '').trim());
          } else if (_p.length >= 3) {
            _who = String(_p[0] || '').trim();
            _acs = String(_p[2] || '').split(',');
            _srv = String(_p[3] || '').trim();
            _soldTs = ralAtTs(String(_p[1] || '').trim());
          } else continue;
          for (var _aj = 0; _aj < _acs.length; _aj++) {
            var _a = String(_acs[_aj] || '').trim();
            if (!_a) continue;
            var _ts = _soldTs || 0;
            if (_who) {                                /* 昵称||账号 -> 出货时间 */
              var _kk = _who + '||' + _a;
              if (!(_kk in _sk) || _sk[_kk] < _ts) _sk[_kk] = _ts;
            }
            if (_srv) {                                /* 账号+区 -> 最新出货时间 */
              _sa[_a] = _sa[_a] || {};
              if (!_sa[_a][_srv] || _sa[_a][_srv] < _ts) _sa[_a][_srv] = _ts;
            }
          }
        }
        RAL.soldK = _sk;
        RAL.soldA = _sa;
      }
      if (j && j.sent) {
        var _pc = {}, _mb = {};
        for (var _sn in j.sent) {
          var _sv = j.sent[_sn] || {};
          if (_sv.pc) _pc[_sn] = 1;
          if (_sv.mb) _mb[_sn] = _sv.mb;
        }
        RAL.sentPc = _pc;
        RAL.sentMb = _mb;
      }
      RAL.ts = (j && j.ts) || 0;
      RAL.link = (j && j.link) || null;
      var fresh = [];
      if (RAL.first) {
        items.forEach(function (it) { RAL.seen[ralKey(it)] = 1; });
        RAL.first = false;
        ralSeenSave();
      } else {
        items.forEach(function (it) {
          var k = ralKey(it);
          if (!RAL.seen[k]) { RAL.seen[k] = 1; fresh.push(it); }
        });
        fresh = ralVerify(fresh);
        if (fresh.length) {
          ralSeenSave();
          RAL.unread += fresh.length;
          ralNotify(fresh);
          ralBadge();
          ralRepaint();
        }
      }
      ralNativeCfg();
      if (manual) toast('提醒已连接 · ' + items.length + ' 条命中');
      ralPaintCfg();
    })
    .catch(function (e) {
      RAL.err = String((e && e.message) || e);
      if (idx + 1 < list.length) { ralFetch(manual, idx + 1); return; }
      if (manual) toast('连不上：' + RAL.err);
      ralPaintCfg();
    });
}
/* 收货页重绘节流：列表内容没变就不重绘；卡片开着只重画卡片；1.2 秒内最多一次 */
var _rpT = 0, _rpP = 0;
function ralRepaint(force) {
  var list = (typeof ralIn === 'function') ? ralIn() : (RAL.items || []);
  var sig = '';
  for (var i = 0; i < list.length; i++) {
    var it = list[i];
    sig += (it.who || '') + (it.srv || '') + (it.dev || '') + (it.acct || '') + (it.at || '') + '|';
  }
  if (!force && sig === RAL.sig) return;
  RAL.sig = sig;
  if (S.tab !== 'recv') return;
  if (SHEET) { try { drawSheet(); } catch (e) {} return; }
  var now = Date.now();
  if (now - _rpT > 1200) { _rpT = now; render(); return; }
  if (_rpP) return;
  _rpP = setTimeout(function () { _rpP = 0; _rpT = Date.now(); render(); }, 1200 - (now - _rpT));
}function ralPaintCfg() {
  var el = $('cfgRalSt');
  if (el) el.textContent = ralStatus();
}
function ralStart() {
  if (RAL.timer) clearInterval(RAL.timer);
  RAL.timer = setInterval(function () { ralFetch(false); }, 20000);
  setTimeout(function () { ralFetch(false); }, 2500);
  ralBadge();
  ralNativeCfg(true);
  setTimeout(function () { ralNativeAsk(); }, 1200);
}
function ralBadge() {
  var btn = document.querySelector('#tabbar [data-tab="recv"]');
  if (!btn) return;
  var b = btn.querySelector('.ral-badge');
  if (!RAL.unread) { if (b) b.remove(); return; }
  if (!b) { b = document.createElement('i'); b.className = 'ral-badge'; btn.appendChild(b); }
  b.textContent = RAL.unread > 99 ? '99+' : String(RAL.unread);
}
function ralBarText(fresh) {
  var GG = ralGroups(fresh), L = [];
  for (var i = 0; i < GG.length; i++) {
    if (i) L.push('');
    L.push(ralGroupText(GG[i]));
  }
  return L.join('\n');
}
function ralNotify(fresh) {
  var old = $('ralBar');
  if (old) old.remove();
  var f = fresh[0] || {};
  var _GN = ralGroups(fresh).length;
  var bar = document.createElement('div');
  bar.id = 'ralBar';
  bar.className = 'ral-bar';
  var sub = (fresh.length > 1)
    ? (fresh.length + ' 条 · ' + _GN + ' 人')
    : (String(f.who || '') + (f.at ? ' · ' + f.at : ''));
  bar.innerHTML = '<div class="ral-ic">收</div>' +
    '<div class="ral-tx"><b>' + esc(f.srv || '') + ' 收货 ' + esc(String(f.price == null ? '' : f.price)) + 'w</b>' +
    '<span>' + esc(sub) + '</span></div>' +
    '<button class="ral-cp" type="button">复制分享</button>' +
    '<button class="ral-x" type="button">×</button>';
  document.body.appendChild(bar);
  var _t1 = setTimeout(function () { if (bar && bar.parentNode) bar.classList.add('ral-out'); }, 9000);
  var _t2 = setTimeout(function () { if (bar && bar.parentNode) bar.remove(); }, 9600);
  var cp = bar.querySelector('.ral-cp');
  if (cp) {
    cp.addEventListener('click', function (ev) {
      ev.stopPropagation();
      ev.preventDefault();
      var txt = ralBarText(fresh);
      if (copyText(txt)) {
        cp.textContent = '已复制';
        cp.classList.add('ok');
        shareText(txt);
      } else {
        showTextSheet('复制失败 · 手动复制', txt);
      }
      clearTimeout(_t1); clearTimeout(_t2);
      setTimeout(function () { if (bar && bar.parentNode) bar.classList.add('ral-out'); }, 1600);
      setTimeout(function () { if (bar && bar.parentNode) bar.remove(); }, 2200);
    });
  }
  try { if (navigator.vibrate) navigator.vibrate([40, 60, 40]); } catch (e) {}
}
/* ---------- 原生通知桥：后台状态栏通知 + 锁屏通知 ----------
   安卓：Native.ralCfg(json) / Native.ralAskNotify()，由 RalService 前台服务轮询 /rcv 并弹通知
   iOS ：messageHandlers.ral {op:'cfg'|'ask'}，由原生后台轮询 /rcv 并发本地通知
   网页只负责把开关/地址/设备号/已见 keys 同步给原生，前台仍由网页自己弹顶部通知条 */
function ralNativeMode() {
  try {
    if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.ral) return 'ios';
    if (window.Native && typeof window.Native.ralCfg === 'function') return 'and';
  } catch (e) {}
  return '';
}
function ralNativeSend(op, data) {
  var m = ralNativeMode();
  if (!m) return false;
  try {
    if (m === 'ios') {
      data = data || {};
      data.op = op;
      window.webkit.messageHandlers.ral.postMessage(data);
    } else if (op === 'cfg') {
      window.Native.ralCfg(JSON.stringify(data || {}));
    } else if (op === 'ask') {
      if (typeof window.Native.ralAskNotify === 'function') window.Native.ralAskNotify();
    } else if (op === 'test') {
      if (typeof window.Native.ralTest === 'function') window.Native.ralTest();
    }
    return true;
  } catch (e) {}
  return false;
}
function ralNativeCfg(force) {
  if (!ralNativeMode()) return;
  var seen = Object.keys(RAL.seen || {});
  var urls = ralCandidates();
  var sig = [RAL.on ? 1 : 0, RAL.notify ? 1 : 0, RAL.linkNotify ? 1 : 0, urls.join(','), ralDev(), seen.length].join('|');
  if (!force && sig === RAL._natSig) return;
  RAL._natSig = sig;
  ralNativeSend('cfg', {
    on: !!(RAL.on && RAL.notify),
    notify: !!RAL.notify,
    urls: urls,
    dev: ralDev(),
    tk: RAL_TK,
    ver: WEB_VER,
    linkOn: !!RAL.linkNotify,
    seen: seen
  });
}
function ralNativeAsk() {
  if (!RAL.notify) return;
  ralNativeSend('ask', {});
  ralNativeCfg(true);
}
/* 点状态栏 / 锁屏通知进来：直接打开收货页 */
window.ralOpenFromNative = function () {
  try {
    var b = $('ralBar'); if (b) b.remove();
    RAL.unread = 0; ralBadge();
    S.tab = 'recv';
    try { closeSheet(); } catch (e) {}
    render();
    ralFetch(true);
  } catch (e) {}
};
/* 系统通知权限被拒时的提示（原生回调） */
window.ralNotifyDenied = function () {
  toast('系统通知未开启，请到手机设置里允许「梦幻金币」通知');
};
function ralOpenRecv() {
  var b = $('ralBar');
  if (b) b.remove();
  RAL.unread = 0;
  ralBadge();
  S.tab = 'recv';
  render();
}
function recvWinH() {
  var v = parseFloat(S.recvWin);
  return (v > 0) ? v : 3;
}
function recvWinOpts() {
  return [
    { v: 0.0833, t: '5 分钟' },
    { v: 0.1667, t: '10 分钟' },
    { v: 0.5, t: '30 分钟' },
    { v: 1, t: '1 小时' },
    { v: 2, t: '2 小时' },
    { v: 3, t: '3 小时' },
    { v: 6, t: '6 小时' },
    { v: 12, t: '12 小时' },
    { v: 24, t: '24 小时' }
  ];
}
function recvWinLabel() {
  var v = recvWinH();
  if (v < 1) return '近 ' + Math.round(v * 60) + ' 分钟';
  return '近 ' + (v === Math.floor(v) ? v : (Math.round(v * 10) / 10)) + ' 小时';
}
function rwBarHtml() {
  var cur = recvWinH(), o = recvWinOpts(), h = '<div class="rw-bar">', hit = false, i, on;
  for (i = 0; i < o.length; i++) {
    on = Math.abs(o[i].v - cur) < 0.0005;
    if (on) hit = true;
    h += '<button class="rw-chip' + (on ? ' on' : '') + '" data-recwset="' + o[i].v + '" type="button">' + o[i].t + '</button>';
  }
  h += '<button class="rw-chip rw-more' + (hit ? '' : ' on') + '" data-recwin="1" type="button">' + (hit ? '自定义 ▾' : esc(recvWinLabel()) + ' ▾') + '</button>';
  h += '</div>';
  return h;
}
/* 实时命中（去重 + 后台校验 + 按时效筛选） */
function ralIdx() {
  if (_rvIdx && _rvIdx.ref === S.rows && _rvIdx.n === S.rows.length) return _rvIdx;
  var byAcct = {}, byDev = {}, i;
  for (i = 0; i < S.rows.length; i++) {
    var r = S.rows[i];
    var a = String(r.acct || '').trim().toLowerCase();
    if (a && !byAcct[a]) byAcct[a] = r;
    var d = String(r.dev || '').trim();
    if (d) {
      var dk = d + '|' + String(zoneOf(r) || '').trim();
      (byDev[dk] = byDev[dk] || []).push(r);
    }
  }
  _rvIdx = { ref: S.rows, n: S.rows.length, byAcct: byAcct, byDev: byDev };
  return _rvIdx;
}
var _rvIdx = null;
/* 手机端不做任何匹配/校验：电脑版推什么就显示什么 */
function ralVerify(list) {
  return list || [];
}
/* 同一个人 + 同一个号（区服/设备/账号）只留最新那条 */
function ralDedup(all) {
  var map = {}, order = [], i;
  for (i = 0; i < all.length; i++) {
    var it = all[i], k = ralKey(it), ts = ralAtTs(it.at);
    if (!map[k]) { map[k] = { it: it, ts: ts }; order.push(k); }
    else if (ts > map[k].ts) { map[k] = { it: it, ts: ts }; }
  }
  var out = [];
  for (i = 0; i < order.length; i++) out.push(map[order[i]].it);
  return ralVerify(out);
}
function ralSoldRemote(it) {
  var a = String(it.acct || '').trim();
  if (!a) return false;
  var sk = RAL.soldK, sa = RAL.soldA;
  var t = ralAtTs(String(it.at || '').trim());
  var s = sk ? sk[String(it.who || '').trim() + '||' + a] : 0;
  if (s && (!t || t <= s)) return true;   /* 出货时间之后的新收货继续显示 */
  var m = sa && sa[a];
  if (m) {
    var z = String(it.srv || '').trim();
    var sz = z ? m[z] : 0;
    if (sz && (!t || t <= sz)) return true;
  }
  return false;
}
/* 收货提醒严格跟随电脑端：/rcv 返回什么就显示什么，手机端不再做去重/时效/已出货等任何筛选 */
function ralIn(noCut) {
  return (RAL.items || []).slice();
}
/* 实时收货总金额 = 命中金币合计 ÷ 比例 */
function ralMoney() {
  var a = ralIn(), g = 0, i;
  for (i = 0; i < a.length; i++) g += (a[i].gold || 0);
  var r = parseFloat(S.ralRatio);
  if (!(r > 0)) r = 11000;
  return { gold: g, yuan: g / r, n: a.length };
}
/* 页眉「收货」后面的比例框 + 总金额 */
function ratioHtml() {
  var m = ralMoney();
  var yuan = m.gold > 0 ? (Math.round(m.yuan * 100) / 100).toFixed(2) : '';
  return '<span class="rw-ratio-row"><span class="rw-ratio-k">比例</span>' +
    '<input id="ralRatio" class="rw-ratio-in" type="number" inputmode="numeric" min="1" step="100" value="' + esc(S.ralRatio || '11000') + '">' +
    (yuan ? '<span class="rw-total">= <b>' + yuan + '</b> 元</span>' : '') +
    '</span>';
}
function recvWinHtml() {
  return '<button class="rw-cap" data-recwin="1" type="button">' + esc(recvWinLabel()) + '<i>▾</i></button>';
}
function ralAtTs(at) {
  var s = String(at || '').trim();
  var m = s.match(/^(?:(\d{1,2})-(\d{1,2})\s+)?(\d{1,2}):(\d{2})$/);
  if (!m) return 0;
  var now = new Date(), d = new Date();
  if (m[1]) { d.setMonth(parseInt(m[1], 10) - 1); d.setDate(parseInt(m[2], 10)); }
  d.setHours(parseInt(m[3], 10), parseInt(m[4], 10), 0, 0);
  var ts = d.getTime();
  if (!m[1] && ts > now.getTime() + 60000) ts -= 86400000;
  return ts;
}
function showRecvWinSheet() {
  if (S.tab !== 'recv') return;
  var cur = recvWinH(), opts = recvWinOpts(), h = '', i, on, hit = false;
  h += '<div class="grab" data-recwclose="1"></div><div class="sh-body">';
  h += '<div class="sh-bar"><div class="sh-title">只看多久内的收货</div>' +
    '<button class="x-btn" data-recwclose="1" aria-label="关闭" type="button">✕</button></div>';
  h += '<div class="rw-opts">';
  for (i = 0; i < opts.length; i++) {
    on = Math.abs(opts[i].v - cur) < 0.0005;
    if (on) hit = true;
    h += '<button class="rw-opt' + (on ? ' on' : '') + '" data-recwset="' + opts[i].v + '" type="button">' + opts[i].t + '</button>';
  }
  h += '</div>';
  h += '<div class="rw-custom"><span>自定义</span>' +
    '<input id="rwIn" class="rcv-in" type="number" min="1" step="1" placeholder="填小时数，比如 4" value="' + (hit ? '' : (Math.round(cur * 100) / 100)) + '">' +
    '<button class="mini-btn rw-ok" id="rwOk" type="button">确定</button></div>';
  h += '</div>';
  $('sheet').innerHTML = h;
  $('sheet').setAttribute('data-kind', 'recw');
  $('sheet').classList.add('on');
  $('sheetMask').classList.add('on');
}
function ralGroups(its) {
  var map = {}, order = [], i;
  for (i = 0; i < its.length; i++) {
    var it = its[i], k = String(it.who || '未知');
    if (!map[k]) { map[k] = { who: k, wx: '', items: [], price: 0, gold: 0, n: 0, keys: [] }; order.push(k); }
    var g = map[k];
    g.items.push(it);
    g.price += (it.price || 0);
    g.gold += (it.gold || 0);
    g.n += 1;
    g.keys.push(ralKey(it));
    if (!g.wx && it.wx) g.wx = it.wx;
  }
  var out = [];
  for (i = 0; i < order.length; i++) out.push(map[order[i]]);
  /* 单卡金币排序（默认从大到小） */
  out.sort(function (a, b) {
    var d = (b.gold || 0) - (a.gold || 0);
    return S.ralDesc ? d : -d;
  });
  return out;
}
function ralW(n) {
  var v = Math.round((n || 0) / 100) / 100;
  return (Math.round(v * 100) / 100) + '';
}
function ralGroupText(g) {
  var ratio = String((window.S && S.ralRatio) || '11000').trim() || '11000';
  var L = [];
  L.push('以下区有货 ' + g.items.length + ' 条 · ' + g.who + (g.wx ? '·' + g.wx : ''));
  L.push('时间：' + (g.items[0] && g.items[0].at ? g.items[0].at : ''));
  L.push('比例：' + ratio);
  L.push('');
  for (var i = 0; i < g.items.length; i++) {
    var it = g.items[i];
    L.push((i + 1) + '. ' + (it.srv || '') + '　收货' + (it.price == null ? '' : it.price) + 'w');
    L.push('   金币库存 ' + ralW(it.gold) + 'w');
  }
  return L.join('\n');
}
function ralBlock() {
  if (!RAL.on) return '';
  if (!RAL.url) {
    return '<div class="ral-card"><div class="ral-hd"><span>实时收货提醒</span>' +
      '<span class="ral-st off">未设置地址</span></div>' +
      '<div class="ral-empty">去「设置」填电脑端的提醒地址，比如 http://你的域名:9098</div></div>';
  }
  if (RAL.err && !RAL.lastOk) {
    return '<div class="ral-card"><div class="ral-hd"><span>实时收货提醒</span>' +
      '<span class="ral-st off">连接失败</span></div>' +
      '<div class="ral-empty">' + esc(RAL.err) + '</div></div>';
  }
  var _all = ralIn(true);
  var _in = ralIn();
  var its = _in.slice(0, 200);
  var h = '<div class="ral-card"><div class="ral-hd"><span>实时收货提醒</span>' +
    '<span class="ral-st">' + esc(ralStatus()) + (ralPcAge() ? ' · ' + esc(ralPcAge()) : '') + ' · 共 ' + _in.length + ' 条</span></div>';
  h += ralLinkHtml();
  if (!its.length) {
    h += '<div class="ral-empty">还没有命中，蹲着就行</div></div>';
    return h;
  }
  var GG = ralGroups(its);
  RALIT = {};
  var _tg = 0, _tn = 0;
  for (var _gi0 = 0; _gi0 < GG.length; _gi0++) { _tg += (GG[_gi0].gold || 0); _tn += GG[_gi0].items.length; }
  h += '<div class="ral-sum">' +
    '<button class="ral-sortb tap" data-ralsort="1" type="button">金币<i>' + (S.ralDesc ? '▼' : '▲') + '</i></button>' +
    '<span class="ral-sum-v">' + _tn + ' 条 · ' + GG.length + ' 人 · 合计 ' + (Math.round(_tg / 100) / 100).toFixed(2) + 'w</span></div>';
  h += '<div class="ral-glist">';
  for (var _gi = 0; _gi < GG.length; _gi++) {
    var _g = GG[_gi];
    var _myN = ralSentN(ralGKey(_g));
    var _pcSent = false, _srvN = 0;
    for (var _si = 0; _si < _g.items.length; _si++) {
      var _k3 = ralSentKey(_g.items[_si]);
      if (RAL.sentPc[_k3]) _pcSent = true;
      if ((RAL.sentMb[_k3] || 0) > _srvN) _srvN = RAL.sentMb[_k3];
    }
    var _nSent = Math.max(_myN, _srvN);
    h += '<div class="ral-grpwrap">' +
      (_pcSent ? '' : '<button class="ral-act ral-act-del" data-raldel="' + _gi + '" type="button">已出货</button>');
    h += '<div class="ral-grp' + (_pcSent ? ' lock' : '') + '">';
    h += '<div class="ral-grp-hd">' +
      '<span class="ral-grp-name tap" data-ralwho="' + _gi + '" title="点一下复制昵称">' + esc(_g.who) + '</span>' +
      (_g.wx ? '<span class="ral-grp-wx">' + esc(_g.wx) + '</span>' : '') +
      (_pcSent
        ? '<button class="ral-grp-cp is-lock" type="button" disabled>' + (_nSent ? ('手机已发送 ' + _nSent) : '电脑已发送') + '</button>'
        : '<button class="ral-grp-cp' + (_nSent ? ' has-n' : '') + '" data-ralcp="' + _gi + '" type="button">' + (_nSent ? ('手机已发送 ' + _nSent) : '复制') + '</button>') +
      (_pcSent
        ? '<button class="ral-grp-wxbtn is-lock" type="button" disabled title="电脑已发送">' + RCV_WX_SVG + '</button>'
        : '<button class="ral-grp-wxbtn" data-ralwx="' + _gi + '" type="button" title="复制微信号">' + RCV_WX_SVG + '</button>') +
      (_pcSent ? '<span class="ral-sent ral-sent-pc">电脑已发</span>' : '') +
      '<span class="ral-grp-n">' + _g.items.length + ' 条 · ' + (Math.round(_g.price * 100) / 100) + 'w</span>' +
      '</div>';
    for (var _jj = 0; _jj < _g.items.length; _jj++) {
      var it = _g.items[_jj];
      RALIT[_gi + '_' + _jj] = { it: it, who: _g.who, wx: _g.wx };
      h += '<div class="ral-it">' +
        '<span class="ral-idx">' + (_jj + 1) + '.</span>' +
        '<button class="ral-srv ral-jump" data-ralzone="' + esc(it.srv || '') + '" data-ralprice="' + esc(String(it.price == null ? '' : it.price)) + '" type="button">' + esc(it.srv || '') + '</button>' +
        '<span class="ral-price">收 ' + esc(String(it.price == null ? '' : it.price)) + 'w</span>' +
        '<button class="ral-dev ral-jump" data-raldev="' + esc(String(it.dev == null ? '' : it.dev)) + '" data-ralprice="' + esc(String(it.price == null ? '' : it.price)) + '" type="button">设备 ' + esc(String(it.dev == null ? '?' : it.dev)) + '</button>' +
        '<span class="ral-gold">' + (Math.round((it.gold || 0) / 100) / 100) + 'w</span>' +
        '<span class="ral-at">' + esc(it.at || '') + '</span>' +
        '</div>';
    }
    h += '</div>';
    h += '</div>';
  }
  h += '</div></div>';
  RAL._g = GG;
  return h;
}
/* 出货队列里点「设备 / 区」：当场弹二级卡片，列这台设备 / 这个区的所有库存（后台实时） */
var RALIT = {};
var SHEET = null;   /* {kind:'dev'|'srv', key, price} */

function sheetRows() {
  if (!SHEET) return [];
  var k = String(SHEET.key == null ? '' : SHEET.key).trim();
  var arr;
  if (SHEET.kind === 'dev') {
    var qn = parseInt(k, 10);
    arr = S.rows.filter(function (r) {
      var dv = String(r.dev == null ? '' : r.dev).trim();
      if (dv === k) return true;
      return /^\d+$/.test(k) && isFinite(qn) && devNum(r) === qn;
    });
  } else {
    arr = S.rows.filter(function (r) { return String(r.srv == null ? '' : r.srv).trim() === k; });
  }
  /* 只算真实库存：金币为 0 的空号、已标出货的账号都不算 */
  var sk = RAL.soldA || {}, alive = [];
  for (var i2 = 0; i2 < arr.length; i2++) {
    var r2 = arr[i2];
    if ((r2.gold || 0) <= 0) continue;
    var a2 = String(r2.acct || '').trim();
    var m2 = a2 ? sk[a2] : null;
    if (m2 && (typeof m2 !== 'object' || m2[String(r2.srv || '').trim()])) continue;
    alive.push(r2);
  }
  arr = alive;
  arr.sort(function (a, b) { return (b.gold || 0) - (a.gold || 0); });
  return arr;
}

function sheetHtml() {
  if (!SHEET) return '';
  var rows = sheetRows();
  var tot = 0, i;
  for (i = 0; i < rows.length; i++) tot += rows[i].gold || 0;
  var title = SHEET.kind === 'dev' ? ('设备 ' + esc(String(SHEET.key == null ? '?' : SHEET.key))) : esc(String(SHEET.key || ''));
  var h = '<div class="rals-mask" data-ralsclose="1"></div><div class="rals-body">' +
    '<div class="rals-hd"><b>' + title + '</b>' +
    '<span class="rals-cnt">' + rows.length + ' 个号 · 合计 ' + (Math.round(tot / 100) / 100) + 'w</span>' +
    '<button class="rals-x" data-ralsclose="1" type="button">✕</button></div>';
  if (!rows.length) {
    h += '<div class="rals-empty">' + (S.token || S.rows.length ? '后台里没有这台设备 / 这个区的号' : '正在拉后台数据…') + '</div>';
  } else {
    h += '<div class="rals-list">';
    for (i = 0; i < rows.length; i++) {
      var r = rows[i], g = Math.round((r.gold || 0) / 100) / 100;
      var bad = isBad(r);
      h += '<div class="rals-it' + (bad ? ' bad' : '') + '">' +
        '<span class="rals-i-srv">' + esc(String(r.srv || r.cross || '—')) + '</span>' +
        '<span class="rals-i-acct">' + esc(String(r.acct || '')) + '</span>' +
        '<span class="rals-i-gold">' + g + 'w</span>' +
        '<span class="rals-i-st">' + esc(String(r.status || '')) + '</span></div>';
    }
    h += '</div>';
  }
  h += '<div class="rals-btns"><button class="rals-b1" data-ralsclose="1" type="button">关闭</button></div>';
  h += '</div>';
  return h;
}

function drawSheet() {
  var old = document.getElementById('ralSheet');
  if (!SHEET) {
    if (old) { old.classList.remove('on'); setTimeout(function () { if (old.parentNode) old.parentNode.removeChild(old); }, 190); }
    return;
  }
  if (!old) {
    var d = document.createElement('div');
    d.className = 'rals-wrap';
    d.id = 'ralSheet';
    d.innerHTML = sheetHtml();
    document.body.appendChild(d);
    setTimeout(function () { d.classList.add('on'); }, 16);
    return;
  }
  old.innerHTML = sheetHtml();
}

function ralOpenSheet(kind, key, price) {
  SHEET = { kind: kind, key: key, price: price };
  drawSheet();   /* 先拿手上现有数据把卡片画出来，不等网络 */
  var age = Date.now() - (S.stamp || 0);
  if (age > 60000 && !busy) {
    /* 让卡片先上屏（两帧后再拉后台），避免同步请求把界面卡住造成点击延迟 */
    requestAnimationFrame(function () {
      setTimeout(function () { if (SHEET && !busy) refresh(true); }, 300);
    });
  } else if (busy) {
    setTimeout(function () { if (SHEET) drawSheet(); }, 260);
  }
}

function ralRefreshSoon(n) {
  if (busy) { if ((n || 0) < 10) setTimeout(function () { ralRefreshSoon((n || 0) + 1); }, 700); return; }
  refresh(true);
}
function ralCloseSheet() {
  SHEET = null;
  drawSheet();
}
/* 卡片左右滑：左滑出「已出货」，右滑出「已发送」 */
var _swp = { el: null, wrap: null, x0: 0, y0: 0, dx: 0, lock: 0 };
document.addEventListener('touchstart', function (ev) {
  var t = ev.target;
  if (!t || !t.closest) return;
  var w = t.closest('.ral-grpwrap');
  if (!w) return;
  var g = w.querySelector('.ral-grp');
  if (!g) return;
  var p = ev.touches[0];
  _swp.el = g; _swp.wrap = w; _swp.x0 = p.clientX; _swp.y0 = p.clientY; _swp.dx = 0; _swp.lock = 0;
  g.classList.add('swiping');
  /* 其他已经滑开的卡复位 */
  try {
    var wraps = document.querySelectorAll('.ral-grpwrap.open');
    for (var oi = 0; oi < wraps.length; oi++) {
      if (wraps[oi] === w) continue;
      wraps[oi].classList.remove('open');
      var og = wraps[oi].querySelector('.ral-grp');
      if (og) og.style.transform = 'translateX(0)';
    }
  } catch (e) {}
}, { passive: true });
document.addEventListener('touchmove', function (ev) {
  if (!_swp.el) return;
  var p = ev.touches[0];
  var dx = p.clientX - _swp.x0, dy = p.clientY - _swp.y0;
  var ax = Math.abs(dx), ay = Math.abs(dy);
  if (!_swp.lock) {
    if (ax < 10 && ay < 10) return;
    /* 只有明显横向才接管，纵向一律交给页面滚动 */
    _swp.lock = (ax > 14 && ax > ay * 1.8) ? 1 : 2;
  }
  if (_swp.lock !== 1) return;
  if (ev.cancelable) ev.preventDefault();
  var d = Math.max(-96, Math.min(96, dx));
  _swp.dx = d;
  _swp.el.style.transform = 'translateX(' + d + 'px)';
}, { passive: false });
document.addEventListener('touchend', function () {
  if (!_swp.el) return;
  var g = _swp.el, w = _swp.wrap, d = _swp.dx;
  _swp.el = null; _swp.wrap = null;
  g.classList.remove('swiping');
  if (d <= -46) { g.style.transform = 'translateX(-88px)'; if (w) w.classList.add('open'); }
  else if (d >= 46) { g.style.transform = 'translateX(88px)'; if (w) w.classList.add('open'); }
  else { g.style.transform = 'translateX(0)'; if (w) w.classList.remove('open'); }
}, { passive: true });
/* 点卡片其他位置把滑开的收回去 */
document.addEventListener('touchstart', function (ev) {
  var t = ev.target;
  if (!t || !t.closest) return;
  if (t.closest('.ral-act')) return;
  try {
    var wraps = document.querySelectorAll('.ral-grpwrap.open');
    for (var oi = 0; oi < wraps.length; oi++) {
      var w = wraps[oi];
      if (w.contains(t)) continue;
      w.classList.remove('open');
      var og = w.querySelector('.ral-grp');
      if (og) og.style.transform = 'translateX(0)';
    }
  } catch (e) {}
}, { passive: true });

document.addEventListener('click', function (ev) {
  var t = ev.target;
  if (!t || !t.closest) return;
  if (t.closest('#ralBar .ral-x')) { var b = $('ralBar'); if (b) b.remove(); ev.stopPropagation(); return; }
  if (t.closest('[data-ralsclose]')) { ralCloseSheet(); ev.stopPropagation(); return; }
  if (t.closest('#ralBar')) { ralOpenRecv(); return; }
  if (t.closest('.ral-grp.lock')) {
    toast('这张卡电脑端已经发过了，手机端不重复发');
    ev.stopPropagation();
    return;
  }
  var _rnb = t.closest('[data-ralwho]');
  if (_rnb) {
    var _ng = (RAL._g || [])[parseInt(_rnb.dataset.ralwho, 10) || 0];
    if (_ng) { copyText(_ng.who); toast('已复制昵称 ' + _ng.who); }
    ev.stopPropagation();
    return;
  }
    if (t.closest && t.closest('[data-ralsort]')) {
      S.ralDesc = S.ralDesc ? 0 : 1;
      try { localStorage.setItem('mg_raldesc', S.ralDesc ? '1' : '0'); } catch (e) {}
      render();
      return;
    }
    var _rxb = t.closest('[data-ralwxt]');
  if (_rxb) { ev.stopPropagation(); return; }
  var _del = t.closest('[data-raldel]');
  if (_del) {
    var _dg = (RAL._g || [])[parseInt(_del.dataset.raldel, 10) || 0];
    if (_dg) {
      for (var _dk = 0; _dk < _dg.keys.length; _dk++) S.ralSold[_dg.keys[_dk]] = Date.now();
      saveRalState();
      ralReportSold(_dg);
      /* 只移掉这次明确标出货的条目，等电脑端下一次 /rcv 为准，不做长期本地隐藏 */
      var _dks = {};
      for (var _dki = 0; _dki < _dg.keys.length; _dki++) _dks[_dg.keys[_dki]] = 1;
      RAL.items = (RAL.items || []).filter(function (it) { return !_dks[ralKey(it)]; });
      toast('已标为出货 · ' + _dg.who + '（电脑端同步）');
      render();
    }
    ev.stopPropagation();
    return;
  }
  var _snd = t.closest('[data-ralsnd]');
  if (_snd) {
    var _sg = (RAL._g || [])[parseInt(_snd.dataset.ralsnd, 10) || 0];
    if (_sg) {
      copyText(ralGroupText(_sg));
      var _gk = ralGKey(_sg), _nn = ralSentBump(_gk);
      saveRalState();
      ralReportSent(_sg);
      toast('已复制 ' + _sg.who + ' 的 ' + _sg.items.length + ' 条（第 ' + _nn + ' 次）');
      render();
    }
    ev.stopPropagation();
    return;
  }
  var _rcp = t.closest('[data-ralcp]');
  if (_rcp) {
    var _cg = (RAL._g || [])[parseInt(_rcp.dataset.ralcp, 10) || 0];
    if (_cg) {
      copyText(ralGroupText(_cg));
      var _ck = ralGKey(_cg), _cn = ralSentBump(_ck);
      saveRalState();
      /* 立即改按钮文案，不等整页重绘 */
      try {
        _rcp.textContent = '手机已发送 ' + _cn;
        _rcp.classList.add('has-n');
      } catch (e) { }
      ralReportSent(_cg);
      toast('手机已发送 ' + _cg.who + ' 的 ' + _cg.items.length + ' 条（第 ' + _cn + ' 次）');
      shareText(ralGroupText(_cg));
    }
    ev.stopPropagation();
    return;
  }
  var _rwb2 = t.closest('[data-ralwx]');
  if (_rwb2) {
    var _wg = (RAL._g || [])[parseInt(_rwb2.dataset.ralwx, 10) || 0];
    if (_wg) {
      if (/Android/i.test(navigator.userAgent || '')) {
        /* 安卓版：点微信图标 = 复制这组收货信息 + 记一次「手机已发送」+ 打开微信（不自动发送） */
        copyText(ralGroupText(_wg));
        var _wk = ralGKey(_wg), _wn = ralSentBump(_wk);
        saveRalState();
        ralReportSent(_wg);
        try {
          var _wcp = _rwb2.parentNode && _rwb2.parentNode.querySelector('[data-ralcp]');
          if (_wcp) {
            _wcp.textContent = '手机已发送 ' + _wn;
            _wcp.classList.add('has-n');
          }
        } catch (e) {}
        var _opened = false;
        try {
          if (window.Native && typeof window.Native.openWeChat === 'function') {
            _opened = !!window.Native.openWeChat();
          } else if (window.MHNative && typeof window.MHNative.openWeChat === 'function') {
            _opened = !!window.MHNative.openWeChat();
          }
        } catch (e) {}
        if (_opened) {
          toast('手机已发送 ' + _wg.who + ' 的 ' + _wg.items.length + ' 条（第 ' + _wn + ' 次），已复制并打开微信');
        } else {
          toast('手机已发送 ' + _wg.who + ' 的 ' + _wg.items.length + ' 条（第 ' + _wn + ' 次），已复制，请打开微信粘贴发送');
        }
        ev.stopPropagation();
        return;
      }
      var _wv = _wg.wx || _wg.who;
      copyText(_wv);
      toast(_wg.wx ? ('已复制微信号 ' + _wg.wx) : '没查到微信号，已复制昵称');
      shareText(_wv);
    }
    ev.stopPropagation();
    return;
  }
  if (t.closest('#cfgRalTest')) {
    RAL.url = ($('cfgRalUrl') && $('cfgRalUrl').value || RAL.url || '').trim();
    RAL.on = true;
    ralSaveCfg();
    ralNativeCfg(true);
    ralNativeSend('test', {});
    ralFetch(true);
    return;
  }
}, true);
/* 安卓原生自动发送的回调：成功就按「手机已发送」记账（和手动点复制同一套） */
window.MHOnWxState = function (s) { if (s) toast(String(s)); };
window.MHOnWxResult = function (ok, name, msg) {
  var g = window.__wxPending;
  if (!ok) { var _lg = ''; try { _lg = String(MHNative.wxLog() || '').split(/\n/).slice(-5).join(' / '); } catch (e) {} toast((msg || '发送失败') + (_lg ? ' · ' + _lg : '')); return; }
  var gs = (RAL && RAL._g) || [];
  for (var i = 0; i < gs.length; i++) { if (gs[i].who === name) { g = gs[i]; break; } }
  if (!g) { toast('已发送 ' + name); return; }
  try {
    var k = ralGKey(g), n = ralSentBump(k);
    saveRalState();
    ralReportSent(g);
    toast('手机已发送 ' + g.who + ' 的 ' + g.items.length + ' 条（第 ' + n + ' 次）');
    render();
  } catch (e) { toast('已发送 ' + name); }
};
document.addEventListener('input', function (ev) {
  var t = ev.target;
  if (t && t.id === 'ralRatio') {
    S.ralRatio = String(t.value || '').trim() || '11000';
    localStorage.setItem('ms_ral_ratio', S.ralRatio);
    return;
  }
}, true);
document.addEventListener('input', function (ev) {
  if (ev.target && ev.target.id === 'cfgRalUrl') {
    RAL.url = ev.target.value.trim();
    ralSaveCfg();
  }
}, true);
document.addEventListener('click', function (ev) {
  var t = ev.target;
  if (t && t.closest && t.closest('#cfgRalSt')) {
    RAL.on = !RAL.on;
    ralSaveCfg();
    ralNativeCfg(true);
    ralPaintCfg();
    toast(RAL.on ? '收货提醒已开' : '收货提醒已关');
    if (RAL.on) ralFetch(true);
  }
}, true);
/* 设置页「通知」开关：后台状态栏通知 + 锁屏通知 */
function ralSwHtml(on, cls, id, attr) {
  return '<button class="mh-sw' + (on ? ' on' : '') + (cls ? ' ' + cls : '') + '" id="' + (id || 'cfgRalNotify') + '" ' + (attr || 'data-ralnotify') + '="1" type="button" role="switch" aria-checked="' + (on ? 'true' : 'false') + '"><i></i></button>';
}
document.addEventListener('click', function (ev) {
  var t = ev.target;
  var sw = (t && t.closest) ? t.closest('[data-rallink]') : null;
  if (!sw) return;
  RAL.linkNotify = !RAL.linkNotify;
  try { localStorage.setItem('mg_rallink', RAL.linkNotify ? '1' : '0'); } catch (e) {}
  sw.classList.toggle('on', RAL.linkNotify);
  sw.setAttribute('aria-checked', RAL.linkNotify ? 'true' : 'false');
  ralNativeCfg(true);
  if (RAL.linkNotify) ralNativeAsk();
  toast(RAL.linkNotify ? '链路断了会推提醒' : '链路断了提醒已关');
}, true);
document.addEventListener('click', function (ev) {
  var t = ev.target;
  var sw = (t && t.closest) ? t.closest('[data-ralnotify]') : null;
  if (!sw) return;
  RAL.notify = !RAL.notify;
  try { localStorage.setItem('mg_ralnotify', RAL.notify ? '1' : '0'); } catch (e) {}
  sw.classList.toggle('on', RAL.notify);
  sw.setAttribute('aria-checked', RAL.notify ? 'true' : 'false');
  ralNativeCfg(true);
  if (RAL.notify) ralNativeAsk();
  toast(RAL.notify ? '收货通知已开（后台状态栏 + 锁屏）' : '收货通知已关');
}, true);
try { ralStart(); } catch (e) {}
