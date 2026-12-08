"""쿠팡 파트너스 API 응답에 어떤 필드가 오는지 확인하는 진단 도구.

  python -m ssau.probe

각 상품 조회 API를 한 번씩 호출해서, 응답 필드 이름과 상품 1개 예시를 출력한다. (키 값은 출력하지 않음)
"""
from __future__ import annotations

import json

from .coupang_api import CoupangPartners, CoupangError

CALLS = [
    ("골드박스", "GET", "/products/goldbox", {}),
    ("카테고리 베스트(가전디지털)", "GET", "/products/bestcategories/1016", {"limit": 3}),
    ("검색(에어프라이어)", "GET", "/products/search", {"keyword": "에어프라이어", "limit": 3}),
    ("쿠팡 PL", "GET", "/products/coupangPL", {"limit": 3}),
]


def short(v):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) < 120 else s[:117] + "…"


def items_of(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("productData", "data", "products"):
            if isinstance(data.get(k), list):
                return data[k]
    return []


def main():
    api = CoupangPartners(sub_id="probe")
    for title, method, path, params in CALLS:
        print(f"\n===== {title}  {method} {path} {params}")
        try:
            data = api._request(method, path, params)
        except CoupangError as e:
            print("  실패:", e)
            continue
        if isinstance(data, dict):
            print("  응답 최상위 필드:", sorted(data.keys()))
        items = items_of(data)
        keys = sorted({k for it in items for k in it})
        print(f"  상품 {len(items)}개, 상품 필드: {keys}")
        if items:
            for k, v in items[0].items():
                print(f"    {k}: {short(v)}")


if __name__ == "__main__":
    main()
