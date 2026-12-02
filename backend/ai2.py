# -*- coding: utf-8 -*-
import re
import ml, ai_summary
from flask import request, session, jsonify
CHAT = {}

def today_att(q, sem, dept="CSE", branch="AIML/DS"):
    r = q("""
        select s.name, a.subject, a.present 
        from attendance a 
        join students s on s.id=a.student_id 
        where (a.date=current_date::text or a.date=(current_timestamp at time zone 'Asia/Kolkata')::date::text) 
          and a.marked_by is not null and s.sem=%s and s.dept=%s and s.branch=%s
        order by a.subject, s.name
    """, (sem, dept, branch))
    subs = set(x["subject"] for x in r if x["subject"])
    multi = len(subs) > 1
    p = [f"{x['name']} ({x['subject']})" if (multi and x["subject"]) else x["name"] for x in r if x["present"]]
    a = [f"{x['name']} ({x['subject']})" if (multi and x["subject"]) else x["name"] for x in r if not x["present"]]
    return dict(p=p, a=a, marked=bool(r))

def insights(q, s, a, subj, th, lang="English"):
    i = (s["id"],); out = []
    l = (lang or "English").strip().capitalize()
    rec = [r["present"] for r in q("select present from attendance where student_id=%s order by date desc limit 28", i)]
    if len(rec) >= 28:
        r1, r0 = sum(rec[:14]) / 14 * 100, sum(rec[14:]) / 14 * 100
        better = r1 >= r0
        if l == "Kannada":
            t = f"ಹಾಜರಾತಿಯು {'ಸುಧಾರಿಸುತ್ತಿದೆ' if better else 'ಕುಸಿಯುತ್ತಿದೆ'}: ಹಿಂದಿನ 2 ವಾರಗಳಲ್ಲಿ {r0:.0f}% ಇತ್ತು, ಈಗಿನ 2 ವಾರಗಳಲ್ಲಿ {r1:.0f}% ಆಗಿದೆ."
        elif l == "Hindi":
            t = f"उपस्थिति {'सुधर रही है' if better else 'कम हो रही है'}: पिछले 2 हफ्तों में {r0:.0f}% की तुलना में हाल के 2 हफ्तों में {r1:.0f}% है।"
        elif l == "Telugu":
            t = f"హాజరు {'మెరుగుపడుతోంది' if better else 'తగ్గుతోంది'}: గత 2 వారాల్లో {r0:.0f}% తో పోలిస్తే ఇటీవలి 2 వారాల్లో {r1:.0f}% ఉంది."
        elif l == "Tamil":
            t = f"வருகைப்பதிவு {'மேம்பட்டு வருகிறது' if better else 'குறைந்து வருகிறது'}: கடந்த 2 வாரங்களில் {r0:.0f}% உடன் ஒப்பிடும்போது சமீபத்திய 2 வாரங்களில் {r1:.0f}% உள்ளது."
        elif l == "Malayalam":
            t = f"ഹാജർ നില {'മെച്ചപ്പെടുന്നു' if better else 'കുറയുന്നു'}: കഴിഞ്ഞ 2 ആഴ്ചയിലെ {r0:.0f}%-മായി താരതമ്യം ചെയ്യുമ്പോൾ സമീപകാല 2 ആഴ്ചയിൽ {r1:.0f}% ആണ്."
        elif l == "Marathi":
            t = f"उपस्थिती {'सुधारत आहे' if better else 'कमी होत आहे'}: मागील 2 आठवड्यांतील {r0:.0f}% च्या तुलनेत अलीकडील 2 आठवड्यांत {r1:.0f}% आहे."
        elif l == "Bengali":
            t = f"উপস্থিতি {'উন্নতি হচ্ছে' if better else 'কমছে'}: আগের 2 সপ্তাহের {r0:.0f}%-এর তুলনায় সাম্প্রতিক 2 সপ্তাহে {r1:.0f}% হয়েছে।"
        elif l == "Gujarati":
            t = f"હાજરી {'સુધરી રહી છે' if better else 'ઘટી રહી છે'}: પાછલા 2 અઠવાડિયાના {r0:.0f}% ની સરખામણીએ હાલના 2 અઠવાડિયામાં {r1:.0f}% છે."
        else:
            t = f"Attendance is {'improving' if better else 'falling'}: {r1:.0f}% in the last 2 weeks vs {r0:.0f}% before."
        out.append((t, better))

    t_att = q("select count(*) n, sum(present) p from attendance where student_id=%s", i, True)
    if len(rec) >= 14 and t_att["n"]:
        pr = (float(t_att["p"] or 0) + sum(rec[:14]) / 14 * 30) / (t_att["n"] + 30) * 100
        safe = pr >= th
        if l == "Kannada":
            t = f"ಮುನ್ಸೂಚನೆ: ಇದೇ ಪ್ರವೃತ್ತಿ ಮುಂದುವರಿದರೆ, ಮುಂದಿನ 30 ದಿನಗಳಲ್ಲಿ ಹಾಜರಾತಿ ಸುಮಾರು {pr:.0f}% ಆಗಲಿದೆ" + (" (ಕನಿಷ್ಠ ಮಿತಿಗಿಂತ ಕಡಿಮೆ)." if not safe else " (ಸುರಕ್ಷಿತ ಮಟ್ಟ).")
        elif l == "Hindi":
            t = f"पूर्वानुमान: यदि यही रुझान जारी रहा, तो अगले 30 दिनों में उपस्थिति लगभग {pr:.0f}% होगी" + (" (न्यूनतम सीमा से कम)।" if not safe else " (सुरक्षित स्तर)।")
        elif l == "Telugu":
            t = f"అంచనా: ఇదే ధోరణి కొనసాగితే, 30 రోజుల్లో హాజరు సుమారు {pr:.0f}% ఉంటుంది" + (" (కనీస పరిమితి కంటే తక్కువ)." if not safe else " (సురక్షితం).")
        elif l == "Tamil":
            t = f"முன்னறிவிப்பு: இதே நிலை தொடர்ந்தால், 30 நாட்களில் வருகை சுமார் {pr:.0f}% ஆக இருக்கும்" + (" (குறைந்தபட்ச தேவைக்குக் கீழே)." if not safe else " (பாதுகாப்பானது).")
        elif l == "Malayalam":
            t = f"പ്രവചനം: ഇതേ രീതി തുടർന്നാൽ, 30 ദിവസത്തിനുള്ളിൽ ഹാജർ ഏകദേശം {pr:.0f}% ആകും" + (" (കുറഞ്ഞ പരിധിക്ക് താഴെ)." if not safe else " (സുരക്ഷിതം).")
        elif l == "Marathi":
            t = f"अंदाज: हाच ट्रेंड चालू राहिल्यास, 30 दिवसांत उपस्थिती सुमारे {pr:.0f}% होईल" + (" (किमान मर्यादेपेक्षा कमी)।" if not safe else " (सुरक्षित)।")
        elif l == "Bengali":
            t = f"পূর্বাভাস: এই গতি অব্যাহত থাকলে, 30 দিনে উপস্থিতি প্রায় {pr:.0f}% হবে" + (" (ন্যূনতম সীমার নিচে)।" if not safe else " (নিরাপদ)।")
        elif l == "Gujarati":
            t = f"અનુમાન: જો આ જ ગતિ ચાલુ રહેશે, તો 30 દિવસમાં હાજરી આશરે {pr:.0f}% થશે" + (" (લઘુત્તમ મર્યાદાથી ઓછી)." if not safe else " (સુરક્ષિત).")
        else:
            t = f"Forecast: if the last 2 weeks' pattern continues, attendance will be about {pr:.0f}% in 30 days" + (" (below the limit)." if not safe else ".")
        out.append((t, safe))

    ex = q("select exam, avg(score) v from marks where student_id=%s group by exam order by exam", i)
    if len(ex) > 1:
        d = float(ex[-1]["v"]) - float(ex[0]["v"])
        grew = d >= 0
        if l == "Kannada": t = f"ಅಂಕಗಳು {ex[0]['exam']} ನಿಂದ {ex[-1]['exam']} ಗೆ {d:+.0f} ರಷ್ಟು ಬದಲಾಗಿವೆ."
        elif l == "Hindi": t = f"{ex[0]['exam']} से {ex[-1]['exam']} तक अंकों में {d:+.0f} का परिवर्तन हुआ।"
        elif l == "Telugu": t = f"{ex[0]['exam']} నుండి {ex[-1]['exam']} వరకు మార్కులలో {d:+.0f} మార్పు వచ్చింది."
        elif l == "Tamil": t = f"{ex[0]['exam']} இலிருந்து {ex[-1]['exam']} வரை மதிப்பெண்களில் {d:+.0f} மாற்றம் ஏற்பட்டது."
        elif l == "Malayalam": t = f"{ex[0]['exam']}-ൽ നിന്ന് {ex[-1]['exam']}-ലേക്ക് മാർക്കിൽ {d:+.0f} മാറ്റമുണ്ടായി."
        elif l == "Marathi": t = f"{ex[0]['exam']} ते {ex[-1]['exam']} दरम्यान गुणांमध्ये {d:+.0f} चा बदल झाला."
        elif l == "Bengali": t = f"{ex[0]['exam']} থেকে {ex[-1]['exam']}-এ নম্বরে {d:+.0f} পরিবর্তন হয়েছে।"
        elif l == "Gujarati": t = f"{ex[0]['exam']} થી {ex[-1]['exam']} સુધીમાં ગુણમાં {d:+.0f} નો ફેરફાર થયો."
        else: t = f"Marks changed by {d:+.0f} from {ex[0]['exam']} to {ex[-1]['exam']}."
        out.append((t, grew))

    if subj:
        lo, hi = min(subj, key=lambda x: x[1]), max(subj, key=lambda x: x[1])
        if l == "Kannada": t = f"ಅತ್ಯುತ್ತಮ ವಿಷಯ: {hi[0]} ({hi[1]}). ಗಮನ ಬೇಕಾದ ವಿಷಯ: {lo[0]} ({lo[1]})."
        elif l == "Hindi": t = f"सर्वश्रेष्ठ विषय: {hi[0]} ({hi[1]})। ध्यान देने योग्य विषय: {lo[0]} ({lo[1]})।"
        elif l == "Telugu": t = f"ఉత్తమ సబ్జెక్ట్: {hi[0]} ({hi[1]}). శ్రద్ధ అవసరమైన సబ్జెక్ట్: {lo[0]} ({lo[1]})."
        elif l == "Tamil": t = f"சிறந்த பாடம்: {hi[0]} ({hi[1]}). கூடுதல் கவனம் தேவைப்படும் பாடம்: {lo[0]} ({lo[1]})."
        elif l == "Malayalam": t = f"ഏറ്റവും മികച്ച വിഷയം: {hi[0]} ({hi[1]}). കൂടുതൽ ശ്രദ്ധിക്കേണ്ട വിഷയം: {lo[0]} ({lo[1]})."
        elif l == "Marathi": t = f"सर्वोत्तम विषय: {hi[0]} ({hi[1]}). जास्त लक्ष देण्याची गरज असलेला विषय: {lo[0]} ({lo[1]})."
        elif l == "Bengali": t = f"সেরা বিষয়: {hi[0]} ({hi[1]})। অতিরিক্ত মনোযোগের প্রয়োজন: {lo[0]} ({lo[1]})।"
        elif l == "Gujarati": t = f"શ્રેષ્ઠ વિષય: {hi[0]} ({hi[1]}). વધુ ધ્યાન આપવાની જરૂર: {lo[0]} ({lo[1]})."
        else: t = f"Strongest subject: {hi[0]} ({hi[1]}). Needs work: {lo[0]} ({lo[1]})."
        out.append((t, lo[1] >= 50))

    if l == "Kannada":
        t = "ಅಸೈನ್‌ಮೆಂಟ್‌ಗಳನ್ನು ಸಾಮಾನ್ಯವಾಗಿ ಸಮಯಕ್ಕೆ ಸರಿಯಾಗಿ ಸಲ್ಲಿಸಲಾಗುತ್ತಿದೆ." if a["late"] <= 0 else f"ಅಸೈನ್‌ಮೆಂಟ್‌ಗಳು ಸರಾಸರಿ {a['late']} ದಿನ ತಡವಾಗಿ ಸಲ್ಲಿಸಲಾಗುತ್ತಿದೆ."
    elif l == "Hindi":
        t = "असाइनमेंट आमतौर पर समय पर जमा किए जा रहे हैं।" if a["late"] <= 0 else f"असाइनमेंट औसतन {a['late']} दिन देरी से जमा हो रहे हैं।"
    elif l == "Telugu":
        t = "అసైన్‌మెంట్లు సాధారణంగా సమయానికి సమర్పించబడుతున్నాయి." if a["late"] <= 0 else f"అసైన్‌మెంట్లు సగటున {a['late']} రోజులు ఆలస్యంగా సమర్పిస్తున్నారు."
    elif l == "Tamil":
        t = "ஒப்படைப்புகள் பொதுவாக சரியான நேரத்தில் சமர்ப்பிக்கப்படுகின்றன." if a["late"] <= 0 else f"ஒப்படைப்புகள் சராசரியாக {a['late']} நாட்கள் தாமதமாகச் சமர்ப்பிக்கப்படுகின்றன."
    elif l == "Malayalam":
        t = "അസൈൻമെന്റുകൾ സാധാരണയായി സമയത്ത് സമർപ്പിക്കുന്നുണ്ട്." if a["late"] <= 0 else f"അസൈൻമെന്റുകൾ ശരാശരി {a['late']} ദിവസം വൈകിയാണ് സമർപ്പിക്കുന്നത്."
    elif l == "Marathi":
        t = "असाइनमेंट्स सहसा वेळेवर जमा केल्या जात आहेत." if a["late"] <= 0 else f"असाइनमेंट्स सरासरी {a['late']} दिवस उशिराने जमा होत आहेत."
    elif l == "Bengali":
        t = "অ্যাসাইনমেন্টগুলো সাধারণত সময়মতো জমা দেওয়া হচ্ছে।" if a["late"] <= 0 else f"অ্যাসাইনমেন্ট গড়ে {a['late']} দিন দেরিতে জমা দেওয়া হচ্ছে।"
    elif l == "Gujarati":
        t = "અસાઇનમેન્ટ સામાન્ય રીતે સમયસર જમા થઈ રહ્યા છે." if a["late"] <= 0 else f"અસાઇનમેન્ટ સરેરાશ {a['late']} દિવસ મોડા જમા થઈ રહ્યા છે."
    else:
        t = "Assignments are usually on time." if a["late"] <= 0 else f"Assignments are about {a['late']} days late on average."
    out.append((t, a["late"] <= 0))
    return out

def clusters(pts):
    """K-means (unsupervised learning) on attendance and average marks. pts = [(name, att, avg)]"""
    import numpy as np
    n = len(pts)
    if n == 0: return []
    k = min(3, n); X = np.array([[p[1], p[2]] for p in pts], float) / 100; o = np.argsort(X.sum(1))
    C = X[[o[int(i * (n - 1) / max(k - 1, 1))] for i in range(k)]]
    for _ in range(15):
        lab = ((X[:, None] - C[None]) ** 2).sum(2).argmin(1)
        C = np.array([X[lab == j].mean(0) if (lab == j).any() else C[j] for j in range(k)])
    rank = np.argsort(np.argsort(C.sum(1))); names = {1: ["Class"], 2: ["Needs support", "High performers"], 3: ["Needs support", "Average", "High performers"]}[k]
    return [dict(name=p[0], att=p[1], avg=p[2], g=names[int(rank[lab[i]])]) for i, p in enumerate(pts)]

def drops(q, sem, dept="CSE", branch="AIML/DS"):
    rows = q("""
        with ranked as (
            select s.id, s.name, a.present,
                   row_number() over (partition by s.id order by a.date desc) as rn
            from students s
            join attendance a on a.student_id = s.id
            where s.sem=%s and s.dept=%s and s.branch=%s
        )
        select name,
               avg(case when rn <= 14 then present::float end) * 100.0
             - avg(case when rn > 14 and rn <= 28 then present::float end) * 100.0 as drop_pct
        from ranked
        where rn <= 28
        group by id, name
        having count(*) >= 28
    """, (sem, dept, branch))
    out = [(r["name"], round(float(r["drop_pct"]))) for r in rows if float(r["drop_pct"]) <= -15]
    return sorted(out, key=lambda x: x[1])

def detect_lang(text, default_lang="English"):
    def_l = (default_lang or "English").strip().capitalize()
    if not text:
        return def_l
    
    # 1. Unicode Range Detection (100% accurate for native scripts)
    if re.search(r'[\u0C80-\u0CFF]', text): return "Kannada"
    if re.search(r'[\u0C00-\u0C7F]', text): return "Telugu"
    if re.search(r'[\u0B80-\u0BFF]', text): return "Tamil"
    if re.search(r'[\u0D00-\u0D7F]', text): return "Malayalam"
    if re.search(r'[\u0980-\u09FF]', text): return "Bengali"
    if re.search(r'[\u0A80-\u0AFF]', text): return "Gujarati"
    if re.search(r'[\u0900-\u097F]', text):
        # Devanagari script is shared by Hindi & Marathi
        if def_l == "Marathi":
            return "Marathi"
        if def_l == "Hindi":
            return "Hindi"
        # Disambiguation by distinctive grammatical markers
        t = text.lower()
        mr_markers = ["आहे", "नाही", "मुलाचे", "कसा", "कशी", "सांगा", "झाली", "करणे", "आजची", "आजचे"]
        hi_markers = ["है", "हैं", "की", "का", "के", "नहीं", "बताओ", "बताएं", "कैसा", "कैसी", "कैसे", "कितना"]
        if any(w in t for w in mr_markers) and not any(w in t for w in hi_markers):
            return "Marathi"
        return "Hindi"

    # 2. Phonetic / Transliterated keyword fallback
    t = text.lower()
    kn_words = ["namaskara", "hegide", "hegidhe", "haajarati", "hajarti", "ankagalu", "anka", "vishaya", "ivattu", "ivathu", "yavaga", "eshtu", "maga", "magalu", "kannada", "maadi"]
    hi_words = ["namaste", "namaskar", "kaisa", "kaisi", "kaise", "upasthiti", "hajiri", "aaj", "kitna", "kitne", "vishay", "padhai", "bachha", "bachhe", "hindi", "batao"]
    te_words = ["namaskaram", "ela", "undhi", "hajaru", "markulu", "eeroju", "chaduvu", "pilladu", "telugu", "enti", "cheppandi"]
    ta_words = ["vanakkam", "eppadi", "varukai", "mathipen", "inru", "padipu", "pillai", "tamil", "ennadhu", "sollunga"]
    ml_words = ["namaskaram", "enganeyundu", "haajar", "markukal", "innu", "paditham", "kutti", "malayalam", "enthaanu", "parayu"]
    mr_words = ["namaskar", "kasa", "kashi", "upasthiti", "gun", "aaj", "abhyas", "mulaga", "marathi", "kay", "sangaa"]
    bn_words = ["nomoshkar", "kemon", "uposthiti", "nombor", "aajke", "porashona", "baccha", "bangla", "ki", "bolun"]
    gu_words = ["namaste", "kem", "chho", "hajari", "gun", "aaje", "bhanatar", "chhokro", "gujarati", "shu", "kaho"]

    if any(w in t for w in kn_words): return "Kannada"
    if any(w in t for w in te_words): return "Telugu"
    if any(w in t for w in ta_words): return "Tamil"
    if any(w in t for w in ml_words): return "Malayalam"
    if any(w in t for w in mr_words): return "Marathi"
    if any(w in t for w in bn_words): return "Bengali"
    if any(w in t for w in gu_words): return "Gujarati"
    if any(w in t for w in hi_words): return "Hindi"

    return def_l

def parse_attendance_query(qn):
    """
    Parses a parent's question to determine:
    1. If it's asking about attendance for a particular day or today.
    2. Which day (today, yesterday, or specific date YYYY-MM-DD).
    Returns (is_day_att, date_type, date_val, display_label)
    """
    t = (qn or "").lower()
    
    # 1. Date extraction
    # ISO date: 2026-11-21 or 2026/11/21
    m_iso = re.search(r'\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b', t)
    if m_iso:
        y, mo, d = m_iso.group(1), int(m_iso.group(2)), int(m_iso.group(3))
        iso_str = f"{y}-{mo:02d}-{d:02d}"
        return True, "date", iso_str, iso_str
        
    # DD-MM-YYYY or DD/MM/YYYY: 21-11-2026 or 21/11/2026
    m_dmy = re.search(r'\b(\d{1,2})[-/](\d{1,2})[-/](20\d{2})\b', t)
    if m_dmy:
        d, mo, y = int(m_dmy.group(1)), int(m_dmy.group(2)), m_dmy.group(3)
        iso_str = f"{y}-{mo:02d}-{d:02d}"
        disp_str = f"{d:02d}-{mo:02d}-{y}"
        return True, "date", iso_str, disp_str

    # Yesterday
    yest_keys = (
        "yesterday", "yesterdays", "yesterday's", "ninne", "kal", "beete kal",
        "ನಿನ್ನೆ", "నిన్న", "நேற்று", "ഇന്നലെ", "काल", "গতকাল", "ગઈકાલે"
    )
    if any(k in t for k in yest_keys):
        return True, "yesterday", None, "yesterday"

    # Today indicators
    today_keys = (
        "today", "todays", "today's", "to-day", "2day", "ivattu", "ivathu", "indu", "aaj", "eeroju", "inru", "indru", "innu", "aajke", "aaje",
        "ಇವತ್ತು", "ಇಂದು", "ಇಂದಿನ", "ಇವತ್ತಿನ", "आज", "आजकी", "आजका", "आजके", "ఈరోజు", "ఈ రోజు", "నేడు", "నేటి",
        "இன்று", "இன்றைய", "இன்றைக்கு", "ഇന്ന്", "ഇന്നത്തെ", "आज", "आजची", "आजचा", "आजचे", "আজ", "আজকে", "আজকের",
        "આજે", "આજની", "આજનો", "આજના"
    )
    has_today = any(k in t for k in today_keys)

    # Attendance/presence/absence keywords across languages and common typos
    att_keys = (
        "attend", "atttend", "atend", "attnd", "present", "presnt", "absent", "absnt", "presence", "absence",
        "class", "classes", "college", "school", "lecture", "lectures", "period", "session", "bunk", "leave",
        "ಹಾಜರಾತಿ", "ಹಾಜರ್", "ತರಗತಿ", "ಬಂದಿದ್ದಾನಾ", "ಬಂದಿದ್ದಾರಾ", "ಹಾಜರಾಗಿದ್ದಾನಾ", "ಹಾಜರಾಗಿದ್ದಾರಾ", "ಗೈರು", "ಗೈರುಹಾಜರ್", "ಕಾಲೇಜು",
        "उपस्थिति", "उपस्थित", "अनुपस्थित", "हाजिरी", "हाजिर", "क्लास", "कक्षा", "कक्षाएं", "कॉलेज",
        "హాజరు", "హాజరయ్యారా", "హాజరైనారా", "గైర్హాజరు", "తరగతి", "క్లాసు", "కాలేజీ",
        "வருகை", "வந்தாரா", "வரவில்லை", "வகுப்பு", "வகுப்பிற்கு", "கல்லூரி",
        "ഹാജർ", "ഹാജരായിട്ടുണ്ടോ", "ഹാജരായത്", "ഗൈർഹാജർ", "ക്ലാസ്", "കോളേജ്",
        "उपस्थिती", "उपस्थित", "अनुपस्थित", "हजेरी", "हजर", "वर्ग", "कॉलेज",
        "উপস্থিতি", "উপস্থিত", "অনুপস্থিত", "ক্লাস", "কলেজ",
        "હાજરી", "હાજર", "ગેરહાજર", "વર્ગ", "ક્લાસ", "કોલેજ"
    )
    has_att = any(k in t for k in att_keys)

    # General percentage / summary indicators that should NOT be treated as a specific day query
    metric_keys = ("percentage", "overall", "total", "shortage", "safe", "limit", "forecast", "rule", "minimum", "ಕನಿಷ್ಠ", "ಮಿತಿ", "न्यूनतम", "प्रतिशत")
    is_metric_query = any(k in t for k in metric_keys)

    if has_today and has_att and not is_metric_query:
        return True, "today", None, "today"

    status_verbs = ("was", "is", "did", "were", "has", "can", "whether")
    has_status_verb = any(v in t.split() or t.startswith(v) for v in status_verbs)
    subject_words = ("child", "kid", "son", "daughter", "he", "she", "student", "they")
    has_subject = any(s in t for s in subject_words)

    if (has_status_verb or has_subject) and any(k in t for k in ("present", "absent", "attend", "atttend", "atend", "bunk")) and not is_metric_query:
        return True, "today", None, "today"

    # Specific phrases for presence / attendance query
    direct_patterns = (
        "did my child attend", "did my kid attend", "whether my child attended", "whether my child atttended",
        "was my child present", "is my child present", "was my child absent", "did he attend", "did she attend",
        "did my child was present", "was my child present for classes", "was my child in class", "is my child in class",
        "attended classes", "attended class", "attend classes", "attend class", "attendance taken", "attendance marked",
        "is attendance taken", "is attendance marked", "has attendance been taken",
        "ಹಾಜರಾಗಿದ್ದಾನಾ", "ಹಾಜರಾಗಿದ್ದಾರಾ", "ಬಂದಿದ್ದಾನಾ", "ತರಗತಿಗೆ ಬಂದಿದ್ದಾನಾ", "ತರಗತಿಗೆ ಹಾಜರಾಗಿದ್ದಾನಾ",
        "उपस्थित था", "उपस्थित थे", "उपस्थित थी", "हाजिरी लगी", "कक्षा में उपस्थित", "कॉलेज गया था"
    )
    if any(p in t for p in direct_patterns) and not is_metric_query:
        return True, "today", None, "today"

    return False, None, None, None

def fetch_day_attendance(q_fn, student_id, date_type, date_val=None):
    """Fetches attendance records for student on the requested date."""
    if date_type == "today":
        return q_fn("select subject, present, marked_by from attendance where student_id=%s and (date=current_date::text or date=(current_timestamp at time zone 'Asia/Kolkata')::date::text)", (student_id,))
    elif date_type == "yesterday":
        return q_fn("select subject, present, marked_by from attendance where student_id=%s and (date=(current_date - interval '1 day')::date::text or date=((current_timestamp at time zone 'Asia/Kolkata')::date - interval '1 day')::date::text)", (student_id,))
    elif date_type == "date" and date_val:
        return q_fn("select subject, present, marked_by from attendance where student_id=%s and date=%s", (student_id, date_val))
    return []

def format_day_attendance(s, a, lang, day_recs, date_type="today", date_val=None):
    """
    Builds the ground-truth answer for attendance on a particular day across all 9 languages.
    Strictly says 'Yes' ONLY if attendance is marked and the student was marked present!
    If no attendance was recorded, clearly states that no attendance was recorded.
    """
    l = lang.capitalize() if lang else "English"
    pres, absn = [], []
    if day_recs:
        for r in day_recs:
            subj = r["subject"] if isinstance(r, dict) else r[0]
            mby = r.get("marked_by", "") if isinstance(r, dict) else (r[2] if len(r) > 2 else "")
            p = r.get("present") if isinstance(r, dict) else r[1]
            label = f"{subj} ({mby})" if mby else subj
            if p:
                pres.append(label)
            else:
                absn.append(label)

    is_today = (date_type == "today" or date_type is None)
    is_yest = (date_type == "yesterday")
    
    def get_date_text(lang_name):
        if is_today:
            return {
                "Kannada": "ಇಂದು", "Hindi": "आज", "Telugu": "ఈరోజు", "Tamil": "இன்று",
                "Malayalam": "ഇന്ന്", "Marathi": "आज", "Bengali": "আজ", "Gujarati": "આજે",
                "English": "Today"
            }.get(lang_name, "Today")
        elif is_yest:
            return {
                "Kannada": "ನಿನ್ನೆ", "Hindi": "कल", "Telugu": "నిన్న", "Tamil": "நேற்று",
                "Malayalam": "ഇന്നലെ", "Marathi": "काल", "Bengali": "গতকাল", "Gujarati": "ગઈકાલે",
                "English": "Yesterday"
            }.get(lang_name, "Yesterday")
        else:
            d = date_val or "that day"
            return {
                "Kannada": f"{d} ರಂದು", "Hindi": f"{d} को", "Telugu": f"{d} తేదీన", "Tamil": f"{d} அன்று",
                "Malayalam": f"{d}-ൽ", "Marathi": f"{d} रोजी", "Bengali": f"{d} তারিখে", "Gujarati": f"{d} ના રોજ",
                "English": f"On {d}"
            }.get(lang_name, f"On {d}")

    dt = get_date_text(l)

    # CASE 1: NO ATTENDANCE RECORDED ON THAT DAY
    if not day_recs:
        if is_today:
            if l == "Kannada": return f"ಇಂದಿನ ತರಗತಿಗಳಿಗೆ ಇನ್ನೂ ಹಾಜರಾತಿ ದಾಖಲಾಗಿಲ್ಲ. ತರಗತಿ ಮುಗಿದ ನಂತರ ಅಧ್ಯಾಪಕರು ದಾಖಲಿಸುತ್ತಾರೆ. ಒಟ್ಟಾರೆ ಹಾಜರಾತಿ {a['att']}% ಆಗಿದೆ."
            if l == "Hindi": return f"आज की कक्षाओं की उपस्थिति अभी तक दर्ज नहीं हुई है। कक्षा पूरी होने के बाद शिक्षक उपस्थिति दर्ज करेंगे। कुल उपस्थिति {a['att']}% है।"
            if l == "Telugu": return f"నేటి తరగతులకు ఇంకా హాజరు నమోదు కాలేదు. తరగతి పూర్తయిన తర్వాత ఉపాధ్యాయులు నమోదు చేస్తారు. మొత్తం హాజరు {a['att']}%."
            if l == "Tamil": return f"இன்றைய வகுப்புகளுக்கான வருகைப்பதிவு இன்னும் எடுக்கப்படவில்லை. வகுப்பு முடிந்ததும் பதியப்படும். மொத்த வருகை {a['att']}%."
            if l == "Malayalam": return f"ഇന്നത്തെ ക്ലാസുകളുടെ ഹാജർ ഇതുവരെ രേഖപ്പെടുത്തിയിട്ടില്ല. ക്ലാസ് കഴിഞ്ഞ ശേഷം അധ്യാപകർ രേഖപ്പെടുത്തും. ആകെ ഹാജർ {a['att']}% ആണ്."
            if l == "Marathi": return f"आजच्या वर्गांची उपस्थिती अजून नोंदवली गेलेली नाही. वर्ग संपल्यानंतर शिक्षक ती नोंदवतील. एकूण उपस्थिती {a['att']}% आहे."
            if l == "Bengali": return f"আজকের ক্লাসের উপস্থিতি এখনও নথিভুক্ত হয়নি। ক্লাস শেষ হওয়ার পর শিক্ষক নথিভুক্ত করবেন। মোট উপস্থিতি {a['att']}%।"
            if l == "Gujarati": return f"આજના વર્ગોની હાજરી હજુ નોંધાઈ નથી. વર્ગ પૂરો થયા પછી શિક્ષક નોંધણી કરશે. કુલ હાજરી {a['att']}% છે."
            return f"No attendance has been recorded for today yet. Faculty update attendance after each session. {s['name']}'s overall attendance is {a['att']}%."
        else:
            if l == "Kannada": return f"{dt} ಯಾವುದೇ ಹಾಜರಾತಿ ದಾಖಲಾಗಿಲ್ಲ. ತರಗತಿ ನಡೆದ ದಿನಗಳಲ್ಲಿ ಮಾತ್ರ ಹಾಜರಾತಿ ದಾಖಲಿಸಲಾಗುತ್ತದೆ. {s['name']} ಅವರ ಒಟ್ಟಾರೆ ಹಾಜರಾತಿ {a['att']}% ಆಗಿದೆ."
            if l == "Hindi": return f"{dt} कोई उपस्थिति दर्ज नहीं की गई थी। केवल कक्षाएं संचालित होने वाले दिनों में उपस्थिति दर्ज की जाती है। {s['name']} की कुल उपस्थिति {a['att']}% है।"
            if l == "Telugu": return f"{dt} ఎటువంటి హాజరు నమోదు కాలేదు. తరగతులు జరిగిన రోజుల్లో మాత్రమే హాజరు నమోదు చేయబడుతుంది. {s['name']} మొత్తం హాజరు {a['att']}%."
            if l == "Tamil": return f"{dt} எந்த வருகைப்பதிவும் செய்யப்படவில்லை. வகுப்புகள் நடைபெற்ற நாட்களில் மட்டுமே வருகை பதியப்படும். {s['name']} அவர்களின் மொத்த வருகைப்பதிவு {a['att']}%."
            if l == "Malayalam": return f"{dt} ഹാജർ രേഖപ്പെടുത്തിയിട്ടില്ല. ക്ലാസുകൾ നടന്ന ദിവസങ്ങളിൽ മാത്രമാണ് ഹാജർ രേഖപ്പെടുത്തുന്നത്. {s['name']}-ന്റെ ആകെ ഹാജർ {a['att']}% ആണ്."
            if l == "Marathi": return f"{dt} कोणतीही उपस्थिती नोंदवली गेली नव्हती. केवळ वर्ग झालेल्या दिवशीच उपस्थिती नोंदवली जाते. {s['name']} ची एकूण उपस्थिती {a['att']}% आहे."
            if l == "Bengali": return f"{dt} কোনো উপস্থিতি নথিভুক্ত করা হয়নি। শুধুমাত্র ক্লাস অনুষ্ঠিত হওয়ার দিনগুলিতেই উপস্থিতি নথিভুক্ত করা হয়। {s['name']}-এর মোট উপস্থিতি {a['att']}%।"
            if l == "Gujarati": return f"{dt} કોઈ હાજરી નોંધાઈ નહોતી. માત્ર વર્ગ ચાલ્યા હોય તેવા દિવસોમાં જ હાજરી નોંધવામાં આવે છે. {s['name']} ની કુલ હાજરી {a['att']}% છે."
            d_val = date_val or "that day"
            return f"No attendance was recorded on {d_val if not (is_today or is_yest) else dt.lower()}. Attendance is only recorded when classes are conducted. {s['name']}'s overall attendance is {a['att']}%."

    # CASE 2: ATTENDANCE RECORDED - PRESENT IN ALL RECORDED CLASSES
    if pres and not absn:
        if l == "Kannada": return f"ಹೌದು! {dt} {s['name']} ಅವರು ದಾಖಲಾದ ಎಲ್ಲಾ {len(pres)} ತರಗತಿಗಳಿಗೆ ಹಾಜರಾಗಿದ್ದಾರೆ: {', '.join(pres)} (ಹಾಜರ್ ✅). ಒಟ್ಟಾರೆ ಹಾಜರಾತಿ {a['att']}% ಆಗಿದೆ."
        if l == "Hindi": return f"हाँ! {dt} {s['name']} सभी दर्ज {len(pres)} कक्षाओं में उपस्थित रहे हैं: {', '.join(pres)} (उपस्थित ✅)। कुल उपस्थिति {a['att']}% है।"
        if l == "Telugu": return f"అవును! {dt} {s['name']} నమోదైన మొత్తం {len(pres)} తరగతులకు హాజరయ్యారు: {', '.join(pres)} (హాజరు ✅). మొత్తం హాజరు {a['att']}%."
        if l == "Tamil": return f"ஆம்! {dt} {s['name']} பதிவான அனைத்து {len(pres)} வகுப்புகளுக்கும் வருகை தந்துள்ளார்: {', '.join(pres)} (வருகை ✅). மொத்த வருகைப்பதிவு {a['att']}%."
        if l == "Malayalam": return f"അതെ! {dt} {s['name']} രേഖപ്പെടുത്തിയ എല്ലാ {len(pres)} ക്ലാസുകളിലും ഹാಜരായിട്ടുണ്ട്: {', '.join(pres)} (ഹാಜർ ✅). ആകെ ഹാಜർ {a['att']}% ആണ്."
        if l == "Marathi": return f"होय! {dt} {s['name']} नोंदवलेल्या सर्व {len(pres)} वर्गांना उपस्थित होते: {', '.join(pres)} (उपस्थित ✅). एकूण उपस्थिती {a['att']}% आहे."
        if l == "Bengali": return f"হ্যাঁ! {dt} {s['name']} নথিভুক্ত সমস্ত {len(pres)} ক্লাসে উপস্থিত ছিলেন: {', '.join(pres)} (উপস্থিত ✅)। মোট উপস্থিতি {a['att']}%।"
        if l == "Gujarati": return f"હા! {dt} {s['name']} નોંધાયેલા તમામ {len(pres)} વર્ગોમાં હાજર રહ્યા છે: {', '.join(pres)} (હાજર ✅). કુલ હાજરી {a['att']}% છે."
        return f"Yes! {dt} {s['name']} was marked present in all {len(pres)} recorded class(es): {', '.join(pres)} (Present ✅). Total attendance is {a['att']}%."

    # CASE 3: ATTENDANCE RECORDED - PRESENT IN SOME, ABSENT IN SOME
    if pres and absn:
        if l == "Kannada": return f"{dt} {s['name']} ಅವರ ಹಾಜರಾತಿ: ಹಾಜರ್ ✅: {', '.join(pres)}; ಗೈರುಹಾಜರ್ ❌: {', '.join(absn)}. ಒಟ್ಟಾರೆ ಹಾಜರಾತಿ {a['att']}% ಆಗಿದೆ."
        if l == "Hindi": return f"{dt} {s['name']} की उपस्थिति स्थिति: उपस्थित ✅: {', '.join(pres)}; अनुपस्थित ❌: {', '.join(absn)}। कुल उपस्थिति {a['att']}% है।"
        if l == "Telugu": return f"{dt} {s['name']} హాజరు వివరాలు: హాజరు ✅: {', '.join(pres)}; గైర్హాజరు ❌: {', '.join(absn)}. మొత్తం హాజరు {a['att']}%."
        if l == "Tamil": return f"{dt} {s['name']} வருகை விவரம்: வருகை ✅: {', '.join(pres)}; வரவில்லை ❌: {', '.join(absn)}. மொத்த வருகை {a['att']}%."
        if l == "Malayalam": return f"{dt} {s['name']}-ന്റെ ഹാജർ: ഹാಜർ ✅: {', '.join(pres)}; ഗൈർഹാജർ ❌: {', '.join(absn)}. ആകെ ഹാಜർ {a['att']}% ആണ്."
        if l == "Marathi": return f"{dt} {s['name']} ची उपस्थिती: उपस्थित ✅: {', '.join(pres)}; अनुपस्थित ❌: {', '.join(absn)}. एकूण उपस्थिती {a['att']}% आहे."
        if l == "Bengali": return f"{dt} {s['name']}-এর উপস্থিতি: উপস্থিত ✅: {', '.join(pres)}; অনুপস্থিত ❌: {', '.join(absn)}। মোট উপস্থিতি {a['att']}%।"
        if l == "Gujarati": return f"{dt} {s['name']} ની હાજરી: હાજર ✅: {', '.join(pres)}; ગેરહાજર ❌: {', '.join(absn)}. કુલ હાજરી {a['att']}% છે."
        d_pref = "Today's" if is_today else f"{dt}"
        return f"{d_pref} attendance for {s['name']}: Present in {', '.join(pres)} ✅; Absent in {', '.join(absn)} ❌. Overall attendance is {a['att']}%."

    # CASE 4: ATTENDANCE RECORDED - ABSENT IN ALL RECORDED CLASSES
    if absn:
        if l == "Kannada": return f"{dt} {s['name']} ಅವರು ಈ ತರಗತಿಗಳಿಗೆ ಗೈರುಹಾಜರಾಗಿದ್ದಾರೆ: {', '.join(absn)} ❌. ಒಟ್ಟಾರೆ ಹಾಜರಾತಿ {a['att']}% ಆಗಿದೆ."
        if l == "Hindi": return f"{dt} {s['name']} इन कक्षाओं में अनुपस्थित रहे हैं: {', '.join(absn)} ❌। कुल उपस्थिति {a['att']}% है।"
        if l == "Telugu": return f"{dt} {s['name']} ఈ తరగతులకు గైర్హాజరయ్యారు: {', '.join(absn)} ❌. మొత్తం హాజరు {a['att']}%."
        if l == "Tamil": return f"{dt} {s['name']} இந்த வகுப்புகளில் வரவில்லை: {', '.join(absn)} ❌. மொத்த வருகை {a['att']}%."
        if l == "Malayalam": return f"{dt} {s['name']} ഈ ക്ലാസുകളിൽ ഗൈർഹാജരാണ്: {', '.join(absn)} ❌. ആകെ ഹാಜർ {a['att']}% ആണ്."
        if l == "Marathi": return f"{dt} {s['name']} या वर्गांना अनुपस्थित होते: {', '.join(absn)} ❌. एकूण उपस्थिती {a['att']}% आहे."
        if l == "Bengali": return f"{dt} {s['name']} এই ক্লাসগুলোতে অনুপস্থিত ছিলেন: {', '.join(absn)} ❌। মোট উপস্থিতি {a['att']}%।"
        if l == "Gujarati": return f"{dt} {s['name']} આ વર્ગોમાં ગેરહાજર રહ્યા છે: {', '.join(absn)} ❌. કુલ હાજરી {a['att']}% છે."
        return f"{dt} {s['name']} was marked absent in: {', '.join(absn)} ❌. Total attendance is {a['att']}%."

def fallback(qn, s, a, subj, th, lang="English", today_recs=None, day_recs=None, date_type="today", date_val=None):
    l = detect_lang(qn, lang)
    t = (qn or "").lower()
    lo = min(subj, key=lambda x: x[1]) if subj else ("General", 0)
    hi = max(subj, key=lambda x: x[1]) if subj else ("General", 0)
    subj_str = ", ".join(f"{sub}: {sc}/25" for sub, sc in subj) if subj else "N/A"

    # 1. Day Attendance Query (Today, yesterday, or specific date)
    is_day_att, q_dtype, q_dval, _ = parse_attendance_query(qn)
    if is_day_att:
        target_recs = day_recs if day_recs is not None else today_recs
        return format_day_attendance(s, a, l, target_recs, q_dtype or date_type or "today", q_dval or date_val)

    # 2. General Attendance Query
    if any(k in t for k in ("attend", "absent", "present", "class", "percentage", "shortage", "leave", "bunk", "ಹಾಜರಾತಿ", "उपस्थिति", "హాజరు", "வருகை", "ഹാജർ", "উপস্থিতি", "હાજરી")):
        safe = a["att"] >= th
        if l == "Kannada":
            st = "ಹಾಜರಾತಿಯು ಸುರಕ್ಷಿತ ಮಟ್ಟದಲ್ಲಿದೆ." if safe else f"ಹಾಜರಾತಿ ಕನಿಷ್ಠ ಮಿತಿ {th}% ಕ್ಕಿಂತ ಕಡಿಮೆಯಿದೆ. ಇದು ಅಪಾಯಕಾರಿ, ಪ್ರತಿ ತರಗತಿಗೂ ಹಾಜರಾಗುವುದು ಕಡ್ಡಾಯವಾಗಿದೆ."
            return f"{s['name']} ಅವರ ಒಟ್ಟು ಹಾಜರಾತಿ {a['att']}% ಆಗಿದೆ (ಕನಿಷ್ಠ ಅಗತ್ಯ {th}%). {st}"
        if l == "Hindi":
            st = "उपस्थिति सुरक्षित और संतोषजनक स्तर पर है।" if safe else f"उपस्थिति न्यूनतम सीमा {th}% से कम है। सभी कक्षाओं में उपस्थित रहना अनिवार्य है।"
            return f"{s['name']} की कुल उपस्थिति {a['att']}% है (न्यूनतम आवश्यक {th}%)। {st}"
        if l == "Telugu":
            st = "హాజరు సురక్షితమైన స్థాయిలో ఉంది." if safe else f"హాజరు కనీస పరిమితి {th}% కంటే తక్కువగా ఉంది. ప్రతి తరగతికి హాజరు కావడం తప్పనిసరి."
            return f"{s['name']} మొత్తం హాజరు {a['att']}% (కనీస అవసరం {th}%). {st}"
        if l == "Tamil":
            st = "வருகைப்பதிவு பாதுகாப்பான அளவில் உள்ளது." if safe else f"வருகைப்பதிவு குறைந்தபட்சத் தேவை {th}% ஐ விடக் குறைவாக உள்ளது. வகுப்புகளுக்குத் தவறாமல் வரவும்."
            return f"{s['name']} அவர்களின் மொத்த வருகைப்பதிவு {a['att']}% (குறைந்தபட்ச தேவை {th}%). {st}"
        if l == "Malayalam":
            st = "ഹാജർ നില സുരക്ഷിതമായ നിലയിലാണ്." if safe else f"ഹാജർ നില കുറഞ്ഞ പരിധിയായ {th}%-ൽ താഴെയാണ്. എല്ലാ ക്ലാസുകളിലും പങ്കെടുക്കാൻ ശ്രദ്ധിക്കുക."
            return f"{s['name']}-ന്റെ ആകെ ഹാജർ {a['att']}% ആണ് (കുറഞ്ഞ ആവശ്യം {th}%). {st}"
        if l == "Marathi":
            st = "उपस्थिती समाधानकारक पातळीवर आहे." if safe else f"उपस्थिती किमान मर्यादा {th}% पेक्षा कमी आहे. सर्व वर्गांना उपस्थित राहणे आवश्यक आहे."
            return f"{s['name']} ची एकूण उपस्थिती {a['att']}% आहे (किमान आवश्यक {th}%). {st}"
        if l == "Bengali":
            st = "উপস্থিতি নিরাপদ এবং সন্তোষজনক স্তরে রয়েছে।" if safe else f"উপস্থিতি ন্যূনতম সীমা {th}%-এর কম। সব ক্লাসে উপস্থিত থাকা আবশ্যক।"
            return f"{s['name']}-এর মোট উপস্থিতি {a['att']}% (ন্যূনতম প্রয়োজন {th}%)। {st}"
        if l == "Gujarati":
            st = "હાજરી સંતોષકારક સ્તરે છે." if safe else f"હાજરી લઘુત્તમ મર્યાદા {th}% કરતાં ઓછી છે. નિયમિત વર્ગમાં હાજર રહેવું જરૂરી છે."
            return f"{s['name']} ની કુલ હાજરી {a['att']}% છે (લઘુત્તમ જરૂરી {th}%). {st}"
        st = "That is in the safe zone. Keep it above the limit." if safe else f"It is below the limit ({th}%), so every missed class matters now."
        return f"{s['name']}'s attendance is {a['att']}% (minimum required: {th}%). {st}"

    # 3. Weakest Subject / Needs Work Query
    if any(k in t for k in ("weak", "improve", "difficult", "struggle", "hard", "focus", "work", "ಕಡಿಮೆ", "ದುರ್ಬಲ", "कमजोर", "मुश्किल", "కఠిన", "తక్కువ", "பலவீன", "പ്രയാസ", "কঠিন", "નબળો")):
        if l == "Kannada":
            return f"{s['name']} ಅವರ ಅತ್ಯಂತ ಕಡಿಮೆ ಅಂಕಗಳ ವಿಷಯ: {lo[0]} (ಸರಾಸರಿ {lo[1]}/25). ಅತ್ಯುತ್ತಮ ವಿಷಯ: {hi[0]} ({hi[1]}/25). ಪ್ರತಿದಿನ {lo[0]} ಅಭ್ಯಾಸಕ್ಕೆ 45 ನಿಮಿಷ ಮೀಸಲಿಡಿ."
        if l == "Hindi":
            return f"{s['name']} का सबसे कमजोर विषय {lo[0]} है (औसत {lo[1]}/25)। मजबूत विषय {hi[0]} है ({hi[1]}/25)। प्रतिदिन {lo[0]} के रिवीजन पर 45 मिनट अतिरिक्त दें।"
        if l == "Telugu":
            return f"{s['name']} యొక్క అత్యంత బలహీనమైన సబ్జెక్ట్ {lo[0]} (సగటు {lo[1]}/25). బలమైన సబ్జెక్ట్ {hi[0]} ({hi[1]}/25). రోజూ {lo[0]} పై 45 నిమిషాలు శ్రద్ధ పెట్టండి."
        if l == "Tamil":
            return f"{s['name']} அவர்களின் பலவீனமான பாடம் {lo[0]} (சராசரி {lo[1]}/25). சிறந்த பாடம் {hi[0]} ({hi[1]}/25). தினமும் {lo[0]} பாடத்திற்கு 45 நிமிடங்கள் ஒதுக்குங்கள்."
        if l == "Malayalam":
            return f"{s['name']}-ന്റെ ഏറ്റവും കുറഞ്ഞ മാർക്കുള്ള വിഷയം {lo[0]} ആണ് (ശരാശരി {lo[1]}/25). മികച്ച വിഷയം {hi[0]} ({hi[1]}/25). ദിവസവും {lo[0]} വിഷയത്തിന് 45 മിനിറ്റ് നൽകുക."
        if l == "Marathi":
            return f"{s['name']} चा सर्वात कमकुवत विषय {lo[0]} आहे (सरासरी {lo[1]}/25). सर्वोत्तम विषय {hi[0]} आहे ({hi[1]}/25). दररोज {lo[0]} च्या अभ्यासासाठी 45 मिनिटे द्या."
        if l == "Bengali":
            return f"{s['name']}-এর সবচেয়ে দুর্বল বিষয় {lo[0]} (গড় {lo[1]}/25)। শক্তিশালী বিষয় {hi[0]} ({hi[1]}/25)। প্রতিদিন {lo[0]}-এর জন্য 45 মিনিট সময় দিন।"
        if l == "Gujarati":
            return f"{s['name']} નો સૌથી નબળો વિષય {lo[0]} છે (સરેરાશ {lo[1]}/25). મજબૂત વિષય {hi[0]} છે ({hi[1]}/25). દરરોજ {lo[0]} વિષય માટે 45 મિનિટ ફાળવો."
        return f"The weakest subject is {lo[0]} (average {lo[1]}/25); strongest subject is {hi[0]} ({hi[1]}/25). The overall internal average is {a['avg']}/25. Revise {lo[0]} for 45 minutes daily."

    # 4. Marks / Score Query
    if any(k in t for k in ("mark", "score", "internal", "test", "cie", "average", "ia", "grade", "ಅಂಕ", "अंक", "मार्क्स", "మార్కులు", "மதிப்பெண்", "മാർക്ക്", "गुण", "নম্বর")):
        if l == "Kannada": return f"{s['name']} ಅವರ ವಿಷಯವಾರು ಆಂತರಿಕ ಅಂಕಗಳು (25 ಕ್ಕೆ): {subj_str}. ಒಟ್ಟಾರೆ ಆಂತರಿಕ ಪರೀಕ್ಷೆಯ ಸರಾಸರಿ {a['avg']}/25 ಆಗಿದೆ."
        if l == "Hindi": return f"{s['name']} के विषयवार आंतरिक अंक (25 में से): {subj_str}। कुल आंतरिक परीक्षा का औसत {a['avg']}/25 है।"
        if l == "Telugu": return f"{s['name']} సబ్జెక్టుల వారీ అంతర్గత మార్కులు (25కి): {subj_str}. మొత్తం అంతర్గత పరీక్షల సగటు {a['avg']}/25."
        if l == "Tamil": return f"{s['name']} பாடவாரியான அகத்தேர்வு மதிப்பெண்கள் (25க்கு): {subj_str}. மொத்த அகத்தேர்வு சராசரி {a['avg']}/25 ஆகும்."
        if l == "Malayalam": return f"{s['name']}-ന്റെ വിഷയാടിസ്ഥാനത്തിലുള്ള ഇന്റേണൽ മാർക്കുകൾ (25-ൽ): {subj_str}. ആകെ ശരാശരി {a['avg']}/25 ആണ്."
        if l == "Marathi": return f"{s['name']} चे विषयवार अंतर्गत गुण (25 पैकी): {subj_str}. एकूण अंतर्गत सरासरी {a['avg']}/25 आहे."
        if l == "Bengali": return f"{s['name']}-এর বিষয়ভিত্তিক অভ্যন্তরীণ নম্বর (25-এ): {subj_str}। মোট অভ্যন্তরীণ গড় {a['avg']}/25।"
        if l == "Gujarati": return f"{s['name']} ના વિષયવાર આંતરિક ગુણ (25 માંથી): {subj_str}. કુલ આંતરિક સરેરાશ {a['avg']}/25 છે."
        return f"Subject-wise internal scores (out of 25) for {s['name']}: {subj_str}. Overall internal test average is {a['avg']}/25."

    # 5. Study Plan Query
    if any(k in t for k in ("plan", "routine", "sched", "study", "help", "timetable", "prepare", "strategy", "ಯೋಜನೆ", "योजना", "ప్రణాళిక", "திட்டம்", "പദ്ധതി", "পরিকল্পনা")):
        if l == "Kannada":
            return f"ಸಾಪ್ತಾಹಿಕ ಅಧ್ಯಯನ ಯೋಜನೆ: 1. ಪ್ರತಿದಿನ ಸಂಜೆ {lo[0]} ವಿಷಯವನ್ನು 45 ನಿಮಿಷ ಅಭ್ಯಾಸ ಮಾಡಿ. 2. ಎಲ್ಲಾ ತರಗತಿಗಳಿಗೆ ಹಾಜರಾಗಿ ಹಾಜರಾತಿಯನ್ನು {th}% ಗಿಂತ ಹೆಚ್ಚಿಸಿ. 3. ಅಸೈನ್‌ಮೆಂಟ್‌ಗಳನ್ನು ಸಮಯಕ್ಕೆ ಸರಿಯಾಗಿ ಸಲ್ಲಿಸಿ."
        if l == "Hindi":
            return f"साप्ताहिक अध्ययन योजना: 1. प्रतिदिन शाम को {lo[0]} विषय का 45 मिनट अध्ययन करें। 2. सभी कक्षाओं में उपस्थित रहकर उपस्थिति {th}% से ऊपर रखें। 3. सभी असाइनमेंट समय पर जमा करें।"
        if l == "Telugu":
            return f"వారపు అధ్యయన ప్రణాళిక: 1. రోజూ సాయంత్రం {lo[0]} సబ్జెక్ట్‌ను 45 నిమిషాలు చదవండి. 2. అన్ని తరగతులకు హాజరై హాజరును {th}% కంటే ఎక్కువగా ఉంచండి. 3. అసైన్‌మెంట్లను సమయానికి సమర్పించండి."
        if l == "Tamil":
            return f"வாராந்திர படிப்புத் திட்டம்: 1. தினமும் மாலையில் {lo[0]} பாடத்தை 45 நிமிடங்கள் படியுங்கள். 2. அனைத்து வகுப்புகளுக்கும் சென்று வருகையை {th}% க்கு மேல் வைத்திருங்கள். 3. ஒப்படைப்புகளை நேரத்தில் முடியுங்கள்."
        if l == "Malayalam":
            return f"പ്രതിവാര പഠന പദ്ധതി: 1. ദിവസവും വൈകുന്നേരം {lo[0]} വിഷയം 45 മിനിറ്റ് പഠിക്കുക. 2. എല്ലാ ക്ലാസുകളിലും പങ്കെടുത്ത് ഹാജർ {th}%-ൽ കൂടുതൽ നിലനിർത്തുക. 3. അസൈൻമെന്റുകൾ കൃത്യസമയത്ത് സമർപ്പിക്കുക."
        if l == "Marathi":
            return f"साप्ताहिक अभ्यास योजना: 1. दररोज संध्याकाळी {lo[0]} विषयाचा 45 मिनिटे अभ्यास करा. 2. सर्व वर्गांना उपस्थित राहून उपस्थिती {th}% पेक्षा जास्त ठेवा. 3. असाइनमेंट्स वेळेवर जमा करा."
        if l == "Bengali":
            return f"সাপ্তাহিক অধ্যয়নের পরিকল্পনা: 1. প্রতিদিন সন্ধ্যায় {lo[0]} বিষয়ে 45 মিনিট মনোযোগ দিন। 2. সব ক্লাসে উপস্থিত থেকে উপস্থিতি {th}%-এর বেশি রাখুন। 3. অ্যাসাইনমেন্ট সময়মতো জমা দিন।"
        if l == "Gujarati":
            return f"સાપ્તાહિક અભ્યાસ યોજના: 1. દરરોજ સાંજે {lo[0]} વિષય માટે 45 મિનિટ ફાળવો. 2. બધા વર્ગોમાં હાજર રહીને હાજરી {th}% થી વધુ રાખો. 3. સમયસર અસાઇનમેન્ટ જમા કરો."
        return f"Weekly study plan for {s['name']}: 1. Attend every class this week. 2. Give 45 mins to revise {lo[0]} every evening. 3. Clear doubts with faculty right away. 4. Submit assignments on time."

    # 6. Exam Forecast Query
    if any(k in t for k in ("pass", "final", "predict", "result", "exam", "sem", "board", "fail", "ಪರೀಕ್ಷೆ", "ಫಲಿತಾಂಶ", "परीक्षा", "परिणाम", "ఫలితం", "தேர்வு", "പരീക്ഷ", "পরীক্ষা")):
        safe = not a["risk"]
        if l == "Kannada":
            st = "ಪ್ರಸ್ತುತ ಪ್ರಗತಿ ಉತ್ತಮವಾಗಿದೆ, ಪರೀಕ್ಷೆಯಲ್ಲಿ ಉತ್ತಮ ಅಂಕ ಪಡೆಯಲಿದ್ದಾರೆ." if safe else "ಇದು ಅಪಾಯದ ವಲಯದಲ್ಲಿದೆ, ತಕ್ಷಣವೇ ಅಧ್ಯಯನದಲ್ಲಿ ಸುಧಾರಣೆ ಅಗತ್ಯ."
            return f"ಎಐ ಮಾದರಿಯು ಸೆಮಿಸ್ಟರ್ ಅಂತಿಮ ಪರೀಕ್ಷೆಯಲ್ಲಿ 100 ಕ್ಕೆ {a['pred']} ಅಂಕಗಳನ್ನು ಅಂದಾಜಿಸಿದೆ. {st}"
        if l == "Hindi":
            st = "वर्तमान गति अच्छी है, अंतिम परीक्षा में अच्छे परिणाम की उम्मीद है।" if safe else "यह चिंताजनक है, तुरंत अधिक मेहनत की आवश्यकता है।"
            return f"एआई मॉडल अंतिम सेमेस्टर परीक्षा में 100 में से {a['pred']} अंकों की भविष्यवाणी करता है। {st}"
        if l == "Telugu":
            st = "ప్రస్తుత పురోగతి బాగుంది, తుది పరీక్షలో ఉత్తీర్ణత ఖాయం." if safe else "ఇది ప్రమాదకర స్థాయిలో ఉంది, వెంటనే మెరుగుదల అవసరం."
            return f"ఏఐ మోడల్ సెమిస్టర్ తుది పరీక్షలో 100కి {a['pred']} మార్కులను అంచనా వేసింది. {st}"
        if l == "Tamil":
            st = "தற்போதைய முன்னேற்றம் சிறப்பாக உள்ளது, தேர்வில் நல்ல மதிப்பெண் பெறலாம்." if safe else "இது கவனிக்கப்பட வேண்டிய நிலை, உடனே கூடுதல் பயிற்சி தேவை."
            return f"ஏஐ மாதிரி இறுதித் தேர்வில் 100க்கு {a['pred']} மதிப்பெண்களைக் கணிக்கிறது. {st}"
        if l == "Malayalam":
            st = "നിലവിലെ പുരോഗതി മികച്ചതാണ്, അന്തിമ പരീക്ഷയിൽ നല്ല വിജയം നേടാം." if safe else "ഇത് കൂടുതൽ ശ്രദ്ധ ആവശ്യമുള്ള നിലയിലാണ്, ഉടൻ മെച്ചപ്പെടുത്തുക."
            return f"എഐ മോഡൽ സെമസ്റ്റർ അന്തിമ പരീക്ഷയിൽ 100-ൽ {a['pred']} മാർക്ക് പ്രവചിക്കുന്നു. {st}"
        if l == "Marathi":
            st = "सध्याची प्रगती चांगली आहे, परीक्षेत चांगले गुण मिळतील." if safe else "हे चिंतेचे क्षेत्र आहे, त्वरित अधिक अभ्यासाची गरज आहे."
            return f"एआय मॉडेल अंतिम सेमिस्टर परीक्षेत 100 पैकी {a['pred']} गुणांचा अंदाज वर्तवते. {st}"
        if l == "Bengali":
            st = "বর্তমান অগ্রগতি ভালো, চূড়ান্ত পরীক্ষায় ভালো ফলের আশা করা যায়।" if safe else "এটি সতর্কতামূলক স্তরে রয়েছে, অবিলম্বে আরও পরিশ্রম দরকার।"
            return f"এআই মডেল চূড়ান্ত সেমিস্টার পরীক্ষায় 100-এ {a['pred']} নম্বরের পূর্বাভাস দিচ্ছে। {st}"
        if l == "Gujarati":
            st = "હાલની પ્રગતિ સારી છે, અંતિમ પરીક્ષામાં સારા ગુણ મળવાની આશા છે." if safe else "આ ચિંતાજનક છે, તરત જ વધુ મહેનતની જરૂર છે."
            return f"એઆઈ મોડેલ અંતિમ સેમેસ્ટર પરીક્ષામાં 100 માંથી {a['pred']} ગુણની આગાહી કરે છે. {st}"
        st = "That looks safe if the current pace continues." if safe else "That is in the risk zone, so start support now."
        return f"The model predicts a final semester exam score of {a['pred']}/100. {st}"

    # 7. Assignment Query
    if any(k in t for k in ("assign", "homework", "submit", "late", "deadline", "submission", "ಅಸೈನ್‌ಮೆಂಟ್", "असाइनमेंट", "అసైన్‌మెంట్", "ஒப்படைப்பு", "അസൈൻമെന്റ്", "অ্যাসাইনমেন্ট")):
        on_time = a["late"] <= 0
        if l == "Kannada": return "ಅಸೈನ್‌ಮೆಂಟ್‌ಗಳನ್ನು ಸರಿಯಾದ ಸಮಯಕ್ಕೆ ಸಲ್ಲಿಸಲಾಗುತ್ತಿದೆ." if on_time else f"ಅಸೈನ್‌ಮೆಂಟ್‌ಗಳು ಸರಾಸರಿ {a['late']} ದಿನ ತಡವಾಗಿ ಸಲ್ಲಿಸಲಾಗುತ್ತಿದೆ. ಸಮಯಕ್ಕೆ ಸಲ್ಲಿಸುವುದು ಅಂತಿಮ ಅಂಕಗಳನ್ನು ಹೆಚ್ಚಿಸುತ್ತದೆ."
        if l == "Hindi": return "असाइनमेंट सही समय पर जमा किए जा रहे हैं।" if on_time else f"असाइनमेंट औसतन {a['late']} दिन देरी से जमा हो रहे हैं। समय पर जमा करने से स्कोर बेहतर होगा।"
        if l == "Telugu": return "అసైన్‌మెంట్లు సమయానికి సమర్పిస్తున్నారు." if on_time else f"అసైన్‌మెంట్లు సగటున {a['late']} రోజులు ఆలస్యమవుతున్నాయి. సమయానికి సమర్పించడం వల్ల స్కోర్ పెరుగుతుంది."
        if l == "Tamil": return "ஒப்படைப்புகள் சரியான நேரத்தில் சமர்ப்பிக்கப்படுகின்றன." if on_time else f"ஒப்படைப்புகள் சராசரியாக {a['late']} நாட்கள் தாமதமாகின்றன. நேரத்தில் முடிப்பது மதிப்பெண்ணை உயர்த்தும்."
        if l == "Malayalam": return "അസൈൻമെന്റുകൾ കൃത്യസമയത്ത് സമർപ്പിക്കുന്നുണ്ട്." if on_time else f"അസൈൻമെന്റുകൾ ശരാശരി {a['late']} ദിവസം വൈകുന്നു. സമയത്ത് സമർപ്പിക്കുന്നത് സ്കോർ മെച്ചപ്പെടുത്തും."
        if l == "Marathi": return "असाइनमेंट्स वेळेवर जमा केल्या जात आहेत." if on_time else f"असाइनमेंट्स सरासरी {a['late']} दिवस उशिराने जमा होत आहेत. वेळेवर जमा केल्यास गुण वाढतील."
        if l == "Bengali": return "অ্যাসাইনমেন্ট সময়মতো জমা দেওয়া হচ্ছে।" if on_time else f"অ্যাসাইনমেন্ট গড়ে {a['late']} দিন দেরিতে জমা হচ্ছে। সময়মতো জমা দিলে নম্বর বৃদ্ধি পাবে।"
        if l == "Gujarati": return "અસાઇનમેન્ટ સમયસર જમા કરવામાં આવી રહ્યા છે." if on_time else f"અસાઇનમેન્ટ સરેરાશ {a['late']} દિવસ મોડા જમા થઈ રહ્યા છે. સમયસર જમા કરવાથી સ્કોર સુધરશે."
        return "Assignments are submitted on time." if on_time else f"Assignments are {a['late']} days late on average. Submitting on time protects the final score."

    # 8. General Overview / Default Greeting
    if l == "Kannada":
        return f"ನಮಸ್ಕಾರ! {s['name']} ಅವರ ವಿವರ: ಹಾಜರಾತಿ {a['att']}%, ಆಂತರಿಕ ಸರಾಸರಿ {a['avg']}/25, ಅಂದಾಜು ಅಂತಿಮ ಅಂಕ {a['pred']}/100. ಗಮನ ಬೇಕಾದ ವಿಷಯ {lo[0]} ({lo[1]}/25). ಹಾಜರಾತಿ, ಅಂಕಗಳು, ಅಥವಾ ಅಧ್ಯಯನ ಯೋಜನೆಯ ಬಗ್ಗೆ ನೀವು ನನ್ನನ್ನು ಕೇಳಬಹುದು."
    if l == "Hindi":
        return f"नमस्ते! {s['name']} का शैक्षणिक विवरण: कुल उपस्थिति {a['att']}%, आंतरिक औसत {a['avg']}/25, अनुमानित अंतिम स्कोर {a['pred']}/100। ध्यान देने योग्य विषय {lo[0]} ({lo[1]}/25) है। आप मुझसे उपस्थिति, अंक या अध्ययन योजना के बारे में पूछ सकते हैं।"
    if l == "Telugu":
        return f"నమస్కారం! {s['name']} విద్యా వివరాలు: హాజరు {a['att']}%, అంతర్గత సగటు {a['avg']}/25, అంచనా వేసిన తుది స్కోరు {a['pred']}/100. శ్రద్ధ అవసరమైన సబ్జెక్ట్ {lo[0]} ({lo[1]}/25). మీరు హాజరు, మార్కులు లేదా అధ్యయన ప్రణాళిక గురించి నన్ను అడగవచ్చు."
    if l == "Tamil":
        return f"வணக்கம்! {s['name']} அவர்களின் கல்வி விவரம்: வருகை {a['att']}%, அகத்தேர்வு சராசரி {a['avg']}/25, கணிக்கப்பட்ட இறுதி மதிப்பெண் {a['pred']}/100. கவனம் தேவைப்படும் பாடம் {lo[0]} ({lo[1]}/25). வருகை, மதிப்பெண் அல்லது படிப்புத் திட்டம் பற்றிக் கேட்கலாம்."
    if l == "Malayalam":
        return f"നമസ്കാരം! {s['name']}-ന്റെ അക്കാദമിക് വിവരങ്ങൾ: ഹാജർ {a['att']}%, ഇന്റേണൽ ശരാശരി {a['avg']}/25, പ്രതീക്ഷിക്കുന്ന അന്തിമ സ്കോർ {a['pred']}/100. ശ്രദ്ധിക്കേണ്ട വിഷയം {lo[0]} ({lo[1]}/25). ഹാജർ, മാർക്ക് അല്ലെങ്കിൽ പഠന പദ്ധതിയേക്കുറിച്ച് എന്നോട് ചോദിക്കാം."
    if l == "Marathi":
        return f"नमस्ते! {s['name']} चा शैक्षणिक तपशील: उपस्थिती {a['att']}%, अंतर्गत सरासरी {a['avg']}/25, अंदाजित अंतिम गुण {a['pred']}/100. लक्ष देण्याचा विषय {lo[0]} ({lo[1]}/25). आपण मला उपस्थिती, गुण किंवा अभ्यास योजनेबद्दल विचारू शकता."
    if l == "Bengali":
        return f"নমস্কার! {s['name']}-এর একাডেমিক বিবরণ: উপস্থিতি {a['att']}%, অভ্যন্তরীণ গড় {a['avg']}/25, আনুমানিক চূড়ান্ত স্কোর {a['pred']}/100। বিশেষ মনোযোগের বিষয় {lo[0]} ({lo[1]}/25)। আপনি উপস্থিতি, নম্বর বা অধ্যয়ন পরিকল্পনা সম্পর্কে জিজ্ঞাসা করতে পারেন।"
    if l == "Gujarati":
        return f"નમસ્તે! {s['name']} ની શૈક્ષણિક વિગતો: હાજરી {a['att']}%, આંતરિક સરેરાશ {a['avg']}/25, અંદાજિત અંતિમ સ્કોર {a['pred']}/100. ધ્યાન આપવાનો વિષય {lo[0]} ({lo[1]}/25) છે. તમે મને હાજરી, ગુણ અથવા અભ્યાસ યોજના વિશે પૂછી શકો છો."
    return f"{s['name']}: attendance {a['att']}%, average {a['avg']}/25, predicted final {a['pred']}/100. Ask me about attendance, weak subjects, the exam forecast or assignments."

def register(app, q, analyse, need, THRESH, allowed_sems, cur_sem, run, cur_scope):
    def me():
        u = q("select * from users where id=%s", (session["uid"],), True); s = q("select * from students where id=%s", (u["student_id"],), True)
        subj = [[r["subject"], round(float(r["v"]))] for r in q("select subject, avg(score) v from marks where student_id=%s group by subject", (s["id"],))]
        return u, s, analyse(s), subj

    @app.route("/api/coach", methods=["POST"])
    @need("parent", "student")
    def coach():
        u, s, a, subj = me()
        active_lang = session.get("lang") or (u["lang"] if u and "lang" in u.keys() and u["lang"] else "English")
        qn = (request.get_json(silent=True) or {}).get("q", "").strip()[:300]
        h = [(r["role"], r["text"]) for r in q("select role, text from chat where user_id=%s order by id desc limit 6", (u["id"],))][::-1]
        resolved_lang = detect_lang(qn, active_lang)
        
        # 1. Check if asking about attendance on today or a specific day
        is_day_att, date_type, date_val, disp_label = parse_attendance_query(qn)
        target_recs = fetch_day_attendance(q, s["id"], date_type or "today", date_val)
        today_recs = target_recs if (date_type == "today" or date_type is None) else fetch_day_attendance(q, s["id"], "today")

        if is_day_att:
            # Verified ground truth: tells 'Yes' if and only if attendance was marked present on that day!
            ans = format_day_attendance(s, a, resolved_lang, target_recs, date_type, date_val)
        else:
            hist = "\n".join(f"{'User' if r == 'me' else 'Coach'}: {t}" for r, t in h[-6:])
            att_status_desc = (
                f"{len(today_recs)} classes recorded today: {[dict(r) for r in today_recs]}"
                if today_recs else "NO_ATTENDANCE_RECORDED_FOR_TODAY_YET"
            )
            dept_label = f"{s['dept']} ({s['branch']})" if ("dept" in s.keys() and "branch" in s.keys() and s["branch"]) else (s["dept"] if "dept" in s.keys() else "Engineering")
            audience = f"student {s['name']}" if session.get("role") == "student" else f"the parent of student {s['name']}"
            p = (
                f"You are a helpful, empathetic, and knowledgeable AI Academic Coach communicating with {audience} (Semester {s['sem']} {dept_label}). "
                f"MANDATORY REQUIREMENT: Answer strictly in pure, natural, simple {resolved_lang}. Use ONLY native {resolved_lang} script. "
                f"Never mix English words or English alphabet characters into {resolved_lang} text. Keep the language polite, simple, and easy to understand. "
                f"Student Data: Overall historical attendance is {a['att']}% (Minimum requirement: {THRESH}%), Internal test score average is {a['avg']}/25, Predicted final exam score is {a['pred']}/100, At Risk status: {a['risk']}, "
                f"Subject-wise marks: {subj}, Assignment lateness: {a['late']} days. "
                f"TODAY'S OFFICIAL ATTENDANCE STATUS: {att_status_desc}. "
                f"CRITICAL GROUND-TRUTH RULES: "
                f"1. Never claim the student attended classes today or was present today if TODAY'S OFFICIAL ATTENDANCE STATUS is NO_ATTENDANCE_RECORDED_FOR_TODAY_YET. "
                f"2. Only confirm presence if records explicitly show present=1. "
                f"3. Never confuse overall historical attendance ({a['att']}%) with today's attendance. "
                f"Recent Conversation:\n{hist}\n"
                f"Question: {qn}\n"
                f"Coach's response (under 60 words, clean simple {resolved_lang}, encouraging and clear):"
            )
            fb_resp = fallback(qn, s, a, subj, THRESH, resolved_lang, today_recs=today_recs, day_recs=target_recs, date_type=date_type, date_val=date_val)
            ans = ai_summary.gemini(p, fb_resp)
            if not today_recs:
                ans_lower = ans.lower()
                hallucination_triggers = [
                    "attended today", "attended class today", "attended classes today", "was present today", "is present today",
                    "attended the class today", "attended her class today", "attended his class today", "attended their class today",
                    "उपस्थित रहे हैं", "उपस्थित थे", "उपस्थित थी", "उपस्थित है", "हाजिर थे",
                    "ಹಾಜರಾಗಿದ್ದಾರೆ", "ಹಾಜರಾಗಿದ್ದಾಳೆ", "ಹಾಜರಾಗಿದ್ದಾನೆ", "ಬಂದಿದ್ದಾರೆ"
                ]
                if any(trig in ans_lower or trig in ans for trig in hallucination_triggers):
                    ans = fb_resp

        run("insert into chat(user_id,role,text) values(%s,%s,%s)", (u["id"], "me", qn))
        run("insert into chat(user_id,role,text) values(%s,%s,%s)", (u["id"], "ai", ans))
        return jsonify(a=ans)

    @app.route("/api/coach/clear", methods=["POST"])
    @need("parent", "student")
    def clear(): run("delete from chat where user_id=%s", (session["uid"],)); return jsonify(ok=1)

    @app.route("/api/goal")
    @need("parent", "student")
    def goal():
        u, s, a, subj = me(); t = float(request.args.get("target", 60)); at, av, la = a["att"], a["avg"], a["late"]
        cur_l = session.get("lang") or "English"
        from i18n import tr
        if ml.predict(at, av, la) >= t:
            return jsonify(text=f"{tr('Already on track', cur_l)}: {tr('predicted score', cur_l)} {a['pred']} {tr('Total', cur_l)} {t:.0f}.")
        na = next((x for x in range(int(at), 101) if ml.predict(x, av, la) >= t), None)
        nv = next((x for x in range(int(av), 101) if ml.predict(at, x, la) >= t), None)
        nb = next((x for x in range(int(at), 101) if ml.predict(x, min(100, av + 10), la) >= t), None)
        o = [f"{tr('Attendance', cur_l)}: {at}% → {na}%" if na else None,
             f"{tr('Avg CIE', cur_l)}: {av} → {nv}" if nv else None,
             f"+10 {tr('Marks', cur_l)} & {nb}% {tr('Attendance', cur_l)}" if nb else None]
        valid_options = [x for x in o if x]
        if valid_options:
            return jsonify(text=f"{tr('Target', cur_l)} {t:.0f}/100: " + "; ".join(valid_options) + ".")
        return jsonify(text=f"{t:.0f} {tr('is out of reach with these factors alone. Try a lower target.', cur_l)}")

    @app.route("/api/intervention/<int:sid>")
    @need("admin", "faculty")
    def intervention(sid):
        d, b = cur_scope()
        s = q("select * from students where id=%s and dept=%s and branch=%s", (sid, d, b), True)
        if not s or s["sem"] not in allowed_sems(): return jsonify(lines=[]), 403
        a = analyse(s)
        subj = [[r["subject"], round(float(r["v"]))] for r in q("select subject, avg(score) v from marks where student_id=%s group by subject", (sid,))]
        weak = min(subj, key=lambda x: x[1])[0] if subj else "core subjects"
        cur_l = session.get("lang") or "English"
        fb = [x for x in [f"Meet {s['name']} and parents to discuss attendance ({a['att']}%)." if a["att"] < THRESH else None,
              f"Arrange extra coaching or practice papers for {weak}.",
              "Set assignment deadlines with reminders." if a["late"] > 2 else None,
              "Review academic progress again in two weeks."] if x]
        p = (f"You are an academic counsellor. Give a 4-step early-intervention plan in {cur_l} for {s['name']}: attendance {a['att']}%, average {a['avg']}, predicted final {a['pred']}, "
             f"weakest subject {weak}, assignments {a['late']} days late. One short line per step, no numbering, no extra text.")
        return jsonify(lines=[l.strip("-•* 0123456789.") for l in ai_summary.gemini(p, "\n".join(fb)).split("\n") if l.strip()][:5])

    @app.route("/api/draft/<int:mid>")
    @need("admin", "faculty")
    def draft(mid):
        m = q("select m.*, s.name sname from messages m join students s on s.id=m.student_id where m.id=%s", (mid,), True)
        if not m or (session["role"] != "admin" and m["faculty_id"] != session["uid"]): return jsonify(text=""), 403
        cur_l = session.get("lang") or "English"
        p = f"Write a polite 2-3 sentence reply in {cur_l} from a college faculty member to this message from the parent of {m['sname']}: \"{m['body']}\". Output only the reply."
        return jsonify(text=ai_summary.gemini(p, f"Hello, thank you for your message regarding {m['sname']}. We will discuss this and take supportive steps shortly."))

    @app.route("/api/explain/<int:sid>")
    @need("parent", "student", "admin", "faculty")
    def explain(sid):
        s = q("select * from students where id=%s", (sid,), True)
        is_viewer = session["role"] in ("parent", "student")
        own = s and is_viewer and s["id"] == q("select student_id v from users where id=%s", (session["uid"],), True)["v"]
        d, b = cur_scope()
        same_scope = s and (s["dept"] or "CSE") == d and (s["branch"] or "") == b
        if not s or not (own or (not is_viewer and same_scope and s["sem"] in allowed_sems())): return jsonify(items=[]), 403
        s_dept = s["dept"] if "dept" in s.keys() and s["dept"] else "CSE"
        s_branch = s["branch"] if "branch" in s.keys() and s["branch"] is not None else ""
        peers = q("select id from students where sem=%s and dept=%s and branch=%s", (s["sem"], s_dept, s_branch))
        amap = analyse.batch(peers) if peers else {}
        an = [amap[p["id"]] for p in peers]
        ref = [sum(x[k] for x in an) / len(an) for k in ("att", "avg", "late")]; a = amap.get(s["id"]) or analyse(s)
        base, items = ml.explain(a["att"], a["avg"], a["late"], ref)
        cur_l = session.get("lang") or "English"
        from i18n import tr
        translated_items = [(tr(name, cur_l), float(val)) for name, val in items]
        return jsonify(pred=float(base), items=translated_items)

    @app.route("/api/clusters")
    @need("admin", "faculty")
    def clus():
        d, b = cur_scope()
        st_list = q("select id, name from students where sem=%s and dept=%s and branch=%s", (cur_sem(), d, b))
        amap = analyse.batch(st_list)
        return jsonify(pts=clusters([(s["name"], amap[s["id"]]["att"], amap[s["id"]]["avg"]) for s in st_list]))

    @app.route("/api/askclass", methods=["POST"])
    @need("admin", "faculty")
    def askclass():
        sem = cur_sem(); d, b = cur_scope(); qn = (request.get_json(silent=True) or {}).get("q", "").strip()[:300]
        st_list = q("select id, name from students where sem=%s and dept=%s and branch=%s", (sem, d, b))
        amap = analyse.batch(st_list)
        rows = [(s["name"], amap[s["id"]]) for s in st_list]
        if not rows: return jsonify(a="There are no students in this semester yet.")
        t = qn.lower(); risk = [n for n, a in rows if a["risk"]]
        low = min(rows, key=lambda r: r[1]["att"]); top = max(rows, key=lambda r: r[1]["pred"]); avg = sum(a["att"] for _, a in rows) / len(rows)
        if any(k in t for k in ("risk", "help", "attention", "weak", "struggl")): fb = ("At risk: " + ", ".join(risk) + ".") if risk else "Nobody is at risk right now."
        elif "attend" in t: fb = f"Lowest attendance is {low[0]} at {low[1]['att']}%. The class average is {avg:.1f}%."
        elif any(k in t for k in ("top", "best", "topper", "perform")): fb = f"Best predicted performer: {top[0]} with {top[1]['pred']}/100."
        else: fb = f"Semester {sem}: {len(rows)} students, average attendance {avg:.1f}%, {len(risk)} at risk. Ask about risk, attendance or top performers."
        ctx = "; ".join(f"{n}: attendance {a['att']}%, avg {a['avg']}, predicted {a['pred']}, at risk {a['risk']}" for n, a in rows)
        cur_l = session.get("lang") or "English"
        return jsonify(a=ai_summary.gemini(f"You are a data assistant for college faculty. Reply in {cur_l}. Semester {sem} class data: {ctx}. Answer in at most 70 words using only this data. Question: {qn}", fb))
