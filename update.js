/* 法答网精选答问知识库 —— 官网同步模块
 * APK 环境：原生 HTTP 抓官网搜索页发现新批次 + 解析正文，合并到本地缓存（绕过 CORS）
 * 网页环境：同源拉取最新 data.js（云端定时任务已同步官网）
 * 数据存 localStorage，页面加载时优先用缓存覆盖内置快照。
 */
(function () {
  'use strict';
  var LS_DATA = 'fada_data_v1', LS_META = 'fada_meta_v1';
  var CN = { '零':0,'一':1,'二':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9 };

  // 启动时同步应用本地缓存（必须同步执行，位于主脚本之前）
  try {
    var cached = localStorage.getItem(LS_DATA);
    if (cached) {
      var arr = JSON.parse(cached);
      if (Array.isArray(arr) && arr.length) window.FADA_DATA = arr;
    }
  } catch (e) {}

  function cn2num(s) {
    s = (s || '').trim();
    if (/^\d+$/.test(s)) return parseInt(s, 10);
    if (s === '十') return 10;
    if (s.indexOf('十') >= 0) {
      var p = s.split('十');
      return (p[0] ? CN[p[0]] : 1) * 10 + (p[1] ? CN[p[1]] : 0);
    }
    var n = 0;
    for (var i = 0; i < s.length; i++) n = n * 10 + (CN[s[i]] || 0);
    return n;
  }

  function getHttp() {
    var C = window.Capacitor;
    if (C && C.Plugins) {
      if (C.Plugins.Http && typeof C.Plugins.Http.get === 'function') return C.Plugins.Http;
      if (C.Plugins.CapacitorHttp && typeof C.Plugins.CapacitorHttp.get === 'function') return C.Plugins.CapacitorHttp;
    }
    if (window.CapacitorHttp && typeof window.CapacitorHttp.get === 'function') return window.CapacitorHttp;
    return null;
  }
  var NATIVE = !!getHttp();

  async function httpGet(url) {
    var H = getHttp();
    if (H) {
      var r = await H.get({ url: url, headers: { 'User-Agent': 'Mozilla/5.0' }, timeout: 30000 });
      return typeof r.data === 'string' ? r.data : JSON.stringify(r.data || {});
    }
    var resp = await fetch(url, { cache: 'no-store' });
    return await resp.text();
  }

  function guessTopic(q) {
    var map = [
      ['刑事','犯罪|刑罚|缓刑|吸毒|贩毒|盗窃|诈骗|受贿|渎职|赌博|刑期|数罪|自首|立功|累犯|监狱|假释|减刑|没收|毒品'],
      ['执行','被执行人|执行法院|执行异议|代位权|以物抵债|执行担保|执行和解|追加.*被执行人|保全|冻结|查封|拍卖'],
      ['婚家','离婚|夫妻|婚姻|抚养|赡养|继承|收养|彩礼|家庭|子女|配偶|监护'],
      ['劳动','劳动|工伤|社保|社会保险|工资|加班|解除劳动合同|劳动者|用人单位'],
      ['公司','股东|股权|公司|出资|决议|法定代表人|破产|清算|债权人'],
      ['合同','合同|债权|债务|违约|利息|借款|买卖|租赁|担保|定金|时效|抵销|解除'],
      ['行政','行政|行政处罚|行政许可|行政赔偿|复议|被告|政府'],
      ['知产','专利|商标|著作权|知识产权|不正当竞争|技术秘密'],
      ['人格权','名誉|隐私|肖像|人格|个人信息|姓名权'],
      ['环境','环境|生态|污染|赔偿磋商|公益诉讼']
    ];
    for (var i = 0; i < map.length; i++) if (new RegExp(map[i][1]).test(q)) return map[i][0];
    return '综合';
  }

  function blockText(el) {
    var out = '';
    var blocks = { p:1, div:1, br:1, strong:1, h1:1, h2:1, h3:1, li:1, td:1 };
    (function walk(n) {
      if (n.nodeType === 3) { out += n.nodeValue; return; }
      if (n.nodeType !== 1) return;
      for (var c = n.firstChild; c; c = c.nextSibling) walk(c);
      if (blocks[n.tagName.toLowerCase()]) out += '\n';
    })(el);
    return out;
  }

  function parsePage(html, batch, url) {
    var doc = new DOMParser().parseFromString(html, 'text/html');
    var z = doc.querySelector('#zoom') || doc.querySelector('.txt_txt') ||
            doc.querySelector('.TRS_Editor') || doc.querySelector('.yui-g') ||
            doc.querySelector('.article-content') || doc.querySelector('.content');
    if (!z) return [];
    var h1 = doc.querySelector('h1') || doc.querySelector('.title');
    var title = h1 ? h1.textContent.replace(/\s+/g, '') : '';
    title = title.replace(/^法答网精选答问[（(]?第?[一二三四五六七八九十\d]+批[）)]?[—\-]*/, '')
                 .replace(/法答网精选答问/g, '') || ('第' + batch + '批');
    var dtm = html.match(/(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})/);
    var date = dtm ? dtm[1] + '-' + ('0' + dtm[2]).slice(-2) + '-' + ('0' + dtm[3]).slice(-2) : '';

    var qr = /^问题\s*(\d+)\s*[：:]\s*(.+)$/;
    function paras(raw) {
      return raw.split('\n').map(function (s) { return s.replace(/\s+/g, ' ').trim(); }).filter(Boolean);
    }
    var list = paras(blockText(z));
    if (list.filter(function (p) { return qr.test(p); }).length < 2) {
      list = paras(z.textContent || '');
    }
    var qa = [], cur = null;
    list.forEach(function (p) {
      var m = p.match(qr);
      if (m) {
        if (cur) qa.push(cur);
        cur = { id: batch + '-' + m[1], batch: batch, batchTitle: title,
                topic: guessTopic(m[2]), question: m[2].trim(), parts: [],
                consultant: '', expert: '', url: url, source: '最高人民法院官网', date: date };
        return;
      }
      if (!cur) return;
      if ((m = p.match(/^咨询人\s*[：:]\s*(.+)$/))) { cur.consultant = m[1].trim(); return; }
      if ((m = p.match(/^(?:答疑专家|答复专家)\s*[：:]\s*(.+)$/))) { cur.expert = m[1].trim(); return; }
      if ((m = p.match(/^答疑意见\s*[：:]\s*(.*)$/))) { if (m[1].trim()) cur.parts.push(m[1].trim()); return; }
      if (/开栏语|开栏的话|法答网是最高人民法院|信息来源|责任编辑/.test(p)) return;
      cur.parts.push(p);
    });
    if (cur) qa.push(cur);
    qa.forEach(function (q) { q.answer = q.parts.join('\n\n'); delete q.parts; });
    return qa;
  }

  async function discover() {
    var found = {};
    for (var pg = 1; pg <= 8; pg++) {
      var url = 'https://www.court.gov.cn/search.html?content=' +
                encodeURIComponent('法答网精选答问') + '&page=' + pg;
      var html;
      try { html = await httpGet(url); } catch (e) { break; }
      var doc = new DOMParser().parseFromString(html, 'text/html');
      var links = doc.querySelectorAll('a[href]');
      for (var i = 0; i < links.length; i++) {
        var href = links[i].getAttribute('href') || '';
        var m = href.match(/\/zixun\/xiangqing\/(\d+)\.html/);
        var t = (links[i].textContent || '').replace(/\s+/g, '');
        if (m && t.indexOf('法答网') >= 0) {
          var bm = t.match(/第([一二三四五六七八九十百零\d]+)批/);
          if (bm) { var b = cn2num(bm[1]); if (b > 0) found[b] = 'https://www.court.gov.cn/zixun/xiangqing/' + m[1] + '.html'; }
        }
      }
    }
    return found;
  }

  function mergeData(added) {
    var data = (window.FADA_DATA || []).slice();
    var seen = {};
    data.forEach(function (q) { seen[q.id] = 1; });
    var fresh = added.filter(function (q) { return q && q.question && q.answer && !seen[q.id]; });
    fresh.forEach(function (q) { data.push(q); });
    data.sort(function (a, b) { return b.batch - a.batch || a.id.localeCompare(b.id); });
    return { data: data, fresh: fresh };
  }

  function save(data, silent) {
    try {
      localStorage.setItem(LS_DATA, JSON.stringify(data));
      localStorage.setItem(LS_META, JSON.stringify({ lastSync: Date.now(), count: data.length }));
    } catch (e) {}
    if (!silent && data) location.reload();
  }

  function setStatus(txt, cls) {
    var el = document.getElementById('ubText');
    if (!el) return;
    el.textContent = txt;
    el.className = 'ub-text' + (cls ? ' ' + cls : '');
  }

  async function check(silent) {
    var btn = document.getElementById('updateBtn');
    if (btn && !silent) btn.disabled = true;
    setStatus(NATIVE ? '正在连接最高人民法院官网…' : '正在获取最新数据…');
    var added = [];
    try {
      if (NATIVE) {
        var found = await discover();
        var have = {};
        (window.FADA_DATA || []).forEach(function (q) { have[q.batch] = 1; });
        var news = Object.keys(found).map(Number).filter(function (b) { return !have[b]; }).sort(function (a, b) { return a - b; });
        if (!news.length) {
          var m = JSON.parse(localStorage.getItem(LS_META) || '{}');
          setStatus('已是最新 · 共 ' + (window.FADA_DATA || []).length + ' 条', 'ok');
          if (m.lastSync) localStorage.setItem(LS_META, JSON.stringify(m));
          if (btn) btn.disabled = false;
          return;
        }
        setStatus('发现新批次：第 ' + news.join('、') + ' 批，正在解析…');
        for (var i = 0; i < news.length; i++) {
          var html = await httpGet(found[news[i]]);
          var qa = parsePage(html, news[i], found[news[i]]);
          added = added.concat(qa);
        }
      } else {
        var text = await httpGet('./data.js');
        var mm = text.match(/window\.FADA_DATA\s*=\s*(\[[\s\S]*\])\s*;/);
        if (!mm) throw new Error('数据格式无法识别');
        var latest = JSON.parse(mm[1]);
        var curCount = (window.FADA_DATA || []).length;
        if (latest.length <= curCount) {
          setStatus('已是最新 · 共 ' + curCount + ' 条', 'ok');
          if (btn) btn.disabled = false;
          return;
        }
        added = latest; // 网页端直接整体替换
      }
      if (NATIVE) {
        var res = mergeData(added);
        if (!res.fresh.length) {
          setStatus('官网有更新但无新增问答', 'ok');
          if (btn) btn.disabled = false;
          return;
        }
        setStatus('新增 ' + res.fresh.length + ' 条，正在载入…', 'ok');
        save(res.data, silent);
        if (!silent) return;
      } else {
        setStatus('已更新至 ' + added.length + ' 条，正在载入…', 'ok');
        save(added, silent);
        if (!silent) return;
      }
    } catch (e) {
      var msg = (e && e.message ? e.message : '网络异常');
      if (!NATIVE && location.protocol === 'file:') {
        msg = '本地文件模式无法在线更新，请打开在线版或使用 App';
      }
      setStatus('更新失败：' + msg + '（已保留现有数据）', 'err');
      if (btn) btn.disabled = false;
    }
  }

  function injectUI() {
    if (document.getElementById('updateBar')) return;
    var wrap = document.querySelector('.search-wrap');
    if (!wrap) return;
    var bar = document.createElement('div');
    bar.id = 'updateBar';
    bar.innerHTML = '<span class="ub-dot"></span>' +
      '<span class="ub-text" id="ubText">当前收录 ' + (window.FADA_DATA || []).length + ' 条</span>' +
      '<button id="updateBtn" class="ub-btn">↻ 检查官网更新</button>';
    wrap.parentNode.insertBefore(bar, wrap.nextSibling);
    var style = document.createElement('style');
    style.textContent =
      '#updateBar{display:flex;align-items:center;gap:10px;max-width:1120px;margin:14px auto 0;padding:10px 16px;' +
      'background:#fff;border:1px solid #e3e8ef;border-radius:10px;box-shadow:0 1px 3px rgba(20,40,80,.04)}' +
      '.ub-dot{width:9px;height:9px;border-radius:50%;background:#1a6fd4;flex:none}' +
      '.ub-text{font-size:13px;color:#5b6b80;flex:1}' +
      '.ub-text.ok{color:#1a8a5a}.ub-text.err{color:#c0392b}' +
      '.ub-btn{border:0;background:#1a6fd4;color:#fff;font-size:13px;padding:7px 14px;border-radius:7px;cursor:pointer}' +
      '.ub-btn:disabled{opacity:.55;cursor:wait}';
    document.head.appendChild(style);
    document.getElementById('updateBtn').addEventListener('click', function () { check(false); });
  }

  function boot() {
    injectUI();
    var meta = {};
    try { meta = JSON.parse(localStorage.getItem(LS_META) || '{}'); } catch (e) {}
    var last = meta.lastSync || 0;
    // 启动后 2 秒静默检查一次（12 小时间隔，避免频繁打扰）
    if (Date.now() - last > 12 * 3600 * 1000) {
      setTimeout(function () { check(true); }, 2000);
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
