// 관리자 통계 화면. Google 로그인으로 받은 임시 토큰으로 애널리틱스 데이터를 직접 불러온다.
// 통계 숫자와 토큰은 파일이나 저장소에 남기지 않는다. 볼 수 있는 사람은 애널리틱스 속성 권한으로 정해진다.
(function () {
  var cfg = document.getElementById('admin').dataset;
  var API = 'https://analyticsdata.googleapis.com/v1beta/properties/' + cfg.property;
  var SCOPE = 'https://www.googleapis.com/auth/analytics.readonly';
  var $ = function (id) { return document.getElementById(id); };
  var token = null, client = null, days = 7, seq = 0;

  function won(n) { return Number(n || 0).toLocaleString('ko-KR'); }
  // 검색어·유입 경로·제목은 외부에서 들어온 값이라 항상 글자로만 넣는다.
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function svg(tag, attrs) { var n = document.createElementNS('http://www.w3.org/2000/svg', tag); Object.keys(attrs).forEach(function (k) { n.setAttribute(k, attrs[k]); }); return n; }
  function say(msg) { $('amsg').textContent = msg || ''; $('amsg').hidden = !msg; }

  function signedOut(msg) {
    token = null; seq++;
    $('dash').hidden = true; $('login').hidden = false;
    ['kpis', 'chart', 'ctable', 'lists'].forEach(function (id) { $(id).textContent = ''; });
    say(msg);
  }

  function login() {
    if (!window.google || !google.accounts) { say('Google 로그인을 불러오지 못했어요. 광고 차단 기능을 끄고 새로고침해 주세요.'); return; }
    client = client || google.accounts.oauth2.initTokenClient({
      client_id: cfg.client, scope: SCOPE, prompt: '',
      callback: function (r) {
        if (r.error || !google.accounts.oauth2.hasGrantedAllScopes(r, SCOPE)) { signedOut('통계 보기 권한을 허용해야 볼 수 있어요. 다시 로그인해 주세요.'); return; }
        token = r.access_token; load();
      },
      error_callback: function (err) {
        say(err.type === 'popup_failed_to_open' ? '로그인 창이 차단됐어요. 팝업을 허용하고 다시 눌러 주세요.' : '로그인 창이 닫혔어요. 다시 눌러 주세요.');
      }
    });
    say(''); client.requestAccessToken();
  }

  function call(method, body) {
    return fetch(API + ':' + method, {
      method: 'POST', headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    }).then(function (r) {
      if (r.ok) return r.json();
      return r.json().catch(function () { return {}; }).then(function (j) {
        var e = new Error('api'); e.status = r.status;
        e.disabled = JSON.stringify(j).indexOf('SERVICE_DISABLED') >= 0;
        throw e;
      });
    });
  }

  function report(dims, metrics, extra) {
    var r = { dateRanges: [{ startDate: days === 1 ? 'today' : (days - 1) + 'daysAgo', endDate: 'today' }],
      dimensions: dims.map(function (d) { return { name: d }; }), metrics: metrics.map(function (m) { return { name: m }; }) };
    Object.keys(extra || {}).forEach(function (k) { r[k] = extra[k]; });
    return r;
  }
  function eq(field, value, type) { return { filter: { fieldName: field, stringFilter: { matchType: type || 'EXACT', value: value } } }; }
  function top(metric, n) { return { limit: n, orderBys: [{ metric: { metricName: metric }, desc: true }] }; }

  function load() {
    var my = ++seq;
    $('login').hidden = true; $('dash').hidden = false; $('dash').classList.add('busy'); say('');
    var clicks = top('eventCount', 10);
    clicks.dimensionFilter = { andGroup: { expressions: [eq('eventName', 'click'), eq('linkDomain', 'coupang.com', 'ENDS_WITH')] } };
    clicks.metricAggregations = ['TOTAL'];
    var words = top('eventCount', 10); words.dimensionFilter = eq('eventName', 'view_search_results');
    Promise.all([
      call('batchRunReports', { requests: [
        report([], ['activeUsers', 'sessions', 'screenPageViews']),
        report([days === 1 ? 'hour' : 'date'], ['activeUsers', 'screenPageViews'], { limit: 100 }),
        report(['pagePath', 'pageTitle'], ['screenPageViews'], top('screenPageViews', 50)),
        report(['sessionSource'], ['sessions'], top('sessions', 10)),
        report(['pagePath', 'pageTitle'], ['eventCount'], clicks)
      ] }),
      call('batchRunReports', { requests: [report(['searchTerm'], ['eventCount'], words)] }),
      call('runRealtimeReport', { metrics: [{ name: 'activeUsers' }] })
    ]).then(function (r) {
      if (my !== seq) return;
      render(r[0].reports, r[1].reports[0], r[2]);
      $('dash').classList.remove('busy');
    }).catch(function (e) {
      if (my !== seq) return;
      $('dash').classList.remove('busy');
      if (e.status === 401) signedOut('로그인 시간이 끝났어요. 다시 로그인해 주세요.');
      else if (e.disabled) signedOut('Google Cloud에서 Analytics Data API가 꺼져 있어요.');
      else if (e.status === 403) signedOut('이 Google 계정은 싸유 통계를 볼 권한이 없어요. 관리자 계정으로 로그인해 주세요.');
      else if (e.status === 429) say('요청이 많아 잠시 막혔어요. 조금 뒤에 새로고침해 주세요.');
      else say('통계를 불러오지 못했어요. 잠시 뒤 새로고침해 주세요.');
    });
  }

  function rows(rep) {
    return ((rep && rep.rows) || []).map(function (r) {
      return { d: (r.dimensionValues || []).map(function (v) { return v.value; }), m: (r.metricValues || []).map(function (v) { return Number(v.value); }) };
    });
  }

  function series(rep) {
    var got = {}, out = [], now = new Date(Date.now() + 9 * 3600e3); // 한국시간
    rows(rep).forEach(function (r) { got[r.d[0]] = r.m; });
    function push(key, label) { var m = got[key] || [0, 0]; out.push({ label: label, users: m[0], views: m[1] }); }
    var i;
    if (days === 1) for (i = 0; i <= now.getUTCHours(); i++) push(('0' + i).slice(-2), i + '시');
    else for (i = days - 1; i >= 0; i--) {
      var d = new Date(now - i * 864e5).toISOString().slice(0, 10);
      push(d.replace(/-/g, ''), Number(d.slice(5, 7)) + '/' + Number(d.slice(8)));
    }
    return out;
  }

  function render(rep, words, live) {
    var t = (rows(rep[0])[0] || { m: [0, 0, 0] }).m, lv = (rows(live)[0] || { m: [0] }).m[0];
    var total = rep[4].totals && rep[4].totals[0] && rep[4].totals[0].metricValues ? rep[4].totals[0].metricValues[0].value : 0;
    var k = $('kpis'); k.textContent = '';
    [['지금 보는 사람', lv, '최근 30분'], ['방문자', t[0], '명'], ['방문 횟수', t[1], '회'], ['페이지 조회', t[2], '회'], ['쿠팡 클릭', total, '회']].forEach(function (x) {
      var box = el('div'); box.appendChild(el('dt', '', x[0]));
      var dd = el('dd', '', won(x[1])); dd.appendChild(el('small', '', x[2])); box.appendChild(dd); k.appendChild(box);
    });
    drawChart(series(rep[1]));
    var L = $('lists'); L.textContent = '';
    L.appendChild(list('많이 본 페이지', pages(rep[2]), '조회'));
    L.appendChild(list('들어온 경로', rows(rep[3]).map(function (r) { return { name: source(r.d[0]), n: r.m[0] }; }), '방문'));
    L.appendChild(list('쿠팡 클릭이 나온 페이지', pages(rep[4]), '클릭'));
    L.appendChild(list('사이트 안 검색어', rows(words).filter(function (r) { return r.d[0] && r.d[0] !== '(not set)'; }).map(function (r) { return { name: r.d[0], n: r.m[0] }; }), '검색'));
    $('upd').textContent = new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }) + ' 기준';
  }

  function source(s) { return { '(direct)': '직접 방문', '(not set)': '알 수 없음' }[s] || s; }
  function pages(rep) { // 제목이 바뀐 같은 주소는 하나로 합친다
    var by = {}, order = [];
    rows(rep).forEach(function (r) {
      var p = r.d[0];
      if (!by[p]) { by[p] = { name: r.d[1] && r.d[1] !== '(not set)' ? r.d[1].replace(/ - 싸유$/, '') : p, sub: p, n: 0 }; order.push(by[p]); }
      by[p].n += r.m[0];
    });
    return order.sort(function (a, b) { return b.n - a.n; }).slice(0, 10);
  }

  function list(title, items, unit) {
    var c = el('section', 'acard'), max = items.length ? items[0].n : 1;
    c.appendChild(el('h2', '', title));
    if (!items.length) { c.appendChild(el('p', 'anone', '아직 기록이 없어요.')); return c; }
    var ol = el('ol', 'alist');
    items.forEach(function (i) {
      var li = el('li'), nm = el('span', 'anm', i.name); nm.title = i.name;
      if (i.sub) nm.appendChild(el('small', '', i.sub));
      li.appendChild(nm); li.appendChild(el('b', '', won(i.n)));
      var bar = el('i'); bar.style.width = Math.max(2, i.n / max * 100) + '%'; li.appendChild(bar);
      li.setAttribute('aria-label', i.name + ', ' + unit + ' ' + won(i.n) + '회'); ol.appendChild(li);
    });
    c.appendChild(ol); return c;
  }

  function drawChart(data) {
    var box = $('chart'); box.textContent = '';
    var W = Math.max(280, box.clientWidth), H = 220, L = 40, R = 14, T = 14, B = 28;
    var peak = Math.max.apply(null, data.map(function (d) { return d.users; }));
    var step = 1; while (step * 4 < peak) step *= (String(step)[0] === '2' ? 2.5 : 2); // 1, 2, 5, 10 …
    var max = step * 4, n = data.length;
    var x = function (i) { return n === 1 ? (L + W - R) / 2 : L + i * (W - L - R) / (n - 1); }, y = function (v) { return T + (H - T - B) * (1 - v / max); };
    var s = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, width: W, height: H, role: 'img', tabindex: 0, 'aria-label': '방문자 추이. 좌우 화살표로 값을 볼 수 있어요.' });
    function text(tx, ty, str, anchor) { var t = svg('text', { x: tx, y: ty, 'text-anchor': anchor }); t.textContent = str; s.appendChild(t); }
    for (var g = 0; g <= 4; g++) { s.appendChild(svg('line', { x1: L, x2: W - R, y1: y(g * step), y2: y(g * step), class: 'grid1' })); text(L - 8, y(g * step) + 4, won(g * step), 'end'); }
    var every = Math.ceil(n / Math.max(2, Math.floor((W - L - R) / 56)));
    data.forEach(function (d, i) { if ((n - 1 - i) % every === 0) text(x(i), H - 8, d.label, i === n - 1 && n > 1 ? 'end' : 'middle'); });
    var pts = data.map(function (d, i) { return x(i).toFixed(1) + ' ' + y(d.users).toFixed(1); });
    s.appendChild(svg('path', { d: 'M' + x(0) + ' ' + y(0) + 'L' + pts.join('L') + 'L' + x(n - 1) + ' ' + y(0) + 'Z', class: 'area' }));
    s.appendChild(svg('path', { d: 'M' + pts.join('L'), class: 'line' }));
    var cross = svg('line', { y1: T, y2: H - B, class: 'cross' }), dot = svg('circle', { r: 4, class: 'dot' });
    s.appendChild(cross); s.appendChild(dot); box.appendChild(s);
    var tip = el('div', 'tip'); box.appendChild(tip); var cur = n - 1;
    function show(i, on) {
      cur = i; var d = data[i];
      dot.setAttribute('cx', x(i)); dot.setAttribute('cy', y(d.users));
      cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.style.opacity = on ? 1 : 0;
      tip.hidden = !on; tip.textContent = '';
      tip.appendChild(el('span', '', d.label)); tip.appendChild(el('b', '', '방문자 ' + won(d.users) + '명')); tip.appendChild(el('span', '', '조회 ' + won(d.views) + '회'));
      tip.style.left = Math.min(W - 70, Math.max(70, x(i))) + 'px';
    }
    show(cur, false);
    s.addEventListener('pointermove', function (ev) {
      var px = ev.clientX - s.getBoundingClientRect().left;
      show(n === 1 ? 0 : Math.max(0, Math.min(n - 1, Math.round((px - L) / (W - L - R) * (n - 1)))), true);
    });
    s.addEventListener('pointerleave', function () { show(n - 1, false); });
    s.addEventListener('focus', function () { show(cur, true); });
    s.addEventListener('blur', function () { show(n - 1, false); });
    s.addEventListener('keydown', function (ev) {
      var m = { ArrowLeft: -1, ArrowRight: 1 }[ev.key]; if (!m) return;
      ev.preventDefault(); show(Math.max(0, Math.min(n - 1, cur + m)), true);
    });
    var tb = $('ctable'); tb.textContent = '';
    data.slice().reverse().forEach(function (d) { var tr = el('tr'); [d.label, won(d.users), won(d.views)].forEach(function (v) { tr.appendChild(el('td', '', v)); }); tb.appendChild(tr); });
    box.redraw = function () { drawChart(data); };
  }

  $('signin').addEventListener('click', login);
  $('refresh').addEventListener('click', load);
  $('signout').addEventListener('click', function () { signedOut('로그아웃했어요.'); });
  $('ranges').addEventListener('click', function (ev) {
    var b = ev.target.closest('button'); if (!b) return;
    days = Number(b.dataset.days);
    [].forEach.call(this.children, function (c) { c.setAttribute('aria-pressed', c === b); });
    load();
  });
  var timer; window.addEventListener('resize', function () { clearTimeout(timer); timer = setTimeout(function () { if (token && $('chart').redraw) $('chart').redraw(); }, 150); });
})();
