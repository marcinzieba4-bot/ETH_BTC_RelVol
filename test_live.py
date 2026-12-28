import csv
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np

import h4_filter as f
import live_book
import live_data
import live_deploy as deploy
import live_site

CARD = dict(ytd=-1.2, year="2026", signal="Long ETH/BTC 1×", as_of="2026-12-27", marked="2026-12-27", note="In BTC · ",
            martingale=86.6, fixed=16.3, before=44.2, typical=69.2, max_dd=-35.8, correlation=.08, count=11)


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
    def test_levels_separate_long_flat_and_short(self):
        for line in (-2e-4, 2e-4):
            state = (.0321, .0322, line, .0310)
            for candles in (1, 6):
                high, low = live_book.levels(state, candles)
                for price, expected in ((high * 1.001, 1), ((high + low) / 2, 0), (low * .999, -1)):
                    self.assertEqual(live_book.side_of(live_book.held(state, price, candles), price), expected)

    def test_size_of_the_next_trade(self):
        for pnl, size in (([], .25), ([-1], .5), ([-1, -1], 1), ([-1] * 5, 1), ([-1, -1, 1], .25)):
            self.assertEqual(live_book.after(np.array(pnl), 4), size)
            self.assertEqual(live_book.after(np.array(pnl), 1), .25)

    def test_gap_in_new_prices_is_refused(self):
        with self.assertRaises(ValueError):
            live_book.market([], {datetime(2027, 1, 1, tzinfo=UTC): (.03, .03)})

    def test_published_trades_are_the_study_trades(self):
        with open("results/h4_filter_trades.csv") as stream:
            study = [r for r in csv.DictReader(stream) if r["open"] == "False"]
        with open("live/trades.csv") as stream:
            live = {(r["account"], r["opened"][:19]): r for r in csv.DictReader(stream)}
        self.assertGreater(len(study), 200)
        for r in study:
            other = live["martingale", r["opened"].replace(" ", "T")]
            self.assertEqual((r["closed"].replace(" ", "T"), float(r["size"])), (other["closed"][:19], float(other["size_btc"])))
            self.assertAlmostEqual(float(r["pnl"]), float(other["net_btc"]), places=5)


class ComingDays(unittest.TestCase):
    """The four-hour job from the day before the start, with invented prices: down, up, sideways, down."""

    def test_every_run_builds_and_the_journal_never_changes(self):
        first = datetime(2026, 12, 28, tzinfo=UTC)
        base = [r for r in f.sample() if r[0] >= datetime(2025, 7, 1, tzinfo=UTC)]
        rows = [r for r in live_data.read(live_data.BARS) if r["time"] < "2026-12-28"]
        spot = {datetime.fromisoformat(r["time"]): (float(r["spot_open"]), float(r["spot_close"])) for r in rows}
        moves = [-.004] * 40 + [.004] * 50 + [.012, -.012] * 12 + [.02, .02, -.03, -.03] * 8 + [-.004] * 40
        price, study, seen, announced, flags = .032, live_site.study(), "", {}, []
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(live_book, "LIVE", Path(folder)), mock.patch.object(f, "sample", lambda: base), \
                mock.patch.object(live_book, "HISTORY", np.datetime64("2025-10-01", "s")):
            for n, move in enumerate(moves):
                opened, before = first + n * timedelta(hours=4), price
                price *= 1 + move
                spot[opened] = before, price
                rows.append(dict(time=opened.isoformat(), spot_open=before, spot_close=price, perp_open=before, perp_close=price, funding_open=0 if opened.hour % 8 else 1e-7, funding_src="est"))
                closed = opened + timedelta(hours=4)
                if n % 17 == 5:
                    continue  # a run that never happened
                published = (closed - timedelta(hours=8)).replace(hour=0)  # yesterday's perpetual prices arrive in the morning
                known = [r for r in rows if r["time"] < published.isoformat()]
                now = closed + timedelta(minutes=6)
                log = [r["signal"] for r in live_book.read("signals.csv")]
                out, history, live, book, side = live_book.build(known, spot, now, log[-1] if log else None)
                live_book.journal(out, live, book, side, {})
                self.assertEqual((out["signal"]["candle_close"], out["through"]), (closed.isoformat(), f"{published - timedelta(1):%Y-%m-%d}"))
                self.assertEqual(out["now"] is None, closed < datetime(2026, 12, 29, tzinfo=UTC))
                if out["now"]:
                    a = out["now"]["martingale"]
                    announced[closed] = a["side"], a["size_btc"], a["next_btc"]
                    text = "next trade is" if not a["side"] else "TRADE: " if out["signal"]["turned"] or out["signal"]["starting"] else "Hold "
                    self.assertIn(text, out["action"])
                    self.assertIn(f"{a['size_btc'] or a['next_btc']:.2f} BTC per 1 BTC", out["action"])
                if log and log[-1] != out["signal"]["name"]:
                    flags.append((log[-1], out["signal"]["name"]))
                    self.assertTrue(out["action"].startswith("TRADE: ") or not out["now"])
                nav = (Path(folder) / "nav.csv").read_text()
                self.assertTrue(nav.startswith(seen))
                seen = nav
                equity = [dict(date=d, martingale_btc=v, fixed_btc=v) for d, v in live_book.day_ends(book, history["martingale"].equity, live_book.HISTORY).items()]
                page = live_site.status(out, equity, live_book.ledger("martingale", history["martingale"]), *(live_book.read(f"{x}.csv") for x in ("signals", "nav", "revisions")))
                self.assertNotRegex(page + live_site.card(out, study)["signal"], r"\b(nan|None|inf)\b")
            # What each run announced for the next open is what the account shows once its prices are in.
            final = f.run(book, side, live_book.LIVE_START).trades
            for closed, (way, size, following) in announced.items():
                at = np.datetime64(closed.replace(tzinfo=None), "s")
                if at > book.time[-1]:
                    continue
                k = int(np.searchsorted(final["opened"], at, "right")) - 1
                holding = k >= 0 and (final["open"][k] or final["closed"][k] > at)
                self.assertEqual((way, size), (final["side"][k], final["size"][k]) if holding else (0, 0))
                if not holding and k + 1 < len(final["size"]):
                    self.assertEqual(following, final["size"][k + 1])
            self.assertEqual(set(final["size"].tolist()), {.25, .5, 1.})
            self.assertGreater(len(flags), 5)
            days = [r["date"] for r in live_book.read("nav.csv")]
            self.assertEqual(days, [f"{datetime(2026, 12, 29) + timedelta(k):%Y-%m-%d}" for k in range(len(days))])
            self.assertEqual(live_book.read("revisions.csv"), [])
            # Official funding changes a recorded day: noted once, line kept.
            for r in known:
                if r["time"].startswith("2027-01-02T08"):
                    r["funding_open"] = 1e-4
            for _ in range(2):
                out, _, live, book, side = live_book.build(known, spot, now)
                live_book.journal(out, live, book, side, {})
            self.assertEqual((Path(folder) / "nav.csv").read_text(), seen)
            self.assertEqual({r["account"] for r in live_book.read("revisions.csv")}, {"martingale", "fixed"})
            self.assertEqual(len(live_book.read("revisions.csv")), 2 * (len(days) - 4))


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
