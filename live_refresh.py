"""Daily job: new prices, model book, journal, pages, site. The last line is the status.

  python live_refresh.py            # everything
  python live_refresh.py --local    # no journal restore and no upload
"""
import sys
import traceback

import live_book
import live_deploy
import live_site


def main(local=False):
    step = "journal restore"
    try:
        if not local:
            live_deploy.restore()
        step = "data and model book"
        before = live_book.read("signals.csv")
        book, trades = live_book.main()
        step = "pages"
        live_site.main()
        if not local:
            step = "site upload"
            live_deploy.deploy()
    except Exception as error:  # noqa: BLE001  report every failure on the status line
        traceback.print_exc()
        print(f"FAILED: {step}: {type(error).__name__}: {error}")
        return 1
    p, s, f = book["position"], book["signal"], book["performance"]
    for note in book["notes"]:
        print("note:", note)
    flags = []
    if before and before[-1]["signal"] != s["name"]:
        flags.append(f"SIGNAL CHANGED to {s['name']}")
    if before and (float(before[-1]["size_x"]), before[-1]["entry"]) != (float(p["size_x"]), str(p["entry"] or "")):
        flags.append("NEW POSITION")
    print(f"action: {book['action']}")
    print(f"revisions this run: {book['revisions_this_run']}")
    print(f"ETHBTC TREND OK - {' and '.join(flags) + ' - ' if flags else ''}signal {s['name']} at {s['bar_close']}, "
          f"book {live_book.SIDE[p['direction']]} {p['size_x']:.0f}x through {book['through']}, "
          f"MTD {f['mtd']:+.2f}% YTD {f['ytd']:+.2f}% since 18 Dec 2026 {f['forward']:+.2f}% (BTC)")
    return 0


if __name__ == "__main__":
    sys.exit(main("--local" in sys.argv))
