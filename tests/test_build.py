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


class H(unittest.TestCase):
    def test_history_badges(self):
        from ssau import history
        hist = {}
        mk = lambda price: [{"id": "1", "name": "A", "price": price}]
        for d, price in [("2026-12-01", 10000), ("2026-12-03", 12000), ("2026-12-05", 11000),
                         ("2026-12-06", 11500), ("2026-12-07", 10800), ("2026-12-08", 10500)]:
            history.record(hist, mk(price), d)
        history.record(hist, mk(9000), "2026-12-09")
        history.record(hist, mk(8400), "2026-12-09")  # 같은 날 재실행은 덮어쓴다
        p = {"id": "1", "price": 8400}
        history.annotate(p, hist, "2026-12-09")
        self.assertEqual(len(hist["1"]["p"]), 7)
        self.assertEqual((p["prevPrice"], p["prevDate"], p["dropRate"]), (10500, "2026-12-08", 20))
        self.assertEqual((p["maxPrice30"], p["offMax30"], p["low30"]), (12000, 30, True))

    def test_first_day_no_badges(self):
        from ssau import history
        hist = {}
        history.record(hist, [{"id": "1", "name": "A", "price": 5000}], "2026-12-09")
        p = {"id": "1", "price": 5000}
        history.annotate(p, hist, "2026-12-09")
        self.assertEqual((p["dropRate"], p["offMax30"], p["low30"]), (0, 0, False))

    def test_prune_old(self):
        from ssau import history
        hist = {"old": {"n": "x", "p": [["2026-01-01", 1]]}}
        history.record(hist, [], "2026-12-09")
        self.assertNotIn("old", hist)
