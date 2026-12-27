// 관리자 통계 화면. Google 로그인으로 받은 임시 토큰으로 애널리틱스 데이터를 직접 불러온다.
// 통계 숫자와 토큰은 파일이나 저장소에 남기지 않는다. 볼 수 있는 사람은 애널리틱스 속성 권한으로 정해진다.
(function () {
  var cfg = document.getElementById('admin').dataset;
  var API = 'https://analyticsdata.googleapis.com/v1beta/properties/' + cfg.property;
  var SCOPE = 'https://www.googleapis.com/auth/analytics.readonly';
  var $ = function (id) { return document.getElementById(id); };
  var token = null, client = null, days = 7, seq = 0, index = null;

  function won(n) { return Number(n || 0).toLocaleString('ko-KR'); }
  // 검색어·유입 경로·제목은 외부에서 들어온 값이라 항상 글자로만 넣는다.
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function svg(tag, attrs) { var n = document.createElementNS('http://www.w3.org/2000/svg', tag); Object.keys(attrs).forEach(function (k) { n.setAttribute(k, attrs[k]); }); return n; }
  function say(msg) { $('amsg').textContent = msg || ''; $('amsg').hidden = !msg; }

  function signedOut(msg) {
    token = null; seq++;
    $('dash').hidden = true; $('login').hidden = false;
    ['kpis', 'charts', 'ctable', 'lists'].forEach(function (id) { $(id).textContent = ''; });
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

  function range() { return { startDate: days === 1 ? 'today' : (days - 1) + 'daysAgo', endDate: 'today', name: 'cur' }; }
  function before() { return { startDate: (days * 2 - 1) + 'daysAgo', endDate: days + 'daysAgo', name: 'prev' }; }
  function report(dims, metrics, extra) {
    var r = { dateRanges: [range()], dimensions: dims.map(function (d) { return { name: d }; }), metrics: metrics.map(function (m) { return { name: m }; }) };
    Object.keys(extra || {}).forEach(function (k) { r[k] = extra[k]; });
    return r;
  }
  function eq(field, value, type) { return { filter: { fieldName: field, stringFilter: { matchType: type || 'EXACT', value: value } } }; }
  function top(metric, n, filter) {
    var r = { limit: n, orderBys: [{ metric: { metricName: metric }, desc: true }] };
    if (filter) r.dimensionFilter = filter;
    return r;
  }
  var CLICK = { andGroup: { expressions: [eq('eventName', 'click'), eq('linkDomain', 'coupang.com', 'ENDS_WITH')] } };

  // 일부 자료만 실패하면 나머지는 그대로 보여 준다. 로그인·권한 문제는 전체를 멈춘다.
  function soft(p) { return p.catch(function (e) { if (e.status === 401 || e.status === 403 || e.status === 429) throw e; return null; }); }
  function products() {
    index = index || fetch(cfg.base + '/search-index.json').then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (list) {
      return list.map(function (p) { return (p[1] + ' ' + (p[5] || '')).toLowerCase(); });
    }).catch(function () { index = null; return null; });
    return index;
  }

  function load() {
    var my = ++seq, unit = days === 1 ? 'hour' : 'date', two = { dateRanges: days === 1 ? [range()] : [range(), before()] };
    var clickTotals = { dateRanges: two.dateRanges, dimensionFilter: CLICK };
    $('login').hidden = true; $('dash').hidden = false; $('dash').classList.add('busy'); say('');
    Promise.all([
      call('batchRunReports', { requests: [
        report([], ['activeUsers', 'sessions', 'screenPageViews', 'newUsers', 'userEngagementDuration'], two),
        report([], ['eventCount'], clickTotals),
        report([unit], ['activeUsers', 'screenPageViews'], { limit: 100 }),
        report([unit], ['eventCount'], { limit: 100, dimensionFilter: CLICK }),
        report(['pagePath', 'pageTitle'], ['screenPageViews'], top('screenPageViews', 250))
      ] }),
      soft(call('batchRunReports', { requests: [
        report(['sessionSource'], ['sessions'], top('sessions', 50)),
        report(['sessionSource'], ['eventCount'], top('eventCount', 50, CLICK)),
        report(['pagePath', 'pageTitle'], ['eventCount'], top('eventCount', 50, CLICK)),
        report(['landingPage'], ['sessions'], top('sessions', 10)),
        report(['searchTerm'], ['eventCount'], top('eventCount', 50, eq('eventName', 'view_search_results')))
      ] })),
      soft(call('batchRunReports', { requests: [
        report(['hour'], ['sessions'], { limit: 24 }),
        report(['deviceCategory'], ['activeUsers'], top('activeUsers', 5)),
        report(['region'], ['activeUsers'], top('activeUsers', 10)),
        report(['newVsReturning'], ['activeUsers'], top('activeUsers', 5))
      ] })),
      soft(call('runRealtimeReport', { metrics: [{ name: 'activeUsers' }] })),
      soft(call('runRealtimeReport', { dimensions: [{ name: 'unifiedScreenName' }], metrics: [{ name: 'activeUsers' }], limit: 10 })),
      products()
    ]).then(function (r) {
      if (my !== seq) return;
      render(r[0].reports, r[1] && r[1].reports, r[2] && r[2].reports, r[3], r[4], r[5]);
      $('dash').classList.remove('busy');
      if (!r[1] || !r[2]) say('일부 통계를 불러오지 못했어요. 잠시 뒤 새로고침해 주세요.');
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

  function totals(rep, n) { // 기간 비교 보고서는 행마다 기간 이름(cur, prev)이 붙는다
    var out = { cur: Array(n).fill(0), prev: null };
    rows(rep).forEach(function (r) { out[r.d[0] === 'prev' ? 'prev' : 'cur'] = r.m; });
    return out;
  }

  function series(rep, clickRep) {
    var got = {}, ck = {}, out = [], now = new Date(Date.now() + 9 * 3600e3); // 한국시간
    rows(rep).forEach(function (r) { got[r.d[0]] = r.m; });
    rows(clickRep).forEach(function (r) { ck[r.d[0]] = r.m[0]; });
    function push(key, label) { var m = got[key] || [0, 0]; out.push({ label: label, users: m[0], views: m[1], clicks: ck[key] || 0 }); }
    var i;
    if (days === 1) for (i = 0; i <= now.getUTCHours(); i++) push(('0' + i).slice(-2), i + '시');
    else for (i = days - 1; i >= 0; i--) {
      var d = new Date(now - i * 864e5).toISOString().slice(0, 10);
      push(d.replace(/-/g, ''), Number(d.slice(5, 7)) + '/' + Number(d.slice(8)));
    }
    return out;
  }

  function pct(a, b) { return b ? (a / b * 100).toFixed(a / b < 0.1 ? 1 : 0) + '%' : '-'; }
  function time(sec) { sec = Math.round(sec); return sec < 60 ? sec + '초' : Math.floor(sec / 60) + '분 ' + sec % 60 + '초'; }

  function render(main, more, who, live, livePages, names) {
    var t = totals(main[0], 5), c = totals(main[1], 1), a = t.cur, b = t.prev, ca = c.cur[0], cb = c.prev ? c.prev[0] : 0;
    var lv = (rows(live)[0] || { m: [0] }).m[0];
    var k = $('kpis'); k.textContent = '';
    [ // 이름, 값, 단위, 이번 기간, 이전 기간
      ['지금 보는 사람', won(lv), '최근 30분'],
      ['방문자', won(a[0]), '명', a[0], b && b[0]],
      ['방문 횟수', won(a[1]), '회', a[1], b && b[1]],
      ['페이지 조회', won(a[2]), '회', a[2], b && b[2]],
      ['쿠팡 클릭', won(ca), '회', ca, cb],
      ['쿠팡 클릭률', a[1] ? (ca / a[1] * 100).toFixed(1) : '0', '% (방문 대비)'],
      ['처음 온 사람', won(a[3]), '명', a[3], b && b[3]],
      ['머문 시간', time(a[0] ? a[4] / a[0] : 0), '1인 평균']
    ].forEach(function (x) {
      var box = el('div'); box.appendChild(el('dt', '', x[0]));
      var dd = el('dd', '', x[1]); dd.appendChild(el('small', '', x[2])); box.appendChild(dd);
      if (x[4]) {
        var diff = Math.round((x[3] - x[4]) / x[4] * 100);
        box.appendChild(el('span', 'dl' + (diff > 0 ? ' up' : diff < 0 ? ' down' : ''), '이전 ' + days + '일보다 ' + (diff > 0 ? '▲ ' + diff + '%' : diff < 0 ? '▼ ' + -diff + '%' : '같음')));
      }
      k.appendChild(box);
    });

    var data = series(main[2], main[3]), C = $('charts'); C.textContent = '';
    addChart(C, '방문자 추이', data, function (d) { return d.users; }, function (d) { return ['방문자 ' + won(d.users) + '명', '조회 ' + won(d.views) + '회']; });
    addChart(C, '쿠팡 클릭 추이', data, function (d) { return d.clicks; }, function (d) { return ['쿠팡 클릭 ' + won(d.clicks) + '회', '방문자 ' + won(d.users) + '명']; });
    if (who && days > 1) {
      var by = {}, hrs = []; rows(who[0]).forEach(function (r) { by[Number(r.d[0])] = r.m[0]; });
      for (var h = 0; h < 24; h++) hrs.push({ label: h + '시', n: by[h] || 0 });
      addChart(C, '방문이 많은 시간', hrs, function (d) { return d.n; }, function (d) { return ['방문 ' + won(d.n) + '회']; }, true);
    }
    redraw(); // 카드가 모두 놓여 폭이 정해진 뒤에 그린다
    var tb = $('ctable'); tb.textContent = '';
    data.slice().reverse().forEach(function (d) { var tr = el('tr'); [d.label, won(d.users), won(d.views), won(d.clicks)].forEach(function (v) { tr.appendChild(el('td', '', v)); }); tb.appendChild(tr); });

    var L = $('lists'), views = {}, title = {}; L.textContent = '';
    var pv = pages(main[4]); pv.forEach(function (p) { views[p.path] = p.n; title[p.path] = p.name; });
    var now = rows(livePages).map(function (r) { return { name: clean(r.d[0]) || '알 수 없음', n: r.m[0] }; });
    if (now.length) L.appendChild(list('지금 보는 페이지', now, '명'));
    L.appendChild(list('많이 본 페이지', pv, '회 조회'));
    if (more) {
      var sc = {}; rows(more[1]).forEach(function (r) { sc[r.d[0]] = r.m[0]; });
      L.appendChild(list('들어온 경로', rows(more[0]).map(function (r) { var n = sc[r.d[0]] || 0; return { name: source(r.d[0]), n: r.m[0], sub: '쿠팡 클릭 ' + won(n) + '회 · 방문 100회당 ' + (n / r.m[0] * 100).toFixed(1) + '회' }; }), '회 방문'));
      L.appendChild(list('처음 들어온 페이지', rows(more[3]).map(function (r) {
        var p = r.d[0] === '(not set)' ? '' : r.d[0], key = p.slice(-1) === '/' ? p : p + '/';
        return { name: p ? title[key] || title[p] || p : '알 수 없음', sub: p, n: r.m[0] };
      }), '회 방문'));
      L.appendChild(list('쿠팡 클릭이 나온 페이지', pages(more[2]).map(function (p) { p.sub = p.path + (views[p.path] ? ' · 조회 100회당 ' + (p.n / views[p.path] * 100).toFixed(1) + '회' : ''); return p; }), '회 클릭'));
      var words = rows(more[4]).filter(function (r) { return r.d[0] && r.d[0] !== '(not set)'; }).map(function (r) { return { name: r.d[0], n: r.m[0] }; });
      L.appendChild(list('사이트 안 검색어', words, '회 검색'));
      if (names) L.appendChild(list('싸유에 없는 검색어', words.filter(function (w) {
        var parts = w.name.toLowerCase().split(/\s+/).filter(Boolean);
        return !names.some(function (n) { return parts.every(function (p) { return n.indexOf(p) >= 0; }); });
      }), '회 검색', '지금 상품 목록에 맞는 상품이 없는 검색어예요. 새로 추적할 상품을 고를 때 참고하세요.', '없는 상품을 찾은 기록이 아직 없어요.'));
    }
    if (who) {
      L.appendChild(list('기기', named(who[1], { mobile: '휴대폰', desktop: 'PC', tablet: '태블릿', 'smart tv': 'TV' }), '명', '', '', true));
      L.appendChild(list('처음 온 사람과 다시 온 사람', named(who[3], { 'new': '처음 온 사람', returning: '다시 온 사람' }), '명', '', '', true));
      L.appendChild(list('지역', named(who[2], REGION), '명'));
    }
    $('upd').textContent = new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }) + ' 기준';
  }

  var REGION = { Seoul: '서울', Busan: '부산', Daegu: '대구', Incheon: '인천', Gwangju: '광주', Daejeon: '대전', Ulsan: '울산', 'Sejong-si': '세종', Sejong: '세종',
    'Gyeonggi-do': '경기', 'Gangwon-do': '강원', 'Gangwon State': '강원', 'Chungcheongbuk-do': '충북', 'North Chungcheong': '충북', 'Chungcheongnam-do': '충남', 'South Chungcheong': '충남',
    'Jeollabuk-do': '전북', 'Jeonbuk State': '전북', 'North Jeolla': '전북', 'Jeollanam-do': '전남', 'South Jeolla': '전남', 'Gyeongsangbuk-do': '경북', 'North Gyeongsang': '경북',
    'Gyeongsangnam-do': '경남', 'South Gyeongsang': '경남', 'Jeju-do': '제주', Jeju: '제주' };
  function named(rep, map) {
    return rows(rep).map(function (r) { var k = r.d[0]; return { name: Object.prototype.hasOwnProperty.call(map, k) ? map[k] : !k || k === '(not set)' ? '알 수 없음' : k, n: r.m[0] }; });
  }
  function clean(t) { return t && t !== '(not set)' ? t.replace(/ - 싸유$/, '') : ''; }
  function source(s) { return { '(direct)': '직접 방문', '(not set)': '알 수 없음' }[s] || s; }
  function pages(rep) { // 제목이 바뀐 같은 주소는 하나로 합친다
    var by = Object.create(null), order = [];
    rows(rep).forEach(function (r) {
      var p = r.d[0];
      if (!by[p]) { by[p] = { name: clean(r.d[1]) || p, sub: p, path: p, n: 0 }; order.push(by[p]); }
      by[p].n += r.m[0];
    });
    return order.sort(function (a, b) { return b.n - a.n; });
  }

  function list(title, items, unit, note, none, share) {
    var c = el('section', 'acard'), sum = items.reduce(function (a, i) { return a + i.n; }, 0);
    items = items.slice(0, 10); var max = items.length ? items[0].n : 1;
    c.appendChild(el('h2', '', title));
    if (note) c.appendChild(el('p', 'anote', note));
    if (!items.length) { c.appendChild(el('p', 'anone', none || '아직 기록이 없어요.')); return c; }
    var ol = el('ol', 'alist');
    items.forEach(function (i) {
      var li = el('li'), nm = el('span', 'anm', i.name); nm.title = i.name;
      if (i.sub && i.sub !== i.name) nm.appendChild(el('small', '', i.sub));
      li.appendChild(nm);
      var v = el('b', '', won(i.n)); v.appendChild(el('small', '', unit + (share ? ' · ' + pct(i.n, sum) : ''))); li.appendChild(v);
      var bar = el('i'); bar.style.width = Math.max(2, i.n / max * 100) + '%'; li.appendChild(bar); ol.appendChild(li);
    });
    c.appendChild(ol); return c;
  }

  // 꺾은선(기본) 또는 막대. lines(d)의 첫 줄이 굵게 나온다.
  function addChart(parent, title, data, val, lines, bars) {
    var card = el('section', 'acard'), box = el('div', 'chart');
    card.appendChild(el('h2', '', title)); card.appendChild(box); parent.appendChild(card);
    box.redraw = function () { drawChart(box, title, data, val, lines, bars); };
  }

  function redraw() { [].forEach.call(document.querySelectorAll('#charts .chart'), function (c) { c.redraw(); }); }

  function drawChart(box, title, data, val, lines, bars) {
    box.textContent = '';
    var W = Math.max(240, box.clientWidth), H = 220, L = 40, R = 14, T = 14, B = 28, n = data.length;
    var peak = Math.max.apply(null, data.map(val));
    var step = 1; while (step * 4 < peak) step *= (String(step)[0] === '2' ? 2.5 : 2); // 1, 2, 5, 10 …
    var max = step * 4, slot = (W - L - R) / n;
    var x = function (i) { return bars ? L + slot * (i + .5) : n === 1 ? (L + W - R) / 2 : L + i * (W - L - R) / (n - 1); }, y = function (v) { return T + (H - T - B) * (1 - v / max); };
    var s = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, width: W, height: H, role: 'img', tabindex: 0 });
    function name(i) { s.setAttribute('aria-label', title + '. ' + data[i].label + ' ' + lines(data[i]).join(', ') + '. 좌우 화살표로 옮겨 볼 수 있어요.'); }
    function text(tx, ty, str, anchor) { var t = svg('text', { x: tx, y: ty, 'text-anchor': anchor }); t.textContent = str; s.appendChild(t); }
    for (var g = 0; g <= 4; g++) { s.appendChild(svg('line', { x1: L, x2: W - R, y1: y(g * step), y2: y(g * step), class: 'grid1' })); text(L - 8, y(g * step) + 4, won(g * step), 'end'); }
    var every = Math.ceil(n / Math.max(2, Math.floor((W - L - R) / 56))), marks = [];
    data.forEach(function (d, i) { if ((bars ? i : n - 1 - i) % every === 0) text(x(i), H - 8, d.label, !bars && i === n - 1 && n > 1 ? 'end' : 'middle'); });
    if (bars) data.forEach(function (d, i) {
      var w = Math.min(24, slot - 2), top = y(val(d)), h = H - B - top, q = Math.min(4, h, w / 2), l = x(i) - w / 2;
      var m = svg('path', { class: 'bar', d: h <= 0 ? '' : 'M' + l + ' ' + (H - B) + 'V' + (top + q) + 'Q' + l + ' ' + top + ' ' + (l + q) + ' ' + top + 'H' + (l + w - q) + 'Q' + (l + w) + ' ' + top + ' ' + (l + w) + ' ' + (top + q) + 'V' + (H - B) + 'Z' });
      marks.push(m); s.appendChild(m);
    });
    else {
      var pts = data.map(function (d, i) { return x(i).toFixed(1) + ' ' + y(val(d)).toFixed(1); });
      s.appendChild(svg('path', { d: 'M' + x(0) + ' ' + y(0) + 'L' + pts.join('L') + 'L' + x(n - 1) + ' ' + y(0) + 'Z', class: 'area' }));
      s.appendChild(svg('path', { d: 'M' + pts.join('L'), class: 'line' }));
    }
    var cross = svg('line', { y1: T, y2: H - B, class: 'cross' }), dot = svg('circle', { r: 4, class: 'dot' });
    if (!bars) { s.appendChild(cross); s.appendChild(dot); }
    box.appendChild(s);
    var tip = el('div', 'tip'); box.appendChild(tip); var cur = n - 1;
    function show(i, on) {
      cur = i; var d = data[i]; name(i);
      dot.setAttribute('cx', x(i)); dot.setAttribute('cy', y(val(d)));
      cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.style.opacity = on ? 1 : 0;
      marks.forEach(function (m, j) { m.style.opacity = on && j !== i ? .45 : 1; });
      tip.hidden = !on; tip.textContent = '';
      tip.appendChild(el('span', '', d.label)); lines(d).forEach(function (t, j) { tip.appendChild(el(j ? 'span' : 'b', '', t)); });
      tip.style.left = Math.min(W - 70, Math.max(70, x(i))) + 'px';
    }
    show(cur, false);
    s.addEventListener('pointermove', function (ev) {
      var px = ev.clientX - s.getBoundingClientRect().left - L, i = bars ? Math.floor(px / slot) : n === 1 ? 0 : Math.round(px / (W - L - R) * (n - 1));
      show(Math.max(0, Math.min(n - 1, i)), true);
    });
    s.addEventListener('pointerleave', function () { show(n - 1, false); });
    s.addEventListener('focus', function () { show(cur, true); });
    s.addEventListener('blur', function () { show(n - 1, false); });
    s.addEventListener('keydown', function (ev) {
      var m = { ArrowLeft: -1, ArrowRight: 1 }[ev.key]; if (!m) return;
      ev.preventDefault(); show(Math.max(0, Math.min(n - 1, cur + m)), true);
    });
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
  var timer; window.addEventListener('resize', function () { clearTimeout(timer); timer = setTimeout(function () { redraw(); }, 150); });
})();
