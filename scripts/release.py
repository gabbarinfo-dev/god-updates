"""Publish a new official G.O.D version.

Usage: python3 scripts/release.py path/to/GOD.apk <versionCode> <versionName> "What's new"
Writes release/GOD.apk and release/app.json; the hourly workflow copies them to GitHub Pages.
G.O.D on each phone checks app.json, downloads the APK and refuses it unless it carries the GabbarInfo signature.
"""
import hashlib, json, os, shutil, sys

apk, code, name, notes = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(root, "release")
os.makedirs(out, exist_ok=True)
data = open(apk, "rb").read()
shutil.copyfile(apk, os.path.join(out, "GOD.apk"))
# Each version also gets its own file name, so a phone that read app.json a minute ago still downloads
# exactly the file that app.json describes (no "file changed on the way" when a newer version lands meanwhile).
shutil.copyfile(apk, os.path.join(out, f"GOD-{code}.apk"))
for f in os.listdir(out):  # keep only the last 3 versioned files
    if f.startswith("GOD-") and f.endswith(".apk") and int(f[4:-4]) <= code - 3:
        os.remove(os.path.join(out, f))
info = {
    "versionCode": code,
    "versionName": name,
    "url": f"https://gabbarinfo-dev.github.io/god-updates/GOD-{code}.apk",
    "sha256": hashlib.sha256(data).hexdigest(),
    "sizeMb": round(len(data) / 1024 / 1024),
    "notes": notes,
}
json.dump(info, open(os.path.join(out, "app.json"), "w"), indent=1)
print(json.dumps(info, indent=1))
