import csv
import json
import tempfile
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from unittest import mock

import live_book
import live_data
import live_deploy as deploy

CARD = dict(ytd=-1.2, year="2026", signal="Long ETH/BTC 1×", as_of="2026-12-28T08:00:00+00:00", marked="2026-12-27", note="In BTC · ",
            per_year=8.4, calmar=0.5, max_dd=-16.7, early=-5.0)


def home(cards=(deploy.AFTER, "defensivebook")):
    q = '\\"'
    word = deploy.WORDS[len(cards)]
    inner = [deploy.tree(CARD) for _ in cards]
    html = "".join(deploy.to_html(x).replace(deploy.ID, i) for x, i in zip(inner, cards))
    grid = ",".join(deploy.payload(x, q).replace(deploy.ID, i) for x, i in zip(inner, cards))
    return (f'<p>{word} systematic strategies, each</p><div class="{deploy.GRID}">{html}</div><script>push("[{q}$L1{q},{q}{word} systematic strategies{q},'
            f'[{q}${q},{q}div{q},null,{{{q}className{q}:{q}{deploy.GRID}{q},{q}children{q}:[{grid}]}}]]")</script>')


class Data(unittest.TestCase):
    def test_small_premium_pays_only_the_premium_beyond_the_clamp(self):
        self.assertAlmostEqual(live_data.estimate_rate([0.0001] * 480), 0)
        self.assertAlmostEqual(live_data.estimate_rate([0.002] * 480), 0.0015)
        self.assertAlmostEqual(live_data.estimate_rate([-0.002] * 480), -0.0015)

    def test_later_minutes_weigh_more(self):
        self.assertGreater(live_data.estimate_rate([0] * 240 + [0.004] * 240), live_data.estimate_rate([0.004] * 240 + [0] * 240))

    def test_incomplete_window_is_refused(self):
        with self.assertRaises(ValueError):
            live_data.estimate_rate([0] * 300)


class Book(unittest.TestCase):
    def test_flip_level_puts_the_signal_at_zero(self):
        state = (0.032, 0.031, 0.0008)
        level = live_book.flip_level(state, 42)
        self.assertAlmostEqual(live_book.held(state, level, 42), 0, places=12)
        self.assertLess(live_book.held(state, level * 0.99, 42), 0)

    def test_journal_only_grows(self):
        day = date(2026, 12, 18)
        rows = [dict(time=f"{d}T20:00:00+00:00", funding_src="est") for d in ("2026-12-18", "2026-12-19")]
        trade = dict(entry_day=datetime(2026, 12, 7, 12, tzinfo=UTC), exit_day=datetime(2026, 12, 20, tzinfo=UTC), exit_reason="cutoff",
                     entry_reason="signal", direction=1, multiplier=2, notional=.5, qty=16., price=.031, exit_price=.032, gross=0., carry=0., fees=0., pnl=0.)
        prices = {day: ".0331", date(2026, 12, 19): ".0332"}

        def book(bar):
            return dict(generated_at=bar, through="2026-12-19", action="Hold", position=dict(direction=1, size_x=2, entry=.031, target=None),
                        signal=dict(name="LONG", value=1e-4, bar_close=bar, eth_btc=.0319, level_7d=.0287))
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(live_book, "LIVE", Path(folder)):
            eq = {live_book.FROZEN: 1.3, day: 1.31, date(2026, 12, 19): 1.32}
            live_book.journal(book("a"), [trade], eq, rows, prices)
            first = (Path(folder) / "nav.csv").read_text()
            live_book.journal(book("a"), [trade], eq, rows, prices)
            self.assertEqual((Path(folder) / "nav.csv").read_text(), first)
            self.assertEqual(len(live_book.read("signals.csv")), 1)
            for _ in range(2):  # official funding changes a recorded day: noted once, line kept
                live_book.journal(book("b"), [trade], eq | {day: 1.311}, rows, prices)
            self.assertEqual((Path(folder) / "nav.csv").read_text(), first)
            self.assertEqual([(r["date"], r["recorded_btc"], r["recomputed_btc"]) for r in live_book.read("revisions.csv")],
                             [("2026-12-18", "1.31000000", "1.31100000")])

    def test_trades_through_the_study_match_the_study(self):
        with open("results/high_trades.csv") as f:
            study = [r for r in csv.DictReader(f) if r["exit_reason"] != "cutoff" and r["start"][:10] == "2023-06-01"
                     and r["model"] == "double2" and r["exit_rule"] == "high" and float(r["cost_bp"]) == 3]
        with open("live/trades.csv") as f:
            live = list(csv.DictReader(f))
        self.assertGreater(len(study), 30)
        for a, b in zip(study, live):
            self.assertEqual(datetime.fromisoformat(a["entry_day"]).date(), datetime.fromisoformat(b["opened"]).date())
            self.assertAlmostEqual(float(a["pnl"]), float(b["net_btc"]), places=7)


class Site(unittest.TestCase):
    def test_card_is_added_after_the_last_crypto_card_and_counted(self):
        out = deploy.patch_home(home(), CARD)
        self.assertEqual(out.count("Three systematic strategies"), 2)
        order = [out.index(f'id="sd-sigdot-{i}"') for i in (deploy.AFTER, deploy.ID, "defensivebook")]
        self.assertEqual(order, sorted(order))
        self.assertIn("text-vr-red", out)

    def test_refresh_replaces_only_this_card(self):
        once = deploy.patch_home(home(), CARD)
        self.assertEqual(deploy.patch_home(once, CARD), once)
        new = deploy.patch_home(once, CARD | dict(signal="Short ETH/BTC 2×"))
        self.assertEqual(new.count("Short ETH/BTC 2×"), 2)
        self.assertEqual(new.count("Long ETH/BTC 1×"), once.count("Long ETH/BTC 1×") - 2)

    def test_count_ignores_cards_that_are_not_systematic(self):
        mixed = home((deploy.AFTER, "defensivebook", "paper")).replace("Three systematic strategies", "Two systematic strategies and one paper strategy")
        once = deploy.patch_home(mixed, CARD)
        self.assertEqual(once.count("Three systematic strategies and one paper strategy"), 2)
        self.assertEqual(deploy.patch_home(once, CARD | dict(ytd=5)).count("Three systematic strategies and one paper strategy"), 2)
        text = '1:["$","p",null,{"children":"Five systematic strategies"}]\n2:["$","div",null,{"className":"' + deploy.GRID + '","children":[]}]\n'
        self.assertIn('"Three systematic strategies and one paper strategy', deploy.patch_home_text(text, once))

    def test_navigation_payload_gets_the_same_desk(self):
        html = deploy.patch_home(home(), CARD)
        old = '1:["$","p",null,{"children":"Five systematic strategies"}]\n2:["$","div",null,{"className":"' + deploy.GRID + '","children":[["$","a",null,{}]]}]\n'
        text = deploy.patch_home_text(old, html)
        self.assertIn("Three systematic strategies", text)
        cards = json.loads(text.split("\n2:")[1])[3]["children"]
        self.assertEqual(len(cards), 3)

    def test_unknown_layout_is_refused(self):
        with self.assertRaises(ValueError):
            deploy.patch_home("<p>Two systematic strategies</p>", CARD)

    def test_feed_keeps_other_strategies(self):
        out = json.loads(deploy.patch_feed('{"strategies": {"other": {"status": "live"}}}', CARD))
        self.assertEqual(out["strategies"]["other"], {"status": "live"})
        self.assertEqual(out["strategies"][deploy.ID]["signal"]["text"], CARD["signal"])


if __name__ == "__main__":
    unittest.main()
