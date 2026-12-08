"""싸유 사이트 빌더.

  python -m ssau.build                    # 쿠팡 파트너스 API로 상품 수집 후 dist/ 생성
  python -m ssau.build --from-html URL    # 기존 ssau.store 페이지에서 상품을 가져와 생성 (API 키 없이 미리보기용)

생성물
  dist/index.html          단독 사이트 (상품 데이터 내장)
  dist/products.json       상품 데이터
  dist/cafe24-snippet.html 카페24 메인에 한 번만 붙여넣는 코드 (products.json을 불러와 표시)
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


# ---------- 정규화 ----------
def _int(v):
    try:
        return int(float(str(v).replace(",", "")))
    except (TypeError, ValueError):
        return 0


def normalize(raw: dict, rank: int, cat_name: str = "") -> dict | None:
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
    }


def dedupe(items):
    seen, out = set(), []
    for p in items:
        if p and p["id"] not in seen:
            seen.add(p["id"])
            out.append(p)
    return out


# ---------- 수집: API ----------
def collect_api(cfg: dict) -> tuple[list, list]:
    from .coupang_api import CoupangPartners, CoupangError

    api = CoupangPartners(sub_id=cfg.get("subId"))
    limit = cfg.get("perCategory", 20)
    deals, cats, errors = [], [], []

    if cfg.get("goldbox", True):
        try:
            deals = dedupe(normalize(r, i + 1, "골드박스") for i, r in enumerate(api.goldbox()))
            print(f"  골드박스 {len(deals)}개")
        except CoupangError as e:
            errors.append(str(e))

    for c in cfg["categories"]:
        products = []
        for src in c["sources"]:
            try:
                if "best" in src:
                    rows = api.best_category(src["best"], limit)
                else:
                    rows = api.search(src["search"], limit)
            except CoupangError as e:
                errors.append(f"[{c['name']}] {e}")
                continue
            products += [normalize(r, i + 1, c["name"]) for i, r in enumerate(rows)]
        # 소스가 여러 개면 순위를 번갈아 섞는다 (여성 1위, 남성 1위, 여성 2위 ...)
        products = sorted(dedupe(products), key=lambda p: p["rank"])
        for i, p in enumerate(products):
            p["rank"] = i + 1
        cats.append({**{k: c[k] for k in ("id", "name") }, "group": c.get("group", ""), "products": products[:limit]})
        print(f"  {c['name']}: {len(products[:limit])}개")

    for e in errors:
        print("  ! " + e, file=sys.stderr)
    if not deals and not any(c["products"] for c in cats):
        raise SystemExit("상품을 하나도 가져오지 못했습니다. API 키와 승인 상태를 확인하세요.")
    return deals, cats


# ---------- 수집: 기존 사이트 HTML ----------
def collect_html(src: str, cfg: dict) -> tuple[list, list]:
    if re.match(r"https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0 ssau-builder"})
        text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    else:
        text = Path(src).read_text("utf-8", "ignore")
    ids = {c["name"]: c["id"] for c in cfg["categories"]}
    deals, cats = [], []
    for sec in re.findall(r'<section id="ssau-group-\d+".*?</section>', text, re.S):
        title = htmllib.unescape(re.search(r"<h2>(.*?)</h2>", sec, re.S).group(1)).strip()
        name = title.split(" · ")[-1].strip()
        rows = []
        for art in re.findall(r'<article class="ss-card">.*?</article>', sec, re.S):
            g = lambda p: (m := re.search(p, art, re.S)) and htmllib.unescape(m.group(1)).strip()
            rows.append({"productUrl": g(r'href="([^"]+)"'), "productImage": g(r'<img[^>]*src="([^"]+)"'),
                         "productName": g(r'class="ss-name"[^>]*>(.*?)</a>'),
                         "productPrice": g(r'class="ss-price">([\d,]+)')})
        products = dedupe(normalize(r, i + 1, name) for i, r in enumerate(rows))
        for i, p in enumerate(products):
            p["id"], p["rank"] = (re.search(r"itemId=(\d+)", p["url"]) or [None, p["id"]])[1], i + 1
        if "특가" in title:
            deals = products
        else:
            group = title.split(" · ")[0].strip() if " · " in title else ""
            cats.append({"id": ids.get(name, f"c{len(cats)}"), "name": name, "group": group, "products": products})
    print(f"  기존 페이지에서 특가 {len(deals)}개, 카테고리 {len(cats)}개 가져옴")
    return deals, cats


# ---------- 조합 ----------
def all_products(deals, cats):
    yield from deals
    for c in cats:
        yield from c["products"]


def apply_history(deals, cats, hist_path: Path | None, day: str | None = None):
    """가격을 기록하고 각 상품에 할인 배지 정보를 붙인다."""
    from . import history
    day = day or history.today_kst()
    hist = history.load(hist_path) if hist_path else {}
    n = history.record(hist, all_products(deals, cats), day)
    for p in all_products(deals, cats):
        history.annotate(p, hist, day)
    if hist_path:
        history.save(hist_path, hist)
        print(f"  가격 기록: 오늘({day}) {n}개 저장, 전체 {len(hist)}개 상품 추적 중")


def build_dataset(cfg, deals, cats) -> dict:
    from .history import effective_discount
    # 인기 TOP: 각 카테고리 판매 1위, 그다음 2위 ... 순으로 번갈아 뽑는다.
    top, depth = [], max((len(c["products"]) for c in cats), default=0)
    for r in range(depth):
        for c in cats:
            if r < len(c["products"]):
                top.append(c["products"][r])
    top = dedupe(top)[: cfg.get("topSellers", 12)]
    # 할인 TOP: 할인율(정가 대비, 없으면 30일 최고가 대비) 높은 순, 같으면 골드박스 노출 순
    top_deals = sorted(deals, key=lambda p: (-effective_discount(p), p["rank"]))[: cfg.get("topDeals", 12)]
    # 가격 내린 상품: 직전 기록보다 싸진 상품, 많이 내린 순
    drops = sorted((p for p in dedupe(all_products(deals, cats)) if p.get("dropRate")),
                   key=lambda p: -p["dropRate"])[: cfg.get("priceDrops", 24)]
    return {
        "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "site": cfg["site"],
        "topSellers": top,
        "topDeals": top_deals,
        "priceDrops": drops,
        "deals": deals,
        "categories": [c for c in cats if c["products"]],
    }


def write_outputs(data: dict, out: Path, data_url: str):
    out.mkdir(parents=True, exist_ok=True)
    app = (ROOT / "templates" / "app.html").read_text("utf-8")
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    (out / "products.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    s = data["site"]
    page = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{htmllib.escape(s['title'])}</title>
<meta name="description" content="{htmllib.escape(s['description'])}">
<meta property="og:title" content="{htmllib.escape(s['title'])}">
<meta property="og:description" content="{htmllib.escape(s['description'])}">
<meta property="og:url" content="{htmllib.escape(s.get('url', ''))}">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<style>html,body{{margin:0;background:#f6f7f9}}</style>
</head><body>
<script>window.SSAU_DATA={js};</script>
{app.replace("__DATA_SRC__", "products.json")}
</body></html>
"""
    (out / "index.html").write_text(page, "utf-8")
    (out / "cafe24-snippet.html").write_text(
        "<!-- 싸유 상품 영역: 카페24 메인(index.html)에 한 번만 붙여넣으세요. 상품은 아래 주소의 products.json에서 자동으로 불러옵니다. -->\n"
        + app.replace("__DATA_SRC__", htmllib.escape(data_url)), "utf-8")
    n = len({p["id"] for p in data["deals"]} | {p["id"] for c in data["categories"] for p in c["products"]})
    print(f"완료: 상품 {n}개 → {out}/index.html, products.json, cafe24-snippet.html")


def main():
    ap = argparse.ArgumentParser(description="싸유 사이트 빌드")
    ap.add_argument("--config", default=str(ROOT / "config.json"))
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--from-html", metavar="URL_OR_FILE", help="API 대신 기존 ssau.store 페이지에서 상품 가져오기")
    ap.add_argument("--data-url", default="products.json",
                    help="카페24 코드가 불러올 products.json 주소 (예: https://<아이디>.github.io/ssau-site/products.json)")
    ap.add_argument("--history", default=str(ROOT / "data" / "price-history.json"),
                    help="가격 기록 파일 (매 실행마다 오늘 가격을 추가)")
    ap.add_argument("--no-history", action="store_true", help="가격 기록을 읽거나 저장하지 않음")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text("utf-8"))
    print("상품 수집 중…")
    deals, cats = collect_html(a.from_html, cfg) if a.from_html else collect_api(cfg)
    apply_history(deals, cats, None if a.no_history else Path(a.history))
    write_outputs(build_dataset(cfg, deals, cats), Path(a.out), a.data_url)


if __name__ == "__main__":
    main()
