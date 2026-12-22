import json
import re
import requests
from bs4 import BeautifulSoup

DATA_FILE = "data.json"
OVERPASS_SERVERS = [
    "https://overpass-api.de" + "/api/interpreter",
    "https://kumi.systems" + "/api/interpreter"
]
TELEGRAM_URL = "https://t.me" + "/s/hilalsabrah"

def load_existing_data():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def guess_region_by_coords(lat, lon):
    if not lat or not lon:
        return "مدينة طرطوس"
    if lat > 35.10:
        return "بانياس"
    if lat < 34.83 and lon > 36.02:
        return "صافيتا"
    if 34.85 <= lat <= 34.96 and lon > 36.05:
        return "الدريكيش"
    if lat > 34.96 and lon > 36.00:
        return "الشيخ بدر"
    return "مدينة طرطوس"

def map_region_name(raw_city, lat, lon):
    if not raw_city:
        return guess_region_by_coords(lat, lon)
    if "بانياس" in raw_city:
        return "بانياس"
    if "صافيتا" in raw_city:
        return "صافيتا"
    if "دريكيش" in raw_city:
        return "الدريكيش"
    if "شيخ بدر" in raw_city:
        return "الشيخ بدر"
    if "طرطوس" in raw_city:
        return "مدينة طرطوس"
    return guess_region_by_coords(lat, lon)

def fetch_all_tartous_osm():
    query = """
    [out:json][timeout:45];
    (
      node["amenity"="pharmacy"](34.62,35.85,35.25,36.35);
      way["amenity"="pharmacy"](34.62,35.85,35.25,36.35);
      relation["amenity"="pharmacy"](34.62,35.85,35.25,36.35);
      node["healthcare"="pharmacy"](34.62,35.85,35.25,36.35);
      way["healthcare"="pharmacy"](34.62,35.85,35.25,36.35);
    );
    out center;
    """
    for url in OVERPASS_SERVERS:
        try:
            res = requests.post(url, data={"data": query}, timeout=50)
            if res.status_code == 200:
                elements = res.json().get("elements", [])
                osm_list = []
                for el in elements:
                    tags = el.get("tags", {})
                    name = tags.get("name:ar") or tags.get("name") or tags.get("name:en")
                    if not name:
                        continue
                    lat = el.get("lat") or el.get("center", {}).get("lat")
                    lon = el.get("lon") or el.get("center", {}).get("lon")
                    
                    raw_city = tags.get("addr:city") or tags.get("addr:district") or ""
                    region = map_region_name(raw_city, lat, lon)
                    address = tags.get("addr:street") or tags.get("addr:full") or f"منطقة {region}"
                    phone = tags.get("phone") or tags.get("contact:phone") or tags.get("mobile") or ""
                    
                    osm_list.append({
                        "name": name.strip(),
                        "pharmacist": "",
                        "region": region,
                        "address": address.strip(),
                        "phone": phone.strip(),
                        "whatsapp": phone.strip(),
                        "lat": lat,
                        "lon": lon,
                        "isDuty": False,
                        "shift": "day"
                    })
                if osm_list:
                    print(f"Fetched {len(osm_list)} pharmacies from {url}")
                    return osm_list
        except Exception as e:
            print(f"Server {url} failed:", e)
    return []

def fetch_telegram_duty_text():
    try:
        res = requests.get(TELEGRAM_URL, timeout=15)
        soup = BeautifulSoup(res.text, "html.parser")
        messages = soup.find_all("div", class_="tgme_widget_message_text")
        recent_texts = [m.get_text(" ", strip=True) for m in messages[-5:]]
        return "\n".join(recent_texts)
    except Exception as e:
        print("Telegram Error:", e)
        return ""

def normalize_name(name):
    name = re.sub(r"صيدلية|الدكتور|الدكتورة|د\.|الشهيد", "", name)
    name = re.sub(r"[أإآ]", "ا", name)
    name = re.sub(r"ة", "ه", name)
    name = re.sub(r"\s+", " ", name)
    return name.strip()

def main():
    existing = load_existing_data()
    osm_data = fetch_all_tartous_osm()
    
    merged = {}
    for item in existing:
        norm = normalize_name(item.get("name", ""))
        if norm:
            merged[norm] = item

    for item in osm_data:
        norm = normalize_name(item["name"])
        if not norm:
            continue
        if norm not in merged:
            merged[norm] = item
        else:
            if not merged[norm].get("lat") and item.get("lat"):
                merged[norm]["lat"] = item["lat"]
                merged[norm]["lon"] = item["lon"]
            if not merged[norm].get("phone") and item.get("phone"):
                merged[norm]["phone"] = item["phone"]
                merged[norm]["whatsapp"] = item["phone"]

    duty_text = fetch_telegram_duty_text()
    norm_duty_text = normalize_name(duty_text)
    
    final_list = []
    for idx, (norm_name, pharma) in enumerate(merged.items(), start=1):
        pharma["id"] = idx
        if len(norm_name) >= 3 and norm_name in norm_duty_text:
            pharma["isDuty"] = True
            if not pharma.get("shift"):
                pharma["shift"] = "day"
        final_list.append(pharma)

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
