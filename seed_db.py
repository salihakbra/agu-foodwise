"""Creates the SQLite schema and seeds the 23 official Dec-2026 AGU SKS menu days.
Attendance (target_portions) is transparent SYNTHETIC data, Zero-PII, for pipeline demonstration only."""
import os, sqlite3, sys

DB_PATH = os.environ.get("FOODWISE_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "agu_foodwise.db"))

COLS = ["date", "day_of_week", "weekday_num", "is_friday_glb", "instruction_mode", "academic_period",
        "academic_intensity_score", "temp_c", "weather_condition", "soup", "soup_kcal", "main_dish", "main_kcal",
        "vegetarian_dish", "veg_kcal", "side_dish", "side_kcal", "dessert_extra", "extra_kcal",
        "main_dish_category", "kcal_vegetarian_option", "kcal_main_option", "menu_popularity_score",
        "est_plate_waste_pct", "target_portions"]
INT = {"weekday_num", "is_friday_glb", "temp_c", "soup_kcal", "main_kcal", "veg_kcal", "side_kcal", "extra_kcal",
       "kcal_vegetarian_option", "kcal_main_option", "target_portions"}
FLOAT = {"academic_intensity_score", "menu_popularity_score", "est_plate_waste_pct"}

RAW = """
2026-12-01 | Tuesday | 2 | 0 | In_Person | Course_Withdrawal_Post_Midterm | 0.92 | 9 | Partly_Cloudy | Domates Corba | 63 | Gar. Firin Tavuk | 330 | Zyt Pirasa | 182 | Soslu Makarna | 300 | Salata Bar | 90 | Poultry | 635 | 783 | 3.9 | 11.5 | 1318
2026-12-02 | Wednesday | 3 | 0 | In_Person | Course_Withdrawal_Post_Midterm | 0.92 | 10 | Clear | Mercimek Corba | 81 | Pureli Kofte | 367 | Sebze Buketi | 180 | Eriste Kavurma | 525 | Ayran | 80 | Red_Meat_Kofte | 866 | 1053 | 4.8 | 7.0 | 1460
2026-12-03 | Thursday | 4 | 0 | In_Person | Withdrawal_and_Active_Learning_Fest | 0.94 | 8 | Partly_Cloudy | Yogurt Corba | 100 | Etli Nohut | 427 | Ispanak Borani | 280 | Seh. Pirinc Pilavi | 367 | Velvet Pasta | 380 | Legumes | 1127 | 1274 | 4.1 | 10.5 | 1365
2026-12-04 | Friday | 5 | 1 | In_Person | Active_Learning_Festival | 0.88 | 9 | Overcast | Ezogelin Corba | 67 | Karniyarik | 285 | Firin Turlu | 177 | Bulgur Pilavi | 285 | Cacik | 82 | Meat_Vegetable | 611 | 719 | 3.6 | 13.5 | 1109
2026-12-07 | Monday | 1 | 0 | In_Person | Active_Learning_Festival | 0.88 | -2 | Snow | Koylu Corba | 120 | Pilic Fajita | 422 | Firin Karnabahar | 245 | Pirinc Pilavi | 367 | Salata Bar | 90 | Poultry | 822 | 999 | 4.5 | 8.5 | 1280
2026-12-08 | Tuesday | 2 | 0 | Online | Active_Learning_Fest_Online_Day | 0.15 | -4 | Snow | Ezogelin Corba | 67 | Firin Patates Oturtma | 450 | Zyt Pirasa | 182 | Napoliten Makarna | 300 | Tiramisu | 440 | Meat_Vegetable | 989 | 1257 | 3.8 | 12.0 | 325
2026-12-09 | Wednesday | 3 | 0 | In_Person | Active_Learning_Festival | 0.88 | -3 | Snow | Yayla Corba | 100 | Izmir Kofte | 350 | Bezelye Yemegi | 260 | Sebzeli Bulgur Pilavi | 285 | Karisik Icecek | 104 | Red_Meat_Kofte | 749 | 839 | 4.4 | 9.0 | 1250
2026-12-10 | Thursday | 4 | 0 | In_Person | Active_Learning_Festival | 0.88 | 1 | Overcast | Zer. Mercimek Corba | 81 | Etli Kuru Fasulye | 292 | Zeytinyagli Brokoli | 90 | Seh. Pirinc Pilavi | 367 | Supangle | 286 | Legumes | 824 | 1026 | 4.0 | 11.0 | 1339
2026-12-11 | Friday | 5 | 1 | In_Person | Active_Learning_Festival | 0.88 | 3 | Partly_Cloudy | Toyga Corba | 96 | Bahcivan Kebabi | 357 | Ispanak Borani | 280 | Peynirli Borek | 324 | Meyve | 55 | Red_Meat_Kofte | 755 | 832 | 3.7 | 12.5 | 1131
2026-12-14 | Monday | 1 | 0 | In_Person | Active_Learning_Festival | 0.88 | 4 | Clear | Mercimek Corba | 81 | Firin Tavuk Baget | 330 | Zeytinyagli Brokoli | 90 | Seh. Pirinc Pilavi | 367 | Salata Bar | 90 | Poultry | 628 | 868 | 3.8 | 12.0 | 1330
2026-12-15 | Tuesday | 2 | 0 | In_Person | Regular_Instruction_Week | 0.84 | 5 | Partly_Cloudy | Arapasi Corba | 111 | Kiymali Ispanak | 190 | Patates Yemegi | 240 | Sebzeli Kuskus | 305 | Profiterol | 357 | Meat_Vegetable | 1013 | 963 | 2.6 | 21.5 | 1131
2026-12-16 | Wednesday | 3 | 0 | In_Person | Regular_Instruction_Week | 0.84 | 2 | Rain | Suzme Mercimek Corba | 81 | Dalyan Kofte | 400 | Firin Karnabahar | 177 | Bulgur Pilavi | 285 | Tarator | 153 | Red_Meat_Kofte | 696 | 919 | 4.3 | 9.5 | 1292
2026-12-17 | Thursday | 4 | 0 | In_Person | Regular_Instruction_Week | 0.84 | 1 | Overcast | Sebze Corba | 66 | Hatay Usulu Tavuk Doner+Tursu | 300 | Kabak Mucver | 130 | Pirinc Pilavi | 367 | Karisik Icecek | 104 | Poultry | 667 | 837 | 4.9 | 6.5 | 1449
2026-12-18 | Friday | 5 | 1 | In_Person | Regular_Instruction_Week | 0.84 | 0 | Snow | Ezogelin Corba | 67 | Manti+Yogurt | 425 | Zyt. Fasulye | 160 | Barbunya Pilaki | 580 | Browni | 382 | Traditional_Pastry | 1189 | 1454 | 5.0 | 6.0 | 1129
2026-12-21 | Monday | 1 | 0 | In_Person | Pre_Finals_Project_and_Quiz_Week | 0.90 | 3 | Partly_Cloudy | Mercimek Corba | 81 | Pilic Elbasan Tava | 502 | Besamel Soslu Ispanak | 280 | Pirinc Pilavi | 367 | Salata Bar | 90 | Poultry | 818 | 1040 | 4.1 | 10.5 | 1385
2026-12-22 | Tuesday | 2 | 0 | In_Person | Pre_Finals_Project_and_Quiz_Week | 0.90 | 4 | Clear | Anadolu Corba | 130 | Sehriyeli Guvec | 502 | Firin Karnabahar | 245 | Gul Boregi | 367 | Dilim Yas Pasta | 380 | Red_Meat_Kofte | 1122 | 1379 | 4.2 | 10.0 | 1393
2026-12-23 | Wednesday | 3 | 0 | In_Person | Pre_Finals_Project_and_Quiz_Week | 0.90 | 2 | Overcast | Yayla Corba | 100 | Hamburger Kofte+Firin Patates | 600 | Pirasa Yemegi | 182 | Salcali Makarna | 300 | Karisik Icecek | 104 | Red_Meat_Kofte | 686 | 1104 | 4.7 | 7.5 | 1460
2026-12-24 | Thursday | 4 | 0 | In_Person | Pre_Finals_Project_and_Quiz_Week | 0.90 | -1 | Snow | Ezogelin Corba | 67 | Etli Nohut | 427 | Kabak Kalye | 160 | Pirinc Pilavi | 367 | Havuc Dilim Baklava | 412 | Legumes | 1006 | 1273 | 4.2 | 10.0 | 1236
2026-12-25 | Friday | 5 | 1 | In_Person | Pre_Finals_Project_and_Quiz_Week | 0.90 | 1 | Partly_Cloudy | Tutmac Corba | 96 | Kiymali Sebze Kebabi | 282 | Firin Turlu | 177 | Dom. Bulgur Pilavi | 322 | Haydari | 96 | Meat_Vegetable | 691 | 796 | 3.3 | 15.5 | 1089
2026-12-28 | Monday | 1 | 0 | In_Person | Pre_Finals_Project_and_Quiz_Week | 0.90 | 2 | Overcast | Mercimek Corba | 81 | Kiymali Ispanak | 190 | Bes. Soslu Brokoli | 280 | Penne Makarna | 300 | Hashasli Revani | 300 | Meat_Vegetable | 961 | 871 | 2.5 | 22.0 | 1176
2026-12-29 | Tuesday | 2 | 0 | In_Person | Pre_Finals_Project_and_Quiz_Week | 0.90 | 3 | Partly_Cloudy | Seh. Corba | 120 | Tavuk Tantuni Sogus | 240 | Sebze Mix | 180 | Mercimekli Bulgur Pilavi | 310 | Ayran | 80 | Poultry | 690 | 750 | 4.5 | 8.5 | 1425
2026-12-30 | Wednesday | 3 | 0 | In_Person | Pre_Finals_Project_and_Quiz_Week | 0.90 | 1 | Rain | Tavuk Suyu Corba | 108 | Etli Kuru Fasulye | 292 | Kabak Sandal | 160 | Pirinc Pilavi | 367 | Puding | 253 | Legumes | 888 | 1020 | 3.9 | 11.5 | 1270
2026-12-31 | Thursday | 4 | 0 | In_Person | New_Year_Eve_Term_Wrapup | 0.68 | 0 | Overcast | Ezogelin Corba | 67 | Eksili Kofte | 327 | Patates Borani | 250 | Cevizli Eriste | 550 | Salata Bar | 90 | Red_Meat_Kofte | 957 | 1034 | 4.2 | 10.0 | 1296
"""


def get_conn(readonly=True):
    """Menu queries use a read-only connection (SQLite URI mode=ro)."""
    if readonly:
        c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    else:
        c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def parse_rows():
    rows = []
    for line in RAW.strip().splitlines():
        parts = [p.strip() for p in line.split(" | ")]
        assert len(parts) == len(COLS), f"bad row: {line[:30]}"
        rec = {}
        for col, val in zip(COLS, parts):
            rec[col] = int(val) if col in INT else float(val) if col in FLOAT else val
        rows.append(rec)
    return rows


def seed(force=False):
    if os.path.exists(DB_PATH) and not force:
        return False
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    types = {c: "INTEGER" if c in INT else "REAL" if c in FLOAT else "TEXT" for c in COLS}
    ddl = ", ".join(f"{c} {types[c]} NOT NULL" + (" PRIMARY KEY" if c == "date" else "") for c in COLS)
    con = sqlite3.connect(DB_PATH)
    con.execute(f"CREATE TABLE canteen_records ({ddl})")
    con.executemany(f"INSERT INTO canteen_records ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
                    [tuple(r[c] for c in COLS) for r in parse_rows()])
    con.commit()
    con.close()
    return True


if __name__ == "__main__":
    print("seeded" if seed(force="--force" in sys.argv) else "exists", DB_PATH)
