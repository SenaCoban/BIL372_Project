#!/usr/bin/env python3
"""
SmartAir synthetic data generator.

Standard library only, fixed seed (42) -> same CSVs on every run.
Writes one CSV per table into datagen/out/ (header row included).
Load them with:  psql -U postgres -d smartair -f datagen/load.sql

Run from the project root:   py datagen/generate.py
"""
import csv
import hashlib
import math
import os
import random
from datetime import date, datetime, timedelta, timezone

SEED = 42
random.seed(SEED)

# --------------------------------------------------------------------------
# CONFIG (edit here)
# --------------------------------------------------------------------------
N_USERS = 2000            # includes the 5 admins and the demo user
N_ADMINS = 5              # user_id 1..5
N_HOMES = 300
TARGET_MEASUREMENTS = 1_370_000
TARGET_COMMANDS = 300_000
N_ORDERS = 4000
N_FAULTS = 450
N_RANDOM_OUTAGES = 150

TZ = timezone(timedelta(hours=3))                     # Europe/Istanbul (no DST)
# "Today" is the moment the script runs, so "last 7 days" / "next 14 days"
# queries always find data. Re-run the generator shortly before the demo.
NOW = datetime.now(TZ).replace(minute=0, second=0, microsecond=0)
MEAS_END = NOW - timedelta(hours=1)                   # last hourly measurement

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")

# --------------------------------------------------------------------------
# FIXED LISTS
# The user interface is in English, but the data is Turkish because SmartAir
# runs in Turkey: person names, addresses, cities/districts, home and room
# names and fault descriptions. Code values (modes, statuses, metrics) and
# product names stay as they are.
# --------------------------------------------------------------------------
DISTRICTS = {
    "Ankara":    ["Çankaya", "Keçiören", "Yenimahalle", "Mamak", "Etimesgut", "Gölbaşı"],
    "İstanbul":  ["Kadıköy", "Beşiktaş", "Üsküdar", "Şişli", "Bakırköy", "Ataşehir",
                  "Maltepe", "Sarıyer"],
    "İzmir":     ["Konak", "Karşıyaka", "Bornova", "Buca", "Bayraklı"],
    "Antalya":   ["Muratpaşa", "Konyaaltı", "Kepez"],
    "Bursa":     ["Nilüfer", "Osmangazi"],
    "Konya":     ["Selçuklu", "Meram"],
    "Eskişehir": ["Tepebaşı", "Odunpazarı"],
    "Trabzon":   ["Ortahisar", "Akçaabat"],
}
CITY_WEIGHT = {"İstanbul": 28, "Ankara": 28, "İzmir": 16, "Antalya": 8,
               "Bursa": 7, "Konya": 5, "Eskişehir": 4, "Trabzon": 4}
CITY_NOV_TEMP = {"İstanbul": 11, "Ankara": 6, "İzmir": 13, "Antalya": 16,
                 "Bursa": 9, "Konya": 4, "Eskişehir": 5, "Trabzon": 10}

# (brand, model_name, device_type, price_try)
DEVICE_MODELS = [
    ("CoolWave", "InverterPro 12K", "ac", 18990),
    ("CoolWave", "InverterPro 18K", "ac", 23990),
    ("AirNova", "Eco 9K", "ac", 14990),
    ("AirNova", "Eco 12K", "ac", 16490),
    ("FrostLine", "Smart 24K", "ac", 31990),
    ("FrostLine", "Smart 12K", "ac", 17990),
    ("SenseOne", "Temp and Occupancy", "sensor", 899),
    ("SenseOne", "Pro", "sensor", 1290),
    ("MotionPlus", "Occupancy", "sensor", 749),
    ("ThermoLink", "Mini", "sensor", 599),
    ("SunGrid", "Rooftop 3kW", "panel", 52000),
    ("SunGrid", "Rooftop 4kW", "panel", 66000),
    ("HelioMax", "Rooftop 5kW", "panel", 79000),
    ("HelioMax", "Rooftop 2.5kW", "panel", 45000),
    ("VoltBank", "Home 5kWh", "battery", 42000),
    ("VoltBank", "Home 10kWh", "battery", 76000),
    ("PowerCell", "Home 7.5kWh", "battery", 58000),
    ("PowerCell", "Home 13.5kWh", "battery", 94000),
]
AC_RATED_KW = {"InverterPro 12K": 1.1, "InverterPro 18K": 1.6, "Eco 9K": 0.8,
               "Eco 12K": 1.0, "Smart 24K": 2.1, "Smart 12K": 1.1}
PANEL_KW = {"Rooftop 3kW": 3.0, "Rooftop 4kW": 4.0, "Rooftop 5kW": 5.0,
            "Rooftop 2.5kW": 2.5}
BATTERY_KWH = {"Home 5kWh": 5.0, "Home 10kWh": 10.0, "Home 7.5kWh": 7.5,
               "Home 13.5kWh": 13.5}

FIRST_NAMES = ["Ahmet", "Mehmet", "Mustafa", "Ali", "Hüseyin", "Emre", "Burak", "Can",
               "Mert", "Kerem", "Oğuz", "Kaan", "Deniz", "Cem", "Serkan", "Yusuf",
               "Murat", "Hakan", "Barış", "Onur", "Tolga", "Selim", "Furkan", "Emir",
               "Ayşe", "Fatma", "Zeynep", "Elif", "Merve", "Selin", "Esra", "Derya",
               "Büşra", "Ece", "Gizem", "Tuğba", "Nazlı", "İrem", "Ceren", "Damla",
               "Sena", "Gamze", "Pınar", "Seda", "Aslı", "Melis", "Özge", "Dilara",
               "Ebru", "Canan"]
LAST_NAMES = ["Yılmaz", "Kaya", "Demir", "Şahin", "Çelik", "Yıldız", "Yıldırım", "Öztürk",
              "Aydın", "Özdemir", "Arslan", "Doğan", "Kılıç", "Aslan", "Çetin", "Kara",
              "Koç", "Kurt", "Özkan", "Şimşek", "Polat", "Özcan", "Korkmaz", "Erdoğan",
              "Yavuz", "Can", "Acar", "Şen", "Aktaş", "Güler", "Bozkurt", "Tekin",
              "Ünal", "Güneş", "Bulut", "Keskin", "Kaplan", "Avcı", "Uçar", "Turan",
              "Işık", "Tunç", "Sarı", "Karaca", "Ateş", "Erdem", "Türk", "Altun",
              "Kalkan", "Duman"]
STREETS = ["Atatürk Cad.", "Cumhuriyet Cad.", "İstiklal Cad.", "Gazi Mustafa Kemal Blv.",
           "Mimar Sinan Sk.", "Fatih Sk.", "Bahar Sk.", "Lale Sk.", "Çiçek Sk.",
           "Deniz Sk.", "Orman Sk.", "Park Cad."]
HOME_NAMES = ["Ev", "Daire", "Aile Evi", "Yazlık", "Şehir Dairesi", "Hafta Sonu Evi"]
ROOM_TEMPLATES = [("Mutfak", "kitchen"), ("Çocuk Odası", "bedroom"),
                  ("Çalışma Odası", "office"), ("Misafir Odası", "bedroom"),
                  ("Antre", "hallway")]
FAULT_TEXT = {
    "ac": ["Klima soğutmuyor", "İç üniteden garip bir ses geliyor",
           "Cihaz birkaç dakika sonra kendiliğinden kapanıyor",
           "Uygulamadan gönderilen komutlara yanıt vermiyor",
           "İç üniteden su damlatıyor"],
    "sensor": ["Sensör yanlış sıcaklık gösteriyor", "Odada kimse olmasa da dolu görünüyor",
               "Sensörün bağlantısı kopuyor"],
    "panel": ["Üretim beklenenden çok düşük", "İnvertör hata kodu veriyor"],
    "battery": ["Batarya tam şarj olmuyor", "Şarj seviyesi çok hızlı düşüyor",
                "Batarya yedek modunda takılı kalıyor"],
}


def pick(weighted):
    items, weights = zip(*weighted)
    return random.choices(items, weights=weights)[0]


def rand_date(a, b):
    return a + timedelta(days=random.randint(0, (b - a).days))


def rand_dt(a, b):
    return a + timedelta(seconds=random.randint(0, int((b - a).total_seconds())))


TR_ASCII = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def email_part(text):
    """Turkish name -> e-mail safe text (lower case, no Turkish characters)."""
    return text.translate(TR_ASCII).lower().replace(" ", "")


def hash_pw(uid, pw):
    salt = f"s{uid}"
    return f"sha256${salt}${hashlib.sha256((salt + pw).encode()).hexdigest()}"


def iso(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S%z")[:-2] + ":" + dt.strftime("%z")[-2:]


writers, files = {}, []


def open_csv(name, header):
    os.makedirs(OUT_DIR, exist_ok=True)
    f = open(os.path.join(OUT_DIR, name + ".csv"), "w", newline="", encoding="utf-8")
    w = csv.writer(f)
    w.writerow(header)
    files.append(f)
    writers[name] = w
    return w


def counts_report(counts):
    print("Rows written:")
    for k, v in counts.items():
        print(f"  {k:<16}{v:>10,}")


# --------------------------------------------------------------------------
# district
# --------------------------------------------------------------------------
district_rows, district_ids = [], {}            # (city, name) -> id
for city, names in DISTRICTS.items():
    for n in names:
        did = len(district_rows) + 1
        district_rows.append((did, city, n))
        district_ids[(city, n)] = did

# --------------------------------------------------------------------------
# app_user (1 = admin, 2..5 = staff, 6 = demo customer, rest = customers)
# --------------------------------------------------------------------------
STAFF = [(1, "Admin", "SmartAir", "admin@smartair.com"),
         (2, "Elif", "Kaya", "elif.kaya@smartair.com"),
         (3, "Burak", "Demir", "burak.demir@smartair.com"),
         (4, "Zeynep", "Arslan", "zeynep.arslan@smartair.com"),
         (5, "Emre", "Koç", "emre.koc@smartair.com")]
users = []
for uid, fn, ln, em in STAFF:
    users.append((uid, fn, ln, em, f"+90530111{uid:04d}", hash_pw(uid, "admin123"),
                  "admin", date(2024, 1, 10) + timedelta(days=uid * 7)))
users.append((6, "Ayşe", "Yılmaz", "demo@smartair.com", "+905302220006",
              hash_pw(6, "demo123"), "customer", date(2024, 3, 15)))
for uid in range(7, N_USERS + 1):
    fn, ln = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
    phone = None if random.random() < 0.10 else (
        "+90" + random.choice(["530", "532", "535", "541", "542", "505", "507"])
        + f"{random.randint(0, 9999999):07d}")
    users.append((uid, fn, ln, f"{email_part(fn)}.{email_part(ln)}{uid}@example.com", phone,
                  hash_pw(uid, "customer123"), "customer",
                  rand_date(date(2024, 1, 1), date(2026, 10, 31))))
customer_ids = list(range(6, N_USERS + 1))

# --------------------------------------------------------------------------
# home, home_member, room
# --------------------------------------------------------------------------
homes, members, rooms = [], {}, {}
member_rows, room_rows = [], []
owners = [6] + random.sample(range(7, N_USERS + 1), N_HOMES - 1)
for hid in range(1, N_HOMES + 1):
    if hid == 1:
        city, dist = "Ankara", "Çankaya"
        area, budget = 120.0, 2500.00
    else:
        city = pick(CITY_WEIGHT.items())
        dist = random.choice(DISTRICTS[city])
        area = round(random.uniform(45, 220), 1)
        budget = None if random.random() < 0.4 else \
            float(round(random.uniform(800, 6000) / 50) * 50)
    addr = f"{random.choice(STREETS)} No:{random.randint(1, 120)}, {dist}/{city}"
    homes.append({"id": hid, "city": city, "district": dist,
                  "district_id": district_ids[(city, dist)], "area": area,
                  "budget": budget, "name": "Ankara Evi" if hid == 1 else
                  random.choice(HOME_NAMES), "address": addr})
    # members: owner + a few others
    mem = {owners[hid - 1]: "owner"}
    extra = [7, 8] if hid == 1 else [random.choice(customer_ids)
                                     for _ in range(random.randint(0, 4))]
    for i, u in enumerate(extra):
        if u not in mem:
            mem[u] = "member" if (hid == 1 and i == 0) or (hid != 1 and
                                                           random.random() < 0.7) \
                else "guest"
    members[hid] = mem
    for u, r in mem.items():
        member_rows.append((u, hid, r))
    # rooms
    n_rooms = 4 if hid == 1 else random.randint(3, 6)
    chosen = [("Salon", "living"), ("Yatak Odası", "bedroom")]
    chosen += random.sample(ROOM_TEMPLATES, n_rooms - 2)
    rooms[hid] = []
    for no, (rn, rt) in enumerate(chosen, 1):
        rooms[hid].append({"no": no, "name": rn, "type": rt})
        room_rows.append((hid, no, rn, rt))

# --------------------------------------------------------------------------
# device_model
# --------------------------------------------------------------------------
model_rows, models_by_type = [], {}
for mid, (brand, name, dtype, price) in enumerate(DEVICE_MODELS, 1):
    stock = 0 if mid in (5, 18) else random.randint(5, 400)   # two sold-out models
    model_rows.append((mid, brand, name, dtype, f"{price:.2f}", stock))
    models_by_type.setdefault(dtype, []).append(mid)
model_info = {mid: DEVICE_MODELS[mid - 1] for mid in range(1, len(DEVICE_MODELS) + 1)}

# --------------------------------------------------------------------------
# device, air_conditioner, battery, comfort_schedule
# --------------------------------------------------------------------------
device_rows, ac_rows, battery_rows, schedule_rows = [], [], [], []
devices = {}           # device_id -> dict
home_state = {h["id"]: {"home": h, "acs": [], "sensors": [], "panel": None,
                        "battery": None} for h in homes}
dev_id = 0


def new_device(hid, mid, room_no):
    global dev_id
    dev_id += 1
    dtype = model_info[mid][2]
    status = "active" if hid == 1 else pick([("active", 93), ("faulty", 4),
                                              ("inactive", 3)])
    d = {"id": dev_id, "home": hid, "model": mid, "type": dtype, "status": status,
         "room_no": room_no}
    devices[dev_id] = d
    prefix = {"ac": "AC", "sensor": "SN", "panel": "PV", "battery": "BT"}[dtype]
    device_rows.append((dev_id, f"SA-{prefix}-{dev_id:06d}", mid, hid, room_no,
                        rand_date(date(2024, 2, 1), date(2026, 9, 30)).isoformat(),
                        status))
    return d


for hid in range(1, N_HOMES + 1):
    st = home_state[hid]
    rl = rooms[hid]
    n_ac = 2 if hid == 1 else random.randint(1, min(len(rl), 4))
    ac_rooms = rl[:2] if hid == 1 else random.sample(rl, n_ac)
    for r in ac_rooms:
        d = new_device(hid, random.choice(models_by_type["ac"]), r["no"])
        mode = "heat" if hid == 1 else pick([("heat", 50), ("eco", 20), ("cool", 5),
                                             ("off", 25)])
        target = {"heat": random.randint(21, 24), "eco": random.randint(19, 21),
                  "cool": random.randint(23, 26), "off": 22}[mode]
        d.update(mode=mode, target=float(target),
                 rated=AC_RATED_KW[model_info[d["model"]][1]], room=r)
        ac_rows.append((d["id"], f"{target:.1f}", mode))
        st["acs"].append(d)
        s = new_device(hid, random.choice(models_by_type["sensor"]), r["no"])
        s.update(ac=d, room=r)
        st["sensors"].append(s)
    if hid == 1 or random.random() < 0.75:
        p = new_device(hid, random.choice(models_by_type["panel"]), None)
        p["kw"] = PANEL_KW[model_info[p["model"]][1]]
        st["panel"] = p
        if hid == 1 or random.random() < 0.6:
            b = new_device(hid, random.choice(models_by_type["battery"]), None)
            bmode = "tariff" if hid == 1 else pick([("self_consumption", 50),
                                                    ("tariff", 35), ("backup", 15)])
            reserve = 20 if hid == 1 else random.choice([10, 15, 20, 30])
            cap = BATTERY_KWH[model_info[b["model"]][1]]
            b.update(cap=cap, bmode=bmode, reserve=reserve,
                     soc=random.uniform(40, 90))
            battery_rows.append((b["id"], f"{cap:.2f}", bmode, reserve))
            st["battery"] = b

# comfort schedules (each row = one day)
sched_id, scheduled_acs = 0, set()
for st in home_state.values():
    for ac in st["acs"]:
        if random.random() > 0.65 and st["home"]["id"] != 1:
            continue
        scheduled_acs.add(ac["id"])
        morning = random.choice(["06:30", "07:00", "07:30"])
        mtemp = float(random.randint(21, 24))
        rows = [(d, morning, "heat", mtemp) for d in range(1, 6)]
        if random.random() < 0.6:
            rows += [(d, "22:30", "eco", float(random.randint(18, 20)))
                     for d in range(1, 6)]
            rows += [(d, "09:00", "heat", mtemp) for d in (6, 7)]
        for day, tm, mode, temp in rows:
            sched_id += 1
            schedule_rows.append((sched_id, ac["id"], day, tm + ":00", mode,
                                  f"{temp:.1f}", "t" if random.random() < 0.85 else "f"))

# --------------------------------------------------------------------------
# measurement (hourly, chronological)
# --------------------------------------------------------------------------
active = lambda d: d["status"] == "active"
rows_per_hour = 0
for st in home_state.values():
    rows_per_hour += sum(1 for a in st["acs"] if active(a))
    rows_per_hour += 2 * sum(1 for s in st["sensors"] if active(s))
    rows_per_hour += 1 if st["panel"] and active(st["panel"]) else 0
    rows_per_hour += 1 if st["battery"] and active(st["battery"]) else 0
hours = TARGET_MEASUREMENTS // rows_per_hour
meas_start = MEAS_END - timedelta(hours=hours - 1)


def occupancy_p(rtype, h):
    if rtype == "bedroom":
        return 0.85 if (h >= 22 or h < 7) else 0.15
    if rtype in ("living", "kitchen"):
        return 0.05 if (h < 7) else 0.2 if h < 17 else 0.75 if h < 23 else 0.2
    if rtype == "office":
        return 0.5 if 9 <= h < 18 else 0.05
    return 0.2


def clip(x, lo, hi):
    return max(lo, min(hi, x))


w_meas = open_csv("measurement", ["measurement_id", "device_id", "metric",
                                  "measured_at", "value"])
mid_ = 0
cloud = {}
for hr in range(hours):
    t = meas_start + timedelta(hours=hr)
    ts, hod, day = iso(t), t.hour, t.date()
    sun = math.sin(math.pi * (hod + 0.5 - 7) / 10) if 7 <= hod < 17 else 0.0
    for hid, st in home_state.items():
        city = st["home"]["city"]
        out_t = CITY_NOV_TEMP[city] + 4 * math.sin(math.pi * (hod - 9) / 12) \
            + random.uniform(-1, 1)
        if (hid, day) not in cloud:
            cloud[(hid, day)] = random.uniform(0.2, 1.0)
        prod = 0.0
        if st["panel"]:
            prod = st["panel"]["kw"] * sun * cloud[(hid, day)] * random.uniform(0.9, 1.0)
        for ac in st["acs"]:
            if not active(ac):
                continue
            if ac["mode"] == "off":
                val = 0.0
            else:
                if ac["mode"] == "cool":
                    duty = clip((out_t - ac["target"] + 6) / 14, 0.05, 1)
                else:
                    duty = clip((ac["target"] - out_t) / 14, 0.05, 1)
                occ = 1.0 if (6 <= hod < 10 or 17 <= hod < 24) else 0.5
                eco = 0.6 if ac["mode"] == "eco" else 1.0
                val = ac["rated"] * duty * occ * eco * random.uniform(0.7, 1.1)
            mid_ += 1
            w_meas.writerow((mid_, ac["id"], "energy_consumed", ts, f"{val:.3f}"))
        for s in st["sensors"]:
            if not active(s):
                continue
            ac = s["ac"]
            if ac["mode"] == "off":
                temp = 15 + out_t * 0.35 + random.gauss(0, 0.6)
            else:
                temp = ac["target"] - (1 if ac["mode"] == "eco" else 0) \
                    + random.gauss(0, 0.6)
            occ = random.randint(1, 3) if random.random() < occupancy_p(
                s["room"]["type"], hod) else 0
            mid_ += 1
            w_meas.writerow((mid_, s["id"], "temperature", ts, f"{temp:.2f}"))
            mid_ += 1
            w_meas.writerow((mid_, s["id"], "occupancy", ts, f"{occ:.3f}"))
        if st["panel"] and active(st["panel"]):
            mid_ += 1
            w_meas.writerow((mid_, st["panel"]["id"], "energy_produced", ts,
                             f"{prod:.3f}"))
        b = st["battery"]
        if b and active(b):
            soc = b["soc"] + prod / b["cap"] * 100 * 0.92
            if 17 <= hod < 23:
                soc -= random.uniform(5, 9) * (1.4 if b["bmode"] == "tariff" else 1.0)
            else:
                soc -= random.uniform(0.1, 0.6)
            if b["bmode"] == "backup":
                soc = max(soc, 80.0)
            b["soc"] = clip(soc, float(b["reserve"]), 100.0)
            mid_ += 1
            w_meas.writerow((mid_, b["id"], "charge_level", ts, f"{b['soc']:.3f}"))
n_measurements = mid_

# --------------------------------------------------------------------------
# command (~300k)
# --------------------------------------------------------------------------
cmd_devices = [d for d in devices.values() if d["type"] in ("ac", "battery")
               and active(d)]
ac_devs = [d for d in cmd_devices if d["type"] == "ac"]
bat_devs = [d for d in cmd_devices if d["type"] == "battery"]
HOUR_W = [1, 1, 1, 1, 1, 2, 4, 8, 8, 5, 4, 4, 4, 4, 4, 5, 6, 8, 10, 10, 9, 7, 4, 2]
cmds = []
cmd_start = NOW - timedelta(days=180)
for _ in range(TARGET_COMMANDS):
    is_bat = bat_devs and random.random() < 0.06
    d = random.choice(bat_devs if is_bat else ac_devs)
    if is_bat:
        ctype = random.choice(["set_battery_mode", "set_reserve"])
        val = random.choice(["self_consumption", "tariff", "backup"]) \
            if ctype == "set_battery_mode" else str(random.choice([10, 15, 20, 30, 40]))
        src = pick([("user", 55), ("system", 45)])
    else:
        ctype = pick([("power", 45), ("set_temp", 40), ("set_mode", 15)])
        val = random.choice(["on", "off"]) if ctype == "power" else \
            str(random.randint(18, 26)) if ctype == "set_temp" else \
            random.choice(["cool", "heat", "eco"])
        src = pick([("user", 40), ("schedule", 45), ("system", 15)])
        if src == "schedule" and d["id"] not in scheduled_acs:
            src = "user"
    uid = random.choice(list(members[d["home"]])) if src == "user" else None
    day = cmd_start + timedelta(days=random.randint(0, 179))
    hr = random.choices(range(24), weights=HOUR_W)[0]
    when = day.replace(hour=hr, minute=random.randint(0, 59),
                       second=random.randint(0, 59), microsecond=0)
    cmds.append((when, d["id"], uid, ctype, val, src))
cmds.sort(key=lambda r: r[0])
w_cmd = open_csv("command", ["command_id", "device_id", "user_id", "issued_at",
                             "command_type", "new_value", "source"])
for i, (when, did, uid, ctype, val, src) in enumerate(cmds, 1):
    w_cmd.writerow((i, did, uid, iso(when), ctype, val, src))

# --------------------------------------------------------------------------
# purchase_order
# --------------------------------------------------------------------------
orders = []
for _ in range(N_ORDERS):
    uid = random.choice(customer_ids)
    mid = random.randint(1, len(DEVICE_MODELS))
    status = pick([("completed", 75), ("pending", 10), ("cancelled", 15)])
    when = rand_dt(NOW - timedelta(days=14), NOW) if status == "pending" else \
        rand_dt(NOW - timedelta(days=365), NOW)
    price = DEVICE_MODELS[mid - 1][3] * random.choice([0.92, 0.95, 1.0, 1.0, 1.0, 1.04])
    qty = pick([(1, 80), (2, 15), (3, 3), (4, 2)])
    orders.append((when, uid, mid, qty, round(price, 2), status))
for when, mid, qty, st_ in [(NOW - timedelta(days=200), 1, 1, "completed"),
                            (NOW - timedelta(days=90), 7, 2, "completed"),
                            (NOW - timedelta(days=3), 15, 1, "pending")]:
    orders.append((when, 6, mid, qty, float(DEVICE_MODELS[mid - 1][3]), st_))
orders.sort(key=lambda r: r[0])

# --------------------------------------------------------------------------
# fault_report
# --------------------------------------------------------------------------
faulty = [d for d in devices.values() if d["status"] == "faulty"]
others = [d for d in devices.values() if d["status"] != "faulty"]
fault_rows = []
fault_inputs = []
for i in range(N_FAULTS):
    d = random.choice(faulty) if (faulty and i < len(faulty)) else random.choice(others)
    uid = random.choice(list(members[d["home"]]))
    opened = rand_dt(NOW - timedelta(days=365), NOW - timedelta(hours=2))
    fault_inputs.append((opened, d, uid))
fault_inputs.sort(key=lambda r: r[0])
for rid, (opened, d, uid) in enumerate(fault_inputs, 1):
    if d["status"] == "faulty":
        status = pick([("open", 60), ("in_progress", 40)])
    elif opened > NOW - timedelta(days=3):
        status = pick([("open", 60), ("in_progress", 40)])
    else:
        status = pick([("resolved", 70), ("in_progress", 10), ("open", 20)])
    resolved = iso(min(opened + timedelta(hours=random.randint(1, 240)), NOW)) \
        if status == "resolved" else None
    fault_rows.append((rid, d["id"], uid, iso(opened),
                       random.choice(FAULT_TEXT[d["type"]]), status, resolved))

# --------------------------------------------------------------------------
# planned_outage (incl. upcoming ones so the "outage preparation" demo works)
# --------------------------------------------------------------------------
home_districts = sorted({h["district_id"] for h in homes})
outages = []
for _ in range(N_RANDOM_OUTAGES):
    start = rand_dt(NOW - timedelta(days=180), NOW + timedelta(days=25))
    start = start.replace(hour=random.randint(8, 16), minute=0, second=0, microsecond=0)
    outages.append((random.choice(home_districts), start,
                    start + timedelta(hours=random.randint(2, 8))))
for _ in range(12):                                   # upcoming, next 3 weeks
    start = (NOW + timedelta(days=random.randint(1, 21))).replace(
        hour=random.randint(8, 16), minute=0, second=0, microsecond=0)
    outages.append((random.choice(home_districts), start,
                    start + timedelta(hours=random.randint(2, 8))))
cankaya = district_ids[("Ankara", "Çankaya")]          # demo user's district
demo_start = (NOW + timedelta(days=2)).replace(hour=10)   # always 2 days ahead
outages.append((cankaya, demo_start, demo_start + timedelta(hours=6)))
outages.sort(key=lambda r: r[1])

# --------------------------------------------------------------------------
# write the remaining CSVs
# --------------------------------------------------------------------------
open_csv("district", ["district_id", "city", "name"]).writerows(district_rows)
open_csv("app_user", ["user_id", "first_name", "last_name", "email", "phone",
                      "password_hash", "account_type", "registered_at"]) \
    .writerows(users)
open_csv("home", ["home_id", "name", "district_id", "address", "area_m2",
                  "monthly_budget_try"]).writerows(
    (h["id"], h["name"], h["district_id"], h["address"], f"{h['area']:.1f}",
     None if h["budget"] is None else f"{h['budget']:.2f}") for h in homes)
open_csv("home_member", ["user_id", "home_id", "member_role"]).writerows(member_rows)
open_csv("room", ["home_id", "room_no", "name", "room_type"]).writerows(room_rows)
open_csv("device_model", ["model_id", "brand", "model_name", "device_type", "price",
                          "stock"]).writerows(model_rows)
open_csv("device", ["device_id", "serial_no", "model_id", "home_id", "room_no",
                    "installed_at", "status"]).writerows(device_rows)
open_csv("air_conditioner", ["device_id", "target_temp", "mode"]).writerows(ac_rows)
open_csv("battery", ["device_id", "capacity_kwh", "battery_mode",
                     "min_reserve_pct"]).writerows(battery_rows)
open_csv("comfort_schedule", ["schedule_id", "device_id", "day_of_week", "start_time",
                              "mode", "target_temp", "is_active"]) \
    .writerows(schedule_rows)
open_csv("purchase_order", ["order_id", "user_id", "model_id", "quantity", "unit_price",
                            "ordered_at", "status"]).writerows(
    (i, uid, mid, q, f"{p:.2f}", iso(w), s)
    for i, (w, uid, mid, q, p, s) in enumerate(orders, 1))
open_csv("fault_report", ["report_id", "device_id", "user_id", "opened_at",
                          "description", "status", "resolved_at"]).writerows(fault_rows)
open_csv("planned_outage", ["outage_id", "district_id", "starts_at", "ends_at"]) \
    .writerows((i, d, iso(s), iso(e)) for i, (d, s, e) in enumerate(outages, 1))

for f in files:
    f.close()

counts_report({"district": len(district_rows), "app_user": len(users),
               "home": len(homes), "home_member": len(member_rows),
               "room": len(room_rows), "device_model": len(model_rows),
               "device": len(device_rows), "air_conditioner": len(ac_rows),
               "battery": len(battery_rows), "comfort_schedule": len(schedule_rows),
               "measurement": n_measurements, "command": len(cmds),
               "purchase_order": len(orders), "fault_report": len(fault_rows),
               "planned_outage": len(outages)})
print(f"CSV files written to: {OUT_DIR}")