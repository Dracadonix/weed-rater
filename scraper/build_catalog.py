#!/usr/bin/env python3
"""Weed Rater catalog scraper.

Pulls public, openly licensed cannabis datasets from GitHub, cleans the strain
and company names, merges duplicates, and writes one compact catalog.json that
the website loads for its search boxes.

Sources (both MIT licensed):
  - kushyapp/cannabis-dataset         ~9.5k strains (type, effects, flavours, breeder)
                                       ~1.8k brands (dispensary / product companies)
  - Shannon-Goddard/cannabis-intelligence-database
                                       ~15.7k strains scraped from seed banks in 2025
                                       (breeder, THC, flavours, effects)

Usage:
  python3 scraper/build_catalog.py --out data/catalog.json

Needs only Python 3.9+ and git. Re-run any time to refresh the catalog, then
commit data/catalog.json (the GitHub Action does this monthly).
"""
import argparse, csv, json, os, re, subprocess, sys
from collections import defaultdict

SOURCES = {
    "kushy": "https://github.com/kushyapp/cannabis-dataset",
    "cid": "https://github.com/Shannon-Goddard/cannabis-intelligence-database",
}

csv.field_size_limit(10**8)


def fetch(cache, name, url):
    dest = os.path.join(cache, name)
    if os.path.isdir(os.path.join(dest, ".git")):
        subprocess.run(["git", "-C", dest, "pull", "-q", "--depth", "1"], check=False)
    else:
        env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
        subprocess.run(["git", "clone", "-q", "--depth", "1", url, dest], check=True, env=env)
    return dest


def find(root, pattern):
    rx = re.compile(pattern, re.I)
    for d, _, files in os.walk(root):
        if "/." in d or "TRASH" in d:
            continue
        for f in sorted(files):
            if rx.search(f):
                return os.path.join(d, f)
    raise FileNotFoundError(f"{pattern} not found in {root}")


def rows(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        yield from csv.DictReader(fh)


def fix_text(s):
    s = (s or "").strip()
    if s.upper() == "NULL":
        return ""
    try:  # repair text that was UTF-8 decoded as cp1252 (e.g. "Doctorâs")
        s = s.encode("cp1252").decode("utf-8")
    except (UnicodeError, UnicodeDecodeError):
        pass
    return re.sub(r"\s+", " ", s).strip()


JUNK_COMPANY = {"", "their", "the", "our", "unknown", "unknown breeder", "n/a", "na", "none", "various"}

# Seed-shop words that get glued onto strain names
NOISE = re.compile(
    r"\b(strain|seeds?|feminized|feminised|fem|f|photo(period)?|auto(flower(ing)?)?|regular|reg|"
    r"limited|edition|cannabis|\d+\s*-?\s*(pk|pack|packs?)|pk|pack|s1|x\d+)\b\.?",
    re.I,
)


def clean_strain(name, company=""):
    n = fix_text(name)
    if company and not re.match(r"^\s*[&x+]\s", re.sub(re.escape(company), " ", n, flags=re.I).strip() + " ", re.I):
        n = re.sub(re.escape(company), " ", n, flags=re.I)
        first = company.split()[0]
        if len(first) > 3:
            n = re.sub(r"^" + re.escape(first) + r"\b", " ", n, flags=re.I)
    n = re.sub(r"\s+-\s+.*$", "", n)  # "Sweet 16 - Happy Valley Genetics"
    n = NOISE.sub(" ", n)
    n = re.sub(r"\s+\d$", "", n.strip())  # "Grape Og 2" listing duplicates
    n = re.sub(r"\s+", " ", n).strip(" -,/")
    return n


def clean_company(name):
    c = fix_text(name)
    c = re.sub(r"\s*\((powered by|uk|usa|us)[^)]*\)", "", c, flags=re.I).strip()
    return "" if c.lower() in JUNK_COMPANY or len(c) < 3 else c


def key(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def split_list(s):
    s = fix_text(s)
    if not s:
        return []
    s = s.strip("[]")
    parts = [p.strip(" '\"").strip() for p in re.split(r"[,;]", s)]
    return [p.title() for p in parts if 2 < len(p) < 20 and " " not in p.strip()]


def to_num(s):
    try:
        v = float(fix_text(s))
    except ValueError:
        return None
    if v > 100:  # kushy stores 2300 for 23.00 %
        v /= 100
    return round(v, 1) if 0 < v <= 40 else None


def build(cache):
    strains = {}
    companies = {}

    def company(name, kind, loc=""):
        c = clean_company(name)
        if not c:
            return ""
        k = key(c)
        cur = companies.setdefault(k, {"n": c, "k": set(), "l": ""})
        cur["k"].add(kind)
        if loc and not cur["l"]:
            cur["l"] = loc
        return cur["n"]

    def strain(name, typ="", thc=None, breeder="", effects=(), flavors=()):
        if not name or len(name) < 2 or len(name) > 60 or not re.search(r"[a-z]", name, re.I):
            return
        k = key(name)
        s = strains.setdefault(k, {"n": name, "t": "", "thc": None, "b": [], "e": [], "f": []})
        if typ and not s["t"]:
            s["t"] = typ
        if thc and not s["thc"]:
            s["thc"] = thc
        if breeder and breeder not in s["b"]:
            s["b"].append(breeder)
        for f, src in (("e", effects), ("f", flavors)):
            for v in src:
                if v not in s[f] and len(s[f]) < 6:
                    s[f].append(v)

    # Kushy
    kdir = fetch(cache, "kushy", SOURCES["kushy"])
    for r in rows(find(kdir, r"^brands-.*\.csv$")):
        cats = [c.strip() for c in fix_text(r["category"]).split(",") if c.strip()]
        company(r["name"], (cats[0] if cats else "Brand"), fix_text(r["location"]))
    for r in rows(find(kdir, r"^strains-.*\.csv$")):
        b = company(r["breeder"], "Breeder")
        t = fix_text(r["type"]).title()
        strain(clean_strain(r["name"]), t if t in ("Indica", "Sativa", "Hybrid") else "",
               to_num(r["thc"]), b, split_list(r["effects"]), split_list(r["flavor"]))

    # Cannabis Intelligence Database
    cdir = fetch(cache, "cid", SOURCES["cid"])
    for r in rows(find(cdir, r"Strains.*Final\.csv$")):
        b = company(r["breeder_name"], "Breeder")
        sat = to_num(r["sativa_percentage"])
        t = "" if sat is None else ("Sativa" if sat >= 65 else "Indica" if sat <= 35 else "Hybrid")
        strain(clean_strain(r["strain_name"], b), t, to_num(r["thc_max"]) or to_num(r["thc_min"]), b,
               split_list(r["effects"]), split_list(r["flavors"]))

    out_s = sorted(strains.values(), key=lambda s: s["n"].lower())
    out_c = sorted(companies.values(), key=lambda c: c["n"].lower())
    return {
        "v": 1,
        "sources": list(SOURCES.values()),
        # compact rows: [name, type, thc, breeders, effects, flavours]
        "strains": [[s["n"], s["t"], s["thc"], s["b"][:3], s["e"], s["f"]] for s in out_s],
        # [name, kinds, location]
        "companies": [[c["n"], sorted(c["k"]), c["l"]] for c in out_c],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="catalog.json")
    ap.add_argument("--cache", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache"))
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    cat = build(a.cache)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(cat, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(cat['strains'])} strains, {len(cat['companies'])} companies -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
