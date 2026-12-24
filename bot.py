import os, re, json, textwrap, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
import requests
from PIL import Image, ImageDraw, ImageFont

FEEDS = [(lg, src, url) for lg in ("nfl", "nba", "mlb") for src, url in (
    ("ESPN", f"https://www.espn.com/espn/rss/{lg}/news"),
    ("CBS Sports", f"https://www.cbssports.com/rss/headlines/{lg}/"),
    ("Yahoo Sports", f"https://sports.yahoo.com/{lg}/rss/"),
)] + [
    ("nfl", "ProFootballTalk", "https://profootballtalk.nbcsports.com/feed/"),
    ("nfl", "Pro Football Rumors", "https://www.profootballrumors.com/feed"),
    ("nba", "Hoops Rumors", "https://www.hoopsrumors.com/feed"),
    ("mlb", "MLB.com", "https://www.mlb.com/feeds/news/rss.xml"),
    ("mlb", "MLB Trade Rumors", "https://www.mlbtraderumors.com/feed"),
]
COLORS = {"nfl": "#013369", "nba": "#c8102e", "mlb": "#0b6e4f"}
MAX_PER_RUN = 10

TEAMS = {
    "nfl": "Cardinals|Falcons|Ravens|Bills|Panthers|Bears|Bengals|Browns|Cowboys|Broncos|Lions|Packers|Texans|Colts|Jaguars|Chiefs|Raiders|Chargers|Rams|Dolphins|Vikings|Patriots|Saints|Giants|Jets|Eagles|Steelers|49ers|Seahawks|Buccaneers|Titans|Commanders",
    "nba": "Hawks|Celtics|Nets|Hornets|Bulls|Cavaliers|Mavericks|Nuggets|Pistons|Warriors|Rockets|Pacers|Clippers|Lakers|Grizzlies|Heat|Bucks|Timberwolves|Pelicans|Knicks|Thunder|Magic|76ers|Sixers|Suns|Trail Blazers|Blazers|Kings|Spurs|Raptors|Jazz|Wizards",
    "mlb": "Diamondbacks|Athletics|Braves|Orioles|Red Sox|Cubs|White Sox|Reds|Guardians|Rockies|Tigers|Astros|Royals|Angels|Dodgers|Marlins|Brewers|Twins|Mets|Yankees|Phillies|Pirates|Padres|Giants|Mariners|Cardinals|Rays|Rangers|Blue Jays|Nationals",
}

def team(league, title):
    # first team named in the headline; case matters so "heat" isn't the Heat
    m = re.search(rf"\b({TEAMS[league]})\b", title)
    return m.group(1) if m else "[Team]"

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=20).read())
    return [((i.findtext("title") or "").strip(), (i.findtext("link") or "").strip())
            for i in root.iter("item")]

def tag(title):
    t = title.lower()
    if re.search(r"\b(rumou?rs?|sources?|reportedly|linked|interest)\b", t): return "REPORT"
    if re.search(r"\b(trade[ds]?|sign(s|ed|ing)?|waive[ds]?)\b", t): return "TRANSACTION"
    if re.search(r"\b(injur\w*|surgery|out for|acl|concussion)\b", t): return "INJURY"
    return "NEWS"

def font(size):
    try: return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError: return ImageFont.load_default(size)

def graphic(league, label, title, source):
    img = Image.new("RGB", (1200, 675), COLORS[league])
    d = ImageDraw.Draw(img)
    d.text((70, 60), f"{league.upper()}  |  {label}", font=font(40), fill="#ffd166")
    size = 68
    while True:
        lines = textwrap.wrap(title, width=int(1700 / size))
        if len(lines) * size * 1.25 <= 400 or size <= 32: break
        size -= 4
    d.multiline_text((70, 170), "\n".join(lines), font=font(size), fill="white", spacing=size // 4)
    d.text((70, 600), f"Source: {source}", font=font(30), fill="white")
    img.save("card.png")

def send(league, source, title, link):
    label = tag(title)
    graphic(league, label, title, source)
    post = f"{label}: {title}"[:200] + f" (via {source}) #{league.upper()}"
    serious = r"\b(die[sd]?|death|dead|passe[sd]|arrest\w*|charge[sd]|assault|abuse|shoot\w*|shot|suicide|cancer|hospital\w*|lawsuit)\b"
    if not re.search(serious, title.lower()):
        post += f"\n{team(league, title)} Panic Meter: ?/10"
    buttons = {"inline_keyboard": [[
        {"text": "Open in X", "url": "https://x.com/intent/post?text=" + urllib.parse.quote(post)},
        {"text": "Check source", "url": link}]]}
    with open("card.png", "rb") as f:
        requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendPhoto",
            data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "caption": post,
                  "reply_markup": json.dumps(buttons)},
            files={"photo": f}, timeout=30).raise_for_status()

def similar(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio() > 0.65

def main():
    first = not os.path.exists("seen.json")
    seen = [] if first else json.load(open("seen.json"))
    new = []
    for league, source, url in FEEDS:
        try:
            for title, link in fetch(url):
                if title and link and not any(similar(title, s) for s in seen):
                    seen.append(title)
                    new.append((league, source, title, link))
        except Exception as e:
            print("Feed failed:", url, e)
    # first run: send one test draft, not the whole backlog
    for item in new[:1 if first else MAX_PER_RUN]:
        try: send(*item)
        except Exception as e: print("Send failed:", type(e).__name__)
    if not first:  # keep overflow for the next run
        for item in new[MAX_PER_RUN:]: seen.remove(item[2])
    json.dump(seen[-3000:], open("seen.json", "w"))

if __name__ == "__main__":
    main()
