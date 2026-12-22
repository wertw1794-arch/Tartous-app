import json
import re
import time
import requests
from bs4 import BeautifulSoup

DATA_FILE = "data.json"
EXTRA_FILE = "extra_pharmacies.txt"
OVERPASS_URL = "https://overpass-api.de" + "/api/interpreter"
TELEGRAM_CHANNELS = [
    "hilalsabrah",
    "tartous_news",
    "tartousnow"
]
HEADERS = {"User-Agent": "TartousPharmaApp/2.0 (TechnoByte)"}

def load_existing_data():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def detect_region_from_text(text):
    if "بانياس" in text:
        return "بانياس"
    if "صافيتا" in text:
        return "صافيتا"
    if "دريكيش" in text:
        return "الدريكيش"
    if "شيخ بدر" in text or "القدموس" in text:
        return "الشيخ بدر"
    return "مدينة طرطوس"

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

def fetch_all_tartous_osm():
    query = """
    [out:json][timeout:60];
    (
      nwr["amenity"="pharmacy"](34.60,35.80,35.30,36.40);
      nwr["healthcare"="pharmacy"](34.60,35.80,35.30,36.40);
      nwr["name"~"صيدلية|Pharmacy",i](34.60,35.80,35.30,36.40);
      nwr["name:ar"~"صيدلية"](34.60,35.80,35.30,36.40);
    );
    out center;
    """
    try:
        res = requests.post(OVERPASS_URL, data={"data": query}, headers=HEADERS, timeout=60)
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
                region = detect_region_from_text(raw_city) if raw_city else guess_region_by_coords(lat, lon)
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
            return osm_list
    except Exception as e:
        print("OSM Error:", e)
    return []

def fetch_telegram_archive(channel, pages=8):
    # سحب عدة صفحات من أرشيف القناة لجمع أكبر عدد من الصيدليات المناوبة السابقة والحالية
    base_url = "https://t.me" + f"/s/{channel}"
    all_messages = []
    before_id = None
    for _ in range(pages):
        try:
            url = f"{base_url}?before={before_id}" if before_id else base_url
            res = requests.get(url, headers=HEADERS, timeout=15)
            if res.status_code != 200:
                break
            soup = BeautifulSoup(res.text, "html.parser")
            msg_divs = soup.find_all("div", class_="tgme_widget_message")
            if not msg_divs:
                break
            for div in msg_divs:
                post_attr = div.get("data-post", "")
                if "/" in post_attr:
                    post_num = int(post_attr.split("/")[-1])
                    if before_id is None or post_num < before_id:
                        before_id = post_num
                text_div = div.find("div", class_="tgme_widget_message_text")
                if text_div:
                    all_messages.append(text_div.get_text("\n", strip=True))
            time.sleep(0.5)
        except Exception as e:
            print(f"Archive error ({channel}):", e)
            break
    return all_messages

def normalize_name(name):
    name = re.sub(r"صيدلية|الدكتور|الدكتورة|د\.|الشهيد|المناوبة|الليلية|النهارية", "", name)
    name = re.sub(r"[أإآ]", "ا", name)
    name = re.sub(r"ة", "ه", name)
    name = re.sub(r"[^\w\s\u0600-\u06FF]", " ", name)
    name = re.sub(r"\s+", " ", name)
    return name.strip()

def extract_pharmacies_from_text(text, merged, mark_duty=False):
    current_region = "مدينة طرطوس"
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        # تحديث المنطقة الحالية إذا كان السطر عنواناً لمنطقة (مثل: صيدليات بانياس المناوبة)
        if any(r in line for r in ["بانياس", "صافيتا", "دريكيش", "شيخ بدر", "القدموس", "طرطوس"]) and len(line) < 45:
            current_region = detect_region_from_text(line)
        
        # البحث عن اسم الصيدلية ورقم الهاتف إن وجد في السطر
        matches = re.findall(r"(صيدلية\s+[\u0600-\u06FF\s]{2,28})", line)
        phone_match = re.search(r"(09\d{8}|043\d{6,7}|\+963\d{8,9})", line.replace(" ", ""))
        phone = phone_match.group(1) if phone_match else ""
        
        for raw_name in matches:
            clean_name = re.split(r"[-–:،(]|هاتف|رقم|مقابل|جانب|شارع|قرب|حي|بناء", raw_name)[0].strip()
            norm = normalize_name(clean_name)
            if len(norm) < 3 or norm in ["طرطوس", "بانياس", "صافيتا", "الدريكيش", "الشيخ بدر", "مناوبه"]:
                continue
            if norm not in merged:
                merged[norm] = {
                    "name": clean_name,
                    "pharmacist": "",
                    "region": current_region,
                    "address": f"محافظة طرطوس - {current_region}",
                    "phone": phone,
                    "whatsapp": phone if phone.startswith("09") or phone.startswith("+963") else "",
                    "isDuty": mark_duty,
                    "shift": "day"
                }
            else:
                if phone and not merged[norm].get("phone"):
                    merged[norm]["phone"] = phone
                if mark_duty:
                    merged[norm]["isDuty"] = True

def main():
    existing = load_existing_data()
    merged = {}
    for item in existing:
        norm = normalize_name(item.get("name", ""))
        if norm:
            item["isDuty"] = False
            merged[norm] = item

    # 1. سحب بيانات الخريطة المفتوحة
    for item in fetch_all_tartous_osm():
        norm = normalize_name(item["name"])
        if norm and norm not in merged:
            merged[norm] = item

    # 2. سحب أرشيف قنوات تيليجرام لجمع مئات الصيدليات
    latest_duty_text = ""
    for ch in TELEGRAM_CHANNELS:
        msgs = fetch_telegram_archive(ch, pages=8)
        if msgs:
            latest_duty_text += "\n" + "\n".join(msgs[-3:])
            for m in msgs:
                if "صيدلية" in m and ("مناوب" in m or "طرطوس" in m or "بانياس" in m or "صافيتا" in m):
                    extract_pharmacies_from_text(m, merged, mark_duty=False)

    # 3. قراءة أي صيدليات إضافية من ملف extra_pharmacies.txt إن وجد
    try:
        with open(EXTRA_FILE, "r", encoding="utf-8") as f:
            extract_pharmacies_from_text(f.read(), merged, mark_duty=False)
    except Exception:
        pass

    # 4. تحديد المناوبة اليوم من أحدث المنشورات
    norm_latest = normalize_name(latest_duty_text)
    final_list = []
    for idx, (norm_name, pharma) in enumerate(merged.items(), start=1):
        pharma["id"] = idx
        if len(norm_name) >= 3 and norm_name in norm_latest:
            pharma["isDuty"] = True
        final_list.append(pharma)

    print(f"Total pharmacies collected: {len(final_list)}")
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()

