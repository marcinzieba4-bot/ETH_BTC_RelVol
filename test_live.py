import csv
import json
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest import mock

import daily
import live_book
import live_data
import live_deploy as deploy

CARD = dict(ytd=-1.2, year="2026", signal="Long ETH/BTC 1×", as_of="2026-12-27", marked="2026-12-27", note="In BTC · ",
            before=7.3, after=2.1, max_dd=-28.9, correlation=.01, count=11)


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
        level = live_book.flip_level(state, 7)
        self.assertAlmostEqual(live_book.held(state, level, 7), 0, places=12)
        self.assertLess(live_book.held(state, level * 0.99, 7), 0)

    def test_four_hour_bars_become_one_day(self):
        base = [daily.Day(date(2026, 12, 17), .03, .03, .03, 0., 0., 0.)]
        rows = [dict(time=f"2026-12-18T{h:02d}:00:00+00:00", spot_close=.030 + h / 1e4, perp_open=.031 + h / 1e4, perp_close=.032 + h / 1e4, funding_open=h / 8 + 1) for h in range(0, 24, 4)]
        spot = {datetime(2026, 12, 19, 20, tzinfo=UTC): (.03, .0333), datetime(2026, 12, 20, 16, tzinfo=UTC): (.03, .04)}
        with mock.patch.object(daily, "load", lambda live=(): base + list(live)):
            book, signal = live_book.market(rows, spot)
            self.assertEqual(book[-1], daily.Day(date(2026, 12, 18), .032, .031, .034, 1., sum(h / 8 + 1 for h in range(4, 24, 4)), 0.))
            self.assertEqual([(d.day.day, d.spot_close) for d in signal[-1:]], [(19, .0333)])  # the unfinished 20th is ignored
            with self.assertRaises(ValueError):
                live_book.market(rows[:-1], spot)

    def test_a_close_at_the_restore_level_is_the_previous_high(self):
        days = [daily.Day(date(2026, 1, 1) + timedelta(n), p, p, p, 0., 0., 0.) for n, p in enumerate((1., 1., .8, .8, .81))]
        line = {d.day: s for d, s in zip(days, (1, 1, -1, -1, -1))}
        out = live_book.account(*daily.simulate(days, line, days[1].day, cap=2))
        self.assertEqual((out["direction"], out["size_x"]), (-1, 2))
        final = daily.Day(days[-1].day + timedelta(1), 0, .8, out["restore"], 0., 0., 0.)
        line[final.day] = -1
        _, path = daily.simulate([*days, final], line, days[1].day, cap=2)
        self.assertAlmostEqual(path[-1]["equity"], path[-1]["goal"], places=12)

    def test_journal_only_grows(self):
        days = [date(2026, 12, 29), date(2026, 12, 30)]
        marks = {d.isoformat(): .0331 for d in days}

        def live(second):
            return {k: ([], [dict(day=d, equity=v, side=1, size_x=1) for d, v in zip(days, (1.01, second))]) for k in ("fixed", "recovery")}

        def book(day):
            return dict(generated_at=day, action="Hold", signal=dict(name="LONG", value=1e-4, day=day, eth_btc=.0319, level_tonight=.02, level_7d=.0287))
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(live_book, "LIVE", Path(folder)):
            live_book.journal(book("a"), None, marks, {})  # before the start there is a signal but no account
            self.assertEqual((len(live_book.read("nav.csv")), len(live_book.read("signals.csv"))), (0, 1))
            live_book.journal(book("a"), live(1.02), marks, {})
            first = (Path(folder) / "nav.csv").read_text()
            live_book.journal(book("a"), live(1.02), marks, {})
            self.assertEqual((Path(folder) / "nav.csv").read_text(), first)
            self.assertEqual(len(live_book.read("signals.csv")), 1)
            for _ in range(2):  # official funding changes a recorded day: noted once, line kept
                live_book.journal(book("b"), live(1.021), marks, {})
            self.assertEqual((Path(folder) / "nav.csv").read_text(), first)
            self.assertEqual([(r["date"], r["account"], r["recorded_btc"], r["recomputed_btc"]) for r in live_book.read("revisions.csv")],
                             [("2026-12-30", k, "1.02000000", "1.02100000") for k in ("fixed", "recovery")])

    def test_published_trades_are_the_study_trades(self):
        with open("results/daily_trades.csv") as f:
            study = [r for r in csv.DictReader(f) if r["closed"]]
        with open("live/trades.csv") as f:
            live = {(r["account"], r["opened"]): r for r in csv.DictReader(f)}
        self.assertGreater(len(study), 100)
        for r in study:
            other = live[r["rule"], r["opened"]]
            self.assertEqual(r["closed"], other["closed"])
            self.assertAlmostEqual(float(r["pnl"]), float(other["net_btc"]), places=7)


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
