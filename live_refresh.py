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
        book = live_book.main()
        step = "pages"
        live_site.main()
        if not local:
            step = "site upload"
            live_deploy.deploy()
    except Exception as error:  # noqa: BLE001  report every failure on the status line
        traceback.print_exc()
        print(f"FAILED: {step}: {type(error).__name__}: {error}")
        return 1
    s, live = book["signal"], book["live"]
    for note in book["notes"]:
        print("note:", note)
    changed = f"SIGNAL CHANGED to {s['name']} - " if s["turned"] and (not before or before[-1]["day"] != s["day"]) else ""
    if live and live["recovery"]["size_x"] > 1 and not s["turned"] and live_book.restored(s, live["recovery"]):
        changed = "RECOVERY ACCOUNT BACK TO NORMAL SIZE - "
    print(f"action: {book['action']}")
    print(f"revisions this run: {book['revisions_this_run']}")
    forward = " ".join(f"{k} {v['return_pct']:+.2f}% ({v['size_x']}x)" for k, v in live.items()) if live else "starts 29 Dec 2026"
    print(f"ETHBTC TREND OK - {changed}signal {s['name']} at the {s['day']} close, accounts through {book['through']}, live {forward}, "
          f"fixed-size backtest YTD {book['performance']['fixed']['ytd']:+.2f}% (BTC)")
    return 0


if __name__ == "__main__":
    sys.exit(main("--local" in sys.argv))
