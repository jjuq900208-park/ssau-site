"""상품 가격 기록과 가격 판정.

기록 파일(data/price-history.json) 형식 (한 상품이 한 줄):
  "상품ID": {"n": 상품명, "p": [["2026-12-08", 15900], ...],
             "m": {"i": 이미지, "u": 파트너스 링크, "c": 카테고리ID, "cn": 카테고리명, "r": 로켓배송, "f": 무료배송}}
하루에 한 값만 남기고(같은 날 여러 번 실행하면 마지막 값), KEEP_DAYS 일이 지난 기록은 지운다.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
KEEP_DAYS = 90
WINDOW = 30
MIN_DAYS_FOR_LOW = 7      # '30일 최저가' 배지에 필요한 최소 기록일
MIN_DAYS_FOR_VERDICT = 7  # '지금 사도 좋아요' 같은 판정에 필요한 최소 기록일
MIN_RATE = 1              # 1% 미만 변동은 표시하지 않는다

VERDICTS = {
    "good": ("지금 사도 좋아요", "g"),
    "avg": ("평균 수준", "y"),
    "wait": ("조금 기다려보세요", "r"),
    "flat": ("가격 변동 없음", "n"),
    "new": ("기록 수집 중", "n"),
}


def today_kst() -> str:
    return datetime.now(KST).date().isoformat()


def load(path: Path) -> dict:
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def save(path: Path, hist: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(k, ensure_ascii=False) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
             for k, v in sorted(hist.items())]
    path.write_text("{\n" + ",\n".join(lines) + "\n}\n", "utf-8")


def record(hist: dict, products, day: str) -> int:
    """오늘 가격과 상품 정보를 기록하고 오래된 기록을 정리한다. 기록한 상품 수를 돌려준다."""
    seen = {}
    for p in products:
        prev = seen.get(p["id"])
        # 같은 상품이 특가와 카테고리에 모두 있으면 카테고리 정보가 있는 쪽을 쓴다
        if prev is None or (not prev.get("catId") and p.get("catId")):
            seen[p["id"]] = p
    for pid, p in seen.items():
        h = hist.setdefault(pid, {"n": p["name"], "p": []})
        h["n"] = p["name"]
        old = h.get("m", {})
        h["m"] = {"i": p.get("image", ""), "u": p.get("url", ""),
                  "c": p.get("catId") or old.get("c", ""), "cn": p.get("catName") or old.get("cn", ""),
                  "r": bool(p.get("rocket")), "f": bool(p.get("freeShipping"))}
        if h["p"] and h["p"][-1][0] == day:
            h["p"][-1][1] = p["price"]
        else:
            h["p"].append([day, p["price"]])
    cutoff = (date.fromisoformat(day) - timedelta(days=KEEP_DAYS)).isoformat()
    for pid in list(hist):
        hist[pid]["p"] = [x for x in hist[pid]["p"] if x[0] >= cutoff]
        if not hist[pid]["p"]:
            del hist[pid]
    return len(seen)


def _pct(old: int, new: int) -> int:
    if old <= 0 or new >= old:
        return 0
    r = round((old - new) * 100 / old)
    return r if r >= MIN_RATE else 0


def stats(rows: list, day: str, price: int | None = None) -> dict:
    """가격 기록으로 배지와 판정 값을 계산한다. price를 안 주면 마지막 기록 가격을 쓴다."""
    if price is None:
        price = rows[-1][1] if rows else 0
    since = (date.fromisoformat(day) - timedelta(days=WINDOW - 1)).isoformat()
    window = [pr for d, pr in rows if d >= since] or [price]
    prev = [(d, pr) for d, pr in rows if d < day]
    lo, hi = min(window), max(window)
    s = {
        "trackedDays": len(rows),
        "prevPrice": prev[-1][1] if prev else 0,
        "prevDate": prev[-1][0] if prev else "",
        "min30": lo, "max30": hi, "avg30": round(sum(window) / len(window)),
        "maxPrice30": hi if len(window) > 1 else 0,
    }
    s["dropRate"] = _pct(s["prevPrice"], price)
    s["offMax30"] = _pct(s["maxPrice30"], price)
    s["low30"] = len(window) >= MIN_DAYS_FOR_LOW and price <= lo and price < hi
    if len(window) < MIN_DAYS_FOR_VERDICT:
        s["verdict"], s["position"] = "new", None
    elif hi == lo:
        s["verdict"], s["position"] = "flat", None
    else:
        pos = (price - lo) / (hi - lo)
        s["position"] = round(min(max(pos, 0), 1), 3)
        s["verdict"] = "good" if pos <= 0.2 else "wait" if pos >= 0.7 else "avg"
    return s


def annotate(p: dict, hist: dict, day: str):
    """상품 dict에 가격 변동 정보를 붙인다."""
    p.update(stats(hist.get(p["id"], {}).get("p", []), day, p["price"]))


def effective_discount(p: dict) -> int:
    """정렬용 할인율: 쿠팡이 준 정가 할인율이 있으면 그것, 없으면 30일 최고가 대비."""
    return p.get("discountRate") or p.get("offMax30") or 0
