"""상품 가격 기록과 할인 배지 계산.

기록 파일(data/price-history.json) 형식:
  {"상품ID": {"n": "상품명", "p": [["2026-12-08", 15900], ...]}, ...}
하루에 한 값만 남기고(같은 날 여러 번 실행하면 마지막 값), KEEP_DAYS 일이 지난 기록은 지운다.

계산 값 (상품마다 붙는다)
  prevPrice / dropRate : 직전 기록일 가격과 비교해 내린 비율(%)
  maxPrice30 / offMax30: 최근 30일 최고가와 비교해 내린 비율(%)
  low30                : 최근 30일 중 최저가 (기록이 MIN_DAYS_FOR_LOW 일 이상일 때만)
  trackedDays          : 기록된 날짜 수
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
KEEP_DAYS = 90
WINDOW = 30
MIN_DAYS_FOR_LOW = 7   # 최저가 배지는 최소 7일치 기록이 있어야 붙인다
MIN_RATE = 1           # 1% 미만 변동은 표시하지 않는다


def today_kst() -> str:
    return datetime.now(KST).date().isoformat()


def load(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    return {}


def save(path: Path, hist: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    # 한 상품이 한 줄이 되도록 저장해 git 변경 내역을 보기 쉽게 한다
    lines = [json.dumps(k, ensure_ascii=False) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
             for k, v in sorted(hist.items())]
    path.write_text("{\n" + ",\n".join(lines) + "\n}\n", "utf-8")


def record(hist: dict, products, day: str) -> int:
    """오늘 가격을 기록하고 오래된 기록을 정리한다. 기록한 상품 수를 돌려준다."""
    seen = {}
    for p in products:
        seen[p["id"]] = p
    for pid, p in seen.items():
        h = hist.setdefault(pid, {"n": p["name"], "p": []})
        h["n"] = p["name"]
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


def annotate(p: dict, hist: dict, day: str):
    """상품 dict에 가격 변동 정보를 붙인다."""
    rows = hist.get(p["id"], {}).get("p", [])
    since = (date.fromisoformat(day) - timedelta(days=WINDOW - 1)).isoformat()
    window = [price for d, price in rows if d >= since]
    p["trackedDays"] = len(rows)
    prev = [(d, price) for d, price in rows if d < day]
    p["prevPrice"] = prev[-1][1] if prev else 0
    p["prevDate"] = prev[-1][0] if prev else ""
    p["dropRate"] = _pct(p["prevPrice"], p["price"])
    p["maxPrice30"] = max(window) if len(window) > 1 else 0
    p["offMax30"] = _pct(p["maxPrice30"], p["price"])
    p["low30"] = (len(window) >= MIN_DAYS_FOR_LOW and p["price"] <= min(window)
                  and p["price"] < max(window))


def effective_discount(p: dict) -> int:
    """정렬용 할인율: 쿠팡이 준 정가 할인율이 있으면 그것, 없으면 30일 최고가 대비."""
    return p.get("discountRate") or p.get("offMax30") or 0
