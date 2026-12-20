#!/usr/bin/env python3
"""Render the Kindle reflection dashboard as one grayscale PNG.

Usage:
  python render.py                 # uses widgets.json, writes out/dashboard.png
  python render.py --layout night  # override the layout
  python render.py --all           # render every layout into out/ (previews)
  python render.py --no-clock      # leave the clock area blank (the Kindle draws it)
"""
import argparse, datetime as dt, hashlib, json, os, sys
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
W, H = 1072, 1448                       # Kindle 11th gen, portrait, 300 ppi
M = 84                                  # outer margin
FONTS = os.path.join(ROOT, "fonts")

# ---------- fonts ----------
_cache = {}
def font(name, size, style=None):
    key = (name, size, style)
    if key not in _cache:
        f = ImageFont.truetype(os.path.join(FONTS, name), size)
        if style:
            try: f.set_variation_by_name(style)
            except Exception: pass
        _cache[key] = f
    return _cache[key]

def sans(size, style="Regular"): return font("Inter.ttf", size, style)
def serif(size, style="Regular"): return font("EBGaramond.ttf", size, style)
def italic(size, style="Italic"): return font("EBGaramond-Italic.ttf", size, style)

# ---------- data ----------
def load_cfg():
    with open(os.path.join(ROOT, "widgets.json")) as f: return json.load(f)

def load_quotes():
    with open(os.path.join(ROOT, "data", "quotes.json")) as f: return json.load(f)

def pick(seq, now, period_minutes, salt=""):
    """Stable pick that changes every period, never repeats back to back."""
    slot = int(now.timestamp() // (period_minutes * 60))
    h = int(hashlib.sha256(f"{salt}{slot}".encode()).hexdigest(), 16)
    return seq[h % len(seq)]

def hijri(now):
    try:
        from hijridate import Gregorian
        h = Gregorian(now.year, now.month, now.day).to_hijri()
        return f"{h.day} {h.month_name()} {h.year}"
    except Exception:
        return ""


# ---------- live data (cached, with safe fallbacks) ----------
import urllib.request, urllib.parse, time
CACHE = os.path.join(ROOT, "data", "cache.json")

def _cache_get(key, max_age):
    try:
        c = json.load(open(CACHE))
        e = c.get(key)
        if e and time.time() - e["t"] < max_age: return e["v"]
    except Exception: pass
    return None

def _cache_put(key, v):
    try: c = json.load(open(CACHE))
    except Exception: c = {}
    c[key] = {"t": time.time(), "v": v}
    json.dump(c, open(CACHE, "w"))

def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kindle-dashboard"})
    with urllib.request.urlopen(req, timeout=20) as r: return json.load(r)

def place(cfg):
    city = (cfg.get("city") or "").strip()
    if not city: return None
    hit = _cache_get("geo:" + city, 30 * 86400)
    if hit: return hit
    try:
        q = urllib.parse.urlencode({"name": city.split(",")[0], "count": 5})
        res = _get_json("https://geocoding-api.open-meteo.com/v1/search?" + q).get("results") or []
        want = [p.strip().lower() for p in city.split(",")[1:]]
        best = next((r for r in res if all(w in (r.get("country", "") + " " + r.get("admin1", "")).lower() for w in want)), res[0] if res else None)
        if best:
            v = {"lat": best["latitude"], "lon": best["longitude"], "name": best["name"]}
            _cache_put("geo:" + city, v); return v
    except Exception: pass
    return None

WMO = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
       66: "Freezing rain", 67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
       80: "Showers", 81: "Showers", 82: "Heavy showers", 85: "Snow showers", 86: "Snow showers",
       95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm"}

SAMPLE_WEATHER = {"temp": 7, "text": "Light rain", "hi": 9, "lo": 3, "note": "Rain easing from 21:00", "sample": True}
SAMPLE_PRAYER = {"Fajr": "06:18", "Dhuhr": "12:09", "Asr": "13:52", "Maghrib": "16:17", "Isha": "17:58", "sample": True}

def weather(cfg, now):
    p = place(cfg)
    if not p: return SAMPLE_WEATHER
    key = f"wx:{p['lat']},{p['lon']}"
    v = _cache_get(key, 25 * 60)
    if v: return v
    try:
        q = urllib.parse.urlencode({"latitude": p["lat"], "longitude": p["lon"], "timezone": cfg.get("timezone", "auto"),
             "current": "temperature_2m,weather_code", "daily": "temperature_2m_max,temperature_2m_min",
             "hourly": "precipitation_probability", "forecast_days": 2})
        j = _get_json("https://api.open-meteo.com/v1/forecast?" + q)
        hrs = j["hourly"]["time"]; pp = j["hourly"]["precipitation_probability"]
        nowh = now.strftime("%Y-%m-%dT%H:00")
        i0 = hrs.index(nowh) if nowh in hrs else 0
        nxt = list(zip(hrs[i0:i0 + 12], pp[i0:i0 + 12]))
        wet = [t for t, x in nxt if (x or 0) >= 50]
        if wet and wet[0] != nowh: note = "Rain likely from " + dt.datetime.fromisoformat(wet[0]).strftime("%H:%M")
        elif wet: note = "Rain likely for the next hours"
        else: note = "Dry for the next 12 hours"
        v = {"temp": round(j["current"]["temperature_2m"]), "text": WMO.get(j["current"]["weather_code"], ""),
             "hi": round(j["daily"]["temperature_2m_max"][0]), "lo": round(j["daily"]["temperature_2m_min"][0]), "note": note}
        _cache_put(key, v); return v
    except Exception:
        return _cache_get(key, 7 * 86400) or SAMPLE_WEATHER

def prayer(cfg, pcfg, now):
    p = place(cfg)
    if not p: return SAMPLE_PRAYER
    key = f"pr:{p['lat']},{p['lon']}:{now:%Y-%m-%d}:{pcfg.get('method', 2)}"
    v = _cache_get(key, 2 * 86400)
    if v: return v
    try:
        q = urllib.parse.urlencode({"latitude": p["lat"], "longitude": p["lon"], "method": pcfg.get("method", 2)})
        t = _get_json(f"https://api.aladhan.com/v1/timings/{now:%d-%m-%Y}?" + q)["data"]["timings"]
        v = {k: t[k][:5] for k in ["Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"]}
        _cache_put(key, v); return v
    except Exception:
        return SAMPLE_PRAYER

# ---------- drawing helpers ----------
def tw(d, text, f): return d.textlength(text, font=f)

def tracked(d, xy, text, f, fill, spacing=0.14, anchor="l"):
    """Letter spaced small caps style label. anchor l, m or r on x."""
    gap = f.size * spacing
    total = sum(tw(d, c, f) for c in text) + gap * (len(text) - 1)
    x, y = xy
    if anchor == "m": x -= total / 2
    elif anchor == "r": x -= total
    for c in text:
        d.text((x, y), c, font=f, fill=fill)
        x += tw(d, c, f) + gap
    return total

def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if tw(d, t, f) <= width: cur = t
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    return lines

def fit_quote(d, text, width, max_h, sizes, face=italic, lh=1.32):
    """Largest size whose wrapped text fits the box."""
    for s in sizes:
        f = face(s)
        lines = wrap(d, text, f, width)
        if len(lines) * s * lh <= max_h: return f, lines, s * lh
    f = face(sizes[-1]); return f, wrap(d, text, f, width), sizes[-1] * lh

def fit_line(d, text, face, sizes, width):
    for sz in sizes:
        f = face(sz)
        if tw(d, text, f) <= width: return f
    return face(sizes[-1])

def hline(d, y, x0=M, x1=W - M, fill=0, width=2): d.line([(x0, y), (x1, y)], fill=fill, width=width)

def progress(d, x, y, w, pct, fg=0, bg=215, h=10):
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=bg)
    if pct > 0: d.rounded_rectangle([x, y, x + max(h, w * pct / 100), y + h], radius=h // 2, fill=fg)

def clock_text(now): return now.strftime("%H:%M")

# ---------- shared blocks ----------
def block_reading(d, x, y, w, cfg, ink, mute, bar_bg):
    r = cfg["reading"]
    tracked(d, (x, y), "READING", sans(22, "SemiBold"), mute)
    pct = f'{r.get("progress", 0)}%'
    d.text((x + w, y), pct, font=sans(22, "Medium"), fill=mute, anchor="ra")
    d.text((x, y + 40), r["title"], font=fit_line(d, r["title"], lambda z: serif(z, "Medium"), [46, 42, 38, 34, 30], w), fill=ink)
    d.text((x, y + 98), r["author"], font=sans(26), fill=mute)
    progress(d, x, y + 146, w, r.get("progress", 0), fg=ink, bg=bar_bg)

def block_next(d, x, y, w, nxt, ink, mute):
    tracked(d, (x, y), "UP NEXT", sans(22, "SemiBold"), mute)
    d.text((x, y + 40), nxt["title"], font=fit_line(d, nxt["title"], lambda z: serif(z, "Medium"), [40, 36, 33, 30, 27], w), fill=ink)
    d.text((x, y + 92), nxt["author"], font=sans(24), fill=mute)
    lines = wrap(d, nxt["why"], italic(30), w)
    for i, ln in enumerate(lines[:2]): d.text((x, y + 132 + i * 38), ln, font=italic(30), fill=ink)

# ---------- layouts ----------
def layout_stoic(img, d, c):
    ink, mute, bar = 0, 96, 215
    y = M - 8
    tracked(d, (M, y), c["now"].strftime("%A  ·  %-d %B").upper(), sans(24, "SemiBold"), ink)
    if c["hijri"]: tracked(d, (W - M, y), c["hijri"].upper(), sans(24, "Medium"), mute, anchor="r")
    hline(d, y + 52, width=3)
    # clock
    if c["draw_clock"]:
        d.text((W / 2, 210), clock_text(c["now"]), font=sans(270, "SemiBold"), fill=ink, anchor="mt")
    c["clock_box"] = (M, 190, W - M, 500)
    # quote
    q = c["quote"]; top, bottom = 540, 1080
    f, lines, lh = fit_quote(d, q["text"], W - 2 * M - 40, 400, [80, 72, 64, 58, 52, 46, 41, 37])
    block_h = len(lines) * lh + 70            # text + author line
    ty = top + (bottom - top - block_h) / 2 + 30
    d.text((W / 2, ty - 70), "\u201C", font=serif(120), fill=170, anchor="mt")
    for ln in lines:
        d.text((W / 2, ty), ln, font=f, fill=ink, anchor="mt"); ty += lh
    tracked(d, (W / 2, ty + 26), q["author"].upper(), sans(24, "SemiBold"), mute, anchor="m")
    # bottom
    hline(d, 1110, width=2, fill=180)
    colw = (W - 2 * M - 64) // 2
    block_reading(d, M, 1146, colw, c["cfg"], ink, mute, bar)
    block_next(d, M + colw + 64, 1146, colw, c["next"], ink, mute)
    d.line([(W / 2, 1146), (W / 2, 1340)], fill=200, width=2)

def layout_almanac(img, d, c):
    ink, mute, bar = 0, 96, 215
    # masthead
    d.text((M, M - 14), c["now"].strftime("%A"), font=serif(84, "SemiBold"), fill=ink)
    d.text((M, M + 82), c["now"].strftime("%-d %B %Y"), font=serif(40), fill=mute)
    if c["hijri"]:
        d.text((W - M, M + 2), "هـ", font=sans(1), fill=255)  # spacer, keeps anchor math simple
        tracked(d, (W - M, M + 20), "HIJRI", sans(20, "SemiBold"), mute, anchor="r")
        d.text((W - M, M + 52), c["hijri"], font=serif(38, "Medium"), fill=ink, anchor="ra")
    hline(d, 228, width=3)
    # clock row
    if c["draw_clock"]:
        d.text((M - 6, 250), clock_text(c["now"]), font=sans(230, "Bold"), fill=ink)
    c["clock_box"] = (M, 240, W - M, 500)
    hline(d, 520, width=2, fill=180)
    # quote with side rule
    q = c["quote"]; band_top, band_bot = 548, 912
    f, lines, lh = fit_quote(d, q["text"], W - 2 * M - 48, 270, [68, 60, 54, 48, 44, 40, 36])
    block_h = len(lines) * lh + 56
    ty = band_top + (band_bot - band_top - block_h) / 2
    d.rectangle([M, ty + 6, M + 7, ty + block_h - 6], fill=ink)
    for ln in lines: d.text((M + 40, ty), ln, font=f, fill=ink); ty += lh
    d.text((M + 40, ty + 12), "\u2014 " + q["author"], font=sans(26, "Medium"), fill=mute)
    # 2x2 cards
    gy, gx = 940, M; cw = (W - 2 * M - 40) // 2; ch = 200
    boxes = [(gx, gy), (gx + cw + 40, gy), (gx, gy + ch + 36), (gx + cw + 40, gy + ch + 36)]
    for (bx, by) in boxes: d.rounded_rectangle([bx, by, bx + cw, by + ch], radius=18, outline=200, width=2)
    p = 26
    block_reading(d, boxes[0][0] + p, boxes[0][1] + p, cw - 2 * p, c["cfg"], ink, mute, bar)
    n = c["next"]; bx, by = boxes[1]
    tracked(d, (bx + p, by + p), "UP NEXT", sans(22, "SemiBold"), mute)
    d.text((bx + p, by + p + 40), n["title"], font=fit_line(d, n["title"], lambda z: serif(z, "Medium"), [38, 34, 31, 28, 26], cw - 2 * p), fill=ink)
    d.text((bx + p, by + p + 90), n["author"], font=sans(24), fill=mute)
    hd = c["hadith"]; bx, by = boxes[2]
    tracked(d, (bx + p, by + p), "HADITH", sans(22, "SemiBold"), mute)
    hf, hl, hlh = fit_quote(d, hd["text"], cw - 2 * p, ch - 2 * p - 40, [32, 29, 26, 24, 22])
    ty = by + p + 38
    for ln in hl: d.text((bx + p, ty), ln, font=hf, fill=ink); ty += hlh
    bx, by = boxes[3]
    tracked(d, (bx + p, by + p), "THIS WEEK", sans(22, "SemiBold"), mute)
    days = [(c["now"] + dt.timedelta(days=i)) for i in range(7)]
    cx = bx + p; step = (cw - 2 * p) / 7
    for i, day in enumerate(days):
        x = cx + step * i + step / 2
        d.text((x, by + p + 52), day.strftime("%a")[0], font=sans(24, "SemiBold" if i == 0 else "Regular"), fill=ink if i == 0 else mute, anchor="mt")
        if i == 0: d.ellipse([x - 26, by + p + 92, x + 26, by + p + 144], fill=ink)
        d.text((x, by + p + 118), str(day.day), font=sans(28, "SemiBold"), fill=255 if i == 0 else ink, anchor="mm")

def layout_editorial(img, d, c):
    ink, mute, bar = 0, 96, 215
    cfg = c["cfg"]
    d.text((W / 2, M - 24), "The Evening Reader", font=serif(76, "SemiBold"), fill=ink, anchor="mt")
    y = M + 74
    hline(d, y, width=4); hline(d, y + 10, width=1)
    meta_y = y + 24
    d.text((M, meta_y), c["now"].strftime("%A, %-d %B %Y"), font=serif(30, "Medium"), fill=ink)
    d.text((W - M, meta_y), c["hijri"], font=serif(30, "Medium"), fill=ink, anchor="ra")
    tracked(d, (W / 2, meta_y + 8), f'NO. {c["now"].timetuple().tm_yday}', sans(20, "SemiBold"), mute, anchor="m")
    hline(d, meta_y + 54, width=1)
    # clock
    if c["draw_clock"]:
        d.text((W / 2, 282), clock_text(c["now"]), font=serif(212, "Medium"), fill=ink, anchor="mt")
    c["clock_box"] = (M, 262, W - M, 500)
    y = 512
    # weather line
    if c.get("weather"):
        wx = c["weather"]
        hline(d, y, width=1)
        tracked(d, (M, y + 22), "WEATHER", sans(20, "SemiBold"), mute)
        d.text((M, y + 54), f'{wx["temp"]}°', font=serif(64, "Medium"), fill=ink)
        tx = M + tw(d, f'{wx["temp"]}°', serif(64, "Medium")) + 22
        d.text((tx, y + 60), wx["text"], font=serif(34, "Medium"), fill=ink)
        d.text((tx, y + 102), f'High {wx["hi"]}°  ·  Low {wx["lo"]}°  ·  {wx["note"]}', font=sans(24), fill=mute)
        y += 150
    # prayer row
    if c.get("prayer"):
        pt = c["prayer"]; names = ["Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"]
        hline(d, y, width=1)
        nowhm = c["now"].strftime("%H:%M")
        nxt = next((n for n in names if pt[n] > nowhm), "Fajr")
        tracked(d, (M, y + 22), "PRAYER", sans(20, "SemiBold"), mute)
        tracked(d, (W - M, y + 22), f"NEXT  {nxt.upper()}  {pt[nxt]}", sans(20, "SemiBold"), ink, anchor="r")
        colw = (W - 2 * M) / 5
        for i, n in enumerate(names):
            cx = M + colw * i + colw / 2; top = y + 60
            if n == nxt:
                d.rounded_rectangle([cx - colw / 2 + 6, top - 6, cx + colw / 2 - 6, top + 92], radius=12, fill=ink)
            fg = 255 if n == nxt else ink; mg = 255 if n == nxt else mute
            tracked(d, (cx, top + 6), n.upper(), sans(19, "SemiBold"), mg, spacing=0.1, anchor="m")
            d.text((cx, top + 36), pt[n], font=serif(40, "Medium"), fill=fg, anchor="mt")
        y += 172
    hline(d, y, width=1)
    # thought for the evening
    hr = c["now"].hour; part = "MORNING" if 4 <= hr < 12 else ("DAY" if hr < 17 else "EVENING")
    tracked(d, (W / 2, y + 26), f"THOUGHT FOR THE {part}", sans(20, "SemiBold"), mute, anchor="m")
    q = c["quote"]; band_top, band_bot = y + 64, 1092
    f, lines, lh = fit_quote(d, q["text"], W - 2 * M - 30, band_bot - band_top - 60, [64, 58, 52, 48, 44, 40, 36, 33, 30], face=serif)
    block_h = len(lines) * lh + 56
    ty = band_top + (band_bot - band_top - block_h) / 2
    for ln in lines:
        d.text((W / 2, ty), ln, font=f, fill=ink, anchor="mt"); ty += lh
    tracked(d, (W / 2, ty + 20), q["author"].upper(), sans(21, "SemiBold"), mute, anchor="m")
    hline(d, 1112, width=4); hline(d, 1122, width=1)
    colw = (W - 2 * M - 64) // 2
    block_reading(d, M, 1150, colw, cfg, ink, mute, bar)
    block_next(d, M + colw + 64, 1150, colw, c["next"], ink, mute)
    d.line([(W / 2, 1150), (W / 2, 1340)], fill=ink, width=1)

def layout_night(img, d, c):
    d.rectangle([0, 0, W, H], fill=0)
    ink, mute, bar = 255, 150, 70
    if c["draw_clock"]:
        d.text((W / 2, 150), clock_text(c["now"]), font=sans(290, "Light"), fill=ink, anchor="mt")
    c["clock_box"] = (M, 130, W - M, 460)
    tracked(d, (W / 2, 500), c["now"].strftime("%A  ·  %-d %B").upper(), sans(26, "Medium"), mute, anchor="m")
    if c["hijri"]: tracked(d, (W / 2, 546), c["hijri"].upper(), sans(22, "Regular"), mute, anchor="m")
    q = c["quote"]; top, bottom = 660, 1130
    f, lines, lh = fit_quote(d, q["text"], W - 2 * M - 40, bottom - top - 60, [60, 54, 48, 44, 40, 36])
    ty = top + (bottom - top - 60 - len(lines) * lh) / 2
    for ln in lines: d.text((W / 2, ty), ln, font=f, fill=ink, anchor="mt"); ty += lh
    tracked(d, (W / 2, ty + 26), q["author"].upper(), sans(22, "Medium"), mute, anchor="m")
    r = c["cfg"]["reading"]
    d.line([(W / 2 - 40, 1230), (W / 2 + 40, 1230)], fill=90, width=2)
    d.text((W / 2, 1262), f'{r["title"]}  ·  {r["author"]}', font=serif(36, "Medium"), fill=ink, anchor="mt")
    progress(d, W / 2 - 180, 1320, 360, r.get("progress", 0), fg=ink, bg=bar, h=8)

LAYOUTS = {"stoic": layout_stoic, "almanac": layout_almanac, "editorial": layout_editorial, "night": layout_night}

def render(layout=None, draw_clock=True, now=None):
    cfg = load_cfg()
    tz = ZoneInfo(cfg.get("timezone", "UTC"))
    now = now or dt.datetime.now(tz)
    quotes = load_quotes()
    general = [q for q in quotes if "Muhammad" not in q["author"]] or quotes
    hadiths = [q for q in quotes if "Muhammad" in q["author"]] or quotes
    c = {
        "cfg": cfg, "now": now, "draw_clock": draw_clock,
        "hijri": hijri(now) if cfg["show"].get("hijri") else "",
        "quote": ({"text": os.environ["DASH_QUOTE"], "author": os.environ.get("DASH_AUTHOR", "Marcus Aurelius")} if os.environ.get("DASH_QUOTE") else pick(general, now, 60, "q")),
        "hadith": pick(hadiths, now, 1440, "h"),
        "next": pick(cfg["next_reads"], now, 1440, "n"),
        "weather": weather(cfg, now) if cfg["show"].get("weather") else None,
        "prayer": prayer(cfg, cfg.get("prayer", {}), now) if cfg["show"].get("prayer") else None,
    }
    name = layout or cfg.get("layout", "stoic")
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    LAYOUTS[name](img, d, c)
    # 16 grey levels, as the e-ink panel shows them
    img = img.point(lambda v: int(round(v / 17)) * 17)
    return img, c


def bundle(outdir, minutes=90):
    """Site for the Kindle: dash.png, one clock crop per upcoming minute, manifest."""
    import tarfile, shutil
    os.makedirs(os.path.join(outdir, "clock"), exist_ok=True)
    cfg = load_cfg(); tz = ZoneInfo(cfg.get("timezone", "UTC"))
    now = dt.datetime.now(tz).replace(second=0, microsecond=0)
    img, c = render(draw_clock=True, now=now)
    img.save(os.path.join(outdir, "dash.png"), optimize=True)
    x0, y0, x1, y1 = c["clock_box"]
    for i in range(minutes):
        t = now + dt.timedelta(minutes=i)
        frame, _ = render(draw_clock=True, now=t)
        frame.crop((x0, y0, x1, y1)).save(os.path.join(outdir, "clock", t.strftime("%H%M") + ".png"), optimize=True)
    with open(os.path.join(outdir, "manifest.txt"), "w") as f:
        f.write(f"generated={now:%Y-%m-%dT%H:%M}\nclock_x={x0}\nclock_y={y0}\nminutes={minutes}\n")
    with tarfile.open(os.path.join(outdir, "bundle.tar.gz"), "w:gz") as tar:
        for name in ["dash.png", "manifest.txt", "clock"]:
            tar.add(os.path.join(outdir, name), arcname=name)
    print("bundle written to", outdir)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--no-clock", action="store_true")
    ap.add_argument("--bundle")
    a = ap.parse_args()
    if a.bundle: bundle(a.bundle); sys.exit(0)
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    names = LAYOUTS if a.all else [a.layout or load_cfg().get("layout", "stoic")]
    for n in names:
        img, c = render(n, draw_clock=not a.no_clock)
        p = os.path.join(ROOT, "out", f"{n}.png" if a.all else "dashboard.png")
        img.save(p, optimize=True); print("wrote", p)
