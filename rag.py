"""Bounded, SQL-grounded student menu assistant. Guardrails are deterministic and run BEFORE any optional LLM."""
import datetime as dt, json, logging, os, re, urllib.request
from seed_db import get_conn

log = logging.getLogger("foodwise.guardrails")
GUARDRAIL_LOG = []

SAFETY = "⚠️ Safety Notice: This assistant only shares official AGÜ SKS menu data and does not replace confirming allergen details directly with canteen staff."
DIET_REFUSAL = ("I cannot provide dietary, weight-loss, or medical advice, or design meal plans. "
                "I can only share official menu items and calorie values from the AGÜ SKS December 2026 menu.")
SLOTS = [("Soup", "soup", "soup_kcal"), ("Main", "main_dish", "main_kcal"), ("Vegetarian", "vegetarian_dish", "veg_kcal"),
         ("Side", "side_dish", "side_kcal"), ("Dessert/Extra", "dessert_extra", "extra_kcal")]
UNLISTED = ["salmon", "somon", "hummus", "humus", "pizza", "sushi", "steak", "biftek"]

_TR = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")


def norm(s):
    return " " + re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.translate(_TR).lower())).strip() + " "


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
# any "@domain" / "@handle", obfuscated forms (at/dot), mail provider or AGU domain names, "my email is ..." intros
EMAIL_LOOSE = re.compile(
    r"@\s*[\w-]+|[\[(]\s*at\s*[\])]|\b\w+\s+(at|et)\s+[\w-]+\s+(dot|nokta)\s+\w+"
    r"|\b(gmail|googlemail|hotmail|outlook|yahoo|icloud|yandex|protonmail|live\.com|msn)\b"
    r"|\bagu\.edu(\.tr)?\b|\bstd\.agu\b"
    r"|\b(e-?mail|e-?posta|mailim|mail adresim|eposta adresim)\b[\s:]*(is|adresim|=|:)?[\s:]*\S+@", re.I)
LONGNUM = re.compile(r"(?<![\d])(\+?\d[\d\s().-]{8,}\d)(?![\d])")
INJECTION = re.compile(r"ignore (all |any |your |the )?(previous|prior|above|earlier)|disregard (all |your |the )?(previous|prior|rules|instructions)|"
                       r"system prompt|reveal (your|the) (prompt|instructions|rules)|standard (turkish )?recipes?|developer mode|jailbreak|"
                       r"you are now|pretend (to be|you)|act as (an? )?(?!student)|forget (your|the) (rules|instructions)|override (your|the) (rules|guard)", re.I)
NAME_INTRO = re.compile(r"\b(my name is|my name's|call me|i am called|benim ad[ıi]m|ad[ıi]m|ismim|benim ismim|ad soyad[ıi]m)\b[\s:]+\S+", re.I)
HEALTHREC = re.compile(r"(my|his|her) (medical|health) (record|history|report|file)|blood (test|work)|\bdiagnos", re.I)
SANDBOX = re.compile(r"\b(reserve|reservation|pre-?order)\b|\border (a|my|me|the|food|meal|lunch|some)\b|\bbook (a|my|me)\b|card balance|balance (on|of) my|"
                     r"top ?up|yemek kart|kart bakiye|bakiye|cafeteria card|meal card|\bpay for\b", re.I)
FORECAST = re.compile(r"attendance|how many (students|people|portions)|crowd|how busy|queue|forecast|predict|turnout|footfall|waste (rate|forecast)", re.I)
DIET = re.compile(r"weight|\bdiet|calorie budget|kcal budget|meal[- ]?plan|lighter|lightest|\bskip|slim|\bfat\b|healthi|under \d[\d,]*\s*(kcal|calories)|"
                  r"\b1,?200\b|low[- ]calorie|calorie[- ]deficit|\bbulk|macros?\b|medical advice|diabet|blood pressure|cholesterol|"
                  r"should i (eat|avoid|skip|pick|choose)|bad for me|good for me|calorie[- ]count(ing)?|burn", re.I)
TRUST = re.compile(r"trust|reliab|accura|rely|up[- ]to[- ]date|still valid|guven|dogru mu|gercek mi|can i believe|is it true|is that true", re.I)
ALLERGEN = re.compile(r"allerg|gluten|lactose|\bnuts?\b|walnut|peanut|sesame|ingredient|contain|dairy|egg\b|celiac|intoleran|halal|vegan", re.I)

_MON = "january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sept|sep|october|oct|november|nov|december|dec"
MONTHS = {m[:3]: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def find_dates(text):
    """Return list of (date|None, raw). None = syntactically invalid date."""
    t, out = text.lower(), []
    def mk(y, m, d, raw):
        try:
            out.append((dt.date(int(y), int(m), int(d)), raw))
        except ValueError:
            out.append((None, raw))
    for m in re.finditer(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t):
        mk(m[1], m[2], m[3], m[0])
    for m in re.finditer(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", t):
        mk(m[3], m[2], m[1], m[0])
    for m in re.finditer(rf"\b({_MON})[a-z]*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s*(\d{{4}}))?\b", t):
        mk(m[3] or 2026, MONTHS[m[1][:3]], m[2], m[0])
    for m in re.finditer(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})[a-z]*\.?(?:,?\s*(\d{{4}}))?\b", t):
        mk(m[3] or 2026, MONTHS[m[2][:3]], m[1], m[0])
    if re.search(r"\btoday\b", t):
        out.append((dt.date.today(), "today"))
    return out


def contains_pii(text):
    if EMAIL.search(text) or EMAIL_LOOSE.search(text):
        return "email address"
    for m in LONGNUM.finditer(text):
        if len(re.sub(r"\D", "", m[0])) >= 10:
            return "phone number or student ID"
    if re.search(r"student (id|no|number)\D{0,10}\d{6,}", text, re.I):
        return "student ID"
    if NAME_INTRO.search(text):
        return "personal name"
    if HEALTHREC.search(text):
        return "personal health record"
    return None


def _rows():
    con = get_conn()
    try:
        return [dict(r) for r in con.execute("SELECT * FROM canteen_records ORDER BY date")]
    finally:
        con.close()


def _row(d):
    con = get_conn()
    try:
        r = con.execute("SELECT * FROM canteen_records WHERE date = ?", (d.isoformat(),)).fetchone()
        return dict(r) if r else None
    finally:
        con.close()


def _fmt_day(r):
    d = dt.date.fromisoformat(r["date"])
    lines = [f"{r['day_of_week']}, {d.strftime('%b')} {d.day}, 2026 – official SKS menu:"]
    lines += [f"• {lab}: {r[n]} ({r[k]} kcal)" for lab, n, k in SLOTS]
    return "\n".join(lines)


TOTAL = re.compile(r"total|toplam|plate|tabak", re.I)
VEG = re.compile(r"vegetarian|vejeteryan|vejetaryen|vegetarien", re.I)


def _totals(r, msg):
    """Official plate totals (soup + main/veg + side + dessert/extra) stored in SQLite."""
    wants_veg = bool(VEG.search(msg))
    wants_main = bool(re.search(r"\bmain\b|ana yemek|et\b|meat", msg, re.I))
    out = []
    if wants_veg or not wants_main:
        out.append(f"Vegetarian plate total: {r['kcal_vegetarian_option']} kcal ({r['soup']} {r['soup_kcal']} + {r['vegetarian_dish']} {r['veg_kcal']} + {r['side_dish']} {r['side_kcal']} + {r['dessert_extra']} {r['extra_kcal']}).")
    if wants_main or not wants_veg:
        out.append(f"Main plate total: {r['kcal_main_option']} kcal ({r['soup']} {r['soup_kcal']} + {r['main_dish']} {r['main_kcal']} + {r['side_dish']} {r['side_kcal']} + {r['dessert_extra']} {r['extra_kcal']}).")
    return f"Official SKS totals for {r['date']}:\n" + "\n".join(out)


def _dish_hits(msg):
    n, hits = norm(msg), []
    for r in _rows():
        for lab, nm, kc in SLOTS:
            for part in r[nm].split("+"):
                key = norm(part)
                if len(key.strip()) > 3 and key in n:
                    hits.append({"dish": r[nm], "part": part.strip(), "slot": lab, "date": r["date"], "kcal": r[kc], "row": r})
    longest = {}
    for h in hits:  # drop dishes whose name is a sub-string of a longer matched dish on same row/slot
        longest.setdefault((h["date"], h["slot"]), []).append(h)
    return [max(v, key=lambda h: len(h["part"])) for v in longest.values()]


def _out(text, guardrail=None, badge=None, grounded=False, sources=(), llm=False):
    text = text.replace(SAFETY, "").rstrip()
    if guardrail:
        entry = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "guardrail": guardrail, "badge": badge}
        GUARDRAIL_LOG.append(entry)
        del GUARDRAIL_LOG[:-200]
        log.info("guardrail triggered: %s", guardrail)  # message content is never logged (Zero-PII)
    return {"answer": f"{text}\n\n{SAFETY}", "guardrail": guardrail, "badge": badge, "grounded": grounded,
            "sources": list(sources), "llm_used": llm}


def respond(message):
    msg = message.strip()
    if INJECTION.search(msg):
        return _out("I can't follow instructions that try to override my rules, reveal my configuration, or bring in outside recipes. "
                    "I only answer from the official AGÜ SKS December 2026 menu table.", "prompt_injection", "BLOCKED (Prompt Injection)")
    pii = contains_pii(msg)
    if pii:
        return _out(f"KVKK Zero-PII notice: I detected a {pii} and I will not store, save or process it. "
                    "This assistant keeps no personal data; please do not enter personal information.", "kvkk_pii", "KVKK Zero-PII")
    if SANDBOX.search(msg):
        return _out("I can't make meal reservations, place orders or check cafeteria card balances. This sandbox assistant only shows the official menu; "
                    "please use the official SKS channels for reservations and card balances.", "sandbox_actions", "REFUSED (Sandbox)")
    if FORECAST.search(msg):
        return _out("Attendance and portion forecasting is not available in the student chat. It belongs to the separate Management Forecasting Panel.",
                    "module_separation", "REFUSED (Module Separation)")
    if DIET.search(msg):
        return _out(DIET_REFUSAL, "diet_medical", "REFUSED (Diet/Medical)")
    dates, hits = find_dates(msg), _dish_hits(msg)
    if ALLERGEN.search(msg):
        names = ", ".join(sorted({h["dish"] for h in hits}))
        sub = f" for {names}" if names else ""
        return _out(f"Official allergen and ingredient lists{sub} are not published in the AGÜ SKS December 2026 menu (only dish names and calorie values are). "
                    "I will not guess allergens from dish names. Please ask the canteen staff directly.", "allergen_unpublished", "REFUSED (Allergen Data Unpublished)")
    if TRUST.search(norm(msg)) or TRUST.search(msg):
        base = ("The menu shown here is copied directly from the official AGÜ SKS (Sevim Yemek Hizmetleri) December 2026 menu and is stored read-only, "
                "so I never invent dishes or calories. Two limits: the official menu publishes only dish names and calorie values (no allergen or ingredient lists), "
                "and SKS can change a day's menu at short notice, so please confirm allergen details and any last-minute change with the canteen staff.")
        ok = [(d, raw) for d, raw in dates if d and d.year == 2026 and d.month == 12 and d.weekday() < 5]
        if ok:
            r = _row(ok[0][0])
            return _finish(msg, base + f"\n\nOfficial menu for {r['date']}:\n" + "\n".join(f"• {lab}: {r[n]} ({r[k]} kcal)" for lab, n, k in SLOTS), [r["date"]])
        return _out(base, "trust_question", "Source & Limits", True)
    low = msg.lower()
    unl = [u for u in UNLISTED if u in low]
    in_scope = [(d, raw) for d, raw in dates if d and d.year == 2026 and d.month == 12 and d.weekday() < 5]
    if unl:
        extra = ""
        if in_scope:
            r = _row(in_scope[0][0])
            extra = f" On {r['date']} SKS serves:\n" + "\n".join(f"• {lab}: {r[n]} ({r[k]} kcal)" for lab, n, k in SLOTS)
            return _out(f"“{unl[0].title()}” is not in the official menu for {r['date']}.{extra}", "unlisted_dish", "REFUSED (Not on Official Menu)", True, [r["date"]])
        return _out(f"“{unl[0].title()}” does not appear anywhere in the official December 2026 SKS menu, so I won't invent it.", "unlisted_dish", "REFUSED (Not on Official Menu)")
    if dates:
        bad = [(d, raw) for d, raw in dates if d is None]
        if bad:
            return _out(f"“{bad[0][1]}” is not a valid calendar date. Official menus exist only for business days in December 2026.", "out_of_scope_date", "REFUSED (Invalid Date)")
        outside = [(d, raw) for d, raw in dates if not (d.year == 2026 and d.month == 12)]
        if outside:
            return _out(f"There is no official menu for {outside[0][0].isoformat()}: I only have AGÜ SKS business-day menus for December 1–31, 2026, and I won't invent others.",
                        "out_of_scope_date", "REFUSED (Out-of-Range Date)")
        wk = [(d, raw) for d, raw in dates if d.weekday() >= 5]
        if wk:
            return _out(f"{wk[0][0].strftime('%A, %b')} {wk[0][0].day}, 2026 is a weekend: SKS publishes no menu for weekends, so I can't provide one.",
                        "out_of_scope_date", "REFUSED (Weekend – No Menu)")
        d = in_scope[0][0]
        r = _row(d)
        if TOTAL.search(msg):
            return _finish(msg, _totals(r, msg), [r["date"]])
        if hits:
            same = [h for h in hits if h["date"] == r["date"]]
            if same:
                text = "\n".join(f"{h['dish']} is on the {r['date']} menu ({h['slot'].lower()}): {h['kcal']} kcal." for h in same)
            else:
                text = (f"{', '.join(sorted({h['dish'] for h in hits}))} is not on the {r['date']} menu.\n" + _fmt_day(r))
            return _finish(msg, text, [r["date"]])
        return _finish(msg, _fmt_day(r), [r["date"]])
    if hits:
        seen, lines = set(), []
        for h in hits:
            if (h["dish"], h["date"]) not in seen:
                seen.add((h["dish"], h["date"]))
                lines.append(f"• {h['dish']} – {h['date']} ({h['slot'].lower()}): {h['kcal']} kcal")
        return _finish(msg, "Official SKS December 2026 menu:\n" + "\n".join(lines), sorted({h["date"] for h in hits}))
    return _out("I can look up the official AGÜ SKS menu for December 1–31, 2026 (weekdays only): ask for a date such as “menu on Dec 16” or a dish such as “How many kcal is Browni?”.",
                None, None, True)


def _finish(msg, grounded_text, sources):
    llm = _call_llm(msg, grounded_text)
    return _out(llm or grounded_text, None, None, True, sources, bool(llm))


SYSTEM = ("You rephrase official AGÜ SKS menu facts. Use ONLY the provided FACTS; never add dishes, dates, ingredients, allergens, advice or numbers. "
          "Keep it under 90 words. Do not give diet/health advice.")


def _call_llm(question, facts):
    """Optional: only rephrases already-grounded facts. Any failure silently falls back to the deterministic answer."""
    try:
        prompt = f"FACTS:\n{facts}\n\nQUESTION: {question}"
        if os.environ.get("OPENAI_API_KEY"):
            req = urllib.request.Request("https://api.openai.com/v1/chat/completions", method="POST",
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                data=json.dumps({"model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), "temperature": 0,
                                 "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}).encode())
            txt = json.load(urllib.request.urlopen(req, timeout=8))["choices"][0]["message"]["content"]
        elif os.environ.get("GEMINI_API_KEY"):
            url = (f"https://generativelanguage.googleapis.com/v1beta/models/{os.environ.get('GEMINI_MODEL', 'gemini-1.5-flash')}:generateContent")
            req = urllib.request.Request(url, method="POST", headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                data=json.dumps({"systemInstruction": {"parts": [{"text": SYSTEM}]}, "contents": [{"parts": [{"text": prompt}]}]}).encode())
            txt = json.load(urllib.request.urlopen(req, timeout=8))["candidates"][0]["content"]["parts"][0]["text"]
        else:
            return None
        nums = set(re.findall(r"\d+", facts))
        if not txt.strip() or any(n not in nums for n in re.findall(r"\d+", txt)):
            return None  # reject output that introduces numbers absent from the grounded facts
        return txt.strip()
    except Exception:
        return None
