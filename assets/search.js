(function () {
  var base = window.SSAU_BASE || '';
  var q = document.getElementById('q'), box = document.getElementById('results');
  var V = { good: ['지금 사도 좋아요', 'g'], avg: ['평균 수준', 'y'], wait: ['조금 기다려보세요', 'r'], flat: ['가격 변동 없음', 'n'] };
  var RANK = { good: 0, avg: 1, flat: 2, new: 3, wait: 4 };
  var ARROW = '<svg class="ar" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 11 11 5M6 5h5v5"/></svg>';
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function won(n) { return Number(n || 0).toLocaleString('ko-KR'); }
  function spark(pts, v) {
    if (!pts || pts.length < 2) return '';
    var lo = Math.min.apply(null, pts), hi = Math.max.apply(null, pts), r = (hi - lo) || 1, w = 100, h = 24;
    var xy = pts.map(function (p, i) { return (i * w / (pts.length - 1)).toFixed(1) + ',' + ((h - 3) - (p - lo) * (h - 6) / r).toFixed(1); }).join(' ');
    return '<svg class="spark s-' + ((V[v] || [0, 'n'])[1]) + '" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true"><polyline fill="none" stroke="currentColor" stroke-width="1.5" vector-effect="non-scaling-stroke" points="' + xy + '"/></svg>';
  }
  function card(p) {
    var href = base + '/p/' + encodeURIComponent(p[0]) + '/', v = V[p[3]];
    var chip = v ? '<span class="vd ' + v[1] + '"><i></i>' + v[0] + '</span>' : '<span class="vd n"><i></i>기록 ' + p[9] + '일째</span>';
    var meta = chip + (p[6] ? '<span class="dn">↓' + p[6] + '%</span>' : '') + (p[11] ? '<span class="lo30">30일 최저</span>' : '');
    var range = p[8] > p[7] ? '<div class="rng"><span>30일 최저 <b>' + won(p[7]) + '</b></span><span>최고 <b>' + won(p[8]) + '</b></span></div>' : '';
    return '<article class="card"><a class="img" href="' + href + '">' +
      (p[4] ? '<img loading="lazy" src="' + esc(p[4]) + '" alt="' + esc(p[1]) + '">' : '<span class="noimg"></span>') +
      (p[10] ? '<span class="rk">로켓배송</span>' : '') + '</a>' +
      '<div class="cb"><div class="ccat">' + esc(p[5] || '') + '</div><div class="meta">' + meta + '</div>' +
      '<a class="cn" href="' + href + '">' + esc(p[1]) + '</a>' +
      '<div class="cprow"><span class="cp">' + won(p[2]) + '<small>원</small></span><a class="go" href="' + href + '">가격 판정' + ARROW + '</a></div>' +
      range + spark(p[12], p[3]) + '</div></article>';
  }
  var SORTS = [
    ['value', '추천순', function (a, b) { return (RANK[a[3]] - RANK[b[3]]) || (b[6] - a[6]) || (a[2] - b[2]); }],
    ['low', '낮은 가격순', function (a, b) { return a[2] - b[2]; }],
    ['drop', '많이 내린 순', function (a, b) { return (b[6] - a[6]) || (a[2] - b[2]); }],
    ['high', '높은 가격순', function (a, b) { return b[2] - a[2]; }]
  ];
  var params = new URLSearchParams(location.search), term = (params.get('q') || '').trim();
  q.value = term;
  if (!term) { box.innerHTML = '<p class="empty">상품명을 입력하면 지금 가격이 싼지 알려드려요.</p>'; return; }
  box.innerHTML = '<p class="empty">찾는 중…</p>';
  fetch(base + '/search-index.json').then(function (r) { return r.json(); }).then(function (idx) {
    var words = term.toLowerCase().split(/\s+/).filter(Boolean);
    var hits = idx.filter(function (p) { var n = (p[1] + ' ' + (p[5] || '')).toLowerCase(); return words.every(function (w) { return n.indexOf(w) >= 0; }); });
    if (!hits.length) { box.innerHTML = '<p class="empty">“' + esc(term) + '”에 맞는 상품이 아직 없어요. 다른 이름으로 찾아보세요.</p>'; return; }
    var prices = hits.map(function (p) { return p[2]; });
    var good = hits.filter(function (p) { return p[3] === 'good'; }).length;
    var drops = hits.filter(function (p) { return p[6] > 0; }).length;
    var lows = hits.filter(function (p) { return p[11]; }).length;
    var cats = {};
    hits.forEach(function (p) { if (p[5]) cats[p[5]] = (cats[p[5]] || 0) + 1; });
    var catList = Object.keys(cats).sort(function (a, b) { return cats[b] - cats[a]; });
    var cheapest = hits.slice().sort(function (a, b) { return a[2] - b[2]; })[0];
    var facts = [
      ['상품', won(hits.length) + '개'],
      ['가격대', won(Math.min.apply(null, prices)) + ' ~ ' + won(Math.max.apply(null, prices)) + '원'],
      ['지금 사기 좋은 상품', good + '개'],
      ['오늘 가격 내림', drops + '개']
    ];
    if (lows) facts.push(['30일 최저가', lows + '개']);
    var state = { sort: 'value', cat: '' };
    function render() {
      var list = hits.filter(function (p) { return !state.cat || p[5] === state.cat; });
      var fn = SORTS.filter(function (s) { return s[0] === state.sort; })[0][2];
      list = list.slice().sort(fn).slice(0, 120);
      document.getElementById('sgrid').innerHTML = list.map(card).join('');
      [].forEach.call(box.querySelectorAll('[data-sort]'), function (b) { b.classList.toggle('on', b.dataset.sort === state.sort); });
      [].forEach.call(box.querySelectorAll('[data-cat]'), function (b) { b.classList.toggle('on', b.dataset.cat === state.cat); });
    }
    box.innerHTML =
      '<div class="shead"><div><div class="eyebrow">검색 결과</div><h2>“' + esc(term) + '”</h2></div>' +
      '<a class="scheap" href="' + base + '/p/' + encodeURIComponent(cheapest[0]) + '/"><span>가장 싼 상품</span><b>' + won(cheapest[2]) + '원</b><em>' + esc(cheapest[1]) + '</em></a></div>' +
      '<dl class="facts">' + facts.map(function (f) { return '<div><dt>' + f[0] + '</dt><dd>' + f[1] + '</dd></div>'; }).join('') + '</dl>' +
      '<div class="sbar"><div class="chips"><button data-cat="" class="on">전체 ' + hits.length + '</button>' +
      catList.map(function (c) { return '<button data-cat="' + esc(c) + '">' + esc(c) + ' ' + cats[c] + '</button>'; }).join('') + '</div>' +
      '<div class="sorts">' + SORTS.map(function (s) { return '<button data-sort="' + s[0] + '">' + s[1] + '</button>'; }).join('') + '</div></div>' +
      '<div class="grid" id="sgrid"></div>' +
      '<p class="mini method">판정은 싸유가 매일 기록한 쿠팡 가격 기준이에요. 기록이 7일 이상 쌓이면 “지금 사도 좋아요” 같은 판정이 붙어요.</p>';
    box.addEventListener('click', function (ev) {
      var b = ev.target.closest('button'); if (!b) return;
      if (b.dataset.sort) state.sort = b.dataset.sort;
      if (b.hasAttribute('data-cat')) state.cat = b.dataset.cat;
      render();
    });
    render();
  }).catch(function () { box.innerHTML = '<p class="empty">검색 정보를 불러오지 못했어요.</p>'; });
})();
