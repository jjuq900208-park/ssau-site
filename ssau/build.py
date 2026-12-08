"""싸유 사이트 빌더.

  python -m ssau.build                    # 쿠팡 파트너스 API로 상품 수집 → 가격 기록 → dist/ 에 사이트 생성
  python -m ssau.build --from-html URL    # API 대신 기존 ssau.store 페이지에서 상품을 가져와 생성 (미리보기용)
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import history

ROOT = Path(__file__).resolve().parent.parent
STALE_DAYS = 3  # 이 기간 동안 목록에 안 나온 상품은 가이드·목록에서 뺀다 (상품 페이지는 유지)


# ---------- 정규화 ----------
def _int(v):
    try:
        return int(float(str(v).replace(",", "")))
    except (TypeError, ValueError):
        return 0


def normalize(raw: dict, rank: int, cat_name: str = "", cat_id: str = "") -> dict | None:
    """API 응답 상품 1개를 사이트용 형식으로 바꾼다. 필수값이 없으면 None."""
    url = raw.get("productUrl") or raw.get("url")
    name = (raw.get("productName") or raw.get("name") or "").strip()
    price = _int(raw.get("productPrice") or raw.get("price"))
    if not url or not name or price <= 0:
        return None
    original = _int(raw.get("originalPrice") or raw.get("basePrice") or raw.get("productOriginalPrice"))
    rate = _int(raw.get("discountRate") or raw.get("productDiscountRate"))
    if not rate and original > price:
        rate = round((original - price) * 100 / original)
    return {
        "id": str(raw.get("productId") or raw.get("id") or url),
        "name": name,
        "price": price,
        "originalPrice": original if original > price else 0,
        "discountRate": rate if 0 < rate < 100 else 0,
        "image": raw.get("productImage") or raw.get("image") or "",
        "url": url,
        "rocket": bool(raw.get("isRocket") or raw.get("rocket")),
        "freeShipping": bool(raw.get("isFreeShipping") or raw.get("freeShipping")),
        "rank": _int(raw.get("rank")) or rank,
        "catName": cat_name or raw.get("categoryName") or "",
        "catId": cat_id,
    }


def dedupe(items):
    seen, out = set(), []
    for p in items:
        if p and p["id"] not in seen:
            seen.add(p["id"])
            out.append(p)
    return out


def in_window(when, day: str) -> bool:
    """when: [["11-01", "02-28"], ...] (월-일). 연말을 넘어가는 기간도 된다. 비어 있으면 항상."""
    if not when:
        return True
    md = day[5:10]
    for a, b in when:
        if (a <= md <= b) if a <= b else (md >= a or md <= b):
            return True
    return False


def next_open(when, day: str) -> str:
    """다음에 열리는 날 (예: '5월 15일')."""
    md = day[5:10]
    starts = sorted(a for a, _ in when or [])
    nxt = next((a for a in starts if a > md), starts[0] if starts else "")
    return f"{int(nxt[:2])}월 {int(nxt[3:])}일" if nxt else ""


def guide_keywords(guides: dict, day: str | None = None) -> list[str]:
    """검색할 키워드. 시즌 기획은 기간 안일 때만 (검색 호출 수를 아끼기 위해)."""
    kws = []
    for g in guides.get("guides", []):
        if day and not in_window(g.get("when"), day):
            continue
        for s in [g] + g.get("sections", []):
            if s.get("search"):
                kws.append(s["search"])
    return kws


# ---------- 수집: API ----------
def collect_api(cfg: dict, guides: dict, cache_path: Path, day: str | None = None):
    """골드박스·카테고리 베스트·검색 결과를 모은다. 검색은 호출 제한이 있어 결과를 저장해 두고 오래된 것부터 갱신한다."""
    from .coupang_api import CoupangPartners, CoupangError

    api = CoupangPartners(sub_id=cfg.get("subId"))
    limit = cfg.get("perCategory", 20)
    max_calls = cfg.get("maxSearchCalls", 10)
    deals, cats, errors = [], [], []
    cache = json.loads(cache_path.read_text("utf-8")) if cache_path.exists() else {}

    if cfg.get("goldbox", True):
        try:
            deals = dedupe(normalize(r, i + 1, "골드박스") for i, r in enumerate(api.goldbox()))
            print(f"  골드박스 {len(deals)}개")
        except CoupangError as e:
            errors.append(str(e))

    # 검색어: 20시간 넘게 지난 것만, 오래된 순으로 최대 maxSearchCalls 개 새로 부른다
    keywords = list(dict.fromkeys([s["search"] for c in cfg["categories"] for s in c["sources"] if "search" in s]
                                  + guide_keywords(guides, day)))
    now = datetime.now(timezone.utc)
    stale = [k for k in keywords if k not in cache
             or now - datetime.fromisoformat(cache[k]["at"]) > timedelta(hours=20)]
    stale.sort(key=lambda k: cache.get(k, {}).get("at", ""))
    for kw in stale[:max_calls]:
        try:
            rows = api.search(kw, 10)
            cache[kw] = {"at": now.isoformat(timespec="seconds"),
                         "rows": [p for p in (normalize(r, i + 1) for i, r in enumerate(rows)) if p]}
            print(f"  검색 '{kw}': {len(cache[kw]['rows'])}개")
        except CoupangError as e:
            errors.append(f"[검색 {kw}] {e}")
    if len(stale) > max_calls:
        print(f"  검색어 {len(stale) - max_calls}개는 다음 실행 때 갱신 (저장된 결과 사용)")
    # 안 쓰는 검색어는 60일 뒤 정리. 가격 기록·화면에는 48시간 안에 받은 결과만 쓴다 (묵은 가격을 오늘 가격으로 기록하지 않도록).
    cache = {k: v for k, v in cache.items()
             if k in keywords or now - datetime.fromisoformat(v["at"]) < timedelta(days=60)}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), "utf-8")
    cache = {k: v for k, v in cache.items() if now - datetime.fromisoformat(v["at"]) < timedelta(hours=48)}

    for c in cfg["categories"]:
        products = []
        for src in c["sources"]:
            if "best" in src:
                try:
                    rows = api.best_category(src["best"], limit)
                except CoupangError as e:
                    errors.append(f"[{c['name']}] {e}")
                    continue
                products += [normalize(r, i + 1) for i, r in enumerate(rows)]
            else:
                products += [dict(p) for p in cache.get(src["search"], {}).get("rows", [])]
        products = sorted(dedupe(products), key=lambda p: p["rank"])[:limit]
        for i, p in enumerate(products):
            p.update(rank=i + 1, catName=c["name"], catId=c["id"])
        cats.append({"id": c["id"], "name": c["name"], "group": c.get("group", ""), "products": products})
        print(f"  {c['name']}: {len(products)}개")

    search_rows = {k: [dict(p) for p in v.get("rows", [])] for k, v in cache.items()}
    for e in errors:
        print("  ! " + e, file=sys.stderr)
    if not deals and not any(c["products"] for c in cats):
        raise SystemExit("상품을 하나도 가져오지 못했습니다. API 키와 승인 상태를 확인하세요.")
    return deals, cats, search_rows


# ---------- 수집: 기존 사이트 HTML (미리보기용) ----------
def collect_html(src: str, cfg: dict):
    if re.match(r"https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0 ssau-builder"})
        text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    else:
        text = Path(src).read_text("utf-8", "ignore")
    ids = {c["name"]: c["id"] for c in cfg["categories"]}
    groups = {c["id"]: c.get("group", "") for c in cfg["categories"]}
    deals, cats = [], []
    for sec in re.findall(r'<section id="ssau-group-\d+".*?</section>', text, re.S):
        title = htmllib.unescape(re.search(r"<h2>(.*?)</h2>", sec, re.S).group(1)).strip()
        name = title.split(" · ")[-1].strip()
        cid = ids.get(name, "")
        rows = []
        for art in re.findall(r'<article class="ss-card">.*?</article>', sec, re.S):
            def g(p):
                m = re.search(p, art, re.S)
                return m and htmllib.unescape(m.group(1)).strip()
            url = g(r'href="([^"]+)"') or ""
            m = re.search(r"itemId=(\d+)", url)
            rows.append({"productId": m.group(1) if m else None, "productUrl": url,
                         "productImage": g(r'<img[^>]*src="([^"]+)"'),
                         "productName": g(r'class="ss-name"[^>]*>(.*?)</a>'),
                         "productPrice": g(r'class="ss-price">([\d,]+)')})
        if "특가" in title:
            deals = dedupe(normalize(r, i + 1, "골드박스") for i, r in enumerate(rows))
        elif cid:
            products = dedupe(normalize(r, i + 1, name, cid) for i, r in enumerate(rows))
            cats.append({"id": cid, "name": name, "group": groups.get(cid, ""), "products": products})
    print(f"  기존 페이지에서 특가 {len(deals)}개, 카테고리 {len(cats)}개 가져옴")
    return deals, cats, {}


# ---------- 조합 ----------
def all_products(deals, cats, search_rows=None):
    for c in cats:          # 카테고리를 먼저 넣어야 카테고리 정보가 남는다
        yield from c["products"]
    yield from deals
    for rows in (search_rows or {}).values():
        yield from rows


def build_catalog(hist: dict, today_items: dict, day: str) -> dict:
    """가격 기록에 있는 모든 상품(최근 90일)을 상품 페이지용 정보로 만든다."""
    cat = {}
    stale_cut = (date.fromisoformat(day) - timedelta(days=STALE_DAYS)).isoformat()
    for pid, h in hist.items():
        m, rows = h.get("m", {}), h["p"]
        t = today_items.get(pid, {})
        price = t.get("price") or rows[-1][1]
        p = {"id": pid, "name": h["n"], "price": price,
             "image": m.get("i", ""), "url": m.get("u", ""),
             "catId": m.get("c", ""), "catName": m.get("cn", ""),
             "rocket": m.get("r", False), "freeShipping": m.get("f", False),
             "discountRate": t.get("discountRate", 0), "originalPrice": t.get("originalPrice", 0),
             "lastSeen": rows[-1][0], "active": rows[-1][0] >= stale_cut, "rows": rows}
        p.update(history.stats(rows, day, price))
        cat[pid] = p
    return cat


VERDICT_ORDER = {"good": 0, "avg": 1, "flat": 2, "new": 2, "wait": 3}


def value_key(p):
    """가격 판정이 좋은 순 → 30일 범위에서 낮은 위치 순 → 싼 순."""
    pos = p["position"] if p.get("position") is not None else 0.5
    return (VERDICT_ORDER[p["verdict"]], pos, p["price"])


def pick_guides(guides: dict, catalog: dict, search_rows: dict, day: str | None = None) -> list:
    """가이드마다 조건에 맞는 상품을 고른다."""
    def candidates(spec):
        ids = [p["id"] for p in search_rows.get(spec.get("search") or "", [])]
        inc = [w.lower() for w in spec.get("include", [])]
        if inc:  # 검색 결과 + 이미 추적 중인 상품 중 이름이 맞는 것
            ids += [pid for pid, p in catalog.items() if any(w in p["name"].lower() for w in inc)]
        out = []
        for pid in dict.fromkeys(ids):
            p = catalog.get(pid)
            if not p or not p["active"]:
                continue
            name = p["name"].lower()
            if inc and not any(w in name for w in inc):
                continue
            if not all(w.lower() in name for w in spec.get("includeAll", [])):
                continue
            if any(w.lower() in name for w in spec.get("exclude", [])):
                continue
            if spec.get("minPrice") and p["price"] < spec["minPrice"]:
                continue
            if spec.get("maxPrice") and p["price"] > spec["maxPrice"]:
                continue
            out.append(p)
        return out

    def sort(lst, how):
        if how == "price":
            return sorted(lst, key=lambda p: p["price"])
        if how == "rank":
            return lst
        return sorted(lst, key=value_key)

    out = []
    for g in guides.get("guides", []):
        g = dict(g)
        g["active"] = in_window(g.get("when"), day) if day else True
        g["reopen"] = "" if g["active"] else next_open(g.get("when"), day)
        how = g.get("sort", "value")
        if g.get("sections"):
            secs = []
            for s in g["sections"]:
                spec = {"exclude": g.get("exclude", []), "minPrice": g.get("minPrice"), "maxPrice": g.get("maxPrice"), **s}
                secs.append(dict(s, products=sort(candidates(spec), how)[: g.get("picks", 4)]))
            g["sections"] = secs
            g["count"] = sum(len(s["products"]) for s in secs)
        else:
            g["products"] = sort(candidates(g), how)[: g.get("picks", 5)]
            g["count"] = len(g["products"])
        out.append(g)
    return out


def main():
    ap = argparse.ArgumentParser(description="싸유 사이트 빌드")
    ap.add_argument("--config", default=str(ROOT / "config.json"))
    ap.add_argument("--guides", default=str(ROOT / "guides.json"))
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--data", default=str(ROOT / "data"), help="가격 기록·검색 결과를 저장하는 폴더")
    ap.add_argument("--from-html", metavar="URL_OR_FILE", help="API 대신 기존 ssau.store 페이지에서 상품 가져오기 (미리보기)")
    ap.add_argument("--no-save", action="store_true", help="가격 기록을 저장하지 않음 (미리보기)")
    ap.add_argument("--base", default=None, help="사이트 경로 접두사 (예: /ssau-site). 기본은 config의 site.base")
    a = ap.parse_args()

    cfg = json.loads(Path(a.config).read_text("utf-8"))
    guides = json.loads(Path(a.guides).read_text("utf-8"))
    data = Path(a.data)
    day = history.today_kst()

    print("상품 수집 중…")
    if a.from_html:
        deals, cats, search_rows = collect_html(a.from_html, cfg)
    else:
        deals, cats, search_rows = collect_api(cfg, guides, data / "search-cache.json", day)

    hist_path = data / "price-history.json"
    hist = history.load(hist_path)
    n = history.record(hist, all_products(deals, cats, search_rows), day)
    if not a.no_save:
        history.save(hist_path, hist)
    print(f"  가격 기록: 오늘({day}) {n}개, 전체 {len(hist)}개 상품 추적 중")

    today_items = {}
    for p in all_products(deals, cats, search_rows):
        today_items.setdefault(p["id"], p)
    catalog = build_catalog(hist, today_items, day)
    for c in cats:
        c["products"] = [catalog[p["id"]] | {"rank": p["rank"]} for p in c["products"] if p["id"] in catalog]
    deals = [catalog[p["id"]] | {"rank": p["rank"]} for p in deals if p["id"] in catalog]

    from .site import render_site
    render_site(Path(a.out), cfg, guides, catalog, deals, [c for c in cats if c["products"]],
                pick_guides(guides, catalog, search_rows, day), day,
                base=cfg["site"].get("base", "") if a.base is None else a.base)


if __name__ == "__main__":
    main()
