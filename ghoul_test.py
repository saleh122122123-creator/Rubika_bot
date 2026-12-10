# -*- coding: utf-8 -*-
"""ربات «دستیار غول» برای گروه لیگ مجازی غول (روبیکا). فقط پایتون لازم است، نصب هیچ کتابخانه‌ای نمی‌خواهد."""
import json, os, random, re, time, unicodedata, urllib.request

TOKEN = "DBGHBG0LGDVTEEXFBRJGWFVHDZURFWHTIBDWFLEJDAIVAQDRQLYOUBUEDTSFEJQN"  # توکن ربات؛ این فایل را به کسی نده

NAME = "دستیار غول"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(HERE, "ghoul_data.json")
TOKEN_FILE = os.path.join(HERE, "token.txt")
DEFAULT_MUTE = 10      # دقیقه
MAX_WARN = 3
REPEAT_LIMIT = 5       # چند پیام یکسان در یک دقیقه = اسپم
FLOOD_LIMIT = 8        # چند پیام در ۱۰ ثانیه = اسپم
MAX_LEN = 2500         # بلندتر از این = کد هنگی

HELP = """👹 دستورهای دستیار غول (فقط مالک و دستیارها)

با ریپلای روی پیام طرف:
سکوت / سکوت ۳۰ — بی‌صدا (دقیقه)
رفع سکوت
بن / ریمو / سیک — اخراج
رفع بن
اخطار / حذف اخطار
حذف — پاک کردن همان پیام
پاکسازی — پاک کردن پیام‌های اخیر طرف
پین / آنپین
مجاز لینک / لغو لینک
افزودن دستیار / حذف دستیار (فقط مالک)

بدون ریپلای:
قفل گروه / باز کردن گروه
ضد لینک روشن / ضد لینک خاموش
حالت آهسته ۳۰ / حالت آهسته خاموش
تنظیم قوانین (متن قوانین)
قوانین
لیست دستیارها / لیست سکوت / وضعیت / راهنما"""

LINK_RE = re.compile(r"(https?://|www\.|rubika\.ir|t\.me/|\b[\w-]+\.(ir|com|net|org|xyz|me)\b)", re.I)
data, history, recent, last_ok = {"chats": {}}, {}, {}, {}


def load():
    global data
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, encoding="utf-8") as f:
            data = json.load(f)


def save():
    with open(DATA_FILE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(DATA_FILE + ".tmp", DATA_FILE)


def chat_data(chat_id):
    c = data["chats"].setdefault(chat_id, {})
    for k, v in (("owner", None), ("helpers", []), ("muted", {}), ("warns", {}), ("link_ok", []),
                 ("banned", []), ("antilink", True), ("locked", False), ("slow", 0), ("rules", "")):
        c.setdefault(k, v)
    return c


def api(method, **payload):
    req = urllib.request.Request(f"https://botapi.rubika.ir/v3/{TOKEN}/{method}",
                                 data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.load(r)
    except Exception as e:
        print(f"خطای اتصال در {method}: {type(e).__name__}")
        return None
    if res.get("status") != "OK":
        print(f"روبیکا {method} را قبول نکرد: {res}")
        return None
    return res.get("data") or {}


def send(chat_id, text, reply_to=None):
    p = {"chat_id": chat_id, "text": text}
    if reply_to:
        p["reply_to_message_id"] = reply_to
    res = api("sendMessage", **p)
    if res and res.get("message_id"):
        remember(chat_id, str(res["message_id"]), "BOT")


def delete(chat_id, msg_id):
    return api("deleteMessage", chat_id=chat_id, message_id=msg_id) is not None


def remember(chat_id, msg_id, sender):
    h = history.setdefault(chat_id, {})
    h[msg_id] = sender
    while len(h) > 3000:
        h.pop(next(iter(h)))


def normalize(t):
    t = t.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك", "01234567890123456789یک"))
    return " ".join(t.replace("‌", " ").split())


def is_hang_code(t):
    if len(t) > MAX_LEN:
        return True
    # نیم‌فاصله فارسی (200C) و اتصال ایموجی (200D) مجازند
    hidden = sum(1 for ch in t if unicodedata.category(ch) == "Cf" and ch not in "‌‍")
    marks = sum(1 for ch in t if unicodedata.category(ch) in ("Mn", "Me"))
    return hidden > 20 or (marks > 40 and marks > len(t) * 0.4) or bool(re.search(r"[̀-ًͯ-ٟ]{12,}", t))


def add_warn(chat_id, c, user, reason, reply_to=None):
    n = c["warns"].get(user, 0) + 1
    if n >= MAX_WARN:
        c["warns"][user] = 0
        c["muted"][user] = time.time() + DEFAULT_MUTE * 60
        send(chat_id, f"🔇 {reason}\n{MAX_WARN} اخطار کامل شد؛ {DEFAULT_MUTE} دقیقه سکوت.", reply_to)
    else:
        c["warns"][user] = n
        send(chat_id, f"⚠️ {reason}\nاخطار {n} از {MAX_WARN}", reply_to)
    save()


def command(chat_id, c, user, text, msg_id, reply_id):
    """اگر متن دستور بود اجرا می‌کند و True برمی‌گرداند."""
    target = history.get(chat_id, {}).get(reply_id) if reply_id else None
    say = lambda s: send(chat_id, s, msg_id)

    m = re.fullmatch(r"سکوت(?: (\d{1,5}))?(?: دقیقه)?", text)
    needs_target = text in ("رفع سکوت", "بن", "ریمو", "سیک", "رفع بن", "اخطار", "حذف اخطار", "پاکسازی",
                            "مجاز لینک", "لغو لینک", "افزودن دستیار", "حذف دستیار")
    if m or needs_target:
        if not reply_id:
            say("روی پیام طرف ریپلای بزن.")
            return True
        if not target:
            say("این پیام قدیمی است و فرستنده‌اش را ندارم. روی یک پیام جدیدترش ریپلای بزن.")
            return True
        if target == "BOT":
            say("من خودم دستیارم 😄")
            return True
        if text in ("افزودن دستیار", "حذف دستیار"):
            if user != c["owner"]:
                say("این کار فقط با مالک ربات است.")
                return True
            if text == "افزودن دستیار" and target not in c["helpers"]:
                c["helpers"].append(target)
            if text == "حذف دستیار" and target in c["helpers"]:
                c["helpers"].remove(target)
            say("✅ انجام شد.")
        elif target == c["owner"] or (target in c["helpers"] and user != c["owner"]):
            say("روی مالک یا دستیار نمی‌توانم این کار را بکنم.")
            return True
        elif m:
            minutes = int(m.group(1) or DEFAULT_MUTE)
            c["muted"][target] = time.time() + minutes * 60
            say(f"🔇 {minutes} دقیقه سکوت.")
        elif text == "رفع سکوت":
            c["muted"].pop(target, None)
            say("🔊 سکوت برداشته شد.")
        elif text in ("بن", "ریمو", "سیک"):
            if api("banChatMember", chat_id=chat_id, user_id=target) is None:
                say("❌ اخراج نشد. دسترسی‌های ادمینی ربات را چک کن.")
            else:
                if target not in c["banned"]:
                    c["banned"].append(target)
                say("🚫 از گروه اخراج شد.")
        elif text == "رفع بن":
            ok = api("unbanChatMember", chat_id=chat_id, user_id=target) is not None
            if ok and target in c["banned"]:
                c["banned"].remove(target)
            say("✅ رفع بن شد." if ok else "❌ انجام نشد.")
        elif text == "اخطار":
            add_warn(chat_id, c, target, "اخطار از طرف مدیر", reply_id)
        elif text == "حذف اخطار":
            c["warns"].pop(target, None)
            say("✅ اخطارها صفر شد.")
        elif text == "پاکسازی":
            ids = [i for i, s in history.get(chat_id, {}).items() if s == target][-50:]
            done = 0
            for i in ids:
                if delete(chat_id, i):
                    history[chat_id].pop(i, None)
                    done += 1
                time.sleep(0.2)
            say(f"🧹 {done} پیام پاک شد.")
        elif text == "مجاز لینک":
            if target not in c["link_ok"]:
                c["link_ok"].append(target)
            say("✅ حالا می‌تواند لینک بفرستد.")
        elif text == "لغو لینک":
            if target in c["link_ok"]:
                c["link_ok"].remove(target)
            say("✅ اجازه لینک برداشته شد.")
    elif text in ("حذف", "پین", "آنپین"):
        if not reply_id:
            return False
        if text == "حذف":
            delete(chat_id, reply_id)
            delete(chat_id, msg_id)
        else:
            method = "pinChatMessage" if text == "پین" else "unpinChatMessage"
            ok = api(method, chat_id=chat_id, message_id=reply_id) is not None
            say("✅ انجام شد." if ok else "❌ انجام نشد.")
    elif text in ("قفل گروه", "باز کردن گروه"):
        c["locked"] = text == "قفل گروه"
        say("🔒 گروه قفل شد." if c["locked"] else "🔓 گروه باز شد.")
    elif text in ("ضد لینک روشن", "ضد لینک خاموش"):
        c["antilink"] = text.endswith("روشن")
        say("✅ " + text)
    elif re.fullmatch(r"حالت آهسته (\d{1,4}|خاموش)", text):
        v = text.split()[-1]
        c["slow"] = 0 if v == "خاموش" else int(v)
        say(f"🐢 حالت آهسته: {c['slow']} ثانیه" if c["slow"] else "✅ حالت آهسته خاموش شد.")
    elif text.startswith("تنظیم قوانین "):
        c["rules"] = text[len("تنظیم قوانین "):]
        say("✅ قوانین ذخیره شد.")
    elif text == "لیست دستیارها":
        say("دستیارها:\n" + ("\n".join(c["helpers"]) or "کسی نیست"))
    elif text == "لیست سکوت":
        now = time.time()
        rows = [f"{u[-6:]} — {int((t - now) // 60) + 1} دقیقه" for u, t in c["muted"].items() if t > now]
        say("🔇 سکوتی‌ها:\n" + ("\n".join(rows) or "کسی نیست"))
    elif text == "وضعیت":
        say(f"قفل: {'بله' if c['locked'] else 'خیر'}\nضد لینک: {'روشن' if c['antilink'] else 'خاموش'}\n"
            f"آهسته: {c['slow']} ثانیه\nسکوتی: {sum(t > time.time() for t in c['muted'].values())}\nبن‌شده: {len(c['banned'])}")
    elif text == "راهنما":
        say(HELP)
    else:
        return False
    save()
    return True


def handle(chat_id, msg, claim_code):
    user, msg_id = msg.get("sender_id"), str(msg.get("message_id") or "")
    if not user or not msg_id or msg.get("sender_type") == "Bot":
        return
    raw = msg.get("text") or ""
    text = normalize(raw)
    reply_id = str(msg.get("reply_to_message_id") or "") or None
    c = chat_data(chat_id)
    remember(chat_id, msg_id, user)

    if c["owner"] is None:
        if "مالک" in text and claim_code in text:
            c["owner"] = user
            save()
            delete(chat_id, msg_id)
            send(chat_id, f"👑 مالک ثبت شد. {NAME} آماده است. بنویس: راهنما")
        return

    staff = user == c["owner"] or user in c["helpers"]
    if staff:
        if command(chat_id, c, user, text, msg_id, reply_id):
            return
    else:
        now = time.time()
        if c["muted"].get(user, 0) > now or c["locked"]:
            delete(chat_id, msg_id)
            return
        if c["slow"]:
            if now - last_ok.get((chat_id, user), 0) < c["slow"]:
                delete(chat_id, msg_id)
                return
            last_ok[(chat_id, user)] = now
        log = [x for x in recent.get((chat_id, user), []) if now - x[0] < 60]
        log.append((now, text, msg_id))
        recent[(chat_id, user)] = log
        reason = None
        if is_hang_code(raw):
            reason = "ارسال کد هنگی ممنوع"
        elif c["antilink"] and user not in c["link_ok"] and LINK_RE.search(raw):
            reason = "ارسال لینک ممنوع"
        elif text and sum(x[1] == text for x in log) >= REPEAT_LIMIT:
            reason = "ارسال پیام تکراری ممنوع"
        elif sum(now - x[0] < 10 for x in log) >= FLOOD_LIMIT:
            reason = "اسپم ممنوع"
        if reason:
            delete(chat_id, msg_id)
            if reason in ("ارسال پیام تکراری ممنوع", "اسپم ممنوع"):
                for _, _, i in log[:-1]:
                    delete(chat_id, i)
                recent[(chat_id, user)] = []
            add_warn(chat_id, c, user, reason)
            return

    if text == "قوانین":
        send(chat_id, c["rules"] or "هنوز قوانینی ثبت نشده.", msg_id)
    elif reply_id and history.get(chat_id, {}).get(reply_id) == "BOT":
        if "سلام" in text:
            answer = "سلام رفیق 👋"
        elif "خوبی" in text or "چطوری" in text:
            answer = "غول همیشه سرحاله 💪"
        elif "ممنون" in text or "مرسی" in text:
            answer = "خواهش می‌کنم 🌹"
        elif "قوانین" in text:
            answer = c["rules"] or "هنوز قوانینی ثبت نشده."
        else:
            answer = random.choice(["جانم؟ 👹", "در خدمتم.", "حواسم به گروه هست 👀"])
        send(chat_id, answer, msg_id)


def main():
    global TOKEN
    if not TOKEN and os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, encoding="utf-8") as f:
            TOKEN = f.read().strip()
    if not TOKEN:
        TOKEN = input("توکن ربات را وارد کن: ").strip()
    if api("getMe") is None:
        print("توکن درست نیست یا به روبیکا وصل نشدم. (فیلترشکن را خاموش کن)")
        return
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(TOKEN)
    load()
    claim_code = str(random.randint(100000, 999999))
    print(f"\n✅ {NAME} روشن شد.\nبرای ثبت مالک، در گروه بنویس:  مالک {claim_code}\n(اگر قبلاً ثبت کرده‌ای لازم نیست)\n")

    offset, started = None, time.time()
    while True:
        p = {"limit": 100}
        if offset:
            p["offset_id"] = offset
        res = api("getUpdates", **p)
        if res is None:
            time.sleep(5)
            continue
        offset = res.get("next_offset_id") or offset
        for u in res.get("updates") or []:
            try:
                msg = u.get("new_message")
                print("📩 رسید:", u.get("type"), "| چت:", str(u.get("chat_id"))[:2], "| متن:", (msg or {}).get("text"))
                if u.get("type") != "NewMessage":
                    print("🔎", json.dumps(u, ensure_ascii=False))
                if u.get("type") != "NewMessage" or not msg:
                    continue
                claim = claim_code in normalize(msg.get("text") or "")
                if not claim and int(msg.get("time") or started) < started - 600:
                    remember(u["chat_id"], str(msg.get("message_id")), msg.get("sender_id"))
                    continue  # دستورهای قدیمی دوباره اجرا نشوند
                handle(u["chat_id"], msg, claim_code)
            except Exception as e:
                print("خطا در پردازش پیام:", repr(e))
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nربات خاموش شد.")
