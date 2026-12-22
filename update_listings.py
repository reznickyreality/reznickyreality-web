#!/usr/bin/env python3
"""
Aktualizácia ponúk z Bazoša pre web Režnický Reality.

Použitie (v priečinku webu):  python3 update_listings.py
Na GitHube ho spúšťa .github/workflows/bazos.yml.

  1. stiahne profil Martiny na Bazoši a zoznam jej inzerátov (predaj aj prenájom),
  2. nové inzeráty pridá aj s fotkami (img/<číslo inzerátu>/),
  3. inzerát, ktorý z Bazoša zmizol, označí po SOLD_AFTER_HOURS hodinách ako
     predaný (na webe ostane s prečiarknutou fotkou),
  4. ak bol inzerát iba obnovený (rovnaký text pod novým číslom), prepojí ho so
     starým a za predaný ho neoznačí,
  5. uloží data/listings.json a data/listings.js (ten číta index.html),
  6. cez build_pages.py vytvorí stránky ponúk pre vyhľadávače a sitemap.xml.

Ručne upravené nadpisy a parametre v listings.json ostávajú zachované.
Ak ponuku nechcete na webe vôbec (napr. stiahnutá z predaja), dajte jej
v listings.json "hidden": true. Ručné zmeny sa na web prenesú príkazom:
    python3 update_listings.py --iba-js
"""
import difflib
import html
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from build_pages import assign_slugs, build

PROFILE = ("https://www.bazos.sk/hodnotenie.php?idmail=16067641&idphone=16068852"
           "&jmeno=Re%C5%BEnick%C3%BD-Reality")
ROOT = Path(__file__).resolve().parent
JSON_PATH = ROOT / "data" / "listings.json"
JS_PATH = ROOT / "data" / "listings.js"
STATUS_PATH = ROOT / "data" / "status.json"
SOLD_AFTER_HOURS = 24   # ako dlho musí inzerát chýbať, kým sa označí ako predaný
HEARTBEAT_DAYS = 14     # GitHub po 60 dňoch bez zmeny v repozitári vypne plánované spúšťanie
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/126 Safari/537.36"}
TYPE_MAP = {"byt": "byt", "dom": "dom", "chata": "chata", "pozemok": "pozemok"}
def type_of(cat):
    if cat in TYPE_MAP:
        return TYPE_MAP[cat]
    if any(k in cat for k in ("kancel", "obchod", "sklad", "hotel", "restaur", "priestor", "garaz")):
        return "priestor"
    if "zahrad" in cat:
        return "pozemok"
    return "iné"


KEEP = ("title", "locality", "district", "type", "deal", "area", "land", "rooms", "priceNote")


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def is_removed(d):
    """True len vtedy, keď Bazoš zmazaný inzerát naozaj presmeruje na zoznam. Pri chybe None."""
    try:
        req = urllib.request.Request(d["url"], headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            final = r.geturl()
    except urllib.error.HTTPError as e:
        return True if e.code in (404, 410) else None
    except OSError:
        return None
    if f"/inzerat/{d['id']}/" in final:
        return False
    return True if "/inzeraty/" in final else None


def text(fragment):
    s = re.sub(r"<br\s*/?>", "\n", fragment, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("​", "")
    s = re.sub(r"[ \t]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def num(s):
    s = s.replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        v = float(s)
        return int(v) if v.is_integer() else v
    except ValueError:
        return None


def parse_profile(page):
    out = []
    for block in re.split(r'<div class=["\']?inzeraty inzeratyflex["\']?>', page)[1:]:
        m = re.search(r'href="(https://[a-z]+\.bazos\.sk/inzerat/(\d+)/[^"]+)"', block)
        if not m:
            continue
        price = re.search(r'class="inzeratycena"><b>(.*?)</b>', block, re.S)
        loc = re.search(r'class="inzeratylok">(.*?)</div>', block, re.S)
        date = re.search(r"\[(\d+)\.(\d+)\.\s*(\d{4})\]", block)
        out.append({
            "url": m.group(1), "id": int(m.group(2)),
            "priceRaw": text(price.group(1)) if price else "",
            "town": text(loc.group(1)).split("\n")[0] if loc else "",
            "date": f"{date.group(3)}-{int(date.group(2)):02d}-{int(date.group(1)):02d}" if date else "",
        })
    return out


def guess(desc, title):
    t = (title + "\n" + desc).lower()
    area = re.search(r"(?:úžitkov|užitkov|podlahov|obytn)\w*\s+ploch\w*[^\d\n]{0,20}(\d[\d ,.]*)\s*m", t) \
        or re.search(r"byt\w*[^\d\n]{0,20}(\d[\d ,.]*)\s*m(?:²|2)", t)
    land = re.search(r"pozem\w*[^\d\n]{0,30}(\d[\d ,.]*)\s*m", t)
    rooms = re.search(r"(\d)\s*-?\s*izb", t)
    return {
        "area": num(area.group(1).strip(" .,")) if area else None,
        "land": num(land.group(1).strip(" .,")) if land else None,
        "rooms": int(rooms.group(1)) if rooms else None,
    }


def parse_detail(item):
    page = get(item["url"])
    title = re.search(r'<h1[^>]*nadpisdetail[^>]*>(.*?)</h1>', page, re.S | re.I)
    desc = re.search(r'<div class=["\']?popisdetail["\']?>(.*?)</div>', page, re.S | re.I)
    crumbs = re.search(r'<div class=["\']?drobky["\']?>(.*?)</div>', page, re.S | re.I)
    crumbs = crumbs.group(1) if crumbs else ""
    n = [int(x) for x in re.findall(r"/img/(\d+)/\d+/%d\.jpg" % item["id"], page)]
    if not title or not crumbs:
        raise ValueError("stránka inzerátu nemá očakávaný tvar")
    title = text(title.group(1))
    reduced = bool(re.match(r"\s*ZNÍŽENÁ CENA\s*-\s*", title, re.I))
    title = re.sub(r"^\s*ZNÍŽENÁ CENA\s*-\s*", "", title, flags=re.I)
    cat = re.search(r"/(?:predam|prenajmu)/([a-z]+)/", crumbs)
    desc = text(desc.group(1)) if desc else ""
    price = num(re.sub(r"[^\d,]", "", item["priceRaw"])) if re.search(r"\d", item["priceRaw"]) else None
    if price is None and "text" in item["priceRaw"].lower():  # „V texte“ – cenu nájdeme v popise
        m = re.search(r"(?:nájom|nájomné|cena)\s*:?\s*(\d[\d \xa0]*)\s*(?:€|eur)", desc, re.I)
        price = num(m.group(1)) if m else None
    d = {
        "id": item["id"],
        "deal": "prenajom" if "/prenajmu/" in crumbs else "predaj",
        "type": type_of(cat.group(1) if cat else ""),
        "title": title,
        "locality": item["town"],
        "district": item["town"],
        "price": price,
        "reduced": reduced,
        "date": item["date"],
        "photos": max(n) if n else 1,
        "url": item["url"],
        "desc": desc,
    }
    if not price:
        d["priceNote"] = "Cena dohodou" if "dohod" in item["priceRaw"].lower() else "Cena na vyžiadanie"
    d.update(guess(desc, title))
    return d


def download_images(d, refresh=False):
    """Stiahne fotky inzerátu do img/<id>/ (ak tam ešte nie sú)."""
    folder = ROOT / "img" / str(d["id"])
    if refresh:
        shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for n in range(1, d["photos"] + 1):
        f = folder / f"{n}.jpg"
        if not f.exists() or f.stat().st_size == 0:
            url = f"https://www.bazos.sk/img/{n}/{str(d['id'])[-3:]}/{d['id']}.jpg"
            try:
                req = urllib.request.Request(url, headers=UA)
                with urllib.request.urlopen(req, timeout=30) as r:
                    f.write_bytes(r.read())
            except Exception as e:  # fotka chýba – preskočíme ju
                print("   fotka", n, "sa nestiahla:", e)
                continue
        paths.append(f"img/{d['id']}/{n}.jpg")
    d["images"] = paths


def write_js(listings):
    public = [{k: v for k, v in x.items() if k not in ("raw", "missingSince")}
              for x in listings if not x.get("hidden")]
    JS_PATH.parent.mkdir(parents=True, exist_ok=True)
    JS_PATH.write_text("/* Generované skriptom update_listings.py */\nwindow.LISTINGS = "
                       + json.dumps(public, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")


def merge(d, old):
    """Nové údaje z Bazoša + ručné úpravy zo starého záznamu."""
    d["raw"] = {k: d.get(k) for k in KEEP}
    for k in KEEP:
        was = old.get(k)
        edited = "raw" not in old or was != old["raw"].get(k)
        if edited and was not in (None, ""):
            d[k] = was
    if d.get("price"):
        d.pop("priceNote", None)
    for k in ("prevIds", "hidden", "slug"):
        if old.get(k):
            d[k] = old[k]
    return d


def same_property(a, b):
    """Je to tá istá nehnuteľnosť pod iným číslom inzerátu?"""
    if a["deal"] != b["deal"] or a["type"] != b["type"]:
        return False
    if a.get("price") and b.get("price") and not 0.7 < a["price"] / b["price"] < 1.43:
        return False
    wa, wb = (re.findall(r"\w+", x.get("desc", "").lower()) for x in (a, b))
    return difflib.SequenceMatcher(None, wa, wb, autojunk=False).ratio() >= 0.75


def link(new, old):
    new["prevIds"] = sorted({*new.get("prevIds", []), *old.get("prevIds", []), old["id"]})


def heartbeat(now):
    try:
        last = datetime.fromisoformat(json.loads(STATUS_PATH.read_text(encoding="utf-8"))["checked"])
    except (OSError, ValueError, KeyError):
        last = None
    if not last or now - last > timedelta(days=HEARTBEAT_DAYS):
        STATUS_PATH.write_text(json.dumps({"checked": now.isoformat(timespec="seconds")}) + "\n", encoding="utf-8")


def main():
    old = {}
    if JSON_PATH.exists():
        old = {x["id"]: x for x in json.loads(JSON_PATH.read_text(encoding="utf-8"))}
    if "--iba-js" in sys.argv:
        listings = list(old.values())
        assign_slugs(listings)
        JSON_PATH.write_text(json.dumps(listings, ensure_ascii=False, indent=1), encoding="utf-8")
        write_js(listings)
        build(listings)
        print(f"data/listings.js vytvorený z listings.json ({len(old)} ponúk)")
        return

    now = datetime.now(timezone.utc)
    page = get(PROFILE)
    count = re.search(r"inzeráty užívateľa \((\d+)\)", page)
    items = parse_profile(page)
    if not count or (int(count.group(1)) and not items):
        sys.exit("Profil na Bazoši sa nepodarilo prečítať (výpadok alebo zmena stránky). Nič som neprepísal.")
    items = [i for i in items if i["url"].startswith("https://reality.bazos.sk/")]

    gone = {i: x for i, x in old.items() if not x.get("manual") and i not in {it["id"] for it in items}}
    result, added, relisted, sold = [], [], [], []
    for it in items:
        prev = old.get(it["id"])
        try:
            d = parse_detail(it)
        except (OSError, ValueError) as e:
            print("  preskočené, skúsim nabudúce:", it["url"], e)
            if prev:
                result.append(prev)
            continue
        source = prev
        if not prev:
            source = next((x for x in gone.values() if same_property(d, x)), None)
            if source:
                gone.pop(source["id"])
                relisted.append(d["title"])
            else:
                added.append(d["title"])
        d = merge(d, source or {"raw": {}})
        if source and not prev:
            link(d, source)
        download_images(d, refresh=bool(prev) and (prev.get("photos"), prev.get("date")) != (d["photos"], d["date"]))
        result.append(d)
        time.sleep(1)

    for x in gone.values():
        if not x.get("sold"):
            twin = next((d for d in result if same_property(d, x)), None)
            removed = is_removed(x)
            if removed and twin:       # duplicitný inzerát, druhý je stále aktívny
                link(twin, x)
                continue
            if removed is False:
                x.pop("missingSince", None)
            elif removed:
                since = x.setdefault("missingSince", now.isoformat(timespec="seconds"))
                if now - datetime.fromisoformat(since) >= timedelta(hours=SOLD_AFTER_HOURS):
                    x.pop("missingSince")
                    x["sold"], x["soldDate"] = True, since[:10]
                    sold.append(x["title"])
        result.append(x)
    result += [x for x in old.values() if x.get("manual")]

    assign_slugs(result)
    JSON_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    write_js(result)
    build(result)
    keep = {str(x["id"]) for x in result}
    for i in old:                       # fotky nahradených inzerátov už netreba
        if str(i) not in keep:
            shutil.rmtree(ROOT / "img" / str(i), ignore_errors=True)
    heartbeat(now)
    print(f"Hotovo: {len(result)} ponúk. Nové: {added}. Obnovené: {relisted}. Predané: {sold}.")


if __name__ == "__main__":
    main()
