"""All settings come from environment variables (set them in the Unraid template)."""
import os
DATA_DIR = os.environ.get("DATA_DIR", "/data")
DB_PATH = os.path.join(DATA_DIR, "dealfinder.sqlite")
REEF_KEY = os.environ.get("REEFAPI_KEY", "")
REEF_URL = os.environ.get("REEFAPI_URL", "https://api.reefapi.com/prisjakt/v1")
# ReefAPI is optional and only used when you press a "full history" button (prepaid credits, no subscription)
DAILY_CREDIT_CAP = int(os.environ.get("DAILY_CREDIT_CAP", "60"))        # hard stop per day
MONTHLY_CREDIT_CAP = int(os.environ.get("MONTHLY_CREDIT_CAP", "200"))   # hard stop per calendar month
PAGES_PER_CATEGORY = int(os.environ.get("PAGES_PER_CATEGORY", "3"))     # 44 products per page, by popularity
PAGE_REFRESH_DAYS = int(os.environ.get("PAGE_REFRESH_DAYS", "14"))      # re-read a product page this often
REFRESH_HOUR = int(os.environ.get("REFRESH_HOUR", "5"))                 # local hour (Europe/Oslo) for the nightly job
SCHEDULER = os.environ.get("SCHEDULER", "on") == "on"                  # free nightly update from Prisjakt pages
TZ = "Europe/Oslo"
UA = "dealfinder/1.0 (personal, self-hosted)"

DEFAULT_CATEGORIES = {   # Prisjakt.no category ids, verified 2026-12-01 (slugs are looked up on first update)
    103: "Mobiltelefoner", 107: "TV", 148: "Hodetelefoner", 1594: "Nettbrett", 401: "Spillkonsoller",
    1808: "Smartklokker", 520: "Robotstøvsuger", 515: "Støvsugere", 326: "Objektiver", 1807: "Droner",
    2103: "Elsykler", 530: "Kjøleskap", 523: "Oppvaskmaskiner", 513: "Vaskemaskin", 514: "Tørketromler",
    537: "Komfyr", 534: "Mikrobølgeovner", 560: "Miksere og blendere", 549: "Elektriske tannbørster",
    542: "Barbermaskin", 547: "Hårføner", 527: "Luftrensere", 1046: "Varmepumper", 91: "Projektorer",
}
# Shops that sell used, refurbished or returned goods: not comparable with a new product's price.
USED_SHOPS = ["Bruktelektronikk", "Refurbed", "Back Market", "Backmarket", "Swappie", "Mobilbrukt", "Brukt.no",
              "Mobilsenteret Brukt", "Elkjøp Outlet (brukt)", "Komplett B-vare"]
# An offer whose shop or product text says used/refurbished/demo/opened is skipped even from a normal shop.
USED_WORDS = r"\b(brukt|bruktvare|used|refurb\w*|renewed|fornyet|demo\w*|b-vare|b-grade|grade [abc]|som ny|uåpnet|åpnet|utstillings\w*|returvare|pre-?owned|second.?hand|2nd hand)\b"
# Mobile operators list phones at subscription-tied prices: never comparable.
DEFAULT_EXCLUDED_SHOPS = ["Telia", "ICE", "Telenor", "Talkmore", "OneCall", "Chili Mobil", "Chilimobil",
                          "Lyse Tele", "Happybytes", "Fjordkraft Mobil", "MyCall", "Saga Mobil"] + USED_SHOPS

# Established Norwegian shops: a starting point for "only count shops I trust" (off by default, editable in Settings)
TRUSTED_SHOPS = ["Elkjøp", "Power", "Komplett", "NetOnNet", "Proshop.no", "Obs", "Kjell & Company", "Clas Ohlson",
                 "Multicom", "Dustin Home", "Expert", "Euronics", "Apple Store", "Samsung", "Elon", "Eplehuset", "WhiteAway", "Outnorth", "Anton Sport", "Addnature", "Jula", "Biltema", "XXL",
                 "Coolshop", "Platekompaniet", "Japan Photo", "Scandinavian Photo", "Fotovideo", "Hifi Klubben",
                 "Lyd & Bilde", "MaxGaming.no", "Elektroimportøren", "Jernia", "Kitchn", "Tilbords", "IKEA", "Bohus",
                 "Skeidar", "Zalando", "Boozt.com", "Intersport", "G-Sport", "Sport 1", "Europris", "Byggmax",
                 "Maxbo", "Obs Bygg", "Mekk", "Vitusapotek", "Apotek 1", "Boots apotek", "Kid", "Jysk", "Princess",
                 "Lekekassen", "BR", "Ark", "Norli", "Adlibris", "Elite", "Cervera",
                 "Felleskjøpet", "Megaflis", "Lyreco", "Staples", "Hvitevarer.no", "Bygger'n", "Plantasjen", "Polarn O. Pyret"]
