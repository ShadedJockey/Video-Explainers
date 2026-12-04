"""Draft 6 images: named works for the new beats, with licences recorded at download time.

    python tools/harvest_v6.py        → assets/v6/<role>.jpg + draft6/asset_credits.json, contact sheet draft6/build/assets_v6.jpg
"""
import json
import sys
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageOps

sys.path.insert(0, str(Path(__file__).parent))
import wm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "v6"
D6 = ROOT / "draft6"
UA = {"User-Agent": "HeroArchetypesExplainer/1.0 (educational video build)"}

COMMONS = {   # role: (file title, api, short title)
    "knight_manesse": ("Codex Manesse Hartmann von Aue.jpg", wm.COMMONS, "Hartmann von Aue as a knight, Codex Manesse (Zurich, c. 1305–1315)"),
    "moon_melies": ("Le voyage dans la lune drawing.jpg", wm.COMMONS, "Georges Méliès, drawing for A Trip to the Moon (1902)"),
    "zhang_heng": ("EastHanSeismograph.JPG", wm.COMMONS, "Replica of Zhang Heng's seismoscope (China, 132 CE)"),
    "hevelius": ("Hevelius Selenographia frontispiece.png", wm.COMMONS, "Frontispiece of Hevelius, Selenographia (1647): Ibn al-Haytham and Galileo"),
    "john_snow": ("John_Snow.jpg", wm.ENWIKI, "John Snow, photograph, 1856"),
}
WELLCOME = {  # role: (image id, short title)
    "snow_map": ("d4gnqhwy", "John Snow's map of cholera deaths around the Broad Street pump (1854)"),
    "pump_water": ("kv4bbupc", "Water from the pump in Broad Street, Golden Square, London"),
    "pump_1791": ("tuu6scna", "A water pump near Bishopsgate Street, etching, 1791"),
    "monster_soup": ("dg7q7nwq", "Monster Soup: a drop of Thames water under the microscope (William Heath, 1828)"),
    "marie_curie": ("sy4kf46z", "Marie Curie, photograph"),
    "galileo": ("uvvmqzwt", "Galileo Galilei, after the portrait by J. Sustermans"),
    "avicenna": ("spsjrsq3", "Avicenna (Ibn Sina), detail from a manuscript of the Canon of Medicine"),
    "hippocrates": ("gzhakpm2", "Hippocrates, line engraving"),
}


CLEVELAND = {  # role: (artwork id, short title)
    "bahram_dragon": (123434, "Bahram Gur slays a dragon, from a Shahnama (Book of Kings) of Firdausi"),
}
AIC = {        # role: (artwork id, short title)
    "earth_spider": (197085, "The Earth Spider Slain by the Brave Samurai Watanabe no Tsuna, woodblock print, Japan, c. 1800–1810"),
    "nitta_shiro": (11229, "Utagawa Kuniyoshi, Nitta Shirō, from Heroes for the Twelve Animals of the Zodiac, woodblock print, Japan"),
}
LOCAL = {      # role: (already-downloaded file with its recorded credit, short title)
    "perseus": ("assets/v4/cand/wellcome_tb6z5fcw.jpg", "draft4/candidates.json", "wellcome_tb6z5fcw",
                "Perseus rescuing Andromeda from a sea-monster, engraving by L. Cars after F. Lemoine, 1728"),
}


def get(url, **kw):
    r = requests.get(url, headers=UA, timeout=90, **kw)
    r.raise_for_status()
    return r


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cp = D6 / "asset_credits.json"
    cred = json.loads(cp.read_text()) if cp.exists() else {}
    for role, (iid, short) in WELLCOME.items():
        if role in cred and (OUT / f"{role}.jpg").exists():
            continue
        try:
            j = get(f"https://api.wellcomecollection.org/catalogue/v2/images/{iid}").json()
            loc = j["locations"][0]
            base = loc["url"].replace("/info.json", "")
            img = None
            for w in ("1600,", "1200,", "full"):
                try:
                    img = get(f"{base}/full/{w}/0/default.jpg")
                    break
                except Exception:
                    continue
            (OUT / f"{role}.jpg").write_bytes(img.content)
            lic = loc.get("license", {}).get("label") or loc.get("license", {}).get("id")
            cred[role] = {"title": short, "licence": f"{lic} (Wellcome Collection)",
                          "page": f"https://wellcomecollection.org/works/{j.get('source', {}).get('id', '')}", "local": f"assets/v6/{role}.jpg"}
            print("  ✓", role, lic)
        except Exception as e:
            print("  ✗", role, e)
    for role, (aid, short) in CLEVELAND.items():
        if role in cred and (OUT / f"{role}.jpg").exists():
            continue
        try:
            j = get(f"https://openaccess-api.clevelandart.org/api/artworks/{aid}").json()["data"]
            img = get(j["images"]["web"]["url"])
            (OUT / f"{role}.jpg").write_bytes(img.content)
            cred[role] = {"title": short, "licence": "CC0 (Cleveland Museum of Art)", "page": j.get("url"), "local": f"assets/v6/{role}.jpg"}
            print("  ✓", role)
        except Exception as e:
            print("  ✗", role, e)
    for role, (aid, short) in AIC.items():
        if role in cred and (OUT / f"{role}.jpg").exists():
            continue
        try:
            j = get(f"https://api.artic.edu/api/v1/artworks/{aid}?fields=id,title,image_id,is_public_domain,artist_title,date_display").json()["data"]
            if not j.get("is_public_domain"):
                raise RuntimeError("not public domain")
            img = get(f"https://www.artic.edu/iiif/2/{j['image_id']}/full/1200,/0/default.jpg")
            (OUT / f"{role}.jpg").write_bytes(img.content)
            cred[role] = {"title": short, "licence": "Public domain (Art Institute of Chicago)", "page": f"https://www.artic.edu/artworks/{aid}",
                          "local": f"assets/v6/{role}.jpg"}
            print("  ✓", role)
        except Exception as e:
            print("  ✗", role, e)
    for role, (src, credfile, key, short) in LOCAL.items():
        c = json.loads((ROOT / credfile).read_text()).get(key, {})
        Image.open(ROOT / src).convert("RGB").save(OUT / f"{role}.jpg", quality=92)
        cred[role] = {"title": short, "licence": c.get("licence", ""), "page": c.get("page", ""), "local": f"assets/v6/{role}.jpg"}
    cp.write_text(json.dumps(cred, indent=1, ensure_ascii=False))
    for role, (title, api, short) in COMMONS.items():
        if role in cred and (OUT / f"{role}.jpg").exists():
            continue
        try:
            i = wm.commons_info(title, api=api, thumb=1600)
            url = i["thumb"] if i.get("thumb") and i["width"] > 1600 else i["url"]
            raw = OUT / f"_{role}"
            wm.download(url, raw)
            Image.open(raw).convert("RGB").save(OUT / f"{role}.jpg", quality=92)
            raw.unlink()
            cred[role] = {"title": short, "file": i["title"], "licence": i["licence"], "artist": i["artist"], "date": i["date"],
                          "page": i["page"], "local": f"assets/v6/{role}.jpg"}
            print("  ✓", role, i["licence"])
        except Exception as e:
            print("  ✗", role, e)
    cp.write_text(json.dumps(cred, indent=1, ensure_ascii=False))
    # contact sheet
    (D6 / "build").mkdir(parents=True, exist_ok=True)
    roles = sorted(cred)
    tw, th = 300, 300
    sheet = Image.new("RGB", (6 * tw, ((len(roles) + 5) // 6) * (th + 26)), (25, 25, 25))
    d = ImageDraw.Draw(sheet)
    for n, r in enumerate(roles):
        im = ImageOps.contain(Image.open(ROOT / cred[r]["local"]).convert("RGB"), (tw - 8, th - 8))
        x, y = (n % 6) * tw, (n // 6) * (th + 26)
        sheet.paste(im, (x + 4, y + 4))
        d.text((x + 4, y + th + 4), f"{r} {im.size}", fill=(255, 230, 120))
    sheet.save(D6 / "build" / "assets_v6.jpg", quality=85)
    print("sheet → draft6/build/assets_v6.jpg")


if __name__ == "__main__":
    main()
