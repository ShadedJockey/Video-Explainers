"""Draft 8 hero pictures → assets/v8/<id>.jpg, with provenance and licences in assets/v8/credits.json.

    python3 tools/harvest_v8.py            (skips pictures already downloaded)

Every hero shown large in draft 8 is new to the series and appears once. Sources, all free to use:
  wiki  English Wikipedia / Wikimedia Commons file (public domain or free licence; a few non-free covers and character art,
        used small, for commentary, as on Wikipedia itself), fetched as a 1280 px standard thumbnail
  loc   Library of Congress (no known restrictions on publication)
  aic   Art Institute of Chicago (public domain, CC0)
  cma   Cleveland Museum of Art (CC0)
  wel   Wellcome Collection (public domain mark or CC BY)
  gh    Studio Ghibli free-use stills (www.ghibli.jp/info/013344/: "use them freely within the bounds of common sense")
Pictures with transparency are flattened onto near-black, so they sit on the stage like prints.
"""
import json
import sys
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import wm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "v8"
UA = {"User-Agent": "HeroArchetypesExplainer/1.0 (educational video build)", "AIC-User-Agent": "HeroArchetypesExplainer (educational video build)"}
BG = (20, 18, 16)

LOC = "Library of Congress, no known restrictions on publication"
# id: (kind, query, title must contain …, credit note[, {crop: [x0, y0, x1, y1] (fractions), title/licence/page for kind url}])
PICKS = {
    # ── title ──
    "endurance_night": ("url", "https://tile.loc.gov/storage-services/master/pnp/cph/3c00000/3c04000/3c04200/3c04242u.tif", "", "Frank Hurley, Imperial Trans-Antarctic Expedition, 1915",
                        {"title": "A night photograph of the Endurance", "licence": LOC, "page": "https://www.loc.gov/item/91796403/",
                         "crop": [0.09, 0.12, 0.91, 0.79]}),
    "mccandless": ("wiki", "File:Bruce McCandless II during EVA in 1984.jpg", "", "NASA, 1984 (public domain)"),
    "robin_fairbanks": ("wiki", "File:Fairbanks Robin Hood standing by wall w sword.jpg", "", "Douglas Fairbanks in Robin Hood, 1922"),
    "earhart": ("url", "https://tile.loc.gov/storage-services/master/pnp/cph/3a20000/3a22000/3a22000/3a22092u.tif", "", "portrait, 1928",
                {"title": "Amelia Earhart", "licence": LOC, "page": "https://www.loc.gov/item/2004671909/"}),
    # ── I ──
    "rostam_ashkabus": ("cma", "Rustam Ashkabus", "challenge of Ashkabus", "Shahnama, Iran, c. 1590–1600", {"crop": [0.08, 0.36, 0.52, 0.72]}),
    "tomoe": ("aic", "Lady Tomoe", "Iwai Kumesaburo", "Utagawa Kunimasa, 1797"),
    "sigurd_gram": ("wiki", "File:Sigurd prüft das Schwert Gram.png", "", "Johannes Gehrts, 1901"),
    "cuchulain": ("wiki", "File:Cuchulain in Battle.jpg", "", "J. C. Leyendecker, 1911"),
    "humbaba_relief": ("wiki", "File:Gilgamesh and Enkidu slaying Humbaba at the Cedar Forest. From Iraq; purchase. 19th-17th century BCE. Vorderasiatisches Museum, Berlin.jpg", "", "terracotta plaque, Old Babylonian, 19th–17th century BCE"),
    "exekias": ("wiki", "File:Exekias - ABV 143 1 - Achilleus and Penthesilea - Oinopion and Dionysos - London BM 1836-0224-127 - 03.jpg", "", "Exekias, amphora, Athens, c. 530 BCE"),
    "samus": ("wiki", "File:Samus Aran.png", "", "Metroid, Nintendo (non-free, used for commentary)"),
    "lara": ("wiki", "File:LaraCroftInfobox.png", "", "Tomb Raider (non-free, used for commentary)"),
    "z1986": ("wiki", "File:Legend of zelda cover (with cartridge) gold.png", "", "The Legend of Zelda, 1986 (non-free cover)"),
    "z2002": ("wiki", "File:The Legend of Zelda The Wind Waker.jpg", "", "The Wind Waker, 2002 (non-free cover)"),
    "z2006": ("wiki", "File:The Legend of Zelda Twilight Princess Game Cover.jpg", "", "Twilight Princess, 2006 (non-free cover)"),
    "z2011": ("wiki", "File:Legend of Zelda Skyward Sword boxart.png", "", "Skyward Sword, 2011 (non-free cover)"),
    "z2023": ("wiki", "File:The Legend of Zelda Tears of the Kingdom cover.jpg", "", "Tears of the Kingdom, 2023 (non-free cover)"),
    # ── II ──
    "raiko_ogre": ("aic", "Raiko demon", "Raiko", "Totoya Hokkei, c. 1825"),
    "semmelweis": ("wiki", "File:Borsos & Doctor Semmelweis Ignác cropped.jpg", "", "photograph by Borsos and Doctor, 1860"),
    "wright_flight": ("loc", "First flight 120 feet in 12 seconds", "First flight", "John T. Daniels, Kitty Hawk, 17 December 1903"),
    "seacole": ("wiki", "File:Mary Jane Seacole.jpeg", "", "Mary Seacole"),
    "mulan_silk": ("wiki", "File:Mulan, 18th century, ink and colors on silk.jpg", "", "ink and colours on silk, 18th century"),
    "momotaro": ("wiki", "File:Momotarō ehon.jpg", "", "picture book, Japan", {"crop": [0.5, 0.0, 1.0, 1.0]}),
    "theseus_pompeii": ("wiki", "File:Wall painting - Theseus victorious over the Minotaur - Pompeii (VII 2 16) - Napoli MAN 9043 - 01.jpg", "", "wall painting, Pompeii, 1st century", {"crop": [0.1, 0.13, 0.98, 0.47]}),
    "jason_rosa": ("cma", "Jason and the Dragon", "Jason and the Dragon", "Salvator Rosa, c. 1663"),
    "gojo_bridge": ("aic", "Yoshitsune Benkei Gojo", "Young Yoshitsune defeats Benkei", "Utagawa Kuniyoshi, c. 1848"),
    "tubman": ("url", "https://tile.loc.gov/storage-services/service/pnp/ppmsca/54200/54232v.jpg", "", "H. Seymour Squyer, c. 1895",
               {"title": "Portrait of Harriet Tubman", "licence": LOC, "page": "https://www.loc.gov/item/2018645051/"}),
    # ── III ──
    "lovelace": ("wiki", "File:Ada Lovelace portrait.jpg", "", "Alfred Edward Chalon, c. 1840"),
    "tesla": ("loc", "Nicola Tesla", "Tesla", "photograph, c. 1890–1900"),
    "kjohnson": ("wiki", "File:Katherine Johnson at NASA, in 1966.jpg", "", "NASA, 1966 (public domain)"),
    "jenner": ("wel", "Edward Jenner portrait", "Edward Jenner. Line engraving", "engraving after James Northcote"),
    "henson": ("loc", "Matthew Henson", "Matthew A. Henson", "trading card, 1910"),
    "ramanujan": ("wiki", "File:Srinivasa Ramanujan-Add. MS a94 version2 (cropped).jpg", "", "passport photograph, c. 1919"),
    "douglass": ("loc", "Frederick Douglass portrait", "head-and-shoulders portrait, facing right", "photograph, c. 1870"),
    "famine": ("wiki", "File:Irish potato famine Bridget O'Donnel.jpg", "", "Illustrated London News, 1849"),
    "hassall_water": ("wel", "Broad Street pump", "Water from a pump in Broad Street", "Arthur Hill Hassall, 1855"),
    "aldrin_moon": ("wiki", "File:A Man on the Moon, AS11-40-5903.jpg", "", "Neil Armstrong, Apollo 11, 1969 (NASA, public domain)"),
    # ── IV ──
    "arthur_ms": ("wiki", "File:History of the Kings (f.75.v) King Arthur.jpg", "", "manuscript, c. 1300s"),
    "arthur_pyle": ("wiki", "File:Arthur-Pyle How Arthur drew forth ye sword.JPG", "", "Howard Pyle, 1903"),
    "arthur_wyeth": ("wiki", "File:Boys King Arthur - N. C. Wyeth - p16.jpg", "", "N. C. Wyeth, 1917"),
    "gilgamesh_vase": ("wiki", "File:Gilgamesh in a Sculptured Vase, Shara Temple, Tell Agrab, Iraq.jpg", "", "carved vase, Tell Agrab, c. 2600 BCE"),
    "achilles_wrath": ("wiki", "File:Leon Benouville The Wrath of Achilles.jpg", "", "François-Léon Benouville, 1847", {"crop": [0.04, 0.02, 0.96, 0.34]}),
    # ── face wall extras ──
    "moana": ("wiki", "File:Moana (character).png", "", "Moana, Disney, 2016 (non-free)"),
    "aang": ("wiki", "File:Avatar Aang.png", "", "Avatar: The Last Airbender (non-free)"),
    "yoshitsune_moon": ("aic", "Yoshitsune Benkei Gojo", "Yoshitsune Awaits Benkei", "Utagawa Hiroshige, c. 1840"),
    "yasumasa": ("aic", "Yoshitoshi Yasumasa flute", "Yasumasa", "Tsukioka Yoshitoshi, 1883"),
    "rostam_aim": ("cma", "Rustam Ashkabus", "Rustam Takes Aim", "Shahnama, c. 1425–50", {"crop": [0.12, 0.29, 0.93, 0.61]}),
    "nightingale": ("wel", "Florence Nightingale Scutari", "receiving wounded soldiers", "lithograph, c. 1855"),
    "endurance_ice": ("loc", "Endurance ship ice Shackleton", "Endurance squeezed", "Frank Hurley, 1915"),
}


def get(url, params=None, tries=6):
    for a in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=90)
        except requests.RequestException:
            time.sleep(3 * (a + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            ra = r.headers.get("retry-after")
            time.sleep(min(60.0, float(ra) + 1) if ra and ra.isdigit() else 6 * (a + 1))
            continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"gave up on {url}")


def wiki(title):
    m = wm.commons_info(title, api=wm.ENWIKI)
    if not m:
        raise RuntimeError(f"no such file {title}")
    url = m["url"]
    for w in (1280, 960, 330):
        if m["width"] > w:
            mm = wm.commons_info(title, api=wm.ENWIKI, thumb=w)
            url = mm["thumb"]
            break
    url = url.split("?")[0].replace("://thumb.wikimedia.org/", "://upload.wikimedia.org/")
    data = None
    for a in range(12):                    # Wikimedia rate-limits thumbnails per client: be patient rather than fast
        time.sleep(8 if a == 0 else 25)
        r = requests.get(url, headers=UA, timeout=90)
        if r.status_code == 200:
            data = r.content
            break
        if r.status_code != 429:
            r.raise_for_status()
    if data is None:
        raise RuntimeError(f"still rate-limited: {url}")
    return data, {"title": title[5:], "licence": m["licence"], "creator": m["artist"], "date": m["date"], "page": m["page"],
                  "nonfree": m.get("nonfree", False)}


def loc(q, must):
    j = get("https://www.loc.gov/photos/", {"q": q, "fo": "json", "c": 25}).json()
    for r in j.get("results", []):
        if must.lower() not in (r.get("title") or "").lower():
            continue
        best, bw = None, 0
        for u in r.get("image_url", []):
            w = int(u.split("w=")[-1]) if "w=" in u else 0
            if w >= bw:
                best, bw = u.split("#")[0], w
        if not best:
            continue
        for big in (best.replace("r.jpg", "v.jpg").replace("_150px.jpg", "v.jpg"), best):
            try:
                data = get(big).content
                break
            except Exception:  # noqa: BLE001
                data = None
        if data:
            return data, {"title": r.get("title"), "licence": "Library of Congress, no known restrictions on publication",
                          "date": r.get("date"), "page": r.get("url") or r.get("id")}
    raise RuntimeError(f"no LOC match for {q!r} / {must!r}")


def aic(q, must):
    j = get("https://api.artic.edu/api/v1/artworks/search", {"q": q, "limit": 30,
            "fields": "id,title,image_id,is_public_domain,artist_title,date_display"}).json()
    for a in j["data"]:
        if a.get("is_public_domain") and a.get("image_id") and must.lower() in a["title"].lower():
            data = get(f"https://www.artic.edu/iiif/2/{a['image_id']}/full/1686,/0/default.jpg").content
            return data, {"title": a["title"], "creator": a.get("artist_title"), "date": a.get("date_display"),
                          "licence": "Public domain (CC0), Art Institute of Chicago", "page": f"https://www.artic.edu/artworks/{a['id']}"}
    raise RuntimeError(f"no AIC match for {q!r} / {must!r}")


def cma(q, must):
    j = get("https://openaccess-api.clevelandart.org/api/artworks/", {"q": q, "has_image": 1, "cc0": 1, "limit": 30}).json()
    for a in j.get("data", []):
        ims = a.get("images") or {}
        if must.lower() in (a.get("title") or "").lower() and (ims.get("print") or ims.get("web")):
            data = get((ims.get("print") or ims.get("web"))["url"]).content
            return data, {"title": a.get("title"), "creator": "; ".join(c.get("description", "") for c in a.get("creators", [])),
                          "date": a.get("creation_date"), "licence": "CC0, Cleveland Museum of Art", "page": a.get("url")}
    raise RuntimeError(f"no Cleveland match for {q!r} / {must!r}")


def wel(q, must):
    j = get("https://api.wellcomecollection.org/catalogue/v2/images", {"query": q, "pageSize": 25}).json()
    for a in j.get("results", []):
        src = a.get("source") or {}
        if must.lower() not in (src.get("title") or "").lower():
            continue
        loc_ = (a.get("locations") or [{}])[0]
        lic = (loc_.get("license") or {}).get("id", "")
        if lic not in ("pdm", "cc-0", "cc-by"):
            continue
        base = loc_["url"].replace("/info.json", "")
        data = get(f"{base}/full/1600,/0/default.jpg").content
        return data, {"title": src.get("title"), "licence": f"{lic.upper()}, Wellcome Collection",
                      "page": f"https://wellcomecollection.org/works/{src.get('id', '')}"}
    raise RuntimeError(f"no Wellcome match for {q!r} / {must!r}")


def ghibli(code):
    url = f"https://www.ghibli.jp/gallery/{code}.jpg"
    return get(url).content, {"title": code, "licence": "Studio Ghibli free-use still (www.ghibli.jp/info/013344/)", "page": url}


def save(data, dest, crop=None):
    im = Image.open(BytesIO(data))
    if im.mode in ("I;16", "I;16B", "I"):
        im = im.point(lambda v: v / 256).convert("L")
    if crop:
        x0, y0, x1, y1 = crop
        im = im.crop((int(x0 * im.width), int(y0 * im.height), int(x1 * im.width), int(y1 * im.height)))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        flat = Image.new("RGB", im.size, BG)
        flat.paste(im, mask=im.getchannel("A"))
        im = flat
    im = im.convert("RGB")
    if max(im.size) > 2000:
        im.thumbnail((2000, 2000), Image.LANCZOS)
    im.save(dest, quality=92)
    return im.size


def main(only=None):
    OUT.mkdir(parents=True, exist_ok=True)
    cp = OUT / "credits.json"
    cred = json.loads(cp.read_text()) if cp.exists() else {}
    picks = dict(PICKS)
    picks.update(GHIBLI)
    for pid, (kind, q, must, note, *rest) in sorted(picks.items(), key=lambda kv: kv[1][0] == "wiki"):   # Wikimedia last (slow)
        extra = rest[0] if rest else {}
        if only and pid not in only:
            continue
        dest = OUT / f"{pid}.jpg"
        if dest.exists() and pid in cred:
            continue
        try:
            fn = {"wiki": lambda: wiki(q), "loc": lambda: loc(q, must), "aic": lambda: aic(q, must), "cma": lambda: cma(q, must),
                  "wel": lambda: wel(q, must), "gh": lambda: ghibli(q), "url": lambda: (get(q).content, {k: v for k, v in extra.items() if k != "crop"})}[kind]
            data, meta = fn()
            size = save(data, dest, extra.get("crop"))
            meta.update({"source": kind, "note": note, "local": f"assets/v8/{pid}.jpg", "size": list(size)})
            cred[pid] = meta
            print(f"  ✓ {pid:18s} {size[0]}×{size[1]}  {meta.get('licence', '')[:60]}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"  ✗ {pid:18s} {e}", flush=True)
        cp.write_text(json.dumps(cred, indent=1, ensure_ascii=False))


GHIBLI = {    # id → ("gh", "<code><nnn>", "", note)
    "ashitaka_boar": ("gh", "mononoke003", "", "Princess Mononoke, Hayao Miyazaki, 1997"),
    "san_leap": ("gh", "mononoke015", "", "Princess Mononoke, 1997"),
    "san_sky": ("gh", "mononoke049", "", "Princess Mononoke, 1997"),
    "ashitaka_yakul": ("gh", "mononoke048", "", "Princess Mononoke, 1997"),
    "pazu_doves": ("gh", "laputa006", "", "Castle in the Sky, Hayao Miyazaki, 1986"),
    "pazu_sheeta": ("gh", "laputa034", "", "Castle in the Sky, 1986"),
}

if __name__ == "__main__":
    main(set(sys.argv[1:]) or None)
