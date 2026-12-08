import time, unittest
from ssau.coupang_api import sign
from ssau.build import normalize, build_dataset

class T(unittest.TestCase):
    def test_sign_format(self):
        h = sign("GET", "/v2/x", "a=1", "secret", "access", time.gmtime(0))
        self.assertTrue(h.startswith("CEA algorithm=HmacSHA256, access-key=access, signed-date=700101T000000Z, signature="))
        self.assertEqual(len(h.rsplit("=", 1)[1]), 64)

    def test_normalize_discount(self):
        p = normalize({"productId": 1, "productName": "A", "productPrice": 7000, "originalPrice": 10000,
                       "productUrl": "https://link.coupang.com/a/x", "isRocket": True}, 1)
        self.assertEqual((p["discountRate"], p["originalPrice"], p["rocket"]), (30, 10000, True))
        self.assertIsNone(normalize({"productName": "no url", "productPrice": 1}, 1))

    def test_top_sellers_interleave(self):
        mk = lambda i, c: normalize({"productId": i, "productName": i, "productPrice": 1, "productUrl": "https://link.coupang.com/" + i}, 1, c)
        cats = [{"id": "a", "name": "a", "products": [mk("a1", "a"), mk("a2", "a")]},
                {"id": "b", "name": "b", "products": [mk("b1", "b")]}]
        deals = [dict(mk("d1", "g"), discountRate=10), dict(mk("d2", "g"), discountRate=50)]
        d = build_dataset({"site": {}}, deals, cats)
        self.assertEqual([p["id"] for p in d["topSellers"]], ["a1", "b1", "a2"])
        self.assertEqual([p["id"] for p in d["topDeals"]], ["d2", "d1"])

if __name__ == "__main__":
    unittest.main()
