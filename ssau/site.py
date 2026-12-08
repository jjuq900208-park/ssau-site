"""정적 사이트 렌더러: 상품 데이터 → dist/ 아래 HTML 페이지들."""
from __future__ import annotations

import html
import json
import shutil
from datetime import datetime
from pathlib import Path

from .history import KST, VERDICTS
from .build import value_key

ROOT = Path(__file__).resolve().parent.parent
e = html.escape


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

    # ---------- 공통 ----------
    def u(self, path: str) -> str:
        return self.base + path

    def write(self, path: str, content: str, sitemap=True):
        f = self.out / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, "utf-8")
        if sitemap and path.endswith("index.html"):
            self.pages.append("/" + path[: -len("index.html")])

    def coupang(self, p, label="쿠팡에서 현재가 확인 ›", cls="btn"):
        return (f'<a class="{cls}" href="{e(p["url"])}" target="_blank" '
                f'rel="sponsored nofollow noopener">{label}</a>')

    def layout(self, path, title, desc, body, og_image="", noindex=False, body_cls=""):
        s = self.s
        season = self.gcfg.get("season")
        nav = [("/deals/", "오늘의 가격 하락"), ("/lowest/", "최저가 도달"), ("/c/", "카테고리"), ("/guide/", "구매 가이드")]
        if season:
            nav.append((f"/guide/{season['slug']}/", season["label"]))
        navh = "".join(f'<a href="{self.u(h)}"{" class=on" if path.startswith(h) else ""}>{e(t)}</a>' for h, t in nav)
        alert = self.cfg.get("alerts", {}).get("url")
        alert_btn = f'<a class="alertbtn" href="{e(alert)}" target="_blank" rel="noopener">🔔 가격 알림 받기</a>' if alert else ""
        canonical = s["url"].rstrip("/") + path
        v = s.get("verify", {})
        verify = ((f'<meta name="google-site-verification" content="{e(v["google"])}">' if v.get("google") else "")
                  + (f'<meta name="naver-site-verification" content="{e(v["naver"])}">' if v.get("naver") else ""))
        return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(canonical)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="{e(s['name'])}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(canonical)}">{f'<meta property="og:image" content="{e(og_image)}">' if og_image else ''}
{'<meta name="robots" content="noindex">' if noindex else ''}{verify}
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<link rel="stylesheet" href="{self.u('/assets/site.css')}">
</head><body class="{body_cls}">
<header class="top"><div class="topin wrap">
 <a class="logo" href="{self.u('/')}">싸<em>유</em></a>
 <nav class="nav">{navh}</nav>
 <a class="sbtn" href="{self.u('/search/')}" aria-label="검색">🔍</a>{alert_btn}
</div></header>
<main>{body}</main>
<footer class="foot"><div class="wrap">
 <p class="disc">{e(s['name'])}는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</p>
 <p>가격은 {e(s['name'])}가 매일 기록한 쿠팡 판매가예요. 가격·재고·배송비는 수시로 바뀌니 최종 가격은 쿠팡에서 확인하세요.
 주문·결제·배송·환불은 쿠팡에서 진행됩니다. · <a href="{self.u('/about/')}">운영 원칙</a></p>
 <p>가격 업데이트: {self.updated}</p>
</div></footer>
</body></html>
"""

    # ---------- 조각 ----------
    def chip(self, p):
        if p["verdict"] in ("good", "avg", "wait"):
            label, c = VERDICTS[p["verdict"]]
            return f'<span class="chip {c}">{label}</span>'
        return ""

    def since(self, p):
        from datetime import date, timedelta
        y = (date.fromisoformat(self.day) - timedelta(days=1)).isoformat()
        return "어제보다" if p["prevDate"] == y else f"{md(p['prevDate'])}보다"

    def price_note(self, p):
        if p.get("discountRate"):
            return f'<div class="was"><s>{won(p["originalPrice"])}원</s> <b>{p["discountRate"]}%</b></div>' if p.get("originalPrice") \
                else f'<div class="was"><b>정가 대비 {p["discountRate"]}%</b></div>'
        if p["low30"]:
            return '<div class="was"><b class="lo">30일 최저가</b></div>'
        if p["offMax30"]:
            return f'<div class="was" title="최근 30일 최고가 {won(p["maxPrice30"])}원"><b>▼{p["offMax30"]}%</b> 30일 최고가 대비</div>'
        return '<div class="was">&nbsp;</div>'

    def spark(self, p, w=100, h=28):
        pts = [pr for _, pr in p["rows"][-30:]]
        if len(pts) < 2:
            return ""
        lo, hi = min(pts), max(pts)
        rng = (hi - lo) or 1
        xy = " ".join(f"{i * w / (len(pts) - 1):.1f},{(h - 3) - (pr - lo) * (h - 6) / rng if hi > lo else h / 2:.1f}"
                      for i, pr in enumerate(pts))
        color = {"good": "#0a7d4f", "wait": "#d92d20"}.get(p["verdict"], "#e3a008" if p["verdict"] == "avg" else "#8b93a1")
        return (f'<svg class="spark" viewBox="0 0 {w} {h}" preserveAspectRatio="none" aria-hidden="true">'
                f'<polyline fill="none" stroke="{color}" stroke-width="2" vector-effect="non-scaling-stroke" points="{xy}"/></svg>')

    def img(self, p, cls=""):
        if p.get("image"):
            return f'<img class="{cls}" loading="lazy" src="{e(p["image"])}" alt="{e(p["name"])}">'
        return f'<span class="noimg {cls}">🛒</span>'

    def card(self, p, rank=0):
        href = self.u(f"/p/{p['id']}/")
        drop = f'<span class="drop">{self.since(p)} ▼{p["dropRate"]}%</span>' if p["dropRate"] else ""
        rk = f'<span class="rank{" r1" if rank == 1 else ""}">{rank}</span>' if rank else ""
        return (f'<article class="card"><a class="img" href="{href}">{self.img(p)}{rk}{self.chip(p)}{drop}</a>'
                f'<div class="cb"><div class="cat">{e(p["catName"])}</div>'
                f'<a class="cn" href="{href}">{e(p["name"])}</a>'
                f'<div class="cp">{won(p["price"])}<small>원</small></div>{self.price_note(p)}{self.spark(p)}'
                f'{self.coupang(p, "쿠팡에서 보기 ›", "go")}</div></article>')

    def grid(self, items, ranked=False, empty="아직 상품이 없어요."):
        if not items:
            return f'<p class="empty">{empty}</p>'
        return '<div class="grid">' + "".join(self.card(p, i + 1 if ranked else 0) for i, p in enumerate(items)) + "</div>"

    def sec(self, title, note, body, more=None):
        m = f'<a class="more" href="{self.u(more)}">전체보기 ›</a>' if more else ""
        return f'<section class="sec wrap"><div class="sh"><h2>{title}</h2><span>{e(note)}</span>{m}</div>{body}</section>'

    # ---------- 페이지 ----------
    def home(self):
        s, season = self.s, self.gcfg.get("season")
        h1 = e(s["headline"])
        if "," in h1:
            a, b = h1.split(",", 1)
            h1 = f"{a},<em>{b}</em>"
        stats = [f"가격 추적 중 <b>{won(len(self.catalog))}</b>개", '<a href="'+self.u('/about/')+'">표시 가격 안내 ›</a>']
        if self.drops:
            stats.insert(0, f"오늘 가격 내린 상품 <b>{won(len(self.drops))}</b>개")
        if self.lows:
            stats.insert(1, f"30일 최저가 도달 <b>{won(len(self.lows))}</b>개")
        body = f"""<div class="hero"><div class="wrap">
<h1>{h1}</h1><p>{e(s['description'])}</p>
<form class="sbox" action="{self.u('/search/')}" method="get"><input name="q" placeholder="상품명 (예: 6평 벽걸이 에어컨)" aria-label="상품 검색"><button>가격 확인</button></form>
<div class="stats">{''.join(f'<span>{x}</span>' for x in stats)}</div></div></div>"""
        if self.drops:
            body += self.sec("📉 오늘 가격이 내려간 상품", "직전 기록 대비 · 매일 아침 갱신", self.grid(self.drops[:10]), "/deals/")
        if self.deals:
            body += self.sec("⏰ 오늘의 골드박스 특가", "쿠팡 한정 특가", self.grid(self.deals[:10]), "/deals/#goldbox")
        if season:
            g = next((x for x in self.guides if x["slug"] == season["slug"]), None)
            tags = "".join(f"<span>{e(sc['title'])}</span>" for sc in (g or {}).get("sections", []))
            body += (f'<div class="wrap"><a class="banner" href="{self.u("/guide/" + season["slug"] + "/")}"><div><div class="k">{e(season["kicker"])}</div>'
                     f'<h3>{e(season["label"].split(" ")[0])} {e(season["title"])}</h3><p>{e(season["intro"])}</p></div><div class="tags">{tags}</div></a></div>')
        if self.guides:
            body += self.sec("📘 가성비 구매 가이드", "매일 기록한 가격으로 고른 추천", self.guide_cards([g for g in self.guides if g["count"]][:8]), "/guide/")
        tops = [c["products"][0] for c in self.cats if c["products"]]
        body += self.sec("🏆 카테고리별 판매 1위", "쿠팡 카테고리 베스트 기준", self.grid(tops[:10]), "/c/")
        alert = self.cfg.get("alerts", {})
        if alert.get("url"):
            body += (f'<div class="wrap"><div class="tele"><span class="ic">✈️</span><div><h4>가격 내리면 바로 알려드려요</h4>'
                     f'<p>{e(alert.get("text", "매일 아침 오늘 가격 내린 상품을 보내드려요."))}</p></div>'
                     f'<a href="{e(alert["url"])}" target="_blank" rel="noopener">무료 구독하기</a></div></div>')
        self.write("index.html", self.layout("/", s["title"], s["description"], body, body_cls="home"))

    def deals_page(self):
        body = (f'<div class="phead wrap"><h1>📉 오늘의 가격 하락</h1><p>싸유가 매일 기록한 쿠팡 가격이 직전 기록보다 내려간 상품이에요.</p></div>'
                + self.sec("가격 내린 순", f"{len(self.drops)}개", self.grid(self.drops[:120], empty="가격 기록이 이틀 이상 쌓이면 여기에 보여요."))
                + f'<div id="goldbox"></div>' + self.sec("⏰ 오늘의 골드박스", "쿠팡 한정 특가 · 매일 오전 갱신", self.grid(self.deals)))
        self.write("deals/index.html", self.layout("/deals/", "오늘 가격 내린 쿠팡 상품 - 싸유",
                                                   "어제보다 가격이 내려간 쿠팡 상품과 오늘의 골드박스 특가를 매일 모았어요.", body))

    def lowest_page(self):
        body = (f'<div class="phead wrap"><h1>🟢 30일 최저가 도달</h1><p>최근 30일 기록 중 지금이 가장 싼 상품이에요. (기록 7일 이상인 상품만)</p></div>'
                + self.sec("최고가 대비 많이 내린 순", f"{len(self.lows)}개", self.grid(self.lows[:120], empty="가격 기록이 7일 이상 쌓이면 여기에 보여요.")))
        self.write("lowest/index.html", self.layout("/lowest/", "30일 최저가 쿠팡 상품 - 싸유",
                                                    "최근 30일 중 가장 싼 가격을 찍은 쿠팡 상품만 모았어요.", body))

    def category_pages(self):
        tiles = "".join(
            f'<a class="tile" href="{self.u("/c/" + c["id"] + "/")}">{self.img(c["products"][0], "ti")}'
            f'<b>{e(c["name"])}</b><span>{e(c["group"] + " · " if c["group"] else "")}{len(c["products"])}개</span></a>' for c in self.cats)
        self.write("c/index.html", self.layout("/c/", "카테고리 - 싸유", "카테고리별 쿠팡 인기상품과 가격 판정.",
                                               f'<div class="phead wrap"><h1>카테고리</h1></div><div class="wrap tiles">{tiles}</div>'))
        for c in self.cats:
            mine = [p for p in self.catalog.values() if p["catId"] == c["id"] and p["active"]]
            drops = sorted((p for p in mine if p["dropRate"]), key=lambda p: -p["dropRate"])
            good = sorted((p for p in mine if p["verdict"] == "good"), key=value_key)
            body = (f'<div class="phead wrap"><div class="crumb"><a href="{self.u("/")}">홈</a> › <a href="{self.u("/c/")}">카테고리</a></div>'
                    f'<h1>{e(c["name"])}</h1><p>쿠팡 {e(c["name"])} 판매 순위와 매일 기록한 가격 판정이에요.</p></div>')
            if good:
                body += self.sec("🟢 지금 사기 좋은 상품", "30일 가격 범위에서 낮은 편", self.grid(good[:10]))
            if drops:
                body += self.sec("📉 가격 내린 상품", "직전 기록 대비", self.grid(drops[:10]))
            body += self.sec("🏆 판매 순위", "쿠팡 기준", self.grid(c["products"], ranked=True))
            self.write(f"c/{c['id']}/index.html", self.layout(
                f"/c/{c['id']}/", f"{c['name']} 인기순위·가격 추이 - 싸유",
                f"쿠팡 {c['name']} 판매 순위와 가격 변동, 지금 사기 좋은 상품을 매일 업데이트해요.", body))

    def chart(self, rows, days, w=520, h=190):
        from datetime import date, timedelta
        since = (date.fromisoformat(self.day) - timedelta(days=days - 1)).isoformat()
        rows = [r for r in rows if r[0] >= since]
        if len(rows) < 2:
            return '<p class="empty">가격 기록이 이틀 이상 쌓이면 그래프가 보여요.</p>'
        t0 = date.fromisoformat(rows[0][0])
        span = max((date.fromisoformat(rows[-1][0]) - t0).days, 1)
        lo, hi = min(r[1] for r in rows), max(r[1] for r in rows)
        rng = (hi - lo) or 1
        top, bot, left, right = 18, h - 26, 4, w - 70
        X = lambda d: left + (date.fromisoformat(d) - t0).days * (right - left) / span
        Y = lambda v: (top + bot) / 2 if hi == lo else bot - (v - lo) * (bot - top) / rng
        pts = " ".join(f"{X(d):.1f},{Y(v):.1f}" for d, v in rows)
        lx, ly = X(rows[-1][0]), Y(rows[-1][1])
        return (f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="최근 {days}일 가격 그래프">'
                f'<g stroke="#eef0f3"><line x1="0" y1="{top}" x2="{right}" y2="{top}"/><line x1="0" y1="{bot}" x2="{right}" y2="{bot}"/></g>'
                f'<text x="{right + 6}" y="{top + 4}" class="ax">{won(hi)}원</text><text x="{right + 6}" y="{bot + 4}" class="ax">{won(lo)}원</text>'
                f'<polyline fill="none" stroke="#141a26" stroke-width="2.5" stroke-linejoin="round" points="{pts}"/>'
                f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="5" fill="#ff3b30"/>'
                f'<text x="{left}" y="{h - 6}" class="ax">{md(rows[0][0])}</text><text x="{right}" y="{h - 6}" class="ax" text-anchor="end">{md(rows[-1][0])}</text></svg>')

    def verdict_box(self, p):
        v = p["verdict"]
        label, c = VERDICTS[v]
        icon = {"good": "🟢", "avg": "🟡", "wait": "🔴"}.get(v, "⚪")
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
        if p["max30"] > p["min30"] and v not in ("new",):
            pos = (p["price"] - p["min30"]) / (p["max30"] - p["min30"]) * 100
            bar = (f'<div class="range"><i style="left:{min(max(pos, 0), 100):.0f}%"></i></div>'
                   f'<div class="rl"><span>최저 {won(p["min30"])}원</span><span>평균 {won(p["avg30"])}원</span><span>최고 {won(p["max30"])}원</span></div>')
        return f'<div class="verdict v-{c}"><div class="t">{icon} {label}</div><p>{msg}</p>{bar}</div>'

    def similar(self, p):
        cands = [q for q in self.catalog.values() if q["catId"] and q["catId"] == p["catId"] and q["id"] != p["id"]
                 and q["active"] and 0.6 * p["price"] <= q["price"] <= 1.6 * p["price"]]
        cands.sort(key=lambda q: (value_key(q)[0], abs(q["price"] - p["price"])))
        return cands[:4]

    def product_pages(self):
        for p in self.catalog.values():
            href_cat = self.u(f"/c/{p['catId']}/") if p["catId"] in self.catnames else None
            crumb = f'<a href="{self.u("/")}">홈</a>' + (f' › <a href="{href_cat}">{e(p["catName"])}</a>' if href_cat else
                                                         (f' › {e(p["catName"])}' if p["catName"] else ""))
            drop = f'<span class="d">{self.since(p)} ▼{p["dropRate"]}%</span>' if p["dropRate"] else ""
            gone = "" if p["active"] else (f'<p class="gone">{md(p["lastSeen"])} 이후 싸유 목록에서 빠진 상품이에요. '
                                           f'아래 가격은 마지막 기록이니 쿠팡에서 현재 가격을 확인하세요.</p>')
            flags = (('<span class="flag">로켓배송</span>' if p["rocket"] else "") +
                     ('<span class="flag free">무료배송</span>' if p["freeShipping"] else ""))
            sims = self.similar(p)
            sim_html = ""
            if sims:
                rows = "".join(f'<a class="sim" href="{self.u("/p/" + q["id"] + "/")}">{self.img(q, "si")}'
                               f'<span class="n"><b>{won(q["price"])}원</b>{e(q["name"])}</span>{self.chip(q)}</a>' for q in sims)
                sim_html = f'<div class="box"><h3>비슷한 가격대 {e(p["catName"])}</h3>{rows}</div>'
            body = f"""<div class="wrap pwrap">
<div class="crumb">{crumb}</div>
<div class="pgrid">
 <div class="pimg">{self.img(p)}</div>
 <div class="pinfo">
  <h1 class="pname">{e(p['name'])}</h1>
  <div class="flags">{flags}</div>
  <div class="pprice">{won(p['price'])}<small>원</small>{drop}</div>
  <p class="pnote">싸유 기록가 ({md(p['lastSeen'])}) · 와우회원가·쿠폰 할인은 빠져 있어 실제 결제가는 더 낮을 수 있어요.</p>
  {gone}{self.verdict_box(p)}
  {self.coupang(p, '쿠팡에서 현재가 확인 ›', 'btn big')}
  <p class="mini">쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 제공받습니다. 가격 기록: {md(p['lastSeen'])}</p>
 </div>
</div>
<div class="box"><h3>가격 변동</h3>
 <div class="tabs"><input type="radio" name="t" id="t30" checked><label for="t30">30일</label><input type="radio" name="t" id="t90"><label for="t90">90일</label>
 <div class="c30">{self.chart(p['rows'], 30)}</div><div class="c90">{self.chart(p['rows'], 90)}</div></div>
</div>
{sim_html}
</div>
<div class="sticky">{self.coupang(p, '쿠팡에서 현재가 확인 ›', 'btn')}</div>"""
            if p["verdict"] in ("good", "avg", "wait"):
                desc = f"{p['name']} 현재 {won(p['price'])}원. 최근 30일 최저 {won(p['min30'])}원 · 최고 {won(p['max30'])}원. 판정: {VERDICTS[p['verdict']][0]}."
            else:
                desc = f"{p['name']} 현재 {won(p['price'])}원. 싸유가 매일 쿠팡 가격을 기록해 최저가와 가격 추이를 보여드려요."
            self.write(f"p/{p['id']}/index.html", self.layout(
                f"/p/{p['id']}/", f"{p['name']} 가격 추이·최저가 - 싸유", desc, body,
                og_image=p.get("image", ""), body_cls="product"))

    def guide_cards(self, guides):
        return '<div class="guides">' + "".join(
            f'<a class="gcard" href="{self.u("/guide/" + g["slug"] + "/")}"><div class="e">{g.get("emoji", "📘")}</div>'
            f'<h4>{e(g["title"])}</h4><p>{e(g.get("summary", ""))}</p></a>' for g in guides) + "</div>"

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

    def pick(self, p, i, items, g, compact=False):
        tag = "최저가 도달" if p["low30"] else (f"{self.since(p)} ▼{p['dropRate']}%" if p["dropRate"] else ("로켓배송" if p["rocket"] else ""))
        why = self.why(p, i, items, g)
        best = i == 0 and not compact
        return (f'<div class="pick{" best" if best else ""}"><span class="no">{i + 1}위{" · 추천" if best else ""}</span>'
                f'<div class="prow"><a href="{self.u("/p/" + p["id"] + "/")}">{self.img(p, "pi")}</a><div>'
                f'<div class="tag">{e(tag)}</div><a class="n" href="{self.u("/p/" + p["id"] + "/")}">{e(p["name"])}</a>'
                f'<div class="pr">{won(p["price"])}원 {self.chip(p)}</div></div></div>'
                f'<div class="spec"><div>30일 최저<b>{won(p["min30"])}원</b></div><div>30일 평균<b>{won(p["avg30"])}원</b></div>'
                f'<div>가격 기록<b>{p["trackedDays"]}일</b></div></div>'
                + (f'<p class="why">{e(why)}</p>' if why else "")
                + self.coupang(p, "쿠팡에서 현재가 확인 ›", "btn" + (" red" if best else "")) + "</div>")

    def guide_pages(self):
        self.write("guide/index.html", self.layout("/guide/", "구매 가이드 - 싸유", "매일 기록한 쿠팡 가격으로 고른 가성비 구매 가이드.",
                                                   '<div class="phead wrap"><h1>📘 구매 가이드</h1><p>가격은 매일 자동으로 갱신돼요.</p></div>'
                                                   f'<div class="wrap">{self.guide_cards(self.guides)}</div>'))
        for g in self.guides:
            crit = "".join(f"<span>✅ {e(c)}</span>" for c in g.get("criteria", []))
            head = (f'<div class="ghero wrap"><div class="crumb"><a href="{self.u("/")}">홈</a> › <a href="{self.u("/guide/")}">구매 가이드</a></div>'
                    f'<div class="k">{"시즌 기획" if g.get("kind") == "season" else "구매 가이드"}</div><h1>{g.get("emoji", "")} {e(g["title"])}</h1>'
                    f'<p>{e(g.get("intro", ""))}</p><div class="u">가격 자동 갱신 · {self.updated}</div>'
                    + (f'<div class="crit">{crit}</div>' if crit else "") + "</div>")
            if g.get("sections"):
                body = head
                for s in g["sections"]:
                    items = s["products"]
                    inner = ('<div class="picks two">' + "".join(self.pick(p, i, items, g, True) for i, p in enumerate(items)) + "</div>"
                             if items else '<p class="empty">조건에 맞는 상품을 모으는 중이에요.</p>')
                    body += f'<section class="sec wrap"><div class="sh"><h2>{e(s["title"])}</h2></div>{inner}</section>'
            else:
                items = g["products"]
                body = head + ('<div class="wrap picks">' + "".join(self.pick(p, i, items, g) for i, p in enumerate(items)) + "</div>"
                               if items else '<p class="empty wrap">조건에 맞는 상품을 모으는 중이에요.</p>')
            body += ('<div class="wrap"><p class="mini">순위는 싸유가 매일 기록한 쿠팡 가격으로 정해요: 가격 판정(30일 범위에서 지금 가격의 위치)이 좋은 순, '
                     '같으면 싼 순. 상품 사양과 설치비 포함 여부는 쿠팡 상품 페이지에서 꼭 확인하세요.</p></div>')
            self.write(f"guide/{g['slug']}/index.html", self.layout(
                f"/guide/{g['slug']}/", f"{g['title']} - 싸유", g.get("intro") or g["title"], body,
                og_image=next((p["image"] for p in (g.get("products") or [x for s in g.get("sections", []) for x in s["products"]]) if p.get("image")), "")))

    def search_page(self):
        idx = [[p["id"], p["name"], p["price"], p["verdict"], p["image"], p["catName"], p["dropRate"]]
               for p in sorted(self.catalog.values(), key=lambda p: (not p["active"], value_key(p)))]
        (self.out / "search-index.json").write_text(json.dumps(idx, ensure_ascii=False, separators=(",", ":")), "utf-8")
        body = (f'<div class="phead wrap"><h1>🔍 가격 검색</h1><p>싸유가 가격을 기록 중인 {won(len(idx))}개 상품에서 찾아요.</p>'
                f'<form class="sbox" action="{self.u("/search/")}" method="get"><input name="q" id="q" placeholder="상품명 (예: 에어프라이어)" aria-label="상품 검색"><button>가격 확인</button></form></div>'
                f'<section class="sec wrap"><div id="results"></div></section>'
                f'<script>window.SSAU_BASE={json.dumps(self.base)};</script><script src="{self.u("/assets/search.js")}"></script>')
        self.write("search/index.html", self.layout("/search/", "가격 검색 - 싸유", "쿠팡 상품 가격 기록 검색", body, noindex=True), sitemap=False)

    def about_page(self):
        body = f"""<div class="phead wrap"><h1>운영 원칙</h1></div><div class="wrap prose">
<h3>싸유는 무엇인가요?</h3><p>쿠팡 상품 가격을 매일 기록해서, 지금 가격이 싼 편인지 알려주는 사이트예요. 상품 판매는 하지 않아요.</p>
<h3>가격 판정 방법</h3><ul>
<li><b>🟢 지금 사도 좋아요</b>: 최근 30일 가격 범위(최저~최고)에서 하위 20% 안쪽</li>
<li><b>🟡 평균 수준</b>: 그 사이</li><li><b>🔴 조금 기다려보세요</b>: 상위 30% 안쪽</li>
<li>기록이 7일 미만이면 판정하지 않아요. 같은 날 여러 번 확인하면 마지막 가격을 기록해요.</li></ul>
<h3>표시 가격</h3><p>싸유의 가격은 쿠팡 파트너스 API가 알려주는 가격을 하루 2번 기록한 값이에요. 와우회원 할인·쿠폰·카드 할인은 빠져 있을 수 있어서
쿠팡 화면의 가격과 다를 수 있어요. 가격 판정은 같은 기준으로 기록한 가격끼리 비교하기 때문에 오르내림 판단에는 영향이 없어요.</p>
<h3>할인 표시</h3><p>‘어제보다 ▼%’와 ‘30일 최고가 대비 ▼%’는 싸유가 기록한 쿠팡 판매가끼리 비교한 값이에요. 정가 대비 할인율이 아니에요.
정가 대비 할인율은 쿠팡이 정보를 줄 때만 따로 표시해요.</p>
<h3>수수료 안내</h3><p>{e(self.s['name'])}는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.
링크를 통해 구매해도 구매자가 내는 금액은 같아요. 순위와 판정은 수수료와 관계없이 가격 기록으로만 정해요.</p>
<h3>주의</h3><p>가격·재고·배송비·쿠폰은 수시로 바뀌어요. 최종 가격과 상품 정보는 쿠팡에서 확인하세요.</p></div>"""
        self.write("about/index.html", self.layout("/about/", "운영 원칙 - 싸유", "싸유의 가격 기록·판정 방법과 쿠팡 파트너스 수수료 안내.", body))

    def extras(self):
        self.write("404.html", self.layout("/404", "페이지를 찾을 수 없어요 - 싸유", "",
                                           f'<div class="phead wrap"><h1>페이지를 찾을 수 없어요</h1><p>목록에서 빠진 상품일 수 있어요. '
                                           f'<a href="{self.u("/search/")}">가격 검색</a>에서 찾아보세요.</p></div>', noindex=True), sitemap=False)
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
    st.guide_pages(); st.search_page(); st.about_page(); st.extras()
    print(f"완료: {len(st.pages)}개 페이지 (상품 {len(catalog)}개) → {out}")
