"""Publish ETH/BTC Trend to zembihf.xyz (S3 plus CloudFront).

  python live_deploy.py --dry-run   # write patched copies to live/patched/, upload nothing
  python live_deploy.py             # back up, upload, invalidate, check the live site

The site has no single source repository: every strategy patches the live files. So each
shared file is fetched, only this strategy's blocks are replaced, and the upload succeeds
only if nobody changed the file in between (S3 If-Match). A clash is retried on the new copy.

  Strategies/ETHBTCTrend/   both pages, the journal CSVs, and h4/ with the withdrawn four-hour version's journal
  strategies/index.html     tab, overview card and content block under Crypto Strategies
  index.html, index.txt     Strategy Desk card after the last crypto card
  data/                     strategy_desk.json entry and ethbtctrend.json

Credentials: AWS_Key and AWS_Pass. Overwritten shared files are copied to veerock-site/backups/.
"""
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from live_site import BASE, NAME, SITE, SUB, num, pct

BUCKET, ROOT, DIST, URL = "s3bucketmz", "veerock-site/static/", "E15IJW4438D21G", "https://zembihf.xyz"
ID = "ethbtc-trend"
AFTER = "weekend-eth"  # the last crypto strategy: tab, card and desk position follow it
PAGES = "Strategies/ETHBTCTrend/"
CSVS = ("trades", "nav", "signals", "revisions")
WORDS = "Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen".split()
COUNT = re.compile(r"(\w+) systematic strategies")
HEADLINE = r'"(\w+ systematic strategies[^"\\]*)"'
CARD = "rounded-2xl border border-vr-border bg-vr-card p-7 flex flex-col"
GRID = "grid grid-cols-1 md:grid-cols-2 gap-5"


def client(name):
    import boto3
    return boto3.client(name, region_name="eu-north-1", aws_access_key_id=os.environ["AWS_Key"],
                        aws_secret_access_key=os.environ["AWS_Pass"])


def div_end(html, start):
    depth = 0
    for m in re.finditer(r"<div\b|</div>", html[start:]):
        depth += 1 if m.group(0) != "</div>" else -1
        if depth == 0:
            return start + m.end()
    raise ValueError("Unbalanced div")


def bracket_end(s, start, quote):
    """End of the JSON array at start. quote is \\" inside a script string, or a plain quote."""
    depth, inside, i = 0, False, start
    while i < len(s):
        if s.startswith(quote, i):
            inside, i = not inside, i + len(quote)
            continue
        if not inside:
            depth += (s[i] == "[") - (s[i] == "]")
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("Unbalanced bracket")


# ---------------------------------------------------------------- front page
def tree(c):
    """The card as React elements. The HTML and both payloads are written from this one source."""
    small = "text-vr-muted text-[10px] font-semibold tracking-widest uppercase mb-2.5"
    color = "text-vr-green" if c["ytd"] >= 0 else "text-vr-red"

    def el(tag, cls, *children, **attrs):
        return tag, dict({"className": cls} if "href" not in attrs else {}, **attrs, **({"className": cls} if "href" in attrs else {})), children
    return el("div", CARD,
              el("div", "flex items-start justify-between gap-3 mb-1",
                 el("a", "font-serif text-2xl font-bold text-vr-text hover:text-vr-gold transition-colors min-w-0", NAME, href=BASE),
                 el("span", "text-vr-faint text-[10px] font-semibold tracking-widest uppercase shrink-0 mt-1", "Crypto")),
              el("div", "text-vr-faint text-xs uppercase tracking-wide mb-6", SUB),
              el("div", "mb-6", el("div", small, "Current signals"),
                 el("div", "flex items-center gap-2.5",
                    el("span", "w-1.5 h-1.5 rounded-full bg-vr-gold shrink-0", id=f"sd-sigdot-{ID}"),
                    el("span", "text-vr-muted text-sm", c["signal"], id=f"sd-sigtext-{ID}"))),
              el("div", "border-t border-vr-border pt-3 mt-auto", el("div", small, "Model book · year to date"),
                 el("div", "flex items-center justify-between mb-1",
                    el("span", f"font-serif text-2xl font-bold {color}", pct(c["ytd"]), id=f"sd-pfval-{ID}", **{"data-sd": "1"}),
                    el("span", "text-sm font-semibold text-vr-faint", c["year"], id=f"sd-pfdelta-{ID}")),
                 el("div", "text-vr-faint text-xs", c["note"],
                    el("a", "hover:text-vr-gold", "full report →", href=BASE + "status/"), id=f"sd-pfnote-{ID}")))


def to_html(node):
    if isinstance(node, str):
        return node
    tag, attrs, children = node
    text = "".join(f' {"class" if k == "className" else k}="{v}"' for k, v in attrs.items())
    return f"<{tag}{text}>{''.join(map(to_html, children))}</{tag}>"


def to_react(node):
    if isinstance(node, str):
        return node
    tag, attrs, children = node
    inner = [to_react(x) for x in children]
    return ["$", tag, None, dict(attrs, **({"children": inner[0] if len(inner) == 1 else inner} if inner else {}))]


def payload(node, quote):
    text = json.dumps(to_react(node), ensure_ascii=False, separators=(",", ":"))
    return text.replace('"', quote)


def place(text, needle, opening, end, new, comma):
    """Replace this strategy's card, or insert it after the last crypto card."""
    k = text.find(needle(ID))
    if k > 0:
        a = text.rfind(opening, 0, k)
        return text[:a] + new + text[end(text, a):]
    k = text.find(needle(AFTER))
    if k < 0:
        raise ValueError(f"Desk card {AFTER} not found")
    e = end(text, text.rfind(opening, 0, k))
    return text[:e] + comma + new + text[e:]


def patch_home(html, c):
    card, q, first = tree(c), '\\"', f"sd-sigdot-{ID}" not in html
    html = place(html, lambda i: f'id="sd-sigdot-{i}"', f'<div class="{CARD}">', div_end, to_html(card), "")
    opening = f'[{q}${q},{q}div{q},null,{{{q}className{q}:{q}{CARD}{q}'
    html = place(html, lambda i: f"sd-sigdot-{i}{q}", opening, lambda s, a: bracket_end(s, a, q), payload(card, q), ",")
    words = COUNT.findall(html)
    if html.count(f"sd-pfval-{ID}") != 2 or html.count("sd-pfval-") != 2 * html.count(' id="sd-pfval-') or len(words) != 2:
        raise ValueError("Unexpected front page structure")
    # The desk also holds cards that are not systematic, so add one for this card and never recount.
    return COUNT.sub(f"{WORDS[WORDS.index(words[0]) + 1]} systematic strategies", html) if first else html


def desk_grid(text, quote):
    opening = f'[{quote}${quote},{quote}div{quote},null,{{{quote}className{quote}:{quote}{GRID}{quote}'
    a = text.find(opening)
    if a < 0 or text.find(opening, a + 1) > 0:
        raise ValueError("Desk grid not found once")
    return a, bracket_end(text, a, quote)


def patch_home_text(text, html):
    """index.txt feeds in-site navigation. Give it the same desk as index.html."""
    a, e = desk_grid(html, '\\"')
    grid = html[a:e].replace('\\"', '"')
    json.loads(grid)
    a, e = desk_grid(text, '"')
    text = text[:a] + grid + text[e:]
    new, old = re.findall(HEADLINE.replace('"', r'\\"'), html), re.findall(HEADLINE, text)
    if len(new) != 1 or len(old) != 1:
        raise ValueError("Unexpected desk headline")
    return text.replace(old[0], new[0])


# ---------------------------------------------------------------- strategies page
def patch_strategies(html, c):
    html = re.sub(rf'<button class="[^"]*strat-btn[^"]*" data-strategy="{ID}"[^>]*>[^<]*</button>', "", html)
    k = html.find(f"loadStrategy('{ID}',document.querySelector")
    if k > 0:
        a = html.rfind('<div class="card-hover', 0, k)
        html = html[:a].rstrip() + html[div_end(html, a):]
    html = re.sub(r"\n// ETHBTCTrend-begin.*?// ETHBTCTrend-end", "", html, flags=re.S)
    button = re.search(rf'<button class="[^"]*strat-btn[^"]*" data-strategy="{AFTER}"[^>]*>([^<]*)</button>', html)
    html = html[:button.end()] + button.group(0).replace(AFTER, ID).replace(button.group(1), NAME) + html[button.end():]
    k = html.find(f"loadStrategy('{AFTER}',document.querySelector")
    e = div_end(html, html.rfind('<div class="card-hover', 0, k))
    cells = "".join(f'\n        <div><div class="font-serif text-xl font-bold {tone}">{value}</div><div class="text-vr-faint text-xs">{label}</div></div>'
                    for value, label, tone in ((pct(c["martingale"]), "In BTC since 2023, martingale", "text-vr-gold"), (pct(c["fixed"]), "In BTC since 2023, fixed size", "text-vr-gold"),
                                               (pct(c["max_dd"], 0), "Max Drawdown, since 2019", "text-vr-text"), (num(c["correlation"], 2, True), f'Avg. Correlation, {c["count"]} strategies', "text-vr-text")))
    card = (f'\n    <div class="card-hover cursor-pointer rounded-2xl border border-vr-gold bg-gradient-to-b from-vr-gold/8 to-vr-card p-7 flex flex-col" '
            f'onclick="loadStrategy(\'{ID}\',document.querySelector(\'[data-strategy={ID}]\'))">\n      <div class="font-serif text-2xl font-bold text-vr-text mb-1">{NAME}</div>\n'
            f'      <div class="text-vr-faint text-xs uppercase tracking-wide mb-4">{SUB}</div>\n      <div class="grid grid-cols-2 gap-3 mb-5 flex-1">{cells}\n      </div>\n'
            '      <span class="text-vr-gold text-xs font-semibold">View Strategy &#8594;</span>\n    </div>')
    html = html[:e] + card + html[e:]
    intro = (f'Follows four-hour ETH/BTC trends, long or short, and stays flat when MACD and EMA300 disagree. The position doubles after a loss, up to four times the starting size. '
             f'In BTC it made {pct(c["martingale"])} since 2023, against {pct(c["fixed"])} at a fixed size. Midnight candles were a lucky choice: with other start times the middle result was {pct(c["typical"], 0)}. '
             f'The largest drawdown was {pct(c["max_dd"], 0)}, in 2019. It has little link to the other strategies. {c["year"]} so far {pct(c["ytd"])}.')
    block = (f'\n// ETHBTCTrend-begin: {NAME} (crypto). Pages: {BASE} (+status/). Rendered by ETH_BTC_RelVol live_refresh.py.\n_CONTENT["{ID}"] = \''
             '<div class="mb-10"><div class="flex items-center gap-2 mb-4"><span class="w-6 h-px bg-vr-gold"></span><span class="text-vr-gold text-xs font-semibold tracking-widest uppercase">Crypto Strategy</span></div>'
             f'<h1 class="font-serif text-4xl md:text-5xl font-bold text-vr-text mb-4">{NAME}</h1><p class="text-vr-muted text-lg max-w-2xl leading-relaxed">{intro} '
             f'<a href="{BASE}status/" class="text-vr-gold">What is on now &#8594;</a></p></div><iframe src="{BASE}index.html" title="{NAME} strategy page" '
             'style="width:100%;height:1400px;border:1px solid #e5e5ee;border-radius:12px;background:#ffffff" onload="try{var d=this.contentWindow.document;this.style.height=(d.documentElement.scrollHeight+32)+&#39;px&#39;}catch(e){}"></iframe>'
             "';\n// ETHBTCTrend-end")
    anchor = "// WeekendETH-end"
    if html.count(anchor) != 1:
        raise ValueError("Content anchor not found once")
    html = html.replace(anchor, anchor + block)
    if html.count(f'data-strategy="{ID}"') != 1 or html.count(f'_CONTENT["{ID}"]') != 1 or html.count(f"loadStrategy('{ID}',document") != 1:
        raise ValueError("Strategies page patch failed")
    return html


def patch_feed(text, c):
    feed = json.loads(text)
    feed["strategies"][ID] = dict(status="awaiting", signal=dict(text=c["signal"], as_of=c["as_of"]))
    return json.dumps(feed, indent=1)


# ---------------------------------------------------------------- upload
def kind(key):
    return {"html": "text/html; charset=utf-8", "json": "application/json", "csv": "text/csv; charset=utf-8",
            "txt": "text/x-component"}[key.rsplit(".", 1)[1]]


def own_files():
    files = {PAGES + p: (SITE / PAGES / p).read_text() for p in ("index.html", "status/index.html")}
    files.update({f"{PAGES}{n}.csv": Path(f"live/{n}.csv").read_text() for n in CSVS})
    files.update({f"{PAGES}h4/{p.name}": p.read_text() for p in sorted(Path("live/h4").glob("*.csv"))})
    files["data/ethbtctrend.json"] = Path("live/state.json").read_text()
    return files


def shared(c, fetch):
    """Yield (key, etag, new text). index.txt copies the desk just written to index.html."""
    for key, patch in (("strategies/index.html", patch_strategies), ("index.html", patch_home), ("data/strategy_desk.json", patch_feed)):
        yield key, lambda text, patch=patch: patch(text, c)
    yield "index.txt", lambda text: patch_home_text(text, fetch("index.html")[0])


def deploy(dry=False):
    from botocore.exceptions import ClientError
    s3, c = client("s3"), json.loads((SITE / "card.json").read_text())
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    done = {}

    def fetch(key):
        if dry and key in done:
            return done[key], None
        o = s3.get_object(Bucket=BUCKET, Key=ROOT + key)
        return o["Body"].read().decode(), o["ETag"]

    def put(key, text, **condition):
        if dry:
            target = Path("live/patched") / key
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        else:
            s3.put_object(Bucket=BUCKET, Key=ROOT + key, Body=text.encode(), ContentType=kind(key),
                          CacheControl="public, max-age=60, must-revalidate", **condition)
        done[key] = text

    for key, text in own_files().items():
        put(key, text)
    for key, patch in shared(c, fetch):
        for attempt in range(5):
            old, etag = fetch(key)
            new = patch(old)
            if new == old:
                break
            if not dry and attempt == 0:
                s3.copy_object(Bucket=BUCKET, CopySource=dict(Bucket=BUCKET, Key=ROOT + key),
                               Key=f"veerock-site/backups/{ts}-ethbtctrend/{key}")
            try:
                put(key, new, IfMatch=etag)
                break
            except ClientError as error:
                if error.response["Error"]["Code"] not in ("PreconditionFailed", "ConditionalRequestConflict") or attempt == 4:
                    raise
                time.sleep(2 + attempt)
    if dry:
        print("Dry run:", *done, sep="\n  ")
        return
    paths = ["/", "/index.html", "/index.txt", "/strategies/*", f"/{PAGES}*", "/data/strategy_desk.json", "/data/ethbtctrend.json"]
    client("cloudfront").create_invalidation(DistributionId=DIST, InvalidationBatch=dict(
        Paths=dict(Quantity=len(paths), Items=paths), CallerReference=f"ethbtctrend-{ts}"))
    print("Uploaded:", *done, sep="\n  ")
    check(c)


def check(c, seconds=90):
    """Wait until visitors get the new version everywhere."""
    state = json.loads(Path("live/state.json").read_text())
    wanted = {"/": c["note"], "/index.txt": c["note"], "/strategies/": f'_CONTENT["{ID}"]', f"{BASE}status/": state["action"], BASE: NAME,
              "/data/ethbtctrend.json": state["generated_at"], "/data/strategy_desk.json": json.dumps(c["signal"])}

    def current(path):
        try:
            return wanted[path] in urllib.request.urlopen(f"{URL}{path}", timeout=20).read().decode()
        except OSError:
            return False
    deadline = time.time() + seconds
    while True:
        with ThreadPoolExecutor() as pool:
            bad = [path for path, ok in zip(wanted, pool.map(current, wanted)) if not ok]
        if not bad:
            print("Live check passed:", *wanted)
            return
        if time.time() > deadline:
            raise RuntimeError(f"Live check failed for {bad}")
        time.sleep(5)


def restore():
    """Take the site's journal when it is ahead of this checkout, for example after a failed push."""
    from botocore.exceptions import ClientError
    s3 = client("s3")
    for name in ("nav", "signals", "revisions"):
        try:
            remote = s3.get_object(Bucket=BUCKET, Key=f"{ROOT}{PAGES}{name}.csv")["Body"].read().decode()
        except ClientError as error:
            if error.response["Error"]["Code"] == "NoSuchKey":
                continue
            raise
        path = Path(f"live/{name}.csv")
        local = path.read_text() if path.exists() else ""
        if remote.startswith(local) and remote != local:
            path.write_text(remote)
            print(f"journal: {name}.csv restored from the site")
        elif not local.startswith(remote):
            raise RuntimeError(f"{name}.csv differs from the site's copy. Compare them before running again")


if __name__ == "__main__":
    deploy("--dry-run" in sys.argv)
