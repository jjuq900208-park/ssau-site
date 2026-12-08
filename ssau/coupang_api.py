"""쿠팡 파트너스 Open API 클라이언트 (HMAC 서명).

필요한 환경변수: COUPANG_ACCESS_KEY, COUPANG_SECRET_KEY
키는 쿠팡 파트너스 > 추가기능 > 파트너스 API 에서 발급받습니다.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

DOMAIN = "https://api-gateway.coupang.com"
BASE = "/v2/providers/affiliate_open_api/apis/openapi/v1"


class CoupangError(RuntimeError):
    pass


def sign(method: str, path: str, query: str, secret_key: str, access_key: str,
         now: time.struct_time | None = None) -> str:
    """쿠팡 CEA HmacSHA256 Authorization 헤더 값을 만든다."""
    signed_date = time.strftime("%y%m%dT%H%M%SZ", now or time.gmtime())
    message = signed_date + method + path + query
    signature = hmac.new(secret_key.encode(), message.encode(), hashlib.sha256).hexdigest()
    return (f"CEA algorithm=HmacSHA256, access-key={access_key}, "
            f"signed-date={signed_date}, signature={signature}")


class CoupangPartners:
    def __init__(self, access_key: str | None = None, secret_key: str | None = None,
                 sub_id: str | None = None, min_interval: float = 1.2):
        self.access_key = access_key or os.environ.get("COUPANG_ACCESS_KEY", "")
        self.secret_key = secret_key or os.environ.get("COUPANG_SECRET_KEY", "")
        if not self.access_key or not self.secret_key:
            raise CoupangError("COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 환경변수가 필요합니다.")
        self.sub_id = sub_id
        self.min_interval = min_interval  # 호출 제한을 피하기 위한 최소 간격(초)
        self._last = 0.0

    def _request(self, method: str, endpoint: str, params: dict | None = None,
                 body: dict | None = None):
        params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        path = BASE + endpoint
        query = urllib.parse.urlencode(params)
        wait = self.min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        url = DOMAIN + path + ("?" + query if query else "")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": sign(method, path, query, self.secret_key, self.access_key),
            "Content-Type": "application/json;charset=UTF-8",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                payload = json.loads(res.read().decode())
        except urllib.error.HTTPError as e:
            raise CoupangError(f"{method} {endpoint} -> HTTP {e.code}: {e.read().decode(errors='ignore')[:300]}")
        except (urllib.error.URLError, TimeoutError) as e:
            raise CoupangError(f"{method} {endpoint} -> 연결 실패: {e}")
        finally:
            self._last = time.time()
        if str(payload.get("rCode")) != "0":
            raise CoupangError(f"{endpoint}: {payload.get('rCode')} {payload.get('rMessage')}")
        return payload.get("data")

    # 골드박스: 매일 오전 7:30 갱신되는 한정 특가
    def goldbox(self, image_size: str = "512x512"):
        return self._request("GET", "/products/goldbox",
                             {"subId": self.sub_id, "imageSize": image_size}) or []

    # 카테고리 베스트: 쿠팡 판매 순위
    def best_category(self, category_id: int, limit: int = 20, image_size: str = "512x512"):
        return self._request("GET", f"/products/bestcategories/{category_id}",
                             {"limit": min(limit, 100), "subId": self.sub_id,
                              "imageSize": image_size}) or []

    # 키워드 검색 (호출 제한이 가장 엄격함: 시간당 횟수 제한)
    def search(self, keyword: str, limit: int = 10, image_size: str = "512x512"):
        data = self._request("GET", "/products/search",
                             {"keyword": keyword, "limit": min(limit, 10),
                              "subId": self.sub_id, "imageSize": image_size}) or {}
        return data.get("productData", []) if isinstance(data, dict) else data

    # 쿠팡 URL -> 파트너스 단축 링크
    def deeplink(self, urls: list[str]):
        return self._request("POST", "/deeplink", body={"coupangUrls": urls, "subId": self.sub_id}) or []
