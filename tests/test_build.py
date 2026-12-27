import time, unittest
from ssau.coupang_api import sign
from ssau.build import normalize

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

    def test_guide_pick_filters(self):
        from ssau.build import pick_guides
        from ssau.history import stats
        def item(pid, name, price, days):
            rows = [[f"2026-12-{d:02d}", price + (d % 3) * 1000] for d in range(1, days)] + [["2026-12-09", price]]
            p = {"id": pid, "name": name, "price": price, "active": True, "rows": rows}
            p.update(stats(rows, "2026-12-09", price))
            return p
        cat = {p["id"]: p for p in [item("a", "6평 벽걸이 에어컨 A", 400000, 9), item("b", "6평 벽걸이 에어컨 B", 380000, 2),
                                     item("c", "2in1 멀티 6평 에어컨", 300000, 9), item("d", "에어컨 커버", 9000, 9)]}
        g = pick_guides({"guides": [{"slug": "x", "title": "t", "include": ["6평"], "exclude": ["멀티"], "picks": 5}]}, cat, {})[0]
        self.assertEqual([p["id"] for p in g["products"]], ["a", "b"])  # 판정 있는 a가 기록 부족한 b보다 먼저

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


class V(unittest.TestCase):
    def test_verdicts(self):
        from ssau.history import stats
        rows = [[f"2026-12-{d:02d}", 10000 + d * 100] for d in range(1, 9)]
        self.assertEqual(stats(rows, "2026-12-09", 10100)["verdict"], "good")
        self.assertEqual(stats(rows, "2026-12-09", 10800)["verdict"], "wait")
        self.assertEqual(stats(rows, "2026-12-09", 10450)["verdict"], "avg")
        self.assertEqual(stats(rows[:3], "2026-12-09", 10100)["verdict"], "new")
        flat = [[f"2026-12-{d:02d}", 5000] for d in range(1, 9)]
        self.assertEqual(stats(flat, "2026-12-09", 5000)["verdict"], "flat")


class S(unittest.TestCase):
    def test_analytics_only_with_id(self):
        import tempfile
        from pathlib import Path
        from ssau.site import render_site
        site = {"name": "싸유", "title": "t", "tagline": "t", "headline": "h", "description": "d", "url": "https://x.kr"}
        with tempfile.TemporaryDirectory() as d:
            for ga in ("", "G-TEST123"):
                out = Path(d) / "dist"
                render_site(out, {"site": site, "analytics": {"ga4": ga}}, {}, {}, [], [], [], "2026-12-27")
                for page in ("index.html", "about/index.html", "404.html"):
                    self.assertEqual(f"gtag('config','{ga}')" in (out / page).read_text("utf-8"), bool(ga), page)
                self.assertEqual("방문 통계" in (out / "about/index.html").read_text("utf-8"), bool(ga))

    def test_admin_page(self):
        import tempfile
        from pathlib import Path
        from ssau.site import render_site
        site = {"name": "싸유", "title": "t", "tagline": "t", "headline": "h", "description": "d", "url": "https://x.kr"}
        with tempfile.TemporaryDirectory() as d:
            for client in ("", "abc.apps.googleusercontent.com"):
                out = Path(d) / "dist"
                render_site(out, {"site": site, "analytics": {"ga4": "G-T", "property": "1", "adminClientId": client}},
                            {}, {}, [], [], [], "2026-12-27")
                self.assertEqual((out / "admin/index.html").exists(), bool(client))
                self.assertEqual(">관리자</a>" in (out / "index.html").read_text("utf-8"), bool(client))
            html = (out / "admin/index.html").read_text("utf-8")
            self.assertIn('content="noindex"', html)
            self.assertNotIn("gtag(", html)
            self.assertNotIn("/admin/", (out / "sitemap.xml").read_text("utf-8"))

    def test_season_window(self):
        from ssau.build import in_window, next_open, guide_keywords
        winter = [["11-01", "02-28"]]
        self.assertTrue(in_window(winter, "2026-12-09"))
        self.assertTrue(in_window(winter, "2027-01-15"))
        self.assertFalse(in_window(winter, "2027-07-01"))
        self.assertTrue(in_window(None, "2027-07-01"))
        camp = [["04-01", "06-15"], ["09-01", "10-31"]]
        self.assertTrue(in_window(camp, "2027-09-10"))
        self.assertFalse(in_window(camp, "2027-07-10"))
        self.assertEqual(next_open(camp, "2027-07-10"), "9월 1일")
        self.assertEqual(next_open(camp, "2027-12-01"), "4월 1일")
        g = {"guides": [{"search": "a"}, {"search": "b", "when": winter}]}
        self.assertEqual(guide_keywords(g, "2027-07-01"), ["a"])
        self.assertEqual(guide_keywords(g, "2026-12-09"), ["a", "b"])
