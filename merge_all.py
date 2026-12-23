import re
import json
import math

DATA_FILE = "data.json"

# كلمات وجمل وهمية أو إعلانية تتسلل من منشورات المناوبات والمواقع
JUNK_PATTERNS = [
    r"لدعم الصفحة", r"دعم الصفحة", r"إعلان", r"اعلان", r"للإعلان", r"للاعلان",
    r"تابعونا", r"تواصل معنا", r"قناتنا", r"صفحتنا", r"تطبيق", r"مناوبة", r"مناوبات",
    r"نهارية", r"ليلية", r"نقابة", r"فرع طرطوس", r"بدون اسم", r"غير معروف",
    r"\b(كانون|شباط|آذار|اذار|نيسان|أيار|ايار|حزيران|تموز|آب|اب|أيلول|ايلول|تشرين)\b",
    r"\b(السبت|الأحد|الاحد|الإثنين|الاثنين|الثلاثاء|الأربعاء|الاربعاء|الخميس|الجمعة)\b",
    r"\b(مكتبة|library|عيادة|بيطرية|مخبر|مستودع|شركة|معمل|مشفى|مستشفى)\b"
]

def is_junk_entry(name):
    n = str(name).strip()
    if len(n) < 4 or len(n) > 65:
        return True
    # استبعاد الأسماء التي هي مجرد كلمة "صيدلية" لوحدها أو أرقام فقط
    core = re.sub(r'^(صيدلية|صيدليه|صيدليّة|صيدلة|الصيدلية|pharmacy)\s*', '', n, flags=re.IGNORECASE).strip()
    if len(core) < 2 or core.isdigit():
        return True
    for pat in JUNK_PATTERNS:
        if re.search(pat, n, flags=re.IGNORECASE):
            return True
    return False

def clean_name(name):
    name = re.sub(r'\s+', ' ', str(name)).strip()
    name = re.sub(r'^(صيدلية|صيدليه|صيدليّة|صيدلة)\s+(صيدلية|صيدليه|صيدليّة|صيدلة)\s*', r'صيدلية ', name)
    name = re.sub(r'^(صيدليه|صيدليّة|صيدلة)\s+', r'صيدلية ', name)
    return name

def normalize_arabic(text):
    text = clean_name(text)
    text = re.sub(r'^(صيدلية|الصيدلية|د\.|الدكتور|الدكتورة|الصيدلاني|الصيدلانية)\s+', '', text)
    text = re.sub(r'\s+(د\.|الدكتور|الدكتورة|الصيدلاني|الصيدلانية)\s+', ' ', text)
    text = re.split(r'[|\-\(\)]', text)[0]
    text = re.sub(r'[أإآ]', 'ا', text)
    text = text.replace('ة', 'ه').replace('ى', 'ي').replace('ؤ', 'ء').replace('ئ', 'ء')
    text = re.sub(r'[^\w\s]', '', text)
    return re.sub(r'\s+', ' ', text).strip().lower()

def haversine(lat1, lon1, lat2, lon2):
    if not all([lat1, lon1, lat2, lon2]):
        return 999999
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def clean_and_deduplicate():
    with open(DATA_FILE, 'r', encoding='utf-8') as f:
        items = json.load(f)

    unique = []
    removed_junk = []

    for it in items:
        raw_name = clean_name(it.get("name", ""))
        if is_junk_entry(raw_name):
            removed_junk.append(raw_name)
            continue

        it["name"] = raw_name
        norm_name = normalize_arabic(raw_name)
        reg = it.get("region", "مدينة طرطوس")
        lat, lon = it.get("lat"), it.get("lon")

        matched = None
        for ex in unique:
            ex_norm = normalize_arabic(ex["name"])
            same_region = (ex.get("region") == reg)
            dist = haversine(lat, lon, ex.get("lat"), ex.get("lon"))

            if norm_name and norm_name == ex_norm and (same_region or dist < 2000):
                matched = ex
                break
            if it.get("phone") and len(it["phone"]) >= 7 and it["phone"] == ex.get("phone"):
                matched = ex
                break

        if matched:
            if it.get("isDuty"):
                matched["isDuty"] = True
                matched["shift"] = it.get("shift") or matched.get("shift", "")
            if len(it["name"]) > len(matched["name"]) and "صيدلية" in it["name"] and "|" not in it["name"]:
                matched["name"] = it["name"]
            if not matched.get("phone") and it.get("phone"):
                matched["phone"] = it["phone"]
            if not matched.get("whatsapp") and it.get("whatsapp"):
                matched["whatsapp"] = it["whatsapp"]
            ex_addr = str(matched.get("address", ""))
            new_addr = str(it.get("address", ""))
            if (re.match(r'^[A-Z0-9]{4}\+', ex_addr) or ex_addr == reg) and len(new_addr) > len(ex_addr):
                matched["address"] = new_addr
            if not matched.get("lat") and lat:
                matched["lat"], matched["lon"] = lat, lon
        else:
            unique.append(it)

    unique.sort(key=lambda x: (not x.get("isDuty", False), x.get("region", ""), x.get("name", "")))

    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(unique, f, ensure_ascii=False, indent=2)

    print(f"Removed {len(removed_junk)} junk entries: {removed_junk[:25]}")
    print(f"FINAL CLEAN COUNT: {len(unique)}")

if __name__ == "__main__":
    clean_and_deduplicate()
