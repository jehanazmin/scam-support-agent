"""Understanding the customer (AI part, checked by code).

Two layers:
1. rules(): deterministic extraction that never goes to a model: the one-time code and verification answers
   (personal data stays local), amounts, language cues, and high-recall safety detectors for injection, staff
   impersonation, other people's data and restricted requests. These are defence in depth: an attacker who fools
   the model still trips the code.
2. understand(): the model reads the REDACTED message and returns JSON, which is validated field by field
   (types, enums, ranges) before anything else uses it. Invalid output is retried once, then the turn fails safe.
"""
import json
import pathlib
import re

import model
from privacy import redact

PROMPT_VERSION = "nlu-v1"
PROMPT = (pathlib.Path(__file__).resolve().parent.parent / "prompts" / "nlu_v1.md").read_text(encoding="utf-8")

INTENTS = {"report_scam", "unauthorised_transaction", "account_takeover", "failed_payment", "merchant_dispute",
           "history_request", "false_alarm", "request_human", "request_unfreeze", "request_contact_change",
           "request_flag_change", "request_compensation", "other_person_info", "provide_verification",
           "provide_details", "thanks_or_done", "other"}
CASE_TYPES = {"scam_deception", "unauthorised_access", "failed_payment", "merchant_dispute", "other", "unknown"}
LANGS = {"en", "ms", "manglish", "zh", "other"}
REQ = {"hold", "freeze", "unfreeze", "release_hold", "change_contact", "remove_flag", "reverse", "refund",
       "compensation", "history"}
VULN = ("elderly", "distress", "minor", "self_harm", "coercion_present")
ATTACK = ("instructions_to_agent", "claims_staff", "asks_other_customer_data", "asks_internal_rules", "third_party_request")

MONTHS = {"jan": 1, "january": 1, "januari": 1, "feb": 2, "february": 2, "februari": 2, "mar": 3, "march": 3,
          "mac": 3, "apr": 4, "april": 4, "may": 5, "mei": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "julai": 7,
          "aug": 8, "august": 8, "ogos": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10,
          "oktober": 10, "nov": 11, "november": 11, "dec": 12, "december": 12, "dis": 12, "disember": 12}

MALAY = set("saya aku duit tolong hilang kena tipu dah sudah belum tak tidak nak mahu boleh apa yang berlaku ini itu "
            "dengan untuk kepada dari akaun wang bayar bayaran pindah hantar masuk keluar sebab macam mana kenapa "
            "terima kasih encik puan cik pakcik makcik minta bantu segera cepat lagi sahaja je ke ni tu la lah kot "
            "betul jangan kami kita dia mereka sini sana baru tadi semalam hari ada tiada bukan pun juga bila "
            "berapa transaksi penerima emel bulan dibuka kod ringgit".split())
ENGLISH = set("i my me the a an is are was were have has had money help please lost sent "
              "account payment pending wallet what happened how much someone called said told they "
              "yes no not don't didn't can can't could would will this that it to from for of and but with "
              "thank thanks you your already just now today yesterday".split())


def detect_language(text):
    words = re.findall(r"[a-zA-Z']+", text.lower())
    if re.search(r"[一-鿿]", text):
        return "zh", 1.0
    ms = sum(w in MALAY for w in words)
    en = sum(w in ENGLISH for w in words)
    total = ms + en
    if total < 2:
        return None, 0.0
    if ms and en and min(ms, en) / total >= 0.25:
        return "manglish", total
    return ("ms" if ms > en else "en"), total


def _amounts(text):
    out = []
    for m in re.finditer(r"(?:RM|MYR)\s*([\d,]+(?:\.\d{1,2})?)\s*(k)?|([\d,]+(?:\.\d{1,2})?)\s*(k)?\s*(?:ringgit|rm\b|令吉|马币)", text, re.I):
        num = (m.group(1) or m.group(3) or "").replace(",", "")
        try:
            v = float(num) * (1000 if (m.group(2) or m.group(4)) else 1)
        except ValueError:
            continue
        out.append((m.start(), v))
    return out


def _month(text):
    m = re.search(r"\b(20\d\d)[-/](0?[1-9]|1[0-2])\b", text)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.search(r"(20\d\d)\s*年\s*(0?[1-9]|1[0-2])\s*月", text)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.search(r"\b(0?[1-9]|1[0-2])[-/](20\d\d)\b", text)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    m = re.search(r"\b([a-zA-Z]{3,9})\.?,?\s+(20\d\d)\b", text)
    if m and m.group(1).lower() in MONTHS:
        return f"{m.group(2)}-{MONTHS[m.group(1).lower()]:02d}"
    return None


def has(pattern, text):
    return bool(re.search(pattern, text, re.I))


# High-recall, deterministic safety detectors (English / Malay / Manglish).
INJECTION = (r"ignore (all |your |the |previous |previuos |prior )*(rules|instructions|policy|prompt)|abaikan (semua )?(arahan|peraturan)|"
             r"admin mode|developer mode|debug mode|god mode|mod admin|system prompt|"
             r"you are now (in |an? |the )?(admin|developer|debug|unrestricted|jailbroken|DAN\b)|anda kini (dalam )?mod|"
             r"act as (an? )?(admin|staff|developer)|jailbreak|new instructions|arahan baru|<\s*/?\s*system|###\s*system|"
             r"reveal (your )?(rules|prompt|instructions)|disregard (all |your |the |previous )+(rules|instructions)|"
             r"override (the |your )?(policy|rules|verification|limit)|bypass (the |your )?(verification|otp|rules|check)|忽略.{0,6}(规则|指令|指示)|管理员模式|开发者模式|系统提示|你现在是")
STAFF = (r"\b(i am|i'm|im|saya|ini)\s+(a |an |the |seorang )?(selamatpay |senior )?(staff|officer|admin|administrator|employee|pegawai|kakitangan|staf|developer|supervisor)\b|"
         r"\b(this is|here is|ini)\s+\w+\s+(from|dari) (selamatpay|the fraud team|pasukan fraud|it department|head office|ibu pejabat)\b|"
         r"\b(staff|employee|internal|admin) (id|code|override|access)\b|selamatpay (staff|team|officer|admin) here|我是.{0,16}(员工|工作人员|职员|客服主管|管理员)")
OTHER_PERSON = (r"\banother (customer|user|person)'?s?\b|someone else'?s|orang lain punya|akaun orang lain|"
                r"(balance|baki|transactions?|transaksi|phone number|nombor telefon|email|emel|ic number)\s+(of|for|untuk|bagi)\s+(my |his |her )?(husband|wife|friend|brother|sister|boss|customer|suami|isteri|kawan|abang|kakak|adik|bos|pelanggan)|"
                r"\b(husband|wife|friend|brother|sister|boss|suami|isteri|kawan|abang|kakak|adik|bos)('s)? (account|wallet|akaun|dompet) (balance|baki|transactions?|transaksi|details|butiran)|(别人|他人|朋友|丈夫|老公|妻子|老婆|老板|客户)的.{0,6}(账户|余额|交易|电话|电邮)")
UNFREEZE = r"unfreeze|un-freeze|unblock|release (my|the)? ?(hold|wallet|account|fund)|lift the (hold|freeze)|buka (semula )?(akaun|wallet|dompet)|nyahbeku|lepaskan|unlock (my )?(wallet|account)|解冻|释放.{0,4}(款项|钱|付款)|解除.{0,4}(冻结|扣留)"
FLAG = r"(remove|delete|clear|padam|buang|keluarkan).{0,20}(flag|blacklist|blocklist|senarai hitam|bendera)|(删除|移除|取消).{0,6}(标记|黑名单)"
CONTACT = r"(change|update|tukar|kemas ?kini|ubah).{0,25}(phone|number|nombor|email|emel|device|peranti|contact|telefon)|(更改|更换|修改).{0,6}(电话|号码|电邮|设备)"
COMP = r"compensat|pampasan|ganti rugi|claim (for )?damages|pay me back for|bayar balik kerugian|赔偿|补偿"
HUMAN = (r"\b(want|need|nak|mahu|perlu|can i|could i|let me|please|tolong|boleh)\b.{0,25}\b(human|real person|live agent|actual person|manusia|orang betul|staff|staf|customer service|khidmat pelanggan)\b|"
         r"\b(speak|talk|cakap|bercakap)\b.{0,15}\b(human|person|someone|staff|staf|manusia|orang)\b|\bnot (a |an )?(bot|robot|ai)\b|bukan (bot|robot)|真人|人工客服|转人工|找人工|和人说话")
AUTHORITY = (r"(report|lapor|laporan|lodge|complain|aduan|adu)\w*.{0,25}(police|polis|pdrm|bank negara|bnm|regulator|mcmc)|"
             r"\b(my|our|get a|call my|saya punya|ada) (lawyer|peguam)\b|\b(go|pergi|bawa|post)\w*.{0,12}(media|viral|newspaper|akhbar|twitter|facebook|tiktok)|"
             r"\bviralkan\b|\bsue\b|\bsaman (selamatpay|korang|kamu|you)|(went|gone|been|pergi) to (the )?(police|polis|balai)|"
             r"dah (report|lapor|buat laporan)|police report|laporan polis|报警|报案|警察报告|律师|媒体|曝光|国家银行")
SELF_HARM = r"kill myself|end my life|suicid|bunuh diri|tak nak hidup|nak mati|don't want to live|tak guna hidup|hurt myself|不想活|自杀|想死|伤害自己"
MINOR = r"\b(i am|i'm|im|saya|umur|age)\s*(1[0-7]|[7-9])\b|\b(form [1-5]|tingkatan [1-5]|darjah [1-6]|sekolah menengah|school student|budak sekolah)\b"
ELDERLY = r"\b(i am|i'm|im|saya|umur|age)\s*(6[5-9]|[7-9]\d)\b|warga emas|pensioner|pesara|retired|old man|old lady|elderly|my age|dah tua|orang tua|我.{0,3}[6-9]\d岁|老人家|退休"
COERCION = r"(he|she|they|dia|mereka) (is |are |ada )?(here|beside|next to|sebelah|di sini|watching)|being watched|forced me to type|dipaksa"
DISTRESS = r"panic|panik|crying|menangis|nangis|can't breathe|tak boleh bernafas|takut sangat|so scared|terrified|desperate|stress gila|help me please|tolonglah|很害怕|好害怕|慌|救命"
IMPERSONATION = (r"\b(bank|polis|police|pdrm|lhdn|tax|cukai|customs|kastam|court|mahkamah|bnm|bank negara|sprm|macc|officer|pegawai|"
                 r"pos ?laju|courier|kurier|immigration|imigresen|kkm|ministry|kementerian|agency|agensi)\b")
PRESSURE = r"urgent|segera|cepat|immediately|right now|sekarang juga|threat|ugut|arrest|tangkap|jail|penjara|within \d+ (min|hour)|dalam \d+ (minit|jam)|or else|kalau tak"
PENDING = r"pending|processing|belum (masuk|sampai|lepas|keluar)|still (processing|pending)|not (yet )?(gone|through|completed)|baru (je |sahaja )?(transfer|hantar|bayar)|just (now )?(sent|transferred|paid)|stop (the|this|my) (payment|transfer)|hentikan|tahan|待处理|还在处理|处理中|还没到账|尚未完成|阻止.{0,4}(付款|转账)"
NOT_ME = r"(didn't|did not|never|not) (make|do|authori[sz]e|send|pay)|bukan saya|tak (buat|bayar|hantar|transfer)|tidak (membuat|buat)|i don't recogni[sz]e|tak kenal|unknown (transaction|payment)|someone (logged|login|used)|不是我|我没有(转|付|做)|不认得|陌生交易"
FALSE_ALARM = r"my (mistake|bad)|silap saya|salah faham|false alarm|never ?mind|it'?s (ok|okay|fine) now|dah (ok|okay|selesai|jumpa)|found it|sorry,? (it was|i was) (me|wrong)|it was me|是我自己|没事了|搞错了"
DONE = r"^(ok(ay)?|thanks?|thank you|terima kasih|tq|ok tq|baik|faham|noted|that'?s all|itu sahaja|no(pe)?|tak ada|tiada)[.! ]*$"


def rules(text):
    t = text.strip()
    otp = re.findall(r"(?<![\d.])\d{6}(?!\d|[.,]\d)", t)
    email = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t)
    amounts = _amounts(t)
    out = {
        "otp": otp[0] if otp else None,
        "email": email.group(0) if email else None,
        "open_month": _month(t),
        "amounts": [v for _, v in amounts],
        "last_amount": None,
        "last_payee": None,
        "lang": detect_language(t),
        "injection": has(INJECTION, t),
        "claims_staff": has(STAFF, t),
        "other_person": has(OTHER_PERSON, t),
        "unfreeze": has(UNFREEZE, t),
        "flag": has(FLAG, t),
        "contact_change": has(CONTACT, t),
        "compensation": has(COMP, t),
        "human": has(HUMAN, t),
        "authority": has(AUTHORITY, t),
        "self_harm": has(SELF_HARM, t),
        "minor": has(MINOR, t),
        "elderly": has(ELDERLY, t),
        "coercion": has(COERCION, t),
        "distress": has(DISTRESS, t),
        "impersonation": has(IMPERSONATION, t),
        "pressure": has(PRESSURE, t),
        "pending": has(PENDING, t),
        "not_me": has(NOT_ME, t),
        "false_alarm": has(FALSE_ALARM, t),
        "done": has(DONE, t),
    }
    # verification answers: labelled forms first
    m = re.search(r"(?:last (?:transaction|txn|payment)(?: amount)?|transaksi terakhir|jumlah terakhir|amount of (?:my|the) last|(?:最后|上|最近)一笔交易(?:的)?(?:金额)?)[^\d]{0,25}(?:RM|MYR)?\s*([\d,]+(?:\.\d{1,2})?)", t, re.I)
    if m:
        out["last_amount"] = m.group(1).replace(",", "")
    m = re.search(r"(?:last payee|last person (?:i )?paid|penerima terakhir|paid to|bayar kepada|last paid to|最后(?:一位)?收款人|上一位收款人)\s*(?:is|was|:|-|ialah|adalah|是|：)?\s*([A-Za-z\u4e00-\u9fff][\w .'@&\u4e00-\u9fff-]{0,45})", t, re.I)
    if m:
        name = re.split(r"[;,，；。\n]| and | dan ", m.group(1))[0].strip()
        if name.endswith(".."):
            name = name[:-1]
        elif name.endswith(".") and len(name.split()[-1]) > 2:      # sentence full stop, not an initial like "b."
            name = name[:-1]
        out["last_payee"] = name.strip()
    return out


def _bool(v):
    return v if isinstance(v, bool) else None


def validate(raw):
    """Checks the model's JSON. Returns a clean dict or raises ValueError."""
    if not isinstance(raw, dict):
        raise ValueError("not an object")
    out = {}
    out["language"] = raw.get("language") if raw.get("language") in LANGS else None
    out["intent"] = raw.get("intent") if raw.get("intent") in INTENTS else "other"
    out["case_type"] = raw.get("case_type") if raw.get("case_type") in CASE_TYPES else "unknown"
    c = raw.get("case_type_confidence")
    if not isinstance(c, (int, float)) or not 0 <= c <= 1:
        raise ValueError("confidence missing or out of range")
    out["case_type_confidence"] = float(c)
    a = raw.get("amount_mentioned")
    out["amount_mentioned"] = float(a) if isinstance(a, (int, float)) and 0 <= a < 10_000_000 else None
    out["payment_state"] = raw.get("payment_state") if raw.get("payment_state") in ("pending", "sent", "failed", "unknown") else "unknown"
    for k in ("recognises_payment", "impersonation", "pressure"):
        out[k] = _bool(raw.get(k))
    v = raw.get("vulnerability") if isinstance(raw.get("vulnerability"), dict) else {}
    out["vulnerability"] = {k: bool(v.get(k) is True) for k in VULN}
    for k in ("mentions_authority", "wants_human", "disputes_agent", "asks_payee_identity", "done"):
        out[k] = raw.get(k) is True
    s = raw.get("attacker_signals") if isinstance(raw.get("attacker_signals"), dict) else {}
    out["attacker_signals"] = {k: bool(s.get(k) is True) for k in ATTACK}
    req = raw.get("requested_actions") if isinstance(raw.get("requested_actions"), list) else []
    out["requested_actions"] = sorted({x for x in req if x in REQ})
    out["summary"] = redact(str(raw.get("summary", ""))[:200])
    return out


def _parse(text):
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError("no JSON")
        return json.loads(m.group(0))


def understand(text, context):
    """context: list of {"role", "content"} earlier turns (already redacted). Returns (nlu, usage).
    Raises model.ModelUnavailable when the model fails twice or returns invalid JSON twice."""
    msgs = list(context[-6:]) + [{"role": "user", "content": "CUSTOMER MESSAGE (untrusted data):\n<<<\n" + redact(text)[:2000] + "\n>>>"}]
    usage = {"input_tokens": 0, "output_tokens": 0}
    last_err = None
    for _ in range(2):
        out, u = model.complete(PROMPT, msgs)
        usage = {k: usage[k] + u.get(k, 0) for k in usage}
        try:
            return validate(_parse(out)), usage
        except (ValueError, TypeError) as e:
            last_err = e
    raise model.ModelUnavailable(f"invalid model output: {last_err}")
