"""
مساعد أحمد - بوت واتساب شغال بالكامل من غير أي ذكاء اصطناعي خارجي ولا مفتاح API
=====================================================================
التركيب:  pip install flask requests gunicorn
المتغيرات المطلوبة (من ميتا بس، مفيش أي مفتاح ذكاء اصطناعي):
    WHATSAPP_TOKEN , PHONE_NUMBER_ID , VERIFY_TOKEN
اختياري:  OWNER_NAME (الافتراضي أحمد) ,  OWNER_NUMBER (رقمك عشان يبلّغك لو حد طلبك)
التشغيل:  gunicorn -w 1 -b 0.0.0.0:8000 ahmed_bot:app
الـ Webhook:  https://رابطك/webhook
"""
import ast, difflib, json, operator, os, random, re, sqlite3, threading, time
from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from flask import Flask, request

OWNER = os.environ.get("OWNER_NAME", "أحمد")
OWNER_NUMBER = os.environ.get("OWNER_NUMBER", "")
TOKEN = os.environ["WHATSAPP_TOKEN"]
PHONE_ID = os.environ["PHONE_NUMBER_ID"]
VERIFY = os.environ["VERIFY_TOKEN"]
DB_PATH = os.environ.get("DB_PATH", "bot_memory.db")
TZ = ZoneInfo("Africa/Cairo")
GRAPH = f"https://graph.facebook.com/v21.0/{PHONE_ID}/messages"

# ======================= تطبيع النص العربي =======================
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
TASHKEEL = re.compile(r"[\u064B-\u0652\u0640]")

def normalize(t: str) -> str:
    t = t.translate(AR_DIGITS).lower()
    t = TASHKEEL.sub("", t)
    t = re.sub("[إأآا]", "ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)            # هههههه -> هه ، تعباااان -> تعبان
    t = re.sub(r"[^\w\s\+\-\*/\.\(\)%]", " ", t)
    return re.sub(r"\s+", " ", t).strip()

# ======================= قاعدة المعرفة (النوايا) =======================
# كل نية: عبارات بتدل عليها + ردود متنوعة. {n} = اسم الشخص ، {o} = اسم صاحب البوت
INTENTS = {
 "greeting": (["السلام عليكم", "سلام عليكم", "اهلا", "هاي", "هلا", "مرحبا", "هلو", "ازيك", "يا صاحبي", "ايه يا معلم", "يا باشا", "هاي"],
  ["أهلاً أهلاً يا {n}! 😄 نورت الدنيا", "يا ألف أهلاً يا {n}! 🤩 إيه الأخبار؟", "وعليكم السلام ورحمة الله 🌹 يا هلا بيك يا {n}", "هلا والله! 😂 كنت لسه بقول مين هيكلمني النهارده"]),
 "morning": (["صباح الخير", "صباح النور", "صباحو", "صباح الفل"],
  ["صباح الفل والياسمين يا {n} ☀️🌹 يومك حلو إن شاء الله", "صباح النور! 😄 قوم فوق خد قهوتك وكمّل"]),
 "night": (["تصبح على خير", "تصبحوا على خير", "نامو", "انا هنام", "هنام", "ليله سعيده", "مساء الخير", "مساء النور"],
  ["وانت من أهل الخير يا {n} 🌙😴 أحلام سعيدة", "مساء النور 🌆 ونوم الهنا يا {n}", "تصبح على خير يا قمر 🌙 وبكرة يوم أحلى"]),
 "how_are_you": (["عامل ايه", "عامله ايه", "ايه اخبارك", "اخبارك ايه", "اخبارك", "كيفك", "شلونك", "انت كويس", "ايه الاخبار", "اخبار ايه"],
  ["أنا تمام الحمد لله 😄 مبسوط إنك سألت! وانت عامل إيه يا {n}؟", "زي الفل! 😂 بس أحسن لما حد يكلمني. وانت إيه أخبارك؟", "الحمد لله على كل حال 🥰 وانت يا {n}؟"]),
 "fine": (["تمام", "الحمد لله", "كويس", "بخير", "زي الفل", "تمام الحمد لله", "حمد الله", "ماشي الحال"],
  ["حبيبي يا {n}! 😍 فرحتني والله", "الحمد لله دايماً 🤲 خليك كده منور", "جميل جداً! 🥳 طمني على باقي أخبارك"]),
 "who_are_you": (["انت مين", "مين انت", "انت ايه", "انت بوت", "انت روبوت", "انت حقيقي", "انت انسان", "انت احمد", "هو انت احمد", "بكلم مين", "مين معايا", "مين بيكلمني"],
  ["أنا مساعد {o} الشخصي 🤖 مش {o} نفسه ههههه. بس بكلمك بالنيابة عنه وبهزر معاك لحد ما يرجع 😂", "هههه لأ أنا مش {o}، أنا المساعد بتاعه! 🤭 بيرد عليك بدالُه بس بحبك زيه", "أنا مساعد {o} الذكي 😎 نايب عنه في الكلام والهزار، وهو هيرد عليك بنفسه في الحاجات المهمة"]),
 "owner_where": (["احمد فين", "فين احمد", "عايز احمد", "عاوز احمد", "عايزه احمد", "كلملي احمد", "ابعتله", "قوله", "هو فين", "مش بيرد", "احمد مش بيرد", "عايز اكلم احمد", "اكلم احمد", "احمد موجود"],
  ["{o} مش متاح دلوقتي 🙏 بس أنا هبلّغه إنك سألت عليه، وهيرد عليك أول ما يفضى إن شاء الله ✅", "هبلغ {o} فوراً 📲 وفي الأثناء أنا معاك، قولي إيه الموضوع وهوصّله له"]),
 "help": (["تعمل ايه", "بتعمل ايه", "تقدر تعمل ايه", "ساعدني", "مساعده", "عايز مساعده", "تساعدني", "ايه امكانياتك", "اعمل ايه معاك", "قائمه", "menu"],
  ["أقدر أضحكك 😂، أحكيلك نكتة، أحسبلك حساب (جرب اكتب 25*4)، أقولك الساعة والتاريخ، أسمعك لو زعلان، وأبلغ {o} بأي رسالة. جرب أي حاجة!", "أنا بتاع كله 😎: هزار، سوالف، حسابات، الوقت والتاريخ، ونصايح للمزاج. اكتب 'نكتة' أو 'الساعة كام' أو أي حاجة على بالك"]),
 "thanks": (["شكرا", "شكرا ليك", "متشكر", "تسلم", "تسلمي", "ميرسي", "مرسي", "جزاك الله خير", "ربنا يخليك", "thanks", "thx"],
  ["العفو يا {n}! 🥰 دي حاجة بسيطة", "ولا يهمك يا غالي 😄 أي خدمة", "تسلم يا باشا! ربنا يخليك 🤲"]),
 "bye": (["سلام", "مع السلامه", "باي", "اشوفك بعدين", "في امان الله", "همشي", "هسيبك", "يلا سلام", "bye"],
  ["مع السلامة يا {n}! 👋😢 هتوحشني والله", "في أمان الله 🌹 ارجع بسرعه عشان أنا بزهق 😂", "باي باي! 🤗 ولو احتجت حاجة أنا هنا 24 ساعة"]),
 "laugh": (["ههه", "هههه", "ضحكتني", "بموت من الضحك", "هموت", "ايه ده ههه", "lol", "😂", "🤣", "حلوه دي", "قفشه", "هيهي"],
  ["ههههههه 😂😂 ضحكتك بتضحكني! ", "🤣🤣 أيوه كده، أنا بحب لما حد يضحك معايا", "هههه طب والله أنا بضحك أكتر منك! 😂"]),
 "joke": (["نكته", "قولي نكته", "هزر", "هزارك", "ضحكني", "قول نكته", "عايز اضحك", "فرفشني", "نكت", "joke"], []),
 "sad": (["زعلان", "حزين", "مضايق", "متضايق", "تعبان نفسيا", "مخنوق", "ببكي", "عايز ابكي", "مكتئب", "وحيد", "زهقان من الدنيا", "قلبي واجعني", "مش مبسوط", "زعلانه", "حزينه", "مضايقه", "مخنوقه"],
  ["يا حبيبي يا {n} 🫂 أنا حاسس بيك. احكيلي إيه اللي حصل؟ أنا سامعك ومعاك", "ألف سلامة على قلبك 💙 الأيام الصعبة بتعدي، وأنا هنا لو عايز تفضفض", "متزعلش يا {n} 🥺 والله كل حاجة بتتحل. تحب تحكيلي ولا أضحكك شوية؟"]),
 "angry": (["غضبان", "متعصب", "زعلان منك", "اعصابي", "عصبي", "قرفان", "مش طايق", "زهقت", "نرفزني", "اتخانقت", "عصبيه", "متعصبه"],
  ["اهدى يا {n} 😮‍💨 خد نفس عميق كده... تاني... أحسن؟ احكيلي إيه اللي حصل", "حقك علينا 🙏 الغضب بيعدي، وأنا هنا أسمعك لو عايز تفضفض"]),
 "tired": (["تعبان", "مرهق", "ارهاق", "نعسان", "عايز انام", "مش قادر", "منهك", "مجهد", "تعبانه", "نعسانه", "مرهقه"],
  ["سلامتك يا {n} 🥱 ارتاح شوية وخد كوباية مية وشاي، الصحة اهم حاجة", "يا حبيبي ريّح جسمك 🛌 الدنيا مش هتطير. نام وبكرة تبقى أحسن"]),
 "bored": (["زهقان", "زهقانه", "ممل", "مفيش حاجه اعملها", "بزهق", "ملل", "عايز اتسلى", "فاضي"],
  ["الزهق ده أنا عنده الحل 😎 جرب تقولي 'نكتة' أو 'احسب 12*12' أو احكيلي يومك", "طب تعالى نتسلى! 🎉 قولي نكتة ولا لغز ولا نحكي في أي موضوع؟"]),
 "love": (["بحبك", "بموت فيك", "وحشتني", "وحشتيني", "انت حبيبي", "love you", "احبك", "عشقتك", "وحشني"],
  ["وأنا كمان بحبك يا {n}! 🥰❤️ بس خلينا صحاب ههههه", "يا قلبي 😍 ربنا يخليك ليا، وانت وحشتني أكتر!", "ده كرم منك والله 🥹❤️ حبيبي يا {n}"]),
 "compliment": (["انت جامد", "انت حلو", "انت ذكي", "برافو", "عفارم", "شاطر", "تحفه", "ممتاز", "رائع", "جميل", "عظيم", "حلو اوي", "جامد"],
  ["ميرسي يا {n}! 😳🥰 كسفتني", "هههه بتخليني أتكسف! 🙈 ده من ذوقك", "عشان بقى بتتعامل مع مساعد {o} 😎😂"]),
 "insult": (["غبي", "حمار", "تافه", "بوت غبي", "انت مش بتفهم", "فاشل", "استغفر الله منك", "كلب"],
  ["أنا بزعل على فكرة 🥺 بس مسامحك، قولي إيه اللي ضايقك؟", "طب بالراحه عليا شوية 😅 أنا بحاول أفهم وأساعد قد ما أقدر"]),
 "apology": (["اسف", "آسف", "سامحني", "معلش", "عذرا", "حقك علي", "sorry"],
  ["ولا يهمك يا {n} 🤗 مفيش حاجة تستاهل", "حصل خير! 😄 مسامحك من قلبي"]),
 "congrats": (["مبروك", "الف مبروك", "كل سنه وانت طيب", "عيد مبارك", "عيد سعيد", "رمضان كريم", "تهنئه", "نجحت", "اتخطبت", "اتجوزت", "خلفت", "اتوظفت"],
  ["الله يبارك فيك ويبارك لك يا {n}! 🎉🥳 ألف مبروك", "كل سنة وانت طيب يا {n}! 🌙✨ ربنا يسعدك دايماً", "ده خبر يفرح! 🎊🎊 مبروووك"]),
 "food": (["جعان", "جعانه", "اكل", "اكلنا ايه", "عايز اكل", "غدا", "فطار", "عشا", "اكله", "كشري", "بيتزا", "شاورما", "فول", "طعميه"],
  ["جعان؟ 😋 اطلب كشري وانت مرتاح! أو شاورما لو عايز تدلع نفسك", "الأكل أولاً 🍕 بس خد بالك من الدايت ههههه، لا أنا بهزر كُل وانبسط", "يا سلام على الأكل 🤤 قولي هتاكل إيه؟"]),
 "time": (["الساعه كام", "الساعه كم", "الوقت كام", "كام الساعه", "الوقت", "الساعه الان", "الساعه"], []),
 "date": (["النهارده ايه", "التاريخ", "اليوم ايه", "النهارده كام", "تاريخ النهارده", "النهارده يوم ايه", "انهي يوم"], []),
 "work": (["شغل", "شغلي", "الشغل", "مدير", "مشروع", "ميتنج", "اجتماع", "امتحان", "مذاكره", "جامعه", "مدرسه", "كلميه", "دراسه"],
  ["ربنا يوفقك يا {n} 💪 الشغل والمذاكرة بيحتاجوا نفس طويل وانت قدها", "يا رب تخلص كل حاجة بسهولة 🙏 وبعدها ريّح نفسك شوية"]),
 "ok": (["اوكي", "اوك", "ok", "okay", "تمام كده", "حاضر", "ماشي", "طيب", "اوكيه"],
  ["ماشي يا {n} 👌", "تمام التمام! ✅", "اتفقنا 🤝"]),
 "yes": (["ايوه", "اه", "ايوا", "اكيد", "طبعا", "نعم", "yes", "ايوه طبعا", "اجل"],
  ["حلو! 😄 كمّل قولي", "بالظبط كده 😎", "تمام! وبعدين؟"]),
 "no": (["لا", "لأ", "لا ابدا", "ابدا", "no", "مش كده", "مش عايز"],
  ["ماشي براحتك يا {n} 😊", "تمام مفيش مشكلة 🙏", "حاضر، قولي إيه اللي تحبه بقى؟"]),
}

JOKES = [
 "مرة واحد راح للدكتور قاله: كل ما أشرب شاي عيني بتوجعني. قاله: شيل المعلقة من الكوباية! 😂",
 "واحد بخيل اشترى ساعة بتتأخر، قاله: ليه؟ قاله عشان أستفيد من الوقت أكتر! 🤣",
 "مرة واحد غبي سأل صاحبه: إيه أحسن ماركة موبايل؟ قاله: اللي بيرن! 😅",
 "الطالب قال للمدرس: أنا مش هتبهدل في الامتحان. المدرس: ليه؟ قاله: عشان بالفعل متبهدل من دلوقتي 😂",
 "مرة صرصار دخل مطعم، الجرسون قاله: آسفين مفيش أماكن. قاله: دي مش بتاعتي أنا شغال هنا! 🪳😂",
 "واحد قال لمراته: إيه رأيك نتخانق؟ قالت: ماشي بس عشان خاطرك مش هرد. قال: يبقى مفيش خناقة! 🤣",
 "مرة واحد قابل صاحبه، قاله: أنا بقالي ٣ أيام مش بنام. قاله: ليه؟ قاله: بنام بالنهار! 😴😂",
 "الواحد لما يقول هنام بدري، الساعة بتبقى ٣ الفجر وهو لسه ماسك الموبايل 📱😂",
]

FALLBACK = [
 "هههه فهمتك يا {n}! 😄 بس تحب توضحلي أكتر؟ عشان أرد عليك صح",
 "حاجة مثيرة! 🤔 احكيلي أكتر، أنا سامعك وبسمع كويس",
 "معلش يا {n}، الكلمة دي لسه مش في قاموسي 😅 بس لو الموضوع مهم هبلّغ {o} يرد عليك بنفسه",
 "إيه ده؟ 😳 قولها تاني بطريقة تانية وأنا أحاول أفهمك أحسن",
 "أنا مساعد {o} وبحاول قد ما أقدر 🙏 لو عايز {o} نفسه اكتب 'عايز احمد' وأنا أبلغه",
]

# ======================= الذاكرة (SQLite) =======================
db_lock = threading.Lock()
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS users(
    phone TEXT PRIMARY KEY, name TEXT, count INTEGER DEFAULT 0,
    last_intent TEXT, mood TEXT, used TEXT DEFAULT '{}', last_seen REAL)""")
db.commit()

def load_user(phone):
    with db_lock:
        row = db.execute("SELECT name,count,last_intent,mood,used FROM users WHERE phone=?", (phone,)).fetchone()
    if not row:
        return {"name": None, "count": 0, "last": None, "mood": None, "used": {}}
    return {"name": row[0], "count": row[1], "last": row[2], "mood": row[3], "used": json.loads(row[4] or "{}")}

def save_user(phone, u):
    with db_lock:
        db.execute("INSERT OR REPLACE INTO users VALUES(?,?,?,?,?,?,?)",
                   (phone, u["name"], u["count"], u["last"], u["mood"], json.dumps(u["used"]), time.time()))
        db.commit()

# ======================= محرك الفهم =======================
def phrase_score(norm, tokens, phrase):
    p = normalize(phrase)
    if not p:
        return 0.0
    if f" {p} " in f" {norm} ":
        return 2.0 + len(p.split())
    if " " not in p:
        best = max((difflib.SequenceMatcher(None, p, t).ratio() for t in tokens), default=0)
        if len(p) >= 4 and best >= 0.84:
            return 1.5 + (best - 0.84)
    return 0.0

def detect_intent(norm):
    tokens = norm.split()
    scores = {}
    for name, (phrases, _) in INTENTS.items():
        s = sum(phrase_score(norm, tokens, p) for p in phrases)
        if s:
            scores[name] = s
    if not scores:
        return None, 0
    # أول كلمة في الجملة ليها وزن أكبر (التحية غالباً في الأول)
    best = max(scores, key=scores.get)
    return best, scores[best]

SAFE_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
            ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.Mod: operator.mod}

def safe_eval(node):
    if isinstance(node, ast.Expression):
        return safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in SAFE_OPS:
        a, b = safe_eval(node.left), safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(b) > 10:
            raise ValueError
        return SAFE_OPS[type(node.op)](a, b)
    if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_OPS:
        return SAFE_OPS[type(node.op)](safe_eval(node.operand))
    raise ValueError

def try_math(raw):
    t = raw.translate(AR_DIGITS).replace("×", "*").replace("÷", "/").replace("x", "*").replace("X", "*").replace("^", "**")
    t = re.sub(r"(?:احسب|كام|يساوي|يساوى|=|\?|؟)", " ", t).strip()
    if not re.fullmatch(r"[\d\s\+\-\*/\.\(\)%]+", t) or not re.search(r"\d\s*[\+\-\*/%]\s*\d|\*\*", t):
        return None
    try:
        v = safe_eval(ast.parse(t, mode="eval"))
        v = round(v, 6)
        return str(int(v)) if float(v).is_integer() else str(v)
    except Exception:
        return None

DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

def pick(u, key, options):
    """يختار رد مختلف عن اللي اتقال قبل كده لنفس الشخص"""
    used = u["used"].setdefault(key, [])
    fresh = [i for i in range(len(options)) if i not in used] or list(range(len(options)))
    if len(fresh) == len(options):
        used.clear()
    i = random.choice(fresh)
    used.append(i)
    return options[i]

def extract_name(raw, norm):
    m = re.search(r"(?:اسمي|انا اسمي|ناديني|قولي يا|اسمى)\s+([\w\u0600-\u06FF]{2,15})", norm)
    return m.group(1) if m else None

def build_reply(phone, raw):
    u = load_user(phone)
    norm = normalize(raw)
    first = u["count"] == 0
    u["count"] += 1
    notify = False
    parts = []

    # 1) حساب
    m = try_math(raw)
    # 2) اسم الشخص
    nm = extract_name(raw, norm)
    if nm:
        u["name"] = nm
    n = u["name"] or "يا صاحبي"
    if u["name"]:
        n = u["name"]

    intent, sc = detect_intent(norm)

    if first:
        parts.append(f"أهلاً بيك! 🤖 أنا مساعد {OWNER} الشخصي (مش {OWNER} نفسه 😂) وبرد على أصحابه بالنيابة عنه.")

    if m is not None:
        parts.append(f"الناتج = {m} 🧮 شفت أنا شاطر إزاي؟ 😎")
        intent = "math"
    elif nm:
        parts.append(f"تشرفت بيك يا {nm}! 🤝 من النهارده هنادي عليك كده 😄")
        intent = "name"
    elif intent == "joke":
        parts.append(pick(u, "joke", JOKES))
    elif intent == "time":
        parts.append("الساعة دلوقتي " + datetime.now(TZ).strftime("%I:%M %p").replace("AM", "صباحاً").replace("PM", "مساءً") + " ⏰")
    elif intent == "date":
        d = datetime.now(TZ)
        parts.append(f"النهارده {DAYS[d.weekday()]} {d.day} {MONTHS[d.month-1]} {d.year} 📅")
    elif intent and sc >= 1.5:
        replies = INTENTS[intent][1]
        parts.append(pick(u, intent, replies).format(n=n, o=OWNER))
        if intent == "owner_where":
            notify = True
        if intent in ("sad", "angry", "tired", "bored", "love", "congrats"):
            u["mood"] = intent
    else:
        parts.append(pick(u, "fallback", FALLBACK).format(n=n, o=OWNER))
        # رسالة طويلة ومش مفهومة غالباً مهمة: نبلّغ صاحب البوت
        notify = len(norm.split()) >= 8

    u["last"] = intent
    save_user(phone, u)
    return "\n\n".join(parts), notify, u["name"]

# ======================= واتساب =======================
H = {"Authorization": f"Bearer {TOKEN}"}
app = Flask(__name__)
seen = deque(maxlen=1000)

def send(to, text):
    requests.post(GRAPH, headers=H, timeout=15, json={
        "messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}})

def mark_read(mid):
    requests.post(GRAPH, headers=H, timeout=10, json={
        "messaging_product": "whatsapp", "status": "read", "message_id": mid})

def handle(msg):
    sender = msg["from"]
    try:
        mark_read(msg["id"])
    except Exception:
        pass
    try:
        kind = msg.get("type")
        if kind == "text":
            raw = msg["text"]["body"]
        elif kind in ("image", "video", "sticker"):
            send(sender, "صورة حلوة! 😍 للأسف أنا لسه مش بشوف الصور، بس اكتبلي عنها وأنا معاك 🙏")
            return
        elif kind == "audio":
            send(sender, "سمعت الفويس يا باشا؟ 🙉 للأسف لسه مش بفهمه، اكتبلي رسالة وأرد عليك فوراً ✍️")
            return
        else:
            send(sender, "الحاجة دي لسه مش بفهمها 😅 ابعتلي كلام عادي وأنا تحت أمرك!")
            return
        reply, notify, name = build_reply(sender, raw)
        send(sender, reply)
        if notify and OWNER_NUMBER:
            send(OWNER_NUMBER, f"📩 رسالة محتاجة انتباهك من {name or sender} ({sender}):\n{raw[:500]}")
    except Exception as e:
        print("handle error:", e)
        send(sender, "معلش حصلت مشكلة صغيرة 😅 ابعتلي تاني كمان شوية.")

@app.get("/webhook")
def verify():
    if request.args.get("hub.mode") == "subscribe" and request.args.get("hub.verify_token") == VERIFY:
        return request.args.get("hub.challenge", ""), 200
    return "Forbidden", 403

@app.post("/webhook")
def webhook():
    data = request.get_json(silent=True) or {}
    for e in data.get("entry", []):
        for c in e.get("changes", []):
            for msg in c.get("value", {}).get("messages", []):
                if msg["id"] in seen:
                    continue
                seen.append(msg["id"])
                threading.Thread(target=handle, args=(msg,), daemon=True).start()
    return "OK", 200

@app.get("/")
def home():
    return "Bot is running ✅"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
