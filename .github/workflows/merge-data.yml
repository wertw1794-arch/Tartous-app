import csv
import re
import json
import math
import os
import glob
from bs4 import BeautifulSoup

DATA_FILE = "data.json"
JSON_EXTRA = "tartous_only.json"
CSV_FILE = "tartus_osm_pharmacies.csv"

TARTOUS_BOUNDS = {"lat_min": 34.65, "lat_max": 35.30, "lng_min": 35.80, "lng_max": 36.35}
EXCLUDE_KEYWORDS = ["library", "مكتبة", "بيطرية", "عيادة", "مخبر", "الموكامبو", "عقارب الصافية"]

def map_to_app_region(raw_city, address="", lat=None, lon=None):
    txt = f"{raw_city} {address}".lower()
    if any(k in txt for k in ["بانياس", "baniyas", "banias", "القدموس", "qadmus", "العنازة"]):
        return "بانياس"
    if any(k in txt for k in ["صافيتا", "safita", "مشتى الحلو", "mashta", "جب الاملس", "الجروية", "كفرصنيف", "عين الجرن", "الصفصافة", "زبرقان", "alkareemeh"]):
        return "صافيتا"
    if any(k in txt for k in ["الدريكيش", "duraykish", "dreikish", "عين الفوقا"]):
        return "الدريكيش"
    if any(k in txt for k in ["الشيخ بدر", "شيخ بدر", "shaykh badr"]):
        return "الشيخ بدر"
    if lat and lon:
        if lat > 35.06 and lon < 36.05: return "بانياس"
        if lat > 34.95 and lon >= 36.02: return "الشيخ بدر"
        if 34.86 <= lat <= 34.95 and lon >= 36.08: return "الدريكيش"
        if lat < 34.87 and lon >= 36.03: return "صافيتا"
    return "مدينة طرطوس"

def clean_name(name):
    name = re.sub(r'\s+', ' ', str(name)).strip()
    name = re.sub(r'^(صيدلية|صيدليه|صيدليّة|صيدلة)\s+(صيدلية|صيدليه|صيدليّة|صيدلة)\s*', r'صيدلية ', name)
    name = re.sub(r'^(صيدليه|صيدليّة|صيدلة)\s+', r'صيدلية ', name)
    return name

def normalize_arabic(text):
    text = clean_name(text)
    text = re.sub(r'^(صيدلية|الصيدلية)\s+', '', text)
    text = re.sub(r'[أإآ]', 'ا', text)
    text = text.replace('ة', 'ه').replace('ى', 'ي')
    text = re.sub(r'[^\w\s]', '', text)
    return text.strip().lower()

def parse_phone_and_wa(raw):
    if not raw or "غير متوفر" in str(raw):
        return "", ""
    digits = re.sub(r'\D', '', str(raw))
    if digits.startswith('00963'): digits = digits[5:]
    elif digits.startswith('963'): digits = digits[3:]
    elif digits.startswith('43') and len(digits) >= 8: digits = digits[2:]
    elif digits.startswith('0'): digits = digits[1:]
    
    if len(digits) == 9 and digits.startswith('9'):
        return f"0{digits}", f"963{digits}"
    elif len(digits) == 7:
        return f"043-{digits}", ""
    elif len(digits) == 6:
        return f"043-{digits}", ""
    return "", ""

def extract_phone_from_addr(addr):
    m = re.search(r'(09\d{8})', addr)
    if m:
        p, w = parse_phone_and_wa(m.group(1))
        return addr.replace(m.group(1), '').strip(' -،/'), p, w
    l = re.search(r'\b([2-8]\d{6})\b', addr)
    if l:
        p, w = parse_phone_and_wa(l.group(1))
        return addr.replace(l.group(1), '').strip(' -،/'), p, w
    return addr, "", ""

def is_valid_tartous(name, lat, lon, status="OPERATIONAL"):
    if status == "CLOSED_PERMANENTLY": return False
    if name.lower().strip() in ["tartus", "baniyas", "safita", "duraykish", "ash shaykh badr", "al-hamidiyah", "pharmacy"]:
        return False
    if any(k in name.lower() for k in EXCLUDE_KEYWORDS): return False
    if lat and lon:
        if not (TARTOUS_BOUNDS["lat_min"] <= lat <= TARTOUS_BOUNDS["lat_max"] and
                TARTOUS_BOUNDS["lng_min"] <= lon <= TARTOUS_BOUNDS["lng_max"]):
            return False
    return True

def haversine(lat1, lon1, lat2, lon2):
    if not all([lat1, lon1, lat2, lon2]): return 999999
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def load_json_file(filepath):
    if not os.path.exists(filepath): return []
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if not isinstance(data, list): return []
    res = []
    for it in data:
        lat = it.get("lat")
        lon = it.get("lon") or it.get("lng")
        name = clean_name(it.get("name", ""))
        if not name or not is_valid_tartous(name, lat, lon): continue
        p, w = parse_phone_and_wa(it.get("phone", ""))
        reg = it.get("region") if it.get("region") in ["مدينة طرطوس", "بانياس", "صافيتا", "الدريكيش", "الشيخ بدر"] else map_to_app_region(it.get("city", ""), it.get("address", ""), lat, lon)
        addr = str(it.get("address", "")).strip()
        if addr in ["2", ""]: addr = reg
        res.append({
            "name": name,
            "pharmacist": it.get("pharmacist", ""),
            "region": reg,
            "address": addr,
            "phone": p or (it.get("phone") if it.get("phone") not in ["غير متوفر", None] else ""),
            "whatsapp": it.get("whatsapp") or w,
            "lat": lat, "lon": lon,
            "isDuty": bool(it.get("isDuty", False)),
            "shift": it.get("shift", "")
        })
    return res

def load_csv():
    if not os.path.exists(CSV_FILE): return []
    items = []
    with open(CSV_FILE, 'r', encoding='utf-8-sig', errors='ignore') as f:
        for row in csv.DictReader(f):
            name = clean_name(row.get('name', ''))
            status = row.get('business_status', 'OPERATIONAL')
            try:
                lat = float(row.get('latitude') or row.get('lat')) if (row.get('latitude') or row.get('lat')) else None
                lon = float(row.get('longitude') or row.get('lon') or row.get('lng')) if (row.get('longitude') or row.get('lon') or row.get('lng')) else None
            except ValueError:
                lat, lon = None, None
            if not name or not is_valid_tartous(name, lat, lon, status): continue
            street = (row.get('street') or row.get('address') or '').strip(' ،,')
            city = (row.get('city') or '').strip(' ،,')
            region = map_to_app_region(city, street, lat, lon)
            phone, wa = parse_phone_and_wa(row.get('phone', ''))
            items.append({
                "name": name, "pharmacist": "", "region": region,
                "address": street or region, "phone": phone, "whatsapp": wa,
                "lat": lat, "lon": lon, "isDuty": False, "shift": ""
            })
    return items

def load_mht():
    mht_files = glob.glob("*.mht*")
    if not mht_files: return []
    with open(mht_files[0], 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()
    html_start = content.find('<!DOCTYPE html>')
    if html_start != -1: content = content[html_start:]
    soup = BeautifulSoup(content, 'html.parser')
    items = []
    for card in soup.select('div.card'):
        h3 = card.find('h3')
        if not h3: continue
        name = clean_name(h3.get_text())
        addr_span = card.select_one('.addr span')
        full_addr = addr_span.get_text(" ", strip=True) if addr_span else ""
        parts = [p.strip() for p in full_addr.split('—')]
        raw_addr = parts[0] if parts else ""
        raw_city = parts[1] if len(parts) > 1 else ""
        raw_addr, ext_p, ext_w = extract_phone_from_addr(raw_addr)
        addr = re.sub(r'^(\d{1,2}|\d{4}-\d{2}-\d{2}|\(بدل\))$', '', raw_addr).replace('(بدل)', '').strip(' -،')
        phone, wa = "", ""
        call_a = card.select_one('a.abtn-call')
        if call_a and call_a.get('href'):
            phone, wa = parse_phone_and_wa(call_a['href'].replace('tel:', ''))
        elif ext_p:
            phone, wa = ext_p, ext_w
        lat, lon = None, None
        dir_a = card.select_one('a.abtn-dir')
        if dir_a and dir_a.get('href'):
            m = re.search(r'destination=([0-9.-]+),([0-9.-]+)', dir_a['href'])
            if m:
                lat, lon = float(m.group(1)), float(m.group(2))
                if "المركزية" in name and lat < 34.0:
                    lat, lon = 34.8778071, 35.8940513
        if not is_valid_tartous(name, lat, lon): continue
        region = map_to_app_region(raw_city, addr, lat, lon)
        items.append({
            "name": name, "pharmacist": "", "region": region,
            "address": addr or region, "phone": phone, "whatsapp": wa,
            "lat": lat, "lon": lon, "isDuty": False, "shift": ""
        })
    return items

def main():
    base_data = load_json_file(DATA_FILE)
    json_extra = load_json_file(JSON_EXTRA)
    csv_items = load_csv()
    mht_items = load_mht()
    
    print(f"data.json: {len(base_data)} | tartous_only.json: {len(json_extra)} | CSV: {len(csv_items)} | Saydalina MHT: {len(mht_items)}")

    for new_it in (json_extra + csv_items + mht_items):
        norm_new = normalize_arabic(new_it["name"])
        matched = next((ex for ex in base_data if normalize_arabic(ex["name"]) == norm_new and haversine(new_it["lat"], new_it["lon"], ex.get("lat"), ex.get("lon")) < 600), None)
        if matched:
            if not matched.get("phone") and new_it["phone"]:
                matched["phone"] = new_it["phone"]
                matched["whatsapp"] = new_it["whatsapp"]
            if re.match(r'^[A-Z0-9]{4}\+', str(matched.get("address", ""))) and len(new_it["address"]) > 8:
                matched["address"] = new_it["address"]
            if not matched.get("lat") and new_it["lat"]:
                matched["lat"], matched["lon"] = new_it["lat"], new_it["lon"]
        else:
            base_data.append(new_it)

    base_data.sort(key=lambda x: (not x["isDuty"], x["region"], x["name"]))

    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(base_data, f, ensure_ascii=False, indent=2)
    print(f"FINAL MERGED TOTAL: {len(base_data)}")

if __name__ == "__main__":
    main()
