(function () {
  var base = window.SSAU_BASE || '';
  var q = document.getElementById('q'), box = document.getElementById('results');
  var V = { good: ['지금 사도 좋아요', 'g'], avg: ['평균 수준', 'y'], wait: ['조금 기다려보세요', 'r'] };
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function won(n) { return Number(n || 0).toLocaleString('ko-KR'); }
  var params = new URLSearchParams(location.search), term = (params.get('q') || '').trim();
  q.value = term;
  if (!term) { box.innerHTML = '<p class="empty">상품명을 입력하면 지금 가격이 싼지 알려드려요.</p>'; return; }
  box.innerHTML = '<p class="empty">찾는 중…</p>';
  fetch(base + '/search-index.json').then(function (r) { return r.json(); }).then(function (idx) {
    var words = term.toLowerCase().split(/\s+/).filter(Boolean);
    var hits = idx.filter(function (p) { var n = p[1].toLowerCase(); return words.every(function (w) { return n.indexOf(w) >= 0; }); }).slice(0, 100);
    if (!hits.length) { box.innerHTML = '<p class="empty">“' + esc(term) + '”에 맞는 상품이 아직 없어요. 다른 이름으로 찾아보세요.</p>'; return; }
    box.innerHTML = '<div class="sh"><h2>“' + esc(term) + '” 가격 확인</h2><span>' + hits.length + '개</span></div><div class="grid">' +
      hits.map(function (p) {
        var href = base + '/p/' + encodeURIComponent(p[0]) + '/', v = V[p[3]];
        return '<article class="card"><a class="img" href="' + href + '">' +
          (p[4] ? '<img loading="lazy" src="' + esc(p[4]) + '" alt="' + esc(p[1]) + '">' : '<span class="noimg">🛒</span>') +
          (v ? '<span class="chip ' + v[1] + '">' + v[0] + '</span>' : '') +
          (p[6] ? '<span class="drop">▼' + p[6] + '%</span>' : '') + '</a>' +
          '<div class="cb"><div class="cat">' + esc(p[5]) + '</div><a class="cn" href="' + href + '">' + esc(p[1]) + '</a>' +
          '<div class="cp">' + won(p[2]) + '<small>원</small></div><a class="go" href="' + href + '">가격 판정 보기 ›</a></div></article>';
      }).join('') + '</div>';
  }).catch(function () { box.innerHTML = '<p class="empty">검색 정보를 불러오지 못했어요.</p>'; });
})();
