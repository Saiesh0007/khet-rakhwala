"""Print the live three-night outlook for a few real places: python check_places.py [place ...]"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

from paala.risk import outlook
from paala.weather import forecast, geocode, now_ist

for name in sys.argv[1:] or ["Hisar", "Sikar", "Bathinda", "Agra", "Ranichauri", "Leh", "Nagpur"]:
    place = geocode(name)
    if not place:
        print(f"{name}: not found")
        continue
    print(f"{place['name']}, {place['state']}")
    for n in outlook(forecast(place["latitude"], place["longitude"]), "mustard", "flowering", now_ist()):
        print(f"  {n['date']}  {n['level']:<5} air {n['min_air_c']:>5}  crop {n['min_crop_c']:>5}  wind {n['wind_kmh']:>2}  cloud {n['cloud_pct']:>3}  at {n['coldest_hour']}")
