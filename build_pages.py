#!/usr/bin/env python3
"""
Statické stránky pre vyhľadávače z data/listings.json.

Spúšťa ho update_listings.py po každej zmene ponúk, samostatne:
    python3 build_pages.py

  - nehnutelnost/<slug>/index.html – vlastná stránka každej ponuky,
  - stránky pre najhľadanejšie slová (PAGES, texty sú v obsah/<adresa>.html),
  - sitemap.xml,
  - zoznam ponúk priamo v HTML úvodnej stránky (medzi značkami PONUKY).
"""
import html
import json
import re
import shutil
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = "https://reznickyreality.sk"
OUT = ROOT / "nehnutelnost"
PHONE = "+421 915 434 898"
TEL = PHONE.replace(" ", "")
EMAIL = "reznickyreality@gmail.com"
TYPES = {"byt": "Byt", "dom": "Dom", "chata": "Chata", "pozemok": "Pozemok",
         "priestor": "Obchodný priestor", "iné": "Iné"}
PAGES = {  # adresa: (titulok, nadpis, popis pre Google, text odkazu)
    "predaj-nehnutelnosti-roznava": (
        "Predaj nehnuteľnosti Rožňava: postup a doklady | Režnický Reality",
        "Predaj bytu a domu v Rožňave",
        "Ako predať byt alebo dom v Rožňave: postup krok za krokom, doklady, poplatky katastra a daň. Predaj vybavím od ocenenia po odovzdanie kľúčov.",
        "Chcem predať"),
    "ocenenie-nehnutelnosti-roznava": (
        "Ocenenie nehnuteľnosti Rožňava: cena bytu a domu | Režnický Reality",
        "Ocenenie nehnuteľnosti v Rožňave",
        "Koľko stojí váš byt alebo dom v Rožňave? Čo mení cenu, za koľko sa byty práve ponúkajú a kedy potrebujete znalecký posudok.",
        "Ocenenie nehnuteľnosti"),
    "byty-na-predaj-roznava": (
        "Byty na predaj Rožňava: 1, 2 a 3-izbové | Režnický Reality",
        "Byty na predaj v Rožňave",
        "Aktuálne byty na predaj v Rožňave s cenou, výmerou a fotkami. Porovnanie cien za m² a pomoc s hypotékou.",
        "Byty na predaj Rožňava"),
    "domy-na-predaj-roznava": (
        "Domy na predaj Rožňava a okolie | Režnický Reality",
        "Domy na predaj v Rožňave a okolí",
        "Rodinné domy a chaty na predaj v Rožňave a okolí, od Slovenského krasu po Slovenský raj. Ceny, pozemky, fotky.",
        "Domy na predaj Rožňava"),
    "prenajom-bytu-roznava": (
        "Prenájom bytu Rožňava: byty na prenájom | Režnický Reality",
        "Prenájom bytov v Rožňave",
        "Byty na prenájom v Rožňave a pomoc pre prenajímateľov: výber nájomcu, zmluva, preberací protokol a odovzdanie.",
        "Prenájom bytu Rožňava"),
}
START, END = "<!-- PONUKY:START -->", "<!-- PONUKY:END -->"
LAZY = ' loading="lazy"'
esc = html.escape


def clean(s):
    return re.sub(r"\s+", " ", str(s or "").replace("\u200b", "")).strip()


def slugify(s):
    s = unicodedata.normalize("NFKD", s.replace("²", "2")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def assign_slugs(listings):
    """Adresa stránky sa určí raz a ostáva rovnaká aj po obnovení inzerátu."""
    used = {x["slug"] for x in listings if x.get("slug")}
    for x in listings:
        if x.get("slug"):
            continue
        base = slugify(f"{x['deal']} {clean(x['title'])} {clean(x['locality'])}")
        slug, n = base, 2
        while slug in used:
            slug, n = f"{base}-{n}", n + 1
        x["slug"] = slug
        used.add(slug)


def number(n):
    return f"{n:,}".replace(",", " ").replace(".", ",")


def price(x):
    if x.get("sold"):
        return "Prenajaté" if x["deal"] == "prenajom" else "Predané"
    if x.get("price"):
        return number(x["price"]) + " €" + (" / mes." if x["deal"] == "prenajom" else "")
    return x.get("priceNote") or "Cena na vyžiadanie"


def path(x):
    return f"/nehnutelnost/{x['slug']}/"


def description(x):
    return "\n".join(line.strip() for line in re.sub(
        r"\n{3,}", "\n\n", re.sub(r"[ \t\r]+\n", "\n", str(x.get("desc") or "").replace("\u200b", ""))).strip().split("\n"))


def meta_description(x):
    facts = [f"{number(x['area'])} m²" if x.get("area") else "",
             f"pozemok {number(x['land'])} m²" if x.get("land") else "", price(x)]
    head = f"{clean(x['title'])}, {clean(x['locality'])}: " + ", ".join(f for f in facts if f) + ". "
    rest = clean(x.get("desc"))
    room = 155 - len(head)
    if len(rest) > room:
        rest = rest[:room].rsplit(" ", 1)[0].rstrip(" ,.–-") + "…"
    return head + rest


def json_ld(data):
    return ('<script type="application/ld+json">'
            + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>")


def schema(x, images):
    url = SITE + path(x)
    page = {"@type": "RealEstateListing", "@id": url, "url": url, "name": clean(x["title"]),
            "description": meta_description(x), "inLanguage": "sk",
            "image": [f"{SITE}/{i}" for i in images[:5]]}
    if x.get("date"):
        page["datePosted"] = x["date"]
    if x.get("price") and not x.get("sold"):
        page["offers"] = {"@type": "Offer", "price": x["price"], "priceCurrency": "EUR",
                          "availability": "https://schema.org/InStock",
                          "seller": {"@id": SITE + "/#maklerka"}}
    crumbs = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Režnický Reality", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": clean(x["title"]), "item": url}]}
    return {"@context": "https://schema.org", "@graph": [page, crumbs]}


def card(x, prefix):
    facts = [f"{number(x['area'])} m²" if x.get("area") else "",
             f"pozemok {number(x['land'])} m²" if x.get("land") else ""]
    meta = "".join(f"<span>{esc(f)}</span>" for f in facts if f)
    return (f'<a class="card" href="{path(x)}"><div class="ph{" sold" if x.get("sold") else ""}">'
            f'<img src="{prefix}{esc(x["images"][0])}" alt="{esc(clean(x["title"]))}" loading="lazy"></div>'
            f'<span class="label">{esc(clean(x["locality"]))}</span><h3>{esc(clean(x["title"]))}</h3>'
            f'<div class="row"><div class="meta">{meta}</div><span class="price">{esc(price(x))}</span></div></a>')


def similar(x, listings):
    others = [o for o in listings if o is not x and not o.get("sold")]
    others.sort(key=lambda o: (o["deal"] != x["deal"], o["type"] != x["type"], o["district"] != x["district"]))
    return others[:3]


def layout(title, desc, url, image, og_title, schema_data, main):
    """Spoločná hlavička a pätička všetkých statických stránok."""
    links = "".join(f'<a href="/{slug}/">{esc(p[3])}</a>' for slug, p in PAGES.items())
    return f"""<!DOCTYPE html>
<html lang="sk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:locale" content="sk_SK">
<meta property="og:site_name" content="Režnický Reality">
<meta property="og:title" content="{esc(og_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/{esc(image)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;0,400;1,300;1,400&family=Manrope:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/css/nehnutelnost.css">
{json_ld(schema_data)}
</head>
<body>
<nav><a class="brand" href="/">Režnický Reality</a><div class="links"><a href="/#ponuky">Ponuky</a><a href="/#kontakt">Kontakt</a></div></nav>
<main class="wrap">
{main}
</main>
<footer><div class="wrap"><div class="flinks">{links}</div><span>JUDr. Martina Režnický - Reality · Páterova 670/42, 048 01 Rožňava</span><a href="mailto:{EMAIL}">{EMAIL}</a></div></footer>
</body>
</html>
"""


def category(x):
    """Stránka so zoznamom, do ktorej ponuka patrí."""
    if x.get("district") != "Rožňava":
        return None
    if x["deal"] == "prenajom":
        return "prenajom-bytu-roznava" if x["type"] == "byt" else None
    return {"byt": "byty-na-predaj-roznava", "dom": "domy-na-predaj-roznava",
            "chata": "domy-na-predaj-roznava"}.get(x["type"])


def page(x, listings):
    title, place = clean(x["title"]), clean(x["locality"])
    deal = "prenájom" if x["deal"] == "prenajom" else "predaj"
    images = x["images"]
    params = [("Typ", TYPES.get(x["type"])), ("Ponuka", deal.capitalize()), ("Lokalita", place),
              ("Okres", x.get("district")), ("Izby", x.get("rooms")),
              ("Plocha", x.get("area") and number(x["area"]) + " m²"),
              ("Pozemok", x.get("land") and number(x["land"]) + " m²")]
    rows = "".join(f"<dt>{k}</dt><dd>{esc(str(v))}</dd>" for k, v in params if v)
    where = "" if slugify(place) in slugify(title) else f", {place}"
    full = f"{title}{where} – {deal} | Režnický Reality"
    photos = [
        f'<a href="/{esc(i)}"><img src="/{esc(i)}" alt="{esc(title)}, {esc(place)} – foto {n}"'
        f'{"" if n == 1 else LAZY}></a>' for n, i in enumerate(images, 1)]
    more = "".join(card(o, "/") for o in similar(x, listings))
    label = "Stav" if x.get("sold") else "Cena"
    cta = "Hľadám podobnú" if x.get("sold") else "Mám záujem o obhliadku"
    cat = category(x)
    group = f' <a class="btn" href="/{cat}/">{esc(PAGES[cat][3])}</a>' if cat else ""
    main = f"""  <a class="btn" href="/#ponuky">← Všetky ponuky</a>{group}
  <div class="hero">{photos[0]}</div>
  <div class="dgrid">
    <div><span class="label">{esc(place)} · {deal}</span><h1>{esc(title)}</h1><div class="desc">{esc(description(x))}</div></div>
    <aside class="side"><span class="label">{label}</span><span class="price">{esc(price(x))}</span>
      <dl class="params">{rows}</dl>
      <a class="btn solid" href="/#kontakt">{cta}</a>
      <a class="btn" href="tel:{TEL}">{PHONE}</a>
      <span class="label">JUDr. Martina Režnický · realitná maklérka</span>
    </aside>
  </div>
  <div class="photos">{"".join(photos[1:])}</div>
  <h2>Ďalšie ponuky</h2>
  <div class="grid">{more}</div>"""
    return layout(full, meta_description(x), SITE + path(x), images[0], f"{title}, {place}",
                  schema(x, images), main)


def grid(listings):
    return '<div class="grid">' + "".join(card(x, "/") for x in listings) + "</div>" if listings else ""


def count(n, one, few, many, verb="Práve ponúkam"):
    if not n:
        return f"Momentálne nemám v ponuke žiadny {one}."
    return f"{verb} {n} {one if n == 1 else few if n < 5 else many}."


def price_table(flats):
    rows = "".join(
        f'<tr><td><a href="{path(x)}">{esc(clean(x["title"]))}</a></td><td>{number(x["area"])} m²</td>'
        f'<td>{number(x["price"])} €</td><td>{number(round(x["price"] / x["area"]))} €/m²</td></tr>'
        for x in sorted(flats, key=lambda x: x["area"]) if x.get("price") and x.get("area"))
    if not rows:
        return "<p>Momentálne nemám v ponuke byt, ktorý by sa dal porovnať.</p>"
    return ('<div class="tabulka"><table><thead><tr><th>Byt</th><th>Výmera</th><th>Cena</th><th>Cena za meter</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")


def landing(slug, listings):
    title, h1, desc, name = PAGES[slug]
    active = [x for x in listings if not x.get("sold")]
    local = [x for x in active if x.get("district") == "Rožňava"]
    sale = [x for x in local if x["deal"] == "predaj"]
    flats = [x for x in sale if x["type"] == "byt"]
    houses = [x for x in sale if x["type"] == "dom"]
    cabins = [x for x in sale if x["type"] == "chata"]
    rent = [x for x in local if x["deal"] == "prenajom" and x["type"] == "byt"]
    parts = {
        "VSETKO": grid(sale[:6]), "BYTY": grid(flats), "DOMY": grid(houses), "PRENAJOM": grid(rent),
        "CHATY": "<h2>Chaty a chalupy</h2>" + grid(cabins) if cabins else "",
        "TABULKA": price_table(flats),
        "POCET_BYTY": count(len(flats), "byt na predaj", "byty na predaj", "bytov na predaj"),
        "POCET_DOMY": count(len(houses), "dom na predaj", "domy na predaj", "domov na predaj"),
        "POCET_PRENAJOM": count(len(rent), "byt na prenájom", "byty na prenájom", "bytov na prenájom"),
    }
    body = (ROOT / "obsah" / f"{slug}.html").read_text(encoding="utf-8")
    body = re.sub(r"{{(\w+)}}", lambda m: parts[m.group(1)], body)
    url = f"{SITE}/{slug}/"
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Režnický Reality", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": h1, "item": url}]}
    main = f"""<article class="text">
<h1>{esc(h1)}</h1>
{body}
</article>
<div class="vyzva"><h2>Zavolajte mi</h2><p>JUDr. Martina Režnický, realitná maklérka pre okres Rožňava a Gemer</p>
<a class="btn solid" href="tel:{TEL}">{PHONE}</a> <a class="btn" href="/#kontakt">Napísať správu</a></div>"""
    return layout(title, desc, url, "img/martina-color.png", h1, crumbs, main)


def sitemap(listings):
    newest = max((x["date"] for x in listings if x.get("date")), default="")
    rows = [(SITE + "/", newest)] + [(f"{SITE}/{slug}/", None) for slug in PAGES] + [(SITE + path(x), x.get("date")) for x in listings]
    body = "".join(f"<url><loc>{esc(u)}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>\n" for u, d in rows)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n')


def build(listings):
    listings = [x for x in listings if not x.get("hidden") and x.get("images")]
    listings.sort(key=lambda x: x.get("date") or "", reverse=True)
    listings.sort(key=lambda x: bool(x.get("sold")))
    shutil.rmtree(OUT, ignore_errors=True)
    for x in listings:
        folder = OUT / x["slug"]
        folder.mkdir(parents=True)
        (folder / "index.html").write_text(page(x, listings), encoding="utf-8")
    for slug in PAGES:
        (ROOT / slug).mkdir(exist_ok=True)
        (ROOT / slug / "index.html").write_text(landing(slug, listings), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(sitemap(listings), encoding="utf-8")
    index = ROOT / "index.html"
    before, rest = index.read_text(encoding="utf-8").split(START)
    after = rest.split(END)[1]
    cards = "\n".join(card(x, "") for x in listings)
    index.write_text(f"{before}{START}\n{cards}\n{END}{after}", encoding="utf-8")


if __name__ == "__main__":
    build(json.loads((ROOT / "data" / "listings.json").read_text(encoding="utf-8")))
