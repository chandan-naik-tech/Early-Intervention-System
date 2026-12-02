import os, requests

_summary_cache = {}

def get_fallback(name, a, lang):
    l = (lang or "English").strip().lower()
    if l == "kannada":
        act = "ದಯವಿಟ್ಟು ಶಿಕ್ಷಕರೊಂದಿಗೆ ಶೀಘ್ರದಲ್ಲೇ ಮಾತನಾಡಿ, ಬೆಂಬಲವನ್ನು ಆರಂಭಿಸಿ." if a["risk"] else "ಉತ್ತಮ ಅಧ್ಯಯನವನ್ನು ಹೀಗೆಯೇ ಮುಂದುವರಿಸಿ ಮತ್ತು ದಿನವೂ ಪುನರಾವರ್ತನೆ ಮಾಡಿ."
        return (f"{name} ಅವರ ಹಾಜರಾತಿ {a['att']}% ಮತ್ತು ಆಂತರಿಕ ಪರೀಕ್ಷೆಯ ಸರಾಸರಿ ಅಂಕ {a['avg']}/25 ಆಗಿದೆ. "
                f"ಅಂದಾಜು ಅಂತಿಮ ಪರೀಕ್ಷೆಯ ಅಂಕ {a['pred']}/100 ಆಗಿದೆ. "
                f"{act}")
    elif l == "hindi":
        act = "कृपया सहायता और मार्गदर्शन के लिए शिक्षकों से जल्द संपर्क करें।" if a["risk"] else "शानदार प्रदर्शन जारी रखें और नियमित अध्ययन करते रहें।"
        return (f"{name} की उपस्थिति {a['att']}% और आंतरिक परीक्षा का औसत अंक {a['avg']}/25 है। "
                f"अनुमानित अंतिम परीक्षा स्कोर {a['pred']}/100 है। "
                f"{act}")
    elif l == "telugu":
        act = "దయచేసి అధ్యాపకులతో త్వరగా మాట్లాడి, సహాయం ప్రారంభించండి." if a["risk"] else "మంచి అధ్యయనాన్ని ఇలాగే కొనసాగించండి మరియు క్రమం తప్పకుండా చదవండి."
        return (f"{name} యొక్క హాజరు {a['att']}% మరియు అంతర్గత పరీక్షల సగటు మార్కులు {a['avg']}/25. "
                f"అంచనా వేసిన తుది పరీక్ష స్కోరు {a['pred']}/100. "
                f"{act}")
    elif l == "tamil":
        act = "தயவுசெய்து ஆசிரியர்களுடன் விரைவில் பேசி வழிகாட்டல் பெறுங்கள்." if a["risk"] else "சிறந்த படிப்பைத் தொடர்ந்து மேற்கொண்டு சீராகப் படியுங்கள்."
        return (f"{name} அவர்களின் வருகைப்பதிவு {a['att']}% மற்றும் அகத்தேர்வு சராசரி மதிப்பெண் {a['avg']}/25 ஆகும். "
                f"எதிர்பார்க்கப்படும் இறுதித் தேர்வு மதிப்பெண் {a['pred']}/100 ஆகும். "
                f"{act}")
    elif l == "malayalam":
        act = "ദയവായി അധ്യാപകരുമായി ഉടൻ സംസാരിച്ച് പിന്തുണ ഉറപ്പാക്കുക." if a["risk"] else "മികച്ച പഠനം ഇതേപടി തുടർന്ന് മുന്നോട്ട് പോകുക."
        return (f"{name}-ന്റെ ഹാജർ {a['att']}%, ഇന്റേണൽ പരീക്ഷകളുടെ ശരാശരി മാർക്ക് {a['avg']}/25 ആണ്. "
                f"പ്രതീക്ഷിക്കുന്ന അന്തിമ പരീക്ഷാ സ്കോർ {a['pred']}/100 ആണ്. "
                f"{act}")
    elif l == "marathi":
        act = "कृपया शिक्षकांशी लवकर संपर्क साधा आणि योग्य मार्गदर्शन मिळवा." if a["risk"] else "उत्तम अभ्यास असाच चालू ठेवा आणि नियमितपणे अभ्यास करा."
        return (f"{name} ची उपस्थिती {a['att']}% आणि अंतर्गत परीक्षेतील सरासरी गुण {a['avg']}/25 आहेत. "
                f"अंदाजित अंतिम परीक्षेचे गुण {a['pred']}/100 आहेत. "
                f"{act}")
    elif l == "bengali":
        act = "অনুগ্রহ করে শিক্ষকদের সাথে শীঘ্রই কথা বলুন এবং সহায়তা গ্রহণ করুন।" if a["risk"] else "ভালো পড়াশোনা চালিয়ে যান এবং নিয়মিত অধ্যয়ন করুন।"
        return (f"{name}-এর উপস্থিতি {a['att']}% এবং অভ্যন্তরীণ পরীক্ষার গড় নম্বর {a['avg']}/25। "
                f"আনুমানিক চূড়ান্ত পরীক্ষার স্কোর {a['pred']}/100। "
                f"{act}")
    elif l == "gujarati":
        act = "કૃપા કરીને શિક્ષકો સાથે જલ્દી વાત કરો અને યોગ્ય માર્ગદર્શન મેળવો." if a["risk"] else "ઉત્તમ અભ્યાસ આ રીતે જ ચાલુ રાખો અને નિયમિત વાંચો."
        return (f"{name} ની હાજરી {a['att']}% અને આંતરિક પરીક્ષાનો સરેરાશ સ્કોર {a['avg']}/25 છે. "
                f"અંદાજિત અંતિમ પરીક્ષા સ્કોર {a['pred']}/100 છે. "
                f"{act}")
    else:
        act = "Please speak with the faculty soon so support can start early." if a["risk"] else "Keep up the good work and continue regular study."
        return (f"{name} has {a['att']}% attendance and an average score of {a['avg']}/25. "
                f"The predicted final exam score is {a['pred']}/100. "
                f"{act}")

def call_llm(prompt, fallback):
    """Calls Groq or Gemini for AI answers. Falls back to rule-based fallback if offline."""
    # 1. Try Groq (Ultra-fast LLM)
    groq_key = os.getenv("GROQ_API_KEY")
    if groq_key:
        try:
            m = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
            r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                              headers={"Authorization": f"Bearer {groq_key.strip()}", "Content-Type": "application/json"},
                              json={"model": m, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2, "max_tokens": 600},
                              timeout=6.0)
            if r.status_code == 200:
                res = r.json()
                choice = res.get("choices", [{}])[0].get("message", {})
                content = (choice.get("content") or "").strip()
                if content:
                    return content
        except Exception:
            pass

    # 2. Try Gemini
    gemini_key = os.getenv("GEMINI_API_KEY")
    if gemini_key:
        try:
            m = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                              headers={"x-goog-api-key": gemini_key.strip()}, timeout=4.0, json={"contents": [{"parts": [{"text": prompt}]}]})
            if r.status_code == 200:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            pass

    return fallback

gemini = call_llm

def summary(name, a, lang):
    cache_key = (name, a["att"], a["avg"], a["late"], a["pred"], a["risk"], (lang or "English").lower())
    if cache_key in _summary_cache:
        return _summary_cache[cache_key]

    fb = get_fallback(name, a, lang)
    if os.getenv("GROQ_API_KEY") or os.getenv("GEMINI_API_KEY"):
        prompt = (f"Write exactly 3 short, plain-language sentences in {lang} for the parent of {name}. "
                  f"MANDATORY REQUIREMENT: Write strictly in pure {lang} using ONLY the native {lang} script. "
                  f"Do not use English words or English alphabet characters. "
                  f"Data: attendance {a['att']}%, average internal test score {a['avg']}/25, assignments submitted on average "
                  f"{a['late']} days late (negative = early), predicted final exam score {a['pred']}/100, at risk: {a['risk']}. "
                  "Be encouraging and suggest one concrete action. Output only the 3 sentences.")
        txt = call_llm(prompt, fb)
        _summary_cache[cache_key] = txt
        return txt

    _summary_cache[cache_key] = fb
    return fb
