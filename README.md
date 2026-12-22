# Web Režnický Reality

Statický web (bez servera a databázy) pre realitnú maklérku Martinu Režnický.

## Súbory
- `index.html` – celý web (úvod, o mne, ponuky s filtrami, detail nehnuteľnosti, kontakt)
- `data/listings.json` – ponuky (dá sa upravovať ručne)
- `data/listings.js` – to isté pre web, vytvára ho skript
- `update_listings.py` – stiahne aktuálne inzeráty z Bazoša
- `build_pages.py` – z ponúk vytvorí stránky v `nehnutelnost/`, `sitemap.xml` a zoznam ponúk v `index.html` (spúšťa sa sám po aktualizácii)
- `obsah/` – texty stránok pre predaj, ocenenie, byty, domy a prenájom (titulky sú v `build_pages.py`)
- `.claude/skills/seo-autopilot/` – zadanie pre denné SEO, `seo/` – jeho poznámky a záznamy

## Ako sa aktualizujú ponuky z Bazoša
Automaticky každú hodinu cez GitHub Actions (`.github/workflows/bazos.yml`):
- nový inzerát (predaj aj prenájom) sa pridá aj s fotkami,
- inzerát zmazaný z Bazoša sa po 24 hodinách označí „Predané“ / „Prenajaté“,
- obnovený inzerát (rovnaký text pod novým číslom) ostáva ako aktívna ponuka.

Hneď sa to dá spustiť na GitHube: Actions > Ponuky z Bazoša > Run workflow,
alebo v počítači `python3 update_listings.py`.

Ponuku, ktorá sa nepredala, ale nemá byť na webe, skryjete v `data/listings.json`
riadkom `"hidden": true`. Ručne upravené nadpisy a parametre ostanú.

## Prenájom alebo ponuka mimo Bazoša
Pridajte záznam do `data/listings.json` (skopírujte existujúci), nastavte
`"deal": "prenajom"`, `"manual": true` a vlastné `"images": ["fotky/1.jpg", ...]`.
Potom spustite `python3 update_listings.py --iba-js`.

## Kontakt
Telefón a e-mail sa menia v `index.html` v riadku `const CONFIG = {...}`.

## Zverejnenie
Priečinok stačí nahrať na ľubovoľný hosting (napr. Netlify, GitHub Pages, Websupport).
Fotky sú uložené v priečinku `img/` (skript sťahuje fotky nových inzerátov automaticky).
