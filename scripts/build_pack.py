#!/usr/bin/env python3
"""
G.O.D Brain — builds the update pack that every G.O.D phone downloads.

Sources (all public, free):
  * OpenPhish community feed      — fresh phishing websites
  * URLhaus (abuse.ch) online     — websites spreading malware / fake app files
  * G.O.D "approved" list         — links and numbers reported by G.O.D users and APPROVED by the G.O.D team

Output (published on GitHub Pages):
  pack.json  — { v, generated, counts, domains[], urls[], numbers[] }
Only scam websites / numbers are in it. Never anybody's messages.
"""
import json, re, sys, time, urllib.request
from urllib.parse import urlsplit

SUPABASE = "https://swzrtlnygnuhzgvheqyq.supabase.co/rest/v1"
PUBLISHABLE_KEY = "sb_publishable_5UeUihiWPdxuA-eMKRnp1g_k-SPefiS"  # public, read-only for the approved list

FEEDS = {
    "openphish": "https://openphish.com/feed.txt",
    "urlhaus": "https://urlhaus.abuse.ch/downloads/text_online/",
    "urlhaus_hosts": "https://urlhaus.abuse.ch/downloads/hostfile/",
    # Community-maintained mirrors (OpenPhish + PhishTank + PhishStats; URLhaus online hosts), no key needed
    "phishing_filter": "https://malware-filter.gitlab.io/malware-filter/phishing-filter-hosts.txt",
    "urlhaus_filter": "https://malware-filter.gitlab.io/malware-filter/urlhaus-filter-hosts-online.txt",
    "phishing_database_today": "https://raw.githubusercontent.com/Phishing-Database/Phishing.Database/master/phishing-domains-NEW-today.txt",
    "phishing_database_links_today": "https://raw.githubusercontent.com/Phishing-Database/Phishing.Database/master/phishing-links-NEW-today.txt",
}
MAX_DOMAINS = 60000

# Shared sites where ONE page can be bad but the site itself is fine — block the exact link, never the whole site.
SHARED_HOSTS = (
    "google.com", "googleusercontent.com", "googleapis.com", "github.com", "githubusercontent.com", "github.io",
    "dropbox.com", "dropboxusercontent.com", "discord.com", "discordapp.com", "discordapp.net", "onedrive.live.com",
    "1drv.ms", "sharepoint.com", "microsoft.com", "live.com", "office.com", "amazonaws.com", "cloudfront.net",
    "azurewebsites.net", "blob.core.windows.net", "web.app", "firebaseapp.com", "appspot.com", "pages.dev",
    "workers.dev", "vercel.app", "netlify.app", "herokuapp.com", "glitch.me", "weebly.com", "wixsite.com",
    "wordpress.com", "blogspot.com", "sites.google.com", "forms.gle", "t.me", "telegram.org", "mediafire.com",
    "bit.ly", "tinyurl.com", "facebook.com", "instagram.com", "whatsapp.com", "linkedin.com", "youtube.com",
    "apple.com", "icloud.com", "yahoo.com", "gitlab.io", "gitlab.com", "bitbucket.org", "archive.org",
    "cdn.discordapp.com", "mega.nz", "box.com", "zoho.com", "notion.site", "canva.com", "ipfs.io", "r2.dev",
    "railway.app", "onrender.com", "replit.app", "repl.co", "000webhostapp.com", "gabbarinfo.com",
)
MAX_URLS = 6000

def fetch(url, headers=None, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "GOD-Brain/1.0 (+https://gabbarinfo.com)", **(headers or {})})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            print(f"  fetch failed ({i+1}/{tries}) {url}: {e}", file=sys.stderr)
            time.sleep(5)
    return None

def host_of(u):
    try:
        h = urlsplit(u if "://" in u else "http://" + u).hostname or ""
    except Exception:
        return ""
    h = h.lower().strip(".")
    return h[4:] if h.startswith("www.") else h

def is_shared(h):
    return any(h == s or h.endswith("." + s) for s in SHARED_HOSTS)

def is_ip(h):
    return re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", h) is not None

def main():
    domains, urls, numbers, counts = set(), set(), set(), {}
    for name, url in FEEDS.items():
        text = fetch(url)
        if text is None:
            counts[name] = "unavailable"
            continue
        n = 0
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("127.0.0.1") or line.startswith("0.0.0.0"):
                parts = line.split()
                line = parts[1] if len(parts) > 1 else ""
            h = host_of(line)
            if not h or "." not in h:
                continue
            n += 1
            if is_shared(h):
                # a shared site (e.g. sites.google.com) is only bad at one exact link — skip entries without a path
                if "/" not in line.split("://", 1)[-1].rstrip("/"):
                    continue
                if len(urls) < MAX_URLS:
                    urls.add(line.split("#")[0][:300])
            else:
                if len(domains) < MAX_DOMAINS:
                    domains.add(h)  # includes raw-IP hosts
        counts[name] = n

    # ---------- G.O.D users' reports: automatic levels ----------
    # Manual lists from the G.O.D team (optional): approved = always block, never_block = never touch.
    def rows(path):
        t = fetch(f"{SUPABASE}/{path}", {"apikey": PUBLISHABLE_KEY})
        try:
            return json.loads(t) if t else []
        except Exception:
            return []

    def norm_number(v):
        d = re.sub(r"[^\d+]", "", str(v))
        if d.startswith("+"):
            return d
        digits = re.sub(r"\D", "", d)
        if len(digits) == 10:
            return "+91" + digits
        if len(digits) == 12 and digits.startswith("91"):
            return "+" + digits
        return d

    never = {(r.get("kind"), (norm_number(r["value"]) if r.get("kind") == "number" else host_of(r.get("value", ""))))
             for r in rows("never_block?select=kind,value")}

    def protected_number(n):
        digits = re.sub(r"\D", "", n)
        local = digits[2:] if digits.startswith("91") and len(digits) == 12 else digits
        return (len(local) < 10                                  # short codes, 100 / 112 / 1930 / bank sender IDs
                or local.startswith(("1800", "1860", "1930"))    # toll-free helplines
                or ("number", n) in never)

    def protected_link(h):
        return is_shared(h) or h.endswith((".gov.in", ".nic.in", ".gov", ".edu", ".ac.in")) or ("link", h) in never

    warn_domains, warn_numbers = set(), set()
    auto = {"warn": 0, "block": 0, "skipped_protected": 0}

    raw = fetch(f"{SUPABASE}/rpc/auto_levels", {"apikey": PUBLISHABLE_KEY, "Content-Type": "application/json"})
    # (GET on an RPC with no arguments works in PostgREST)
    for r in (json.loads(raw) if raw else []):
        try:
            kind = r["kind"]; phones = int(r["phones"]); flagged = int(r["flagged_phones"]); not_scam = int(r["not_scam"])
            first = time.mktime(time.strptime(r["first_reported"][:19], "%Y-%m-%dT%H:%M:%S"))
            last = time.mktime(time.strptime(r["last_reported"][:19], "%Y-%m-%dT%H:%M:%S"))
        except Exception:
            continue
        value = norm_number(r["value"]) if kind == "number" else host_of(r["value"])
        if not value:
            continue
        if (kind == "number" and protected_number(value)) or (kind == "link" and protected_link(value)):
            auto["skipped_protected"] += 1
            continue
        # LEVEL 2 — BLOCK: many phones, over time, mostly confirmed by G.O.D's own check, few "not a scam" votes
        if phones >= 10 and flagged * 2 >= phones and (last - first) >= 2 * 3600 and not_scam * 4 < phones:
            (numbers if kind == "number" else domains).add(value); auto["block"] += 1
        # LEVEL 1 — WARN: a few phones, at least one confirmed by G.O.D, not mostly disputed
        elif phones >= 2 and flagged >= 1 and not_scam * 2 < phones:
            (warn_numbers if kind == "number" else warn_domains).add(value); auto["warn"] += 1
    counts["auto_from_reports"] = auto

    a = 0
    for row in rows("approved?select=kind,value"):
        v = str(row.get("value", "")).strip().lower()
        if row.get("kind") == "number":
            numbers.add(norm_number(v)); a += 1
        elif row.get("kind") == "link":
            h = host_of(v)
            if h and not is_shared(h):
                domains.add(h); a += 1
            elif v:
                urls.add(v); a += 1
    counts["approved_by_god_team"] = a

    # never_block always wins
    domains -= {v for k, v in never if k == "link"}
    numbers -= {v for k, v in never if k == "number"}
    warn_domains -= domains
    warn_numbers -= numbers

    if not domains and not urls and not numbers:
        print("Nothing collected — keeping the previous pack.", file=sys.stderr)
        sys.exit(1)

    pack = {
        "v": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "counts": counts,
        "domains": sorted(domains),
        "urls": sorted(urls),
        "numbers": sorted(numbers),
        "warnDomains": sorted(warn_domains),
        "warnNumbers": sorted(warn_numbers),
    }
    with open("site/pack.json", "w") as f:
        json.dump(pack, f, separators=(",", ":"))
    with open("site/index.html", "w") as f:
        f.write(f"""<!doctype html><meta charset=utf-8><title>G.O.D update pack</title>
<body style="font-family:system-ui;max-width:640px;margin:40px auto;padding:0 16px">
<h1>G.O.D — Guard On Device</h1><p>Public list of scam websites and numbers used by the G.O.D app by GabbarInfo.
It contains no personal data and nobody's messages.</p>
<p>Last updated: {pack['generated']} · {len(domains)} websites · {len(urls)} links · {len(numbers)} numbers blocked ·
{len(warn_domains)} websites / {len(warn_numbers)} numbers with a warning</p>
<p>Numbers and websites reported by G.O.D users get a <b>warning</b> after 2+ phones report them (and G.O.D confirmed it),
and are <b>blocked</b> only after 10+ phones over 2+ hours. Entries expire after 30 days without new reports.
Helplines, toll-free and government numbers are never blocked. Wrongly listed? Contact GabbarInfo.</p>
<p><a href="pack.json">pack.json</a></p></body>""")
    print(json.dumps(pack["counts"]), len(domains), "domains", len(urls), "urls", len(numbers), "numbers")

if __name__ == "__main__":
    import os; os.makedirs("site", exist_ok=True); main()
