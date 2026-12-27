"""정적 사이트 렌더러: 상품 데이터 → dist/ 아래 HTML 페이지들."""
from __future__ import annotations

import html
import json
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

from .history import KST, VERDICTS
from .build import value_key

ROOT = Path(__file__).resolve().parent.parent
e = html.escape
ARROW = '<svg class="ar" viewBox="0 0 16 16" aria-hidden="true"><path d="M5 11 11 5M6 5h5v5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
SEARCH = '<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="9" cy="9" r="6" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="m14 14 3.5 3.5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>'


def won(n) -> str:
    return f"{int(n or 0):,}"


def md(d: str) -> str:
    """'2026-12-08' → '12/8'"""
    return f"{int(d[5:7])}/{int(d[8:10])}" if d else ""


class Site:
    def __init__(self, out: Path, cfg: dict, guides_cfg: dict, catalog: dict, deals: list, cats: list,
                 guides: list, day: str, base: str = ""):
        self.out, self.cfg, self.s = out, cfg, cfg["site"]
        self.gcfg, self.catalog, self.deals, self.cats, self.guides = guides_cfg, catalog, deals, cats, guides
        self.day, self.base = day, base.rstrip("/")
        self.updated = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
        self.pages: list[str] = []
        active = [p for p in catalog.values() if p["active"]]
        self.drops = sorted((p for p in active if p["dropRate"]), key=lambda p: -p["dropRate"])
        self.lows = sorted((p for p in active if p["low30"]), key=lambda p: -p["offMax30"])
        self.catnames = {c["id"]: c["name"] for c in cats}
        # 지금 열린 시즌 기획: guides.json 순서가 우선순위. 상품이 모인 것을 먼저.
        live = [g for g in guides if g.get("kind") == "season" and g.get("active", True)]
        self.season = next((g for g in live if g.get("count")), live[0] if live else None)
        # 목록 순서: 열린 시즌 기획 → 일반 가이드. 기간이 지난 시즌 기획은 목록에서 뺀다.
        self.listed = ([g for g in live if g.get("count")]
                       + [g for g in guides if g.get("kind") != "season" and g.get("count")])

    # ---------- 공통 ----------
    @property
    def has_admin(self) -> bool:
        a = self.cfg.get("analytics", {})
        return bool(a.get("property") and a.get("adminClientId"))

    def u(self, path: str) -> str:
        return self.base + path

    def write(self, path: str, content: str, sitemap=True):
        f = self.out / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, "utf-8")
        if sitemap and path.endswith("index.html"):
            self.pages.append("/" + path[: -len("index.html")])

    def coupang(self, p, label="쿠팡에서 현재가 확인", cls="btn"):
        return (f'<a class="{cls}" href="{e(p["url"])}" target="_blank" '
                f'rel="sponsored nofollow noopener">{label}{ARROW}</a>')

    def layout(self, path, title, desc, body, og_image="", noindex=False, body_cls="", track=True, head=""):
        s = self.s
        season = self.season
        nav = [("/deals/", "가격 하락"), ("/lowest/", "최저가"), ("/c/", "카테고리"), ("/guide/", "구매 가이드")]
        if season:
            nav.append((f"/guide/{season['slug']}/", season.get("label") or season["title"]))
        navh = "".join(f'<a href="{self.u(h)}"{" class=on" if path.startswith(h) else ""}>{e(t)}</a>' for h, t in nav)
        alert = self.cfg.get("alerts", {}).get("url")
        alert_btn = f'<a class="alertbtn" href="{e(alert)}" target="_blank" rel="noopener">가격 알림</a>' if alert else ""
        canonical = s["url"].rstrip("/") + path
        v = s.get("verify", {})
        verify = ((f'<meta name="google-site-verification" content="{e(v["google"])}">' if v.get("google") else "")
                  + (f'<meta name="naver-site-verification" content="{e(v["naver"])}">' if v.get("naver") else ""))
        ga = e((self.cfg.get("analytics", {}).get("ga4") if track else "") or "")
        analytics = (f'<script async src="https://www.googletagmanager.com/gtag/js?id={ga}"></script>'
                     "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
                     f"gtag('js',new Date());gtag('config','{ga}');</script>") if ga else ""
        admin = f' <a class="adminlink" href="{self.u("/admin/")}" rel="nofollow">관리자</a>' if self.has_admin else ""
        return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(canonical)}">
<meta name="theme-color" content="#fbfbf9">
<meta property="og:type" content="website"><meta property="og:site_name" content="{e(s['name'])}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(canonical)}">{f'<meta property="og:image" content="{e(og_image)}">' if og_image else ''}
{'<meta name="robots" content="noindex">' if noindex else ''}{verify}
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23111'/%3E%3Ctext x='16' y='22' font-size='16' text-anchor='middle' fill='white' font-family='sans-serif' font-weight='800'%3E싸%3C/text%3E%3C/svg%3E">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<link rel="stylesheet" href="{self.u('/assets/site.css')}">
{analytics}{head}</head><body class="{body_cls}">
<header class="top"><div class="topin wrap">
 <a class="logo" href="{self.u('/')}">싸유<i></i></a>
 <nav class="nav">{navh}</nav>
 <form class="hsearch" action="{self.u('/search/')}" method="get">{SEARCH}<input name="q" placeholder="상품 가격 검색" aria-label="상품 가격 검색"></form>
 <a class="sbtn" href="{self.u('/search/')}" aria-label="검색">{SEARCH}</a>{alert_btn}
</div></header>
<main>{body}</main>
<footer class="foot"><div class="wrap footin">
 <div><a class="logo" href="{self.u('/')}">싸유<i></i></a><p>{e(s['description'])}</p></div>
 <div class="fl"><a href="{self.u('/deals/')}">가격 하락</a><a href="{self.u('/lowest/')}">최저가</a><a href="{self.u('/c/')}">카테고리</a><a href="{self.u('/guide/')}">구매 가이드</a><a href="{self.u('/about/')}">운영 원칙</a></div>
 <div class="legal"><p>{e(s['name'])}는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</p>
 <p>표시 가격은 {e(s['name'])}가 매일 기록한 쿠팡 판매가로, 와우회원가·쿠폰은 반영되지 않을 수 있어요. 주문·결제·배송·환불은 쿠팡에서 진행됩니다.</p>
 <p>가격 업데이트 {self.updated}{admin}</p></div>
</div></footer>
</body></html>
"""

    # ---------- 조각 ----------
    def chip(self, p):
        if p["verdict"] in ("good", "avg", "wait"):
            label, c = VERDICTS[p["verdict"]]
            return f'<span class="vd {c}"><i></i>{label}</span>'
        return ""

    def since(self, p):
        y = (date.fromisoformat(self.day) - timedelta(days=1)).isoformat()
        return "어제보다" if p["prevDate"] == y else f"{md(p['prevDate'])}보다"

    def drop(self, p, long=False):
        if not p["dropRate"]:
            return ""
        return f'<span class="dn" title="{self.since(p)} {p["dropRate"]}% 내림">↓{p["dropRate"]}%{(" " + self.since(p)) if long else ""}</span>'

    def price_note(self, p):
        if p.get("discountRate"):
            return (f'<div class="was"><s>{won(p["originalPrice"])}원</s> {p["discountRate"]}%</div>' if p.get("originalPrice")
                    else f'<div class="was">정가 대비 {p["discountRate"]}%</div>')
        if p["low30"]:
            return '<div class="was lo">30일 최저가</div>'
        if p["offMax30"]:
            return f'<div class="was" title="최근 30일 최고가 {won(p["maxPrice30"])}원">30일 최고가보다 {p["offMax30"]}% 낮음</div>'
        return ""

    def spark(self, p, w=100, h=24):
        pts = [pr for _, pr in p["rows"][-30:]]
        if len(pts) < 2:
            return ""
        lo, hi = min(pts), max(pts)
        rng = (hi - lo) or 1
        xy = " ".join(f"{i * w / (len(pts) - 1):.1f},{(h - 3) - (pr - lo) * (h - 6) / rng if hi > lo else h / 2:.1f}"
                      for i, pr in enumerate(pts))
        return (f'<svg class="spark s-{VERDICTS[p["verdict"]][1]}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" aria-hidden="true">'
                f'<polyline fill="none" stroke="currentColor" stroke-width="1.5" vector-effect="non-scaling-stroke" points="{xy}"/></svg>')

    def img(self, p, cls=""):
        if p.get("image"):
            return f'<img class="{cls}" loading="lazy" src="{e(p["image"])}" alt="{e(p["name"])}">'
        return f'<span class="noimg {cls}"></span>'

    def card(self, p, rank=0):
        href = self.u(f"/p/{p['id']}/")
        rk = f'<span class="rank">{rank:02d}</span>' if rank else ""
        meta = self.chip(p) + self.drop(p)
        return (f'<article class="card"><a class="img" href="{href}">{self.img(p)}{rk}</a>'
                f'<div class="cb">{f"<div class=meta>{meta}</div>" if meta else ""}'
                f'<a class="cn" href="{href}">{e(p["name"])}</a>'
                f'<div class="cprow"><span class="cp">{won(p["price"])}<small>원</small></span>'
                f'{self.coupang(p, "쿠팡", "go")}</div>{self.price_note(p)}{self.spark(p)}</div></article>')

    def grid(self, items, ranked=False, empty="아직 상품이 없어요."):
        if not items:
            return f'<p class="empty">{empty}</p>'
        return '<div class="grid">' + "".join(self.card(p, i + 1 if ranked else 0) for i, p in enumerate(items)) + "</div>"

    def sec(self, title, note, body, more=None, eyebrow=""):
        m = f'<a class="more" href="{self.u(more)}">전체보기</a>' if more else ""
        eb = f'<div class="eyebrow">{e(eyebrow)}</div>' if eyebrow else ""
        return (f'<section class="sec wrap"><div class="sh"><div>{eb}<h2>{e(title)}</h2>'
                f'{f"<p>{e(note)}</p>" if note else ""}</div>{m}</div>{body}</section>')

    def phead(self, title, desc="", crumb=""):
        return (f'<div class="phead wrap">{crumb}<h1>{e(title)}</h1>{f"<p>{desc}</p>" if desc else ""}</div>')

    def crumbs(self, *items):
        parts = [f'<a href="{self.u("/")}">홈</a>'] + [f'<a href="{self.u(h)}">{e(t)}</a>' if h else e(t) for t, h in items]
        return '<div class="crumb">' + '<span>/</span>'.join(parts) + "</div>"

    # ---------- 페이지 ----------
    def home(self):
        s, season = self.s, self.season
        h1 = e(s["headline"])
        if "," in h1:
            a, b = h1.split(",", 1)
            h1 = f"{a},<br><em>{b.strip()}</em>"
        # 실시간 추적 패널: 추적 상품 수 + 오늘 기록한 가격이 한 줄씩 넘어가는 티커
        total = len(self.catalog)
        records = sum(p["trackedDays"] for p in self.catalog.values())
        tick = (self.drops[:6] + [p for p in self.lows if not p["dropRate"]][:4]
                or (self.deals + [c["products"][0] for c in self.cats if c["products"]])[:8])
        tick_h = "".join(
            f'<a href="{self.u("/p/" + p["id"] + "/")}"><span class="tn">{e(p["name"])}</span>'
            f'<span class="tp">{won(p["price"])}원</span>'
            + (f'<span class="dn">↓{p["dropRate"]}%</span>' if p["dropRate"] else ('<span class="lo">30일 최저</span>' if p["low30"] else ""))
            + "</a>" for p in tick)
        mini = []
        if self.drops:
            mini.append(f"오늘 가격 내림 <b>{won(len(self.drops))}</b>")
        if self.lows:
            mini.append(f"30일 최저가 <b>{won(len(self.lows))}</b>")
        mini.append(f"누적 가격 기록 <b>{won(records)}</b>회")
        upd = self.updated.replace(" ", "T") + ":00+09:00"
        stats_h = (f'<div class="live"><div class="lvtop"><span class="pulse"></span><b>가격 추적 중</b>'
                   f'<span class="lvt" data-t="{upd}">{self.updated[5:].replace("-", "/")} 업데이트</span></div>'
                   f'<div class="lvmain"><b class="count" data-n="{total}">{won(total)}</b>'
                   f'<span>개 초특가·인기 상품의<br>가격을 매일 추적하고 있어요</span></div>'
                   + (f'<div class="ticker" style="--n:{len(tick)}"><div class="tk">{tick_h}{tick_h}</div></div>' if tick else "")
                   + f'<div class="lvmini">{" · ".join(mini)}</div></div>')
        spot = self.drops[0] if self.drops else (self.deals[0] if self.deals else None)
        spot_h = ""
        if spot:
            label = "오늘 가장 많이 내린 상품" if self.drops else "오늘의 골드박스"
            href = self.u(f"/p/{spot['id']}/")
            spot_h = (f'<a class="spot" href="{href}"><div class="eyebrow">{label}</div>'
                      f'<div class="spimg">{self.img(spot)}</div><div class="spname">{e(spot["name"])}</div>'
                      f'<div class="spprice"><b>{won(spot["price"])}<small>원</small></b>{self.drop(spot, True)}</div>'
                      f'{self.spark(spot, 200, 40)}</a>')
        body = f"""<section class="hero"><div class="wrap heroin">
<div class="herotext">
 <div class="eyebrow">쿠팡 가격 기록 · 매일 3회 갱신</div>
 <h1>{h1}</h1><p class="lead">{e(s['description'])}</p>
 <form class="sbox" action="{self.u('/search/')}" method="get">{SEARCH}<input name="q" placeholder="상품명을 입력해 보세요" aria-label="상품 검색"><button>가격 확인</button></form>
 {stats_h}
</div>{spot_h}</div></section>
<script>(function(){{var c=document.querySelector('.live .count'),t=document.querySelector('.lvt');
if(t){{var m=Math.round((Date.now()-new Date(t.dataset.t))/60000);if(m>=0&&m<2880)t.textContent=(m<60?(m<1?'방금':m+'분 전'):Math.floor(m/60)+'시간 전')+' 업데이트';}}
if(!c||matchMedia('(prefers-reduced-motion: reduce)').matches)return;var n=+c.dataset.n,s=null;
function f(ts){{if(!s)s=ts;var k=Math.min((ts-s)/1400,1);k=1-Math.pow(1-k,3);c.textContent=Math.round(n*k).toLocaleString('ko-KR');if(k<1)requestAnimationFrame(f);}}
requestAnimationFrame(f);}})();</script>"""
        if self.drops:
            body += self.sec("오늘 가격이 내려간 상품", "직전 기록보다 싸진 상품이에요.", self.grid(self.drops[:10]), "/deals/", "Price drop")
        if self.deals:
            body += self.sec("오늘의 골드박스", "쿠팡이 매일 아침 여는 한정 특가예요.", self.grid(self.deals[:10]), "/deals/#goldbox", "Gold box")
        if season:
            tags = "".join(f"<span>{e(sc['title'])}</span>" for sc in season.get("sections", []))
            kicker = season.get("kicker") or f"{int(self.day[5:7])}월 시즌 기획"
            body += (f'<div class="wrap"><a class="banner" href="{self.u("/guide/" + season["slug"] + "/")}">'
                     f'<div><div class="eyebrow">{e(kicker)}</div><h3>{e(season["title"])}</h3><p>{e(season.get("summary", ""))}</p></div>'
                     f'<div class="tags">{tags}</div><span class="bgo">기획전 보기{ARROW}</span></a></div>')
        ready = self.listed
        if ready:
            body += self.sec("구매 가이드", "매일 기록한 가격으로 지금 사기 좋은 순서를 정해요.", self.guide_cards(ready[:8]), "/guide/", "Buying guide")
        tops = [c["products"][0] for c in self.cats if c["products"]]
        body += self.sec("카테고리별 판매 1위", "쿠팡 카테고리 베스트 기준이에요.", self.grid(tops[:10]), "/c/", "Best seller")
        alert = self.cfg.get("alerts", {})
        if alert.get("url"):
            body += (f'<div class="wrap"><div class="tele"><div><h4>가격이 내리면 알려드릴게요</h4>'
                     f'<p>{e(alert.get("text", "매일 아침 오늘 가격 내린 상품을 보내드려요."))}</p></div>'
                     f'<a class="btn" href="{e(alert["url"])}" target="_blank" rel="noopener">무료 구독</a></div></div>')
        self.write("index.html", self.layout("/", s["title"], s["description"], body, body_cls="home"))

    def deals_page(self):
        body = (self.phead("오늘의 가격 하락", "싸유가 매일 기록한 쿠팡 가격이 직전 기록보다 내려간 상품이에요.")
                + self.sec("많이 내린 순", f"{len(self.drops)}개", self.grid(self.drops[:120], empty="가격 기록이 이틀 이상 쌓이면 여기에 보여요."))
                + '<div id="goldbox"></div>' + self.sec("오늘의 골드박스", "쿠팡 한정 특가 · 매일 오전 갱신", self.grid(self.deals)))
        self.write("deals/index.html", self.layout("/deals/", "오늘 가격 내린 쿠팡 상품 - 싸유",
                                                   "어제보다 가격이 내려간 쿠팡 상품과 오늘의 골드박스 특가를 매일 모았어요.", body))

    def lowest_page(self):
        body = (self.phead("30일 최저가 도달", "최근 30일 기록 중 지금이 가장 싼 상품이에요. 기록이 7일 이상인 상품만 보여드려요.")
                + self.sec("최고가 대비 많이 내린 순", f"{len(self.lows)}개", self.grid(self.lows[:120], empty="가격 기록이 7일 이상 쌓이면 여기에 보여요.")))
        self.write("lowest/index.html", self.layout("/lowest/", "30일 최저가 쿠팡 상품 - 싸유",
                                                    "최근 30일 중 가장 싼 가격을 찍은 쿠팡 상품만 모았어요.", body))

    def category_pages(self):
        tiles = "".join(
            f'<a class="tile" href="{self.u("/c/" + c["id"] + "/")}"><div class="tiimg">{self.img(c["products"][0], "ti")}</div>'
            f'<div><b>{e(c["name"])}</b><span>{len(c["products"])}개 상품</span></div></a>' for c in self.cats)
        self.write("c/index.html", self.layout("/c/", "카테고리 - 싸유", "카테고리별 쿠팡 인기상품과 가격 판정.",
                                               self.phead("카테고리", "카테고리마다 판매 순위와 가격 판정을 매일 업데이트해요.") + f'<div class="wrap tiles">{tiles}</div>'))
        for c in self.cats:
            mine = [p for p in self.catalog.values() if p["catId"] == c["id"] and p["active"]]
            drops = sorted((p for p in mine if p["dropRate"]), key=lambda p: -p["dropRate"])
            good = sorted((p for p in mine if p["verdict"] == "good"), key=value_key)
            body = self.phead(c["name"], f"쿠팡 {e(c['name'])} 판매 순위와 매일 기록한 가격 판정이에요.", self.crumbs(("카테고리", "/c/")))
            if good:
                body += self.sec("지금 사기 좋은 상품", "30일 가격 범위에서 낮은 편이에요.", self.grid(good[:10]))
            if drops:
                body += self.sec("가격 내린 상품", "직전 기록 대비", self.grid(drops[:10]))
            body += self.sec("판매 순위", "쿠팡 기준", self.grid(c["products"], ranked=True))
            self.write(f"c/{c['id']}/index.html", self.layout(
                f"/c/{c['id']}/", f"{c['name']} 인기순위·가격 추이 - 싸유",
                f"쿠팡 {c['name']} 판매 순위와 가격 변동, 지금 사기 좋은 상품을 매일 업데이트해요.", body))

    def chart(self, rows, days, w=1100, h=240):
        since = (date.fromisoformat(self.day) - timedelta(days=days - 1)).isoformat()
        rows = [r for r in rows if r[0] >= since]
        if len(rows) < 2:
            return '<p class="empty sm">가격 기록이 이틀 이상 쌓이면 그래프가 보여요.</p>'
        t0 = date.fromisoformat(rows[0][0])
        span = max((date.fromisoformat(rows[-1][0]) - t0).days, 1)
        lo, hi = min(r[1] for r in rows), max(r[1] for r in rows)
        rng = (hi - lo) or 1
        top, bot, left, right = 16, h - 28, 0, w - 78
        X = lambda d: left + (date.fromisoformat(d) - t0).days * (right - left) / span
        Y = lambda v: (top + bot) / 2 if hi == lo else bot - (v - lo) * (bot - top) / rng
        pts = [(X(d), Y(v)) for d, v in rows]
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        area = f"{pts[0][0]:.1f},{bot} " + line + f" {pts[-1][0]:.1f},{bot}"
        lx, ly = pts[-1]
        gid = f"g{days}"
        return (f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="최근 {days}일 가격 그래프">'
                f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#111" stop-opacity=".10"/>'
                f'<stop offset="1" stop-color="#111" stop-opacity="0"/></linearGradient></defs>'
                f'<g class="gl"><line x1="0" y1="{top}" x2="{right}" y2="{top}"/><line x1="0" y1="{bot}" x2="{right}" y2="{bot}"/></g>'
                f'<polygon points="{area}" fill="url(#{gid})"/>'
                f'<polyline fill="none" stroke="#111" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="{line}"/>'
                f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4.5" fill="#fff" stroke="#111" stroke-width="2"/>'
                f'<text x="{right + 10}" y="{top + 4}" class="ax">{won(hi)}</text><text x="{right + 10}" y="{bot + 4}" class="ax">{won(lo)}</text>'
                f'<text x="{left}" y="{h - 6}" class="ax">{md(rows[0][0])}</text><text x="{right}" y="{h - 6}" class="ax" text-anchor="end">{md(rows[-1][0])}</text></svg>')

    def verdict_box(self, p):
        v = p["verdict"]
        label, c = VERDICTS[v]
        diff = p["avg30"] - p["price"]
        avg_txt = (f"30일 평균보다 <b>{won(diff)}원 저렴</b>해요." if diff > 0 else
                   f"30일 평균보다 {won(-diff)}원 비싸요." if diff < 0 else "30일 평균과 같은 가격이에요.")
        msg = {
            "good": ("최근 30일 중 <b>가장 싼 가격</b>이에요. " if p["low30"] else "최근 30일 가격 중 <b>낮은 편</b>이에요. ") + avg_txt,
            "avg": "최근 30일 평균 근처 가격이에요. " + avg_txt,
            "wait": "최근 30일보다 <b>비싼 편</b>이에요. 가격이 내려가길 기다려보세요. " + avg_txt,
            "flat": "최근 30일 동안 가격이 그대로예요.",
            "new": f"가격 기록을 모으는 중이에요 ({p['trackedDays']}일째). 7일 이상 쌓이면 지금 사도 될지 판정해 드려요.",
        }[v]
        bar = ""
        if p["max30"] > p["min30"] and v != "new":
            pos = (p["price"] - p["min30"]) / (p["max30"] - p["min30"]) * 100
            bar = (f'<div class="meter"><div class="track"><i style="left:{min(max(pos, 0), 100):.0f}%"></i></div>'
                   f'<div class="ml"><span>최저 <b>{won(p["min30"])}</b></span><span>평균 <b>{won(p["avg30"])}</b></span><span>최고 <b>{won(p["max30"])}</b></span></div></div>')
        return (f'<div class="verdict v-{c}"><div class="vt"><span class="dot"></span>{label}</div>'
                f'<p>{msg}</p>{bar}</div>')

    def similar(self, p):
        cands = [q for q in self.catalog.values() if q["catId"] and q["catId"] == p["catId"] and q["id"] != p["id"]
                 and q["active"] and 0.6 * p["price"] <= q["price"] <= 1.6 * p["price"]]
        cands.sort(key=lambda q: (value_key(q)[0], abs(q["price"] - p["price"])))
        return cands[:4]

    def product_pages(self):
        for p in self.catalog.values():
            href_cat = f"/c/{p['catId']}/" if p["catId"] in self.catnames else None
            crumb = self.crumbs((p["catName"], href_cat)) if p["catName"] else self.crumbs()
            gone = "" if p["active"] else (f'<p class="gone">{md(p["lastSeen"])} 이후 싸유 목록에서 빠진 상품이에요. '
                                           f'아래 가격은 마지막 기록이니 쿠팡에서 현재 가격을 확인하세요.</p>')
            flags = (('<span class="flag">로켓배송</span>' if p["rocket"] else "") +
                     ('<span class="flag">무료배송</span>' if p["freeShipping"] else ""))
            sims = self.similar(p)
            sim_html = ""
            if sims:
                sim_html = self.sec(f"비슷한 가격대 {p['catName']}", "", self.grid(sims))
            body = f"""<div class="wrap pwrap">
{crumb}
<div class="pgrid">
 <div class="pimg">{self.img(p)}</div>
 <div class="pinfo">
  <div class="flags">{flags}</div>
  <h1 class="pname">{e(p['name'])}</h1>
  <div class="pprice"><b>{won(p['price'])}<small>원</small></b>{self.drop(p, True)}</div>
  <p class="pnote">싸유 기록가 · {md(p['lastSeen'])} · 와우회원가·쿠폰 할인은 빠져 있어 실제 결제가는 더 낮을 수 있어요.</p>
  {gone}{self.verdict_box(p)}
  {self.coupang(p, '쿠팡에서 현재가 확인', 'btn big')}
  <p class="mini">쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 제공받습니다.</p>
 </div>
</div>
<div class="panel"><div class="ph"><h3>가격 변동</h3>
 <div class="tabs"><input type="radio" name="t" id="t30" checked><label for="t30">30일</label><input type="radio" name="t" id="t90"><label for="t90">90일</label>
 <div class="c30">{self.chart(p['rows'], 30)}</div><div class="c90">{self.chart(p['rows'], 90)}</div></div></div>
</div>
</div>
{sim_html}
<div class="sticky"><div><b>{won(p['price'])}원</b>{self.chip(p)}</div>{self.coupang(p, '쿠팡에서 보기', 'btn')}</div>"""
            if p["verdict"] in ("good", "avg", "wait"):
                desc = f"{p['name']} 현재 {won(p['price'])}원. 최근 30일 최저 {won(p['min30'])}원 · 최고 {won(p['max30'])}원. 판정: {VERDICTS[p['verdict']][0]}."
            else:
                desc = f"{p['name']} 현재 {won(p['price'])}원. 싸유가 매일 쿠팡 가격을 기록해 최저가와 가격 추이를 보여드려요."
            self.write(f"p/{p['id']}/index.html", self.layout(
                f"/p/{p['id']}/", f"{p['name']} 가격 추이·최저가 - 싸유", desc, body,
                og_image=p.get("image", ""), body_cls="product"))

    def guide_cards(self, guides):
        out = []
        for g in guides:
            imgs = [p for p in (g.get("products") or [x for s in g.get("sections", []) for x in s["products"]]) if p.get("image")][:3]
            thumbs = "".join(f'<img loading="lazy" src="{e(p["image"])}" alt="">' for p in imgs)
            out.append(f'<a class="gcard" href="{self.u("/guide/" + g["slug"] + "/")}"><div class="gthumbs">{thumbs}</div>'
                       f'<div class="gb"><div class="eyebrow">{"시즌 기획" if g.get("kind") == "season" else "구매 가이드"}</div>'
                       f'<h4>{e(g["title"])}</h4><p>{e(g.get("summary", ""))}</p></div></a>')
        return '<div class="guides">' + "".join(out) + "</div>"

    def why(self, p, i, items, g):
        notes = g.get("notes", {})
        out = [notes[p["id"]]] if p["id"] in notes else []
        if p["low30"]:
            out.append("오늘 최근 30일 최저가를 찍었어요.")
        elif p["verdict"] == "good":
            out.append("최근 30일 가격 범위에서 낮은 편이에요.")
        if p["dropRate"]:
            out.append(f"{self.since(p)} {p['dropRate']}% 내렸어요.")
        if items and p["price"] == min(x["price"] for x in items) and len(items) > 1:
            out.append("이 목록에서 가장 저렴해요.")
        if p["rocket"]:
            out.append("로켓배송 상품이에요.")
        if p["verdict"] == "new":
            out.append(f"가격 기록 {p['trackedDays']}일째라 판정은 아직이에요.")
        return " ".join(out)

    def pick(self, p, i, items, g):
        why = self.why(p, i, items, g)
        href = self.u("/p/" + p["id"] + "/")
        best = i == 0
        return (f'<article class="pick{" best" if best else ""}"><div class="no">{i + 1:02d}</div>'
                f'<a class="pkimg" href="{href}">{self.img(p, "pi")}</a>'
                f'<div class="pkb">{"<div class=eyebrow>싸유 추천</div>" if best else ""}'
                f'<a class="n" href="{href}">{e(p["name"])}</a>'
                f'<div class="meta">{self.chip(p)}{self.drop(p, True)}</div>'
                + (f'<p class="why">{e(why)}</p>' if why else "")
                + f'<dl class="spec"><div><dt>30일 최저</dt><dd>{won(p["min30"])}원</dd></div><div><dt>30일 평균</dt><dd>{won(p["avg30"])}원</dd></div>'
                f'<div><dt>가격 기록</dt><dd>{p["trackedDays"]}일</dd></div></dl></div>'
                f'<div class="pkcta"><div class="pr">{won(p["price"])}<small>원</small></div>{self.coupang(p, "쿠팡에서 보기", "btn" + (" dark" if best else ""))}</div></article>')

    def guide_pages(self):
        self.write("guide/index.html", self.layout("/guide/", "구매 가이드 - 싸유", "매일 기록한 쿠팡 가격으로 고른 가성비 구매 가이드.",
                                                   self.phead("구매 가이드", "가격은 매일 자동으로 갱신되고, 순위도 그날 가격으로 다시 정해져요.")
                                                   + f'<div class="wrap">{self.guide_cards(self.listed)}</div>'))
        for g in self.guides:
            crit = "".join(f"<span>{e(c)}</span>" for c in g.get("criteria", []))
            head = (f'<div class="ghero wrap">{self.crumbs(("구매 가이드", "/guide/"))}'
                    f'<div class="eyebrow">{"시즌 기획" if g.get("kind") == "season" else "구매 가이드"} · {self.updated[:10]} 가격 기준</div>'
                    f'<h1>{e(g["title"])}</h1><p>{e(g.get("intro", ""))}</p>'
                    + (f'<div class="crit">{crit}</div>' if crit else "") + "</div>")
            body = head
            off = not g.get("active", True)
            if off:
                now = self.season
                body += (f'<div class="wrap"><p class="gone">이 기획은 지금 쉬는 중이에요.'
                         + (f' {e(g["reopen"])}부터 다시 열려요.' if g.get("reopen") else "")
                         + (f' 지금은 <a href="{self.u("/guide/" + now["slug"] + "/")}"><b>{e(now["title"])}</b></a>을 확인해 보세요.' if now else "")
                         + "</p></div>")
            if g.get("sections"):
                for s in g["sections"]:
                    items = s["products"]
                    inner = ('<div class="picks">' + "".join(self.pick(p, i, items, g) for i, p in enumerate(items)) + "</div>"
                             if items else '<p class="empty">조건에 맞는 상품을 모으는 중이에요.</p>')
                    body += self.sec(s["title"], "", inner)
            else:
                items = g["products"]
                body += ('<div class="wrap picks">' + "".join(self.pick(p, i, items, g) for i, p in enumerate(items)) + "</div>"
                         if items else '<div class="wrap"><p class="empty">조건에 맞는 상품을 모으는 중이에요.</p></div>')
            body += ('<div class="wrap"><p class="mini method">순위는 싸유가 매일 기록한 쿠팡 가격으로 정해요. 가격 판정(최근 30일 범위에서 지금 가격의 위치)이 좋은 순서, '
                     '같으면 싼 순서예요. 상품 사양과 설치비 포함 여부는 쿠팡 상품 페이지에서 꼭 확인하세요.</p></div>')
            self.write(f"guide/{g['slug']}/index.html", self.layout(
                f"/guide/{g['slug']}/", f"{g['title']} - 싸유", g.get("intro") or g["title"], body, noindex=off and not g["count"],
                og_image=next((p["image"] for p in (g.get("products") or [x for s in g.get("sections", []) for x in s["products"]]) if p.get("image")), "")),
                sitemap=not (off and not g["count"]))

    def search_page(self):
        # [id, 이름, 가격, 판정, 이미지, 카테고리, 하락률, 30일최저, 30일최고, 기록일수, 로켓, 30일최저도달, 최근 가격들]
        idx = [[p["id"], p["name"], p["price"], p["verdict"], p["image"], p["catName"], p["dropRate"],
                p["min30"], p["max30"], p["trackedDays"], int(bool(p["rocket"])), int(bool(p["low30"])),
                [pr for _, pr in p["rows"][-30:]] if len({pr for _, pr in p["rows"][-30:]}) > 1 else []]
               for p in sorted(self.catalog.values(), key=lambda p: (not p["active"], value_key(p)))]
        (self.out / "search-index.json").write_text(json.dumps(idx, ensure_ascii=False, separators=(",", ":")), "utf-8")
        body = (self.phead("가격 검색", f"싸유가 가격을 기록 중인 {won(len(idx))}개 상품에서 찾아요.")
                + f'<div class="wrap"><form class="sbox" action="{self.u("/search/")}" method="get">{SEARCH}<input name="q" id="q" placeholder="상품명 (예: 에어프라이어)" aria-label="상품 검색"><button>가격 확인</button></form></div>'
                f'<section class="sec wrap"><div id="results"></div></section>'
                f'<script>window.SSAU_BASE={json.dumps(self.base)};</script><script src="{self.u("/assets/search.js")}"></script>')
        self.write("search/index.html", self.layout("/search/", "가격 검색 - 싸유", "쿠팡 상품 가격 기록 검색", body, noindex=True), sitemap=False)

    def about_page(self):
        privacy = ("<h3>방문 통계</h3><p>사이트를 개선하려고 Google 애널리틱스로 방문 통계를 모아요. 이때 쿠키를 쓰고, 본 페이지·검색어·누른 외부 링크·유입 경로·"
                   "기기 종류·대략적인 지역 같은 이용 정보가 Google로 전송돼요. 이름이나 연락처는 받지 않아요. 원하지 않으면 브라우저에서 쿠키를 차단하거나 "
                   '<a href="https://tools.google.com/dlpage/gaoptout?hl=ko" target="_blank" rel="noopener">Google 애널리틱스 차단 도구</a>를 설치하면 돼요.</p>\n'
                   if self.cfg.get("analytics", {}).get("ga4") else "")
        body = self.phead("운영 원칙", "싸유가 가격을 기록하고 판정하는 방법이에요.") + f"""<div class="wrap prose">
<h3>싸유는 무엇인가요?</h3><p>쿠팡 상품 가격을 매일 기록해서, 지금 가격이 싼 편인지 알려주는 사이트예요. 상품 판매는 하지 않아요.</p>
<h3>가격 판정 방법</h3><ul>
<li><span class="vd g"><i></i>지금 사도 좋아요</span> 최근 30일 가격 범위(최저~최고)에서 하위 20% 안쪽</li>
<li><span class="vd y"><i></i>평균 수준</span> 그 사이</li><li><span class="vd r"><i></i>조금 기다려보세요</span> 상위 30% 안쪽</li>
<li>기록이 7일 미만이면 판정하지 않아요. 같은 날 여러 번 확인하면 마지막 가격을 기록해요.</li></ul>
<h3>표시 가격</h3><p>싸유의 가격은 쿠팡 파트너스 API가 알려주는 가격을 하루 2번 기록한 값이에요. 와우회원 할인·쿠폰·카드 할인은 빠져 있을 수 있어서
쿠팡 화면의 가격과 다를 수 있어요. 가격 판정은 같은 기준으로 기록한 가격끼리 비교하기 때문에 오르내림 판단에는 영향이 없어요.</p>
<h3>할인 표시</h3><p>‘↓%’와 ‘30일 최고가보다 %낮음’은 싸유가 기록한 쿠팡 판매가끼리 비교한 값이에요. 정가 대비 할인율이 아니에요.</p>
<h3>수수료 안내</h3><p>{e(self.s['name'])}는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.
링크를 통해 구매해도 구매자가 내는 금액은 같아요. 순위와 판정은 수수료와 관계없이 가격 기록으로만 정해요.</p>
{privacy}<h3>주의</h3><p>가격·재고·배송비·쿠폰은 수시로 바뀌어요. 최종 가격과 상품 정보는 쿠팡에서 확인하세요.</p></div>"""
        self.write("about/index.html", self.layout("/about/", "운영 원칙 - 싸유", "싸유의 가격 기록·판정 방법과 쿠팡 파트너스 수수료 안내.", body))

    def admin_page(self):
        """본인만 보는 통계 화면. 파일에는 숫자가 없고, Google 로그인 뒤 애널리틱스 권한이 있을 때만 불러온다."""
        a = self.cfg.get("analytics", {})
        if not self.has_admin:
            return
        ranges = "".join(f'<button type="button" data-days="{d}" aria-pressed="{"true" if d == 7 else "false"}">{t}</button>'
                         for d, t in ((1, "오늘"), (7, "7일"), (28, "28일"), (90, "90일")))
        body = self.phead("방문자 통계", "관리자만 볼 수 있어요.") + f"""<div class="wrap awrap" id="admin" data-property="{e(a["property"])}" data-client="{e(a["adminClientId"])}" data-base="{e(self.base)}">
<p class="amsg" id="amsg" role="status" hidden></p>
<div class="alogin" id="login"><h2>관리자 로그인</h2><p>싸유 애널리틱스 권한이 있는 Google 계정으로 로그인하세요.</p><button type="button" class="btn" id="signin">Google로 로그인</button></div>
<div id="dash" hidden>
<div class="abar"><div id="ranges" role="group" aria-label="기간">{ranges}</div><div class="aend"><span id="upd"></span><button type="button" id="refresh">새로고침</button><button type="button" id="signout">로그아웃</button></div></div>
<dl class="facts" id="kpis"></dl>
<div id="charts"></div>
<details id="trend"><summary>날짜별 숫자 표로 보기</summary><table><thead><tr><th>날짜</th><th>방문자</th><th>조회</th><th>쿠팡 클릭</th></tr></thead><tbody id="ctable"></tbody></table></details>
<div id="lists"></div></div></div>
<script src="https://accounts.google.com/gsi/client" async></script><script src="{self.u("/assets/admin.js")}"></script>"""
        self.write("admin/index.html", self.layout("/admin/", "방문자 통계 - 싸유", "", body, noindex=True, track=False,
                   head=f'<link rel="stylesheet" href="{self.u("/assets/admin.css")}">'), sitemap=False)

    def extras(self):
        self.write("404.html", self.layout("/404", "페이지를 찾을 수 없어요 - 싸유", "",
                                           self.phead("페이지를 찾을 수 없어요", f'목록에서 빠진 상품일 수 있어요. <a href="{self.u("/search/")}">가격 검색</a>에서 찾아보세요.'),
                                           noindex=True), sitemap=False)
        site = self.s["url"].rstrip("/")
        urls = "".join(f"<url><loc>{e(site + p)}</loc><lastmod>{self.day}</lastmod></url>" for p in self.pages)
        (self.out / "sitemap.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', "utf-8")
        (self.out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n", "utf-8")
        if self.s.get("domain") and not self.base:
            (self.out / "CNAME").write_text(self.s["domain"] + "\n", "utf-8")
        shutil.copytree(ROOT / "assets", self.out / "assets", dirs_exist_ok=True)


def render_site(out: Path, cfg, guides_cfg, catalog, deals, cats, guides, day, base=""):
    if out.exists():
        shutil.rmtree(out)
    st = Site(out, cfg, guides_cfg, catalog, deals, cats, guides, day, base)
    st.home(); st.deals_page(); st.lowest_page(); st.category_pages(); st.product_pages()
    st.guide_pages(); st.search_page(); st.about_page(); st.admin_page(); st.extras()
    print(f"완료: {len(st.pages)}개 페이지 (상품 {len(catalog)}개) → {out}")
