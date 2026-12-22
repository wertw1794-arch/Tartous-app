import json
import re
import requests
from bs4 import BeautifulSoup

DATA_FILE = "data.json"
OVERPASS_SERVERS = [
    "https://overpass-api.de" + "/api/interpreter",
    "https://kumi.systems" + "/api/interpreter",
    "https://mail.ru" + "/api/interpreter"
]
TELEGRAM_URL = "https://t.me" + "/s/hilalsabrah"
HEADERS = {"User-Agent": "TartousPharmaApp/1.0 (TechnoByte)"}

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
    # يبحث عن كل صيدلية بالتصنيف أو بالاسم العربي/الإنكليزي في كامل محافظة طرطوس
    query = """
    [out:json][timeout:60];
    (
      nwr["amenity"="pharmacy"](34.60,35.80,35.30,36.40);
      nwr["healthcare"="pharmacy"](34.60,35.80,35.30,36.40);
      nwr["shop"="chemist"](34.60,35.80,35.30,36.40);
      nwr["name"~"صيدلية|Pharmacy",i](34.60,35.80,35.30,36.40);
      nwr["name:ar"~"صيدلية"](34.60,35.80,35.30,36.40);
    );
    out center;
    """
    for url in OVERPASS_SERVERS:
        try:
            res = requests.post(url, data={"data": query}, headers=HEADERS, timeout=60)
            print(f"Server {url} status: {res.status_code}")
            if res.status_code == 200:
                elements = res.json().get("elements", [])
                print(f"Found {len(elements)} raw elements on map")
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
                    return osm_list
        except Exception as e:
            print(f"Server {url} error:", e)
    return []

def fetch_telegram_messages():
    try:
        res = requests.get(TELEGRAM_URL, headers=HEADERS, timeout=20)
        soup = BeautifulSoup(res.text, "html.parser")
        messages = soup.find_all("div", class_="tgme_widget_message_text")
        return [m.get_text("\n", strip=True) for m in messages[-10:]]
    except Exception as e:
        print("Telegram Error:", e)
        return []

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

    tg_messages = fetch_telegram_messages()
    full_tg_text = "\n".join(tg_messages)
    
    # استخراج أي صيدلية جديدة مذكورة في منشورات تيليجرام وإضافتها للدليل تلقائياً
    for line in full_tg_text.splitlines():
        if "صيدلية" in line:
            match = re.search(r"(صيدلية\s+[\u0600-\u06FF\s]{2,25})", line)
            if match:
                raw_name = match.group(1).strip()
                norm = normalize_name(raw_name)
                if len(norm) >= 3 and norm not in merged:
                    merged[norm] = {
                        "name": raw_name,
                        "pharmacist": "",
                        "region": "مدينة طرطوس",
                        "address": "محافظة طرطوس (محدث من المناوبات)",
                        "phone": "",
                        "whatsapp": "",
                        "isDuty": True,
                        "shift": "day"
                    }

    norm_duty_text = normalize_name(full_tg_text)
    final_list = []
    for idx, (norm_name, pharma) in enumerate(merged.items(), start=1):
        pharma["id"] = idx
        if len(norm_name) >= 3 and norm_name in norm_duty_text:
            pharma["isDuty"] = True
            if not pharma.get("shift"):
                pharma["shift"] = "day"
        final_list.append(pharma)

    print(f"Total saved pharmacies: {len(final_list)}")
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
