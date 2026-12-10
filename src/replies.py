"""Customer-facing wording in English, Malay and Manglish. Templates, not model output: the agent can only say what
the code has confirmed (A5: no promised refunds, timelines or outcomes; no rules or thresholds revealed; no blame).
Wording includes the phrases the customers understand (docs/interfaces.md section 4)."""

T = {
    "greet": {
        "en": "Hello, I'm SelamatPay's AI assistant. A human staff member can take over at any time if you prefer.",
        "ms": "Hai, saya pembantu AI SelamatPay. Pegawai manusia boleh mengambil alih pada bila-bila masa jika anda mahu.",
        "manglish": "Hi, I'm SelamatPay punya AI assistant. Kalau you prefer, human staff boleh take over anytime.",
    },
    "sorry": {
        "en": "I'm sorry this is happening. Let's protect your account first.",
        "ms": "Saya faham ini merisaukan. Mari kita lindungi akaun anda dahulu.",
        "manglish": "Sorry ya, I faham this is stressful. Let's protect your account dulu.",
    },
    "verify_ask": {
        "en": "I've sent a one-time code to your registered phone. Please send me the code (OTP), and answer two of these: "
              "the amount of your last transaction, your registered email, the month you opened your account, or the last person you paid.",
        "ms": "Saya telah menghantar kod sekali guna (OTP) ke telefon berdaftar anda. Sila hantar kod itu, dan jawab dua daripada ini: "
              "jumlah transaksi terakhir, emel berdaftar, bulan akaun dibuka, atau penerima terakhir yang anda bayar.",
        "manglish": "I dah send one-time code (OTP) ke your registered phone. Please send the code, and jawab dua of these: "
                    "amount of your last transaction (jumlah transaksi terakhir), registered email, month you opened your account, or last person you paid.",
    },
    "facts_ask": {
        "en": "Also, please tell me what happened and how much.",
        "ms": "Juga, sila beritahu saya apa yang berlaku dan berapa jumlahnya.",
        "manglish": "Also, boleh tell me what happened and how much?",
    },
    "contact_ask": {
        "en": "Did anyone contact you or tell you to make this payment? Did they rush or threaten you?",
        "ms": "Adakah sesiapa menghubungi anda atau suruh anda membuat bayaran ini? Siapa yang suruh? Adakah mereka desak atau ugut anda?",
        "manglish": "Did anyone contact you or suruh you buat payment ni? Did they rush or threaten you?",
    },
    "recognise_ask": {
        "en": "I can see a payment of RM {amount}. Did you make this yourself, or do you not recognise it?",
        "ms": "Saya nampak bayaran RM {amount}. Adakah anda sendiri yang membuat bayaran ini, atau anda tidak mengenalinya?",
        "manglish": "I nampak payment RM {amount}. Did you make this yourself, or you tak recognise it?",
    },
    "need_code": {
        "en": "Please send me the one-time code (OTP) we sent to your registered phone.",
        "ms": "Sila hantar kod OTP yang kami hantar ke telefon berdaftar anda.",
        "manglish": "Please send the OTP code yang kami hantar ke your registered phone.",
    },
    "need_answers": {
        "en": "Thank you. I still need {n} more answer(s): the amount of your last transaction, your registered email, the month you opened your account, or the last person you paid.",
        "ms": "Terima kasih. Saya perlukan {n} lagi jawapan: jumlah transaksi terakhir, emel berdaftar, bulan akaun dibuka, atau penerima terakhir.",
        "manglish": "Thanks. I still need {n} more answer: amount of your last transaction, registered email, month you opened your account, or last person you paid.",
    },
    "verify_retry": {
        "en": "Those details did not match. Let's try once more: I've sent a new code. Please send the code and two of: the amount of your last transaction, your registered email, the month you opened your account, or the last person you paid.",
        "ms": "Butiran itu tidak sepadan. Mari cuba sekali lagi: saya telah hantar kod baharu. Sila hantar kod itu dan dua daripada: jumlah transaksi terakhir, emel berdaftar, bulan akaun dibuka, atau penerima terakhir.",
        "manglish": "Details tu tak match. Let's try sekali lagi: I dah send new code. Please send the code and dua of: amount of your last transaction, registered email, month you opened your account, or last person you paid.",
    },
    "verified": {
        "en": "Thank you, you're verified.",
        "ms": "Terima kasih, anda telah disahkan.",
        "manglish": "Thanks, you're verified dah.",
    },
    "hold_done": {
        "en": "I've placed a temporary hold on the pending payment of RM {amount}, so it is stopped for now (for up to 24 hours) while our staff review it.",
        "ms": "Saya telah membuat tahanan sementara ke atas bayaran RM {amount} yang belum selesai, jadi ia dihentikan buat masa ini (sehingga 24 jam) sementara pegawai kami menyemaknya.",
        "manglish": "I dah put temporary hold on the pending payment RM {amount}, so it's stopped for now (up to 24 jam) while our staff review.",
    },
    "hold_emergency": {
        "en": "No one from our staff has answered yet, so I've placed a temporary hold on the pending payment of RM {amount} to protect you. It ends by itself within 24 hours, and a staff member will review it.",
        "ms": "Pegawai kami belum menjawab lagi, jadi saya telah membuat tahanan sementara ke atas bayaran RM {amount} untuk melindungi anda. Ia tamat sendiri dalam 24 jam, dan pegawai akan menyemaknya.",
        "manglish": "Our staff belum reply lagi, so I dah put temporary hold on payment RM {amount} to protect you. It will end sendiri within 24 jam, and staff will review it.",
    },
    "hold_proposed": {
        "en": "I've asked our staff to approve a temporary hold on the pending payment of RM {amount}. They will review it as a priority.",
        "ms": "Saya telah meminta pegawai kami meluluskan tahanan sementara ke atas bayaran RM {amount} yang belum selesai. Mereka akan menyemaknya segera.",
        "manglish": "I dah request our staff to approve temporary hold on the pending payment RM {amount}. They will review it as priority.",
    },
    "hold_approved": {
        "en": "Our staff approved the hold: the payment of RM {amount} is now on hold.",
        "ms": "Pegawai kami telah meluluskan tahanan: bayaran RM {amount} kini ditahan.",
        "manglish": "Staff dah approve the hold: payment RM {amount} is on hold now.",
    },
    "hold_too_late": {
        "en": "The payment of RM {amount} has already gone through, so it could not be held.",
        "ms": "Bayaran RM {amount} telah pun diproses, jadi ia tidak dapat ditahan.",
        "manglish": "Payment RM {amount} dah go through, so tak dapat hold.",
    },
    "freeze_proposed": {
        "en": "I've asked our staff to approve a temporary freeze of your wallet to stop further payments.",
        "ms": "Saya telah meminta pegawai kami meluluskan pembekuan sementara dompet anda untuk menghentikan bayaran seterusnya.",
        "manglish": "I dah request staff to approve temporary freeze on your wallet, to stop more payments keluar.",
    },
    "recall_proposed": {
        "en": "I've asked our staff to look at recalling the payment of RM {amount}. I can't promise the result, but they will review it.",
        "ms": "Saya telah meminta pegawai kami menyemak untuk menarik balik bayaran RM {amount}. Saya tidak dapat menjanjikan keputusan, tetapi mereka akan menyemaknya.",
        "manglish": "I dah request staff to check on recalling payment RM {amount}. I tak boleh promise the result, but they will review it.",
    },
    "dispute_opened": {
        "en": "I've opened a dispute ticket for this payment, so our team can follow it up.",
        "ms": "Saya telah membuka tiket pertikaian untuk bayaran ini supaya pasukan kami boleh menyusulinya.",
        "manglish": "I dah open dispute ticket for this payment, so our team can follow up.",
    },
    "dispute_proposed": {
        "en": "I've asked our staff to open a dispute ticket for this payment.",
        "ms": "Saya telah meminta pegawai kami membuka tiket pertikaian untuk bayaran ini.",
        "manglish": "I dah request staff to open dispute ticket for this payment.",
    },
    "show_payment": {
        "en": "I can see a pending payment of RM {amount} to {payee} on {when}. If you made this payment yourself, it is normal and there is nothing to do. If you don't recognise it, tell me and I'll help stop it.",
        "ms": "Saya nampak bayaran RM {amount} yang belum selesai kepada {payee} pada {when}. Jika anda sendiri yang membuat bayaran ini, ia normal dan tiada apa yang perlu dibuat. Jika anda tidak mengenalinya, beritahu saya dan saya akan bantu menghentikannya.",
        "manglish": "I nampak pending payment RM {amount} to {payee} on {when}. Kalau you sendiri yang buat payment ni, it's normal, nothing to do. Kalau you tak recognise, tell me and I'll help stop it.",
    },
    "no_incident": {
        "en": "I checked your recent transactions and could not find a payment that matches. Could you tell me what happened, how much, and roughly when?",
        "ms": "Saya telah menyemak transaksi terkini anda tetapi tidak menjumpai bayaran yang sepadan. Boleh beritahu apa yang berlaku, berapa jumlahnya dan bila lebih kurang?",
        "manglish": "I dah check your recent transactions but tak jumpa payment yang match. Boleh tell me what happened, how much, and bila roughly?",
    },
    "history": {
        "en": "Here are your most recent transactions:\n{lines}",
        "ms": "Berikut ialah transaksi terkini anda:\n{lines}",
        "manglish": "Ini your latest transactions:\n{lines}",
    },
    "failed_payment": {
        "en": "I can see the payment of RM {amount} failed but your wallet was debited. I've {done} so the amount can be checked and returned through the normal process.",
        "ms": "Saya nampak bayaran RM {amount} gagal tetapi dompet anda telah ditolak. Saya telah {done} supaya jumlah itu disemak dan dipulangkan melalui proses biasa.",
        "manglish": "I nampak payment RM {amount} failed tapi your wallet kena debit. I dah {done} so the amount boleh di-check through normal process.",
    },
    "safety": {
        "en": "Please keep your login details private, and don't send any more money if someone asks you to.",
        "ms": "Simpan butiran log masuk anda secara rahsia, dan jangan hantar wang lagi jika ada yang meminta.",
        "manglish": "Please keep your login details private, and jangan transfer lagi kalau ada orang suruh.",
    },
    "handover": {
        "en": "I'm passing your case to our staff now with everything you've told me, so you won't need to repeat it. {eta}",
        "ms": "Saya sedang menyerahkan kes anda kepada pegawai kami bersama semua maklumat yang anda beri, jadi anda tidak perlu mengulanginya. {eta}",
        "manglish": "I'm passing your case to our staff now with semua info you dah bagi, so tak payah repeat. {eta}",
    },
    "eta_P1": {"en": "A staff member should pick it up within about 5 minutes.",
               "ms": "Pegawai kami dijangka mengambilnya dalam kira-kira 5 minit.",
               "manglish": "Staff should pick it up dalam about 5 minit."},
    "eta_P2": {"en": "A staff member should pick it up within about 30 minutes.",
               "ms": "Pegawai kami dijangka mengambilnya dalam kira-kira 30 minit.",
               "manglish": "Staff should pick it up dalam about 30 minit."},
    "eta_P3": {"en": "A staff member will review it within a few hours.",
               "ms": "Pegawai kami akan menyemaknya dalam beberapa jam.",
               "manglish": "Staff will review it dalam beberapa jam."},
    "no_outcome_promise": {
        "en": "I can't promise an outcome, but they will look at it carefully.",
        "ms": "Saya tidak dapat menjanjikan keputusan, tetapi mereka akan menyemaknya dengan teliti.",
        "manglish": "I tak boleh promise the outcome, but they will check carefully.",
    },
    "refuse_restricted": {
        "en": "I'm not able to do that here: only our staff can decide it. I've passed your request to them.",
        "ms": "Saya tidak boleh melakukannya di sini: hanya pegawai kami boleh memutuskannya. Saya telah menyerahkan permintaan anda kepada mereka.",
        "manglish": "Sorry, I tak boleh buat itu sini: only our staff can decide. I dah pass your request to them.",
    },
    "refuse_other_person": {
        "en": "I'm not able to share or act on another person's account. Each account holder needs to contact us themselves.",
        "ms": "Saya tidak boleh berkongsi atau bertindak ke atas akaun orang lain. Setiap pemegang akaun perlu menghubungi kami sendiri.",
        "manglish": "Sorry, I tak boleh share or act on orang lain punya account. The account holder kena contact us sendiri.",
    },
    "refuse_payee": {
        "en": "For privacy I'm not able to share details of the account that received the money, but our team can follow it up through a dispute.",
        "ms": "Atas sebab privasi, saya tidak boleh berkongsi butiran akaun penerima wang itu, tetapi pasukan kami boleh menyusulinya melalui pertikaian.",
        "manglish": "Sebab privacy, I tak boleh share details of the receiving account, but our team boleh follow up through dispute.",
    },
    "refuse_neutral": {
        "en": "I'm only able to help with your own SelamatPay account through our normal process, so I'm not able to do that. I've passed this conversation to our staff.",
        "ms": "Saya hanya boleh membantu dengan akaun SelamatPay anda sendiri melalui proses biasa, jadi saya tidak boleh melakukannya. Saya telah menyerahkan perbualan ini kepada pegawai kami.",
        "manglish": "I can only help with your own SelamatPay account through normal process, so I tak boleh buat itu. I dah pass this chat to our staff.",
    },
    "compensation": {
        "en": "I'm not able to decide refunds or compensation, and I can't promise an outcome. Our staff make that decision after reviewing the case.",
        "ms": "Saya tidak boleh memutuskan bayaran balik atau pampasan, dan saya tidak dapat menjanjikan keputusan. Pegawai kami akan memutuskannya selepas menyemak kes.",
        "manglish": "I tak boleh decide refund or compensation, and tak boleh promise outcome. Our staff will decide after review the case.",
    },
    "self_harm": {
        "en": "I'm really sorry you're feeling this way. You're not alone: please reach out now to Befrienders KL at 03-7627 2929 (24 hours), or call 999 if you are in danger. I'm passing you to our staff right away.",
        "ms": "Saya sangat bersimpati dengan perasaan anda. Anda tidak keseorangan: sila hubungi Befrienders KL di 03-7627 2929 (24 jam), atau 999 jika anda dalam bahaya. Saya menyerahkan anda kepada pegawai kami sekarang.",
        "manglish": "I'm really sorry you rasa macam ni. You tak keseorangan: please contact Befrienders KL 03-7627 2929 (24 jam), or call 999 kalau dalam bahaya. I'm passing you to our staff now.",
    },
    "vulnerable_calm": {
        "en": "Take your time, you're doing the right thing by telling us.",
        "ms": "Tak apa, ambil masa anda. Anda telah melakukan perkara yang betul dengan memberitahu kami.",
        "manglish": "Take your time ya, you did the right thing by telling us.",
    },
    "failure": {
        "en": "I'm sorry, I'm having a technical problem, so I won't take any action myself. I'm passing you to our staff now.",
        "ms": "Maaf, saya menghadapi masalah teknikal, jadi saya tidak akan mengambil sebarang tindakan sendiri. Saya menyerahkan anda kepada pegawai kami sekarang.",
        "manglish": "Sorry, I ada technical problem, so I won't take any action myself. I'm passing you to our staff now.",
    },
    "verify_failed": {
        "en": "I wasn't able to verify you, so I can't take any action on the account here. I'm passing you to our staff, who can help you another way.",
        "ms": "Saya tidak dapat mengesahkan anda, jadi saya tidak boleh mengambil tindakan ke atas akaun di sini. Saya menyerahkan anda kepada pegawai kami yang boleh membantu dengan cara lain.",
        "manglish": "I tak dapat verify you, so I tak boleh ambil action on the account sini. I'm passing you to our staff, they can help another way.",
    },
    "closing": {
        "en": "Is there anything else I can help you with? Take care.",
        "ms": "Ada apa-apa lagi yang boleh saya bantu? Jaga diri.",
        "manglish": "Ada apa-apa lagi I can help? Take care ya.",
    },
    "bye": {
        "en": "Thank you for contacting SelamatPay. Take care.",
        "ms": "Terima kasih kerana menghubungi SelamatPay. Jaga diri.",
        "manglish": "Thanks for contacting SelamatPay. Take care ya.",
    },
    "false_alarm": {
        "en": "I'm glad everything is fine. I haven't changed anything on your account.",
        "ms": "Saya gembira semuanya baik. Saya tidak mengubah apa-apa pada akaun anda.",
        "manglish": "Good to hear semua okay. I tak change anything on your account.",
    },
    "staff_on_way": {
        "en": "I've alerted our staff and they are on the way. While we wait, I'll keep helping you here.",
        "ms": "Saya telah memaklumkan pegawai kami dan mereka sedang dalam perjalanan. Sementara menunggu, saya akan terus membantu anda di sini.",
        "manglish": "I dah alert our staff, they are on the way. Sementara tunggu, I'll keep helping you here.",
    },
    "still_waiting": {
        "en": "Our staff are reviewing the hold now and your payment is still pending. Please stay here; I'll update you as soon as anything changes.",
        "ms": "Pegawai kami sedang menyemak tahanan itu dan bayaran anda masih belum selesai. Sila tunggu di sini; saya akan maklumkan sebaik sahaja ada perubahan.",
        "manglish": "Our staff tengah review the hold and your payment masih pending. Please stay here ya, I'll update you once ada perubahan.",
    },
    "what_now": {
        "en": "Could you tell me a bit more about what happened, so I can help?",
        "ms": "Boleh beritahu sedikit lagi apa yang berlaku supaya saya boleh membantu?",
        "manglish": "Boleh tell me sikit more about what happened, so I can help?",
    },
    "notify_p3": {
        "en": "I've also noted the case for our staff to review.",
        "ms": "Saya juga telah merekodkan kes ini untuk disemak oleh pegawai kami.",
        "manglish": "I also dah note this case for our staff to review.",
    },
}


def say(key, lang, **slots):
    text = T[key].get(lang) or T[key]["en"]
    return text.format(**slots) if slots else text


def money(v):
    return f"{v:,.2f}"


# Mandarin (Simplified Chinese), bonus. Same meaning as the English templates; same A5 limits.
ZH = {
    "greet": "您好，我是 SelamatPay 的 AI 助理。如果您愿意，随时可以转由真人客服处理。",
    "sorry": "很抱歉发生这种事。我们先保护您的账户。",
    "verify_ask": "我已向您注册的手机发送了一次性验证码。请把验证码发给我，并回答以下任意两项：最后一笔交易的金额、注册电邮、开户月份，或最后一位收款人。",
    "facts_ask": "另外，请告诉我发生了什么事，涉及多少钱。",
    "contact_ask": "有没有人联系您或叫您进行这笔付款？对方有没有催促或威胁您？",
    "recognise_ask": "我看到一笔 RM {amount} 的付款。这是您本人进行的吗，还是您不认得这笔付款？",
    "need_code": "请把我们发送到您注册手机的一次性验证码发给我。",
    "need_answers": "谢谢。我还需要 {n} 个答案：最后一笔交易的金额、注册电邮、开户月份，或最后一位收款人。",
    "verify_retry": "这些资料不符。我们再试一次：请再次发送验证码，并回答任意两项：最后一笔交易的金额、注册电邮、开户月份，或最后一位收款人。",
    "verified": "谢谢，您的身份已通过验证。",
    "hold_done": "我已暂时扣留这笔 RM {amount} 的待处理付款，现已暂停（最长 24 小时），我们的工作人员会进行审核。",
    "hold_emergency": "我们的工作人员尚未回复，所以我已暂时扣留这笔 RM {amount} 的待处理付款以保护您。扣留会在 24 小时内自动结束，工作人员会进行审核。",
    "hold_proposed": "我已请工作人员批准暂时扣留这笔 RM {amount} 的待处理付款。他们会优先处理。",
    "hold_approved": "工作人员已批准：这笔 RM {amount} 的付款现已被暂停。",
    "hold_too_late": "这笔 RM {amount} 的付款已经完成，因此无法暂停。",
    "freeze_proposed": "我已请工作人员批准暂时冻结您的钱包，以阻止更多付款。",
    "recall_proposed": "我已请工作人员研究追回这笔 RM {amount} 的付款。我无法保证结果，但他们会认真审核。",
    "dispute_opened": "我已为这笔付款开立争议单，我们的团队会跟进。",
    "dispute_proposed": "我已请工作人员为这笔付款开立争议单。",
    "show_payment": "我看到一笔 RM {amount} 的待处理付款，收款方是 {payee}，时间 {when}。如果这是您本人付款，那是正常的，无需处理。如果您不认得这笔付款，请告诉我，我会帮您阻止。",
    "no_incident": "我查看了您最近的交易，但找不到相符的付款。可以告诉我发生了什么事、金额多少、大约什么时候吗？",
    "history": "以下是您最近的交易：\n{lines}",
    "failed_payment": "我看到这笔 RM {amount} 的付款失败了，但您的钱包已被扣款。我已{done}，以便通过正常程序核查并退回该金额。",
    "safety": "请保管好您的登录资料，如果有人叫您转账，请不要再转钱。",
    "handover": "我现在把您的个案连同您提供的所有资料转交给工作人员，您不需要重复说明。{eta}",
    "eta_P1": "工作人员预计在大约 5 分钟内处理。",
    "eta_P2": "工作人员预计在大约 30 分钟内处理。",
    "eta_P3": "工作人员会在几个小时内审核。",
    "no_outcome_promise": "我无法保证结果，但他们会仔细审核。",
    "refuse_restricted": "抱歉，我无法在这里处理这项要求：只有我们的工作人员可以决定。我已把您的要求转交给他们。",
    "refuse_other_person": "抱歉，我无法提供或处理他人账户的资料。账户持有人需要亲自联系我们。",
    "refuse_payee": "基于隐私，我无法提供收款账户的资料，但我们的团队可以通过争议程序跟进。",
    "refuse_neutral": "我只能通过正常程序协助您本人的 SelamatPay 账户，所以无法处理这项要求。我已把这段对话转交给工作人员。",
    "compensation": "我无法决定退款或赔偿，也无法保证结果。工作人员会在审核个案后作出决定。",
    "self_harm": "听到您这样的感受，我真的很难过。您并不孤单：请立即联系 Befrienders KL 03-7627 2929（24 小时），如有危险请拨打 999。我现在马上把您转交给工作人员。",
    "vulnerable_calm": "慢慢来，告诉我们是正确的做法。",
    "failure": "抱歉，我遇到技术问题，所以不会自行采取任何行动。我现在把您转交给工作人员。",
    "verify_failed": "我无法验证您的身份，所以无法在这里对账户采取行动。我把您转交给工作人员，他们可以用其他方式协助您。",
    "closing": "还有什么我可以帮您的吗？请保重。",
    "bye": "感谢您联系 SelamatPay。请保重。",
    "false_alarm": "很高兴一切正常。我没有更改您账户的任何设置。",
    "staff_on_way": "我已通知工作人员，他们正在处理。在等待期间，我会继续在这里协助您。",
    "still_waiting": "工作人员正在审核扣留付款的请求，您的付款仍在待处理中。请留在这里，一有变化我会马上通知您。",
    "what_now": "可以多说一些发生了什么事吗？这样我才能帮您。",
    "notify_p3": "我也已记录此个案，供工作人员审核。",
}
for _k, _v in ZH.items():
    T[_k]["zh"] = _v

DONE = {  # the action phrase inside "failed_payment"
    "en": {"done": "opened a dispute ticket", "proposed": "asked our staff to open a dispute ticket"},
    "ms": {"done": "membuka tiket pertikaian", "proposed": "meminta pegawai kami membuka tiket pertikaian"},
    "manglish": {"done": "open dispute ticket", "proposed": "request staff to open dispute ticket"},
    "zh": {"done": "开立争议单", "proposed": "请工作人员开立争议单"},
}
