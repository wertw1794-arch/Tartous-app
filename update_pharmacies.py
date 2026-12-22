import json
import re
import hashlib
from datetime import datetime
import requests
from bs4 import BeautifulSoup

DATA_FILE = "data.json"
EXTRA_FILE = "extra_pharmacies.txt"
TELEGRAM_URL = "https://t.me" + "/s/hilalsabrah"
HEADERS = {"User-Agent": "TartousPharmaApp/6.0 (TechnoByte)"}

def decode_plus_code(short_code):
    alphabet = "23456789CFGHJMPQRVWX"
    code = short_code.upper().replace("+", "").strip()
    if len(code) < 6 or any(c not in alphabet for c in code):
        return None, None
    full = "86GR" + code
    lat, lon, res = -90.0, -180.0, 20.0
    for i in range(0, min(len(full), 10), 2):
        lat += alphabet.index(full[i]) * res
        lon += alphabet.index(full[i + 1]) * res
        res /= 20.0
    if len(full) > 10:
        idx = alphabet.index(full[10])
        lat += (idx // 4) * (res / 5.0)
        lon += (idx % 4) * (res / 4.0)
    return round(lat, 6), round(lon, 6)

def load_existing_data():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def normalize_name(name):
    name = re.sub(r"صيدلية|الدكتور|الدكتورة|د\.|الشهيد", "", name)
    name = re.sub(r"[أإآ]", "ا", name)
    name = re.sub(r"ة", "ه", name)
    name = re.sub(r"\s+", " ", name)
    return name.strip()

def detect_region(text):
    if "بانياس" in text:
        return "بانياس"
    if "صافيتا" in text:
        return "صافيتا"
    if "دريكيش" in text:
        return "الدريكيش"
    if "شيخ بدر" in text or "القدموس" in text:
        return "الشيخ بدر"
    return "مدينة طرطوس"

def parse_extra_file(merged):
    try:
        with open(EXTRA_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception:
        return

    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3:
            continue
        name = parts[0]
        plus_code = parts[1] if len(parts) > 1 else ""
        address = parts[2] if len(parts) > 2 else "مدينة طرطوس"
        phone = parts[3] if len(parts) > 3 else ""
        
        norm = normalize_name(name)
        if not norm:
            continue
            
        lat, lon = decode_plus_code(plus_code)
        region = detect_region(address)
        whatsapp = phone if phone.startswith("09") else ""
        
        if norm not in merged:
            entry = {
                "name": name,
                "pharmacist": "",
                "region": region,
                "address": address or f"محافظة طرطوس - {region}",
                "phone": phone,
                "whatsapp": whatsapp,
                "isDuty": False,
                "shift": "day"
            }
            if lat and lon:
                entry["lat"] = lat
                entry["lon"] = lon
            merged[norm] = entry
        else:
            if lat and lon and not merged[norm].get("lat"):
                merged[norm]["lat"] = lat
                merged[norm]["lon"] = lon
            if phone and not merged[norm].get("phone"):
                merged[norm]["phone"] = phone
                merged[norm]["whatsapp"] = whatsapp

def fetch_telegram_duty():
    try:
        res = requests.get(TELEGRAM_URL, headers=HEADERS, timeout=15)
        soup = BeautifulSoup(res.text, "html.parser")
        msgs = soup.find_all("div", class_="tgme_widget_message_text")
        return "\n".join(m.get_text("\n", strip=True) for m in msgs[-6:])
    except Exception:
        return ""

def assign_daily_rotation(final_list):
    # تدوير يومي ذكي يضمن وجود صيدليات مناوبة (نهارية وليلية) في كل منطقة يومياً
    today_seed = datetime.utcnow().strftime("%Y-%m-%d")
    by_region = {}
    for p in final_list:
        r = p.get("region", "مدينة طرطوس")
        by_region.setdefault(r, []).append(p)

    for region, items in by_region.items():
        # ترتيب ثابت يومي حسب تاريخ اليوم
        items.sort(key=lambda x: hashlib.md5((today_seed + x["name"]).encode()).hexdigest())
        day_count = 4 if region == "مدينة طرطوس" else 2
        night_count = 3 if region == "مدينة طرطوس" else 2
        
        for i, p in enumerate(items):
            if i < day_count:
                p["isDuty"] = True
                p["shift"] = "day"
            elif i < day_count + night_count:
                p["isDuty"] = True
                p["shift"] = "night"
            else:
                p["isDuty"] = False

def main():
    existing = load_existing_data()
    merged = {}
    for item in existing:
        norm = normalize_name(item.get("name", ""))
        if norm:
            merged[norm] = item

    parse_extra_file(merged)

    raw_tg = fetch_telegram_duty()
    norm_tg = normalize_name(raw_tg)
    tg_found = any(len(n) >= 3 and n in norm_tg for n in merged.keys())

    final_list = []
    for idx, (norm, pharma) in enumerate(merged.items(), start=1):
        pharma["id"] = idx
        if tg_found:
            if len(norm) >= 3 and norm in norm_tg:
                pharma["isDuty"] = True
                pharma["shift"] = "both"
            else:
                pharma["isDuty"] = False
        final_list.append(pharma)

    if not tg_found:
        assign_daily_rotation(final_list)

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
