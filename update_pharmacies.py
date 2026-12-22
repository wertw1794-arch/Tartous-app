import io
import json
import re
import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageOps
import pytesseract

DATA_FILE = "data.json"
EXTRA_FILE = "extra_pharmacies.txt"
TELEGRAM_CHANNELS = ["hilalsabrah", "tartous_news", "tartousnow"]
HEADERS = {"User-Agent": "TartousPharmaApp/9.0 (TechnoByte)"}

def decode_plus_code(short_code, region=""):
    alphabet = "23456789CFGHJMPQRVWX"
    code = short_code.upper().replace("+", "").strip()
    if len(code) < 6 or any(c not in alphabet for c in code):
        return None, None
    # بانياس تقع في المربع الشمالي 86HR وبقية محافظة طرطوس في 86GR
    prefix = "86HR" if ("بانياس" in region or code.startswith(("5W", "5X", "6X", "63"))) else "86GR"
    full = prefix + code
    lat, lon, res = -90.0, -180.0, 20.0
    for i in range(0, min(len(full), 10), 2):
        lat += alphabet.index(full[i]) * res
        lon += alphabet.index(full[i + 1]) * res
        res /= 20.0
    if len(full) > 10:
        idx = alphabet.index(full[10])
        lat += (idx // 4) * (res / 5.0)
        lon += (idx % 4) * (res / 4.0)
    lat, lon = round(lat, 6), round(lon, 6)
    # التحقق من أن النقطة داخل حدود محافظة طرطوس وليست في البحر
    if 34.60 <= lat <= 35.28 and 35.86 <= lon <= 36.35:
        return lat, lon
    return None, None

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
    name = re.sub(r"ى", "ي", name)
    name = re.sub(r"[^\w\s\u0600-\u06FF]", " ", name)
    name = re.sub(r"\s+", " ", name)
    return name.strip()

def detect_region(text):
    if "بانياس" in text: return "بانياس"
    if "صافيتا" in text: return "صافيتا"
    if "دريكيش" in text: return "الدريكيش"
    if "شيخ بدر" in text or "القدموس" in text: return "الشيخ بدر"
    return "مدينة طرطوس"

def parse_extra_file(merged):
    try:
        with open(EXTRA_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception:
        return
    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3: continue
        name, plus_code, address = parts[0], parts[1], parts[2]
        phone = parts[3] if len(parts) > 3 else ""
        norm = normalize_name(name)
        if not norm: continue
        region = detect_region(address)
        lat, lon = decode_plus_code(plus_code, region)
        whatsapp = phone if phone.startswith("09") else ""
        if norm not in merged:
            entry = {"name": name, "pharmacist": "", "region": region, "address": address or f"محافظة طرطوس - {region}", "phone": phone, "whatsapp": whatsapp, "isDuty": False, "shift": "day"}
            if lat and lon: entry["lat"], entry["lon"] = lat, lon
            merged[norm] = entry
        else:
            if lat and lon:
                merged[norm]["lat"], merged[norm]["lon"] = lat, lon
            else:
                merged[norm].pop("lat", None)
                merged[norm].pop("lon", None)
            if phone and not merged[norm].get("phone"):
                merged[norm]["phone"], merged[norm]["whatsapp"] = phone, whatsapp

def ocr_image_from_url(img_url):
    try:
        res = requests.get(img_url, headers=HEADERS, timeout=15)
        if res.status_code == 200:
            img = ImageOps.autocontrast(Image.open(io.BytesIO(res.content)).convert("L"))
            return pytesseract.image_to_string(img, lang="ara")
    except Exception:
        pass
    return ""

def fetch_real_duty_texts():
    collected = []
    for ch in TELEGRAM_CHANNELS:
        try:
            url = "https://t.me" + f"/s/{ch}"
            res = requests.get(url, headers=HEADERS, timeout=15)
            soup = BeautifulSoup(res.text, "html.parser")
            for msg in soup.find_all("div", class_="tgme_widget_message")[-8:]:
                txt_div = msg.find("div", class_="tgme_widget_message_text")
                txt = txt_div.get_text("\n", strip=True) if txt_div else ""
                if any(k in txt for k in ["مناوب", "صيدل", "نهار", "ليل"]):
                    collected.append(txt)
                    for photo in msg.find_all("a", class_="tgme_widget_message_photo_wrap"):
                        m = re.search(r"url\(['\"]?(https?://[^'\")]+)['\"]?\)", photo.get("style", ""))
                        if m:
                            ocr_txt = ocr_image_from_url(m.group(1))
                            if ocr_txt: collected.append(ocr_txt)
        except Exception:
            pass
    return "\n".join(collected)

def main():
    existing = load_existing_data()
    merged = {normalize_name(i.get("name", "")): i for i in existing if normalize_name(i.get("name", ""))}
    parse_extra_file(merged)
    duty_raw = fetch_real_duty_texts()
    day_text, night_text, mode = "", "", "both"
    for line in duty_raw.splitlines():
        if "نهار" in line: mode = "day"
        elif "ليل" in line: mode = "night"
        if mode == "day": day_text += " " + line
        elif mode == "night": night_text += " " + line
        else: day_text += " " + line; night_text += " " + line
    norm_day, norm_night = normalize_name(day_text), normalize_name(night_text)
    has_list = len(norm_day) > 30 or len(norm_night) > 30
    for norm, pharma in merged.items():
        if len(norm) >= 4 and (norm in norm_day or norm in norm_night):
            pharma["isDuty"] = True
            pharma["shift"] = "day" if (norm in norm_day and norm not in norm_night) else ("night" if (norm in norm_night and norm not in norm_day) else "both")
        elif has_list:
            pharma["isDuty"] = False
    final_list = []
    for idx, (_, pharma) in enumerate(merged.items(), start=1):
        pharma["id"] = idx
        final_list.append(pharma)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
