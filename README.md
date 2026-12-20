# Kindle reflection dashboard

A calm e-ink dashboard for a jailbroken Kindle (11th gen, 1072 x 1448): clock, Gregorian and Hijri date,
weather, prayer times, a rotating quote, the current book and the next one to read.

The Kindle runs no app. GitHub draws the whole screen every 15 minutes and publishes it with
GitHub Pages; the Kindle downloads `bundle.tar.gz` and shows it. The bundle also holds the clock
pre-drawn for the next 90 minutes, so the Kindle swaps in the right minute without any fonts.

## Change what it shows
Edit `widgets.json` (the GitHub website or app works):
- `layout`: `editorial`, `stoic`, `almanac` or `night`
- `city`: for weather and prayer times, for example `Vancouver, Canada`
- `reading` and `next_reads`: your books
- `show`: switch widgets on or off
- `prayer.method`: Aladhan calculation method (2 = ISNA)

Quotes live in `data/quotes.json`.

## Preview on a computer
    pip install -r requirements.txt
    python render.py --all      # every layout into out/
    python render.py --bundle out/site

Weather: Open-Meteo. Prayer times: Aladhan. Fonts: EB Garamond and Inter (SIL Open Font License).
