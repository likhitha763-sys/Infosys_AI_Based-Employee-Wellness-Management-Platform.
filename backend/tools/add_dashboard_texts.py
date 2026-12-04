"""Adds the dashboard texts to every language file in backend/app/locales.

Safe to run more than once: a key that already exists is never overwritten.
Run from the project root:
    python backend/tools/add_dashboard_texts.py
"""

import json
import re
import sys
from pathlib import Path

LOCALES = Path(__file__).resolve().parents[1] / "app" / "locales"

TEXTS = {
    "en": {
        "dash_title": "Your mood dashboard",
        "dash_limit_label": "Entries in the line chart",
        "dash_card_entries": "Journal entries",
        "dash_card_avg": "Average sentiment",
        "dash_card_sent": "Most common sentiment",
        "dash_card_emotion": "Most common emotion",
        "dash_rhythm_title": "Emotional rhythm",
        "dash_include": "Include neutral and 'no clear emotion'",
        "dash_tab_mix": "Emotion mix",
        "dash_tab_counts": "Emotion counts",
        "dash_tab_sentiment": "Sentiment mix",
        "dash_emotions_title": "Emotions detected",
        "dash_recent_title": "Recent journal entries",
        "dash_col_date": "Date",
        "dash_col_text": "Text",
        "dash_col_emotion": "Emotion",
        "dash_col_sentiment": "Sentiment",
        "dash_col_compound": "Compound",
        "dash_entry_one": "entry",
        "dash_entry_many": "entries",
        "dash_tie": "tie",
        "sent_positive": "Positive",
        "sent_neutral": "Neutral",
        "sent_negative": "Negative",
        "dash_empty": "You have no saved analyses yet. Analyze some text in the other tabs and your dashboard will fill in here.",
        "dash_history_hint": "Open the My history tab to see every entry with its full report.",
        "dash_rhythm_showing": "Showing your newest {shown} of {total} entries.",
    },
    "hi": {
        "dash_title": "आपका मूड डैशबोर्ड",
        "dash_limit_label": "लाइन चार्ट में प्रविष्टियाँ",
        "dash_card_entries": "जर्नल प्रविष्टियाँ",
        "dash_card_avg": "औसत सेंटिमेंट",
        "dash_card_sent": "सबसे आम सेंटिमेंट",
        "dash_card_emotion": "सबसे आम भावना",
        "dash_rhythm_title": "भावनात्मक लय",
        "dash_include": "न्यूट्रल और 'कोई स्पष्ट भावना नहीं' शामिल करें",
        "dash_tab_mix": "भावनाओं का मिश्रण",
        "dash_tab_counts": "भावनाओं की गिनती",
        "dash_tab_sentiment": "सेंटिमेंट का मिश्रण",
        "dash_emotions_title": "पहचानी गई भावनाएँ",
        "dash_recent_title": "हाल की जर्नल प्रविष्टियाँ",
        "dash_col_date": "तारीख़",
        "dash_col_text": "पाठ",
        "dash_col_emotion": "भावना",
        "dash_col_sentiment": "सेंटिमेंट",
        "dash_col_compound": "कंपाउंड",
        "dash_entry_one": "प्रविष्टि",
        "dash_entry_many": "प्रविष्टियाँ",
        "dash_tie": "बराबरी",
        "sent_positive": "सकारात्मक",
        "sent_neutral": "तटस्थ",
        "sent_negative": "नकारात्मक",
        "dash_empty": "आपका कोई सहेजा गया विश्लेषण अभी नहीं है। अन्य टैब में कुछ पाठ का विश्लेषण करें, तो आपका डैशबोर्ड यहाँ भर जाएगा।",
        "dash_history_hint": "हर प्रविष्टि को उसकी पूरी रिपोर्ट के साथ देखने के लिए मेरा इतिहास टैब खोलें।",
        "dash_rhythm_showing": "आपकी {total} में से सबसे नई {shown} प्रविष्टियाँ दिखाई जा रही हैं।",
    },
    "te": {
        "dash_title": "మీ మూడ్ డాష్‌బోర్డ్",
        "dash_limit_label": "లైన్ చార్ట్‌లో ఎంట్రీలు",
        "dash_card_entries": "జర్నల్ ఎంట్రీలు",
        "dash_card_avg": "సగటు సెంటిమెంట్",
        "dash_card_sent": "అత్యంత సాధారణ సెంటిమెంట్",
        "dash_card_emotion": "అత్యంత సాధారణ భావోద్వేగం",
        "dash_rhythm_title": "భావోద్వేగ లయ",
        "dash_include": "తటస్థం మరియు 'స్పష్టమైన భావోద్వేగం లేదు' చేర్చండి",
        "dash_tab_mix": "భావోద్వేగాల మిశ్రమం",
        "dash_tab_counts": "భావోద్వేగాల సంఖ్యలు",
        "dash_tab_sentiment": "సెంటిమెంట్ మిశ్రమం",
        "dash_emotions_title": "గుర్తించిన భావోద్వేగాలు",
        "dash_recent_title": "ఇటీవలి జర్నల్ ఎంట్రీలు",
        "dash_col_date": "తేదీ",
        "dash_col_text": "వచనం",
        "dash_col_emotion": "భావోద్వేగం",
        "dash_col_sentiment": "సెంటిమెంట్",
        "dash_col_compound": "కాంపౌండ్",
        "dash_entry_one": "ఎంట్రీ",
        "dash_entry_many": "ఎంట్రీలు",
        "dash_tie": "సమానం",
        "sent_positive": "సానుకూలం",
        "sent_neutral": "తటస్థం",
        "sent_negative": "ప్రతికూలం",
        "dash_empty": "మీకు ఇంకా సేవ్ చేసిన విశ్లేషణలు లేవు. ఇతర ట్యాబ్‌లలో కొంత వచనాన్ని విశ్లేషించండి, మీ డాష్‌బోర్డ్ ఇక్కడ నిండుతుంది.",
        "dash_history_hint": "ప్రతి ఎంట్రీని పూర్తి నివేదికతో చూడటానికి నా చరిత్ర ట్యాబ్ తెరవండి.",
        "dash_rhythm_showing": "మీ {total} ఎంట్రీలలో తాజా {shown} చూపబడుతున్నాయి.",
    },
    "ta": {
        "dash_title": "உங்கள் மனநிலை டாஷ்போர்டு",
        "dash_limit_label": "வரி வரைபடத்தில் பதிவுகள்",
        "dash_card_entries": "நாட்குறிப்புப் பதிவுகள்",
        "dash_card_avg": "சராசரி உணர்வுப் போக்கு",
        "dash_card_sent": "மிகவும் பொதுவான உணர்வுப் போக்கு",
        "dash_card_emotion": "மிகவும் பொதுவான உணர்ச்சி",
        "dash_rhythm_title": "உணர்ச்சி ஓட்டம்",
        "dash_include": "நடுநிலை மற்றும் 'தெளிவான உணர்ச்சி இல்லை' ஆகியவற்றைச் சேர்",
        "dash_tab_mix": "உணர்ச்சிக் கலவை",
        "dash_tab_counts": "உணர்ச்சி எண்ணிக்கை",
        "dash_tab_sentiment": "உணர்வுப் போக்குக் கலவை",
        "dash_emotions_title": "கண்டறியப்பட்ட உணர்ச்சிகள்",
        "dash_recent_title": "சமீபத்திய நாட்குறிப்புப் பதிவுகள்",
        "dash_col_date": "தேதி",
        "dash_col_text": "உரை",
        "dash_col_emotion": "உணர்ச்சி",
        "dash_col_sentiment": "உணர்வுப் போக்கு",
        "dash_col_compound": "கூட்டு",
        "dash_entry_one": "பதிவு",
        "dash_entry_many": "பதிவுகள்",
        "dash_tie": "சமம்",
        "sent_positive": "நேர்மறை",
        "sent_neutral": "நடுநிலை",
        "sent_negative": "எதிர்மறை",
        "dash_empty": "இன்னும் சேமிக்கப்பட்ட பகுப்பாய்வுகள் எதுவும் இல்லை. மற்ற தாவல்களில் சில உரையைப் பகுப்பாய்வு செய்யுங்கள்; உங்கள் டாஷ்போர்டு இங்கே நிரம்பும்.",
        "dash_history_hint": "ஒவ்வொரு பதிவையும் அதன் முழு அறிக்கையுடன் காண, எனது வரலாறு தாவலைத் திறக்கவும்.",
        "dash_rhythm_showing": "உங்கள் {total} பதிவுகளில் புதிய {shown} பதிவுகள் காட்டப்படுகின்றன.",
    },
    "ml": {
        "dash_title": "നിങ്ങളുടെ മൂഡ് ഡാഷ്ബോർഡ്",
        "dash_limit_label": "ലൈൻ ചാർട്ടിലെ എൻട്രികൾ",
        "dash_card_entries": "ജേണൽ എൻട്രികൾ",
        "dash_card_avg": "ശരാശരി സെന്റിമെന്റ്",
        "dash_card_sent": "ഏറ്റവും സാധാരണമായ സെന്റിമെന്റ്",
        "dash_card_emotion": "ഏറ്റവും സാധാരണമായ വികാരം",
        "dash_rhythm_title": "വൈകാരിക താളം",
        "dash_include": "ന്യൂട്രലും 'വ്യക്തമായ വികാരമില്ല' എന്നതും ഉൾപ്പെടുത്തുക",
        "dash_tab_mix": "വികാരങ്ങളുടെ മിശ്രണം",
        "dash_tab_counts": "വികാരങ്ങളുടെ എണ്ണം",
        "dash_tab_sentiment": "സെന്റിമെന്റ് മിശ്രണം",
        "dash_emotions_title": "കണ്ടെത്തിയ വികാരങ്ങൾ",
        "dash_recent_title": "സമീപകാല ജേണൽ എൻട്രികൾ",
        "dash_col_date": "തീയതി",
        "dash_col_text": "വാചകം",
        "dash_col_emotion": "വികാരം",
        "dash_col_sentiment": "സെന്റിമെന്റ്",
        "dash_col_compound": "കോമ്പൗണ്ട്",
        "dash_entry_one": "എൻട്രി",
        "dash_entry_many": "എൻട്രികൾ",
        "dash_tie": "തുല്യം",
        "sent_positive": "പോസിറ്റീവ്",
        "sent_neutral": "ന്യൂട്രൽ",
        "sent_negative": "നെഗറ്റീവ്",
        "dash_empty": "നിങ്ങൾക്ക് ഇതുവരെ സേവ് ചെയ്ത വിശകലനങ്ങളൊന്നുമില്ല. മറ്റ് ടാബുകളിൽ കുറച്ച് വാചകം വിശകലനം ചെയ്യൂ; നിങ്ങളുടെ ഡാഷ്ബോർഡ് ഇവിടെ നിറയും.",
        "dash_history_hint": "ഓരോ എൻട്രിയും അതിന്റെ പൂർണ്ണ റിപ്പോർട്ടോടെ കാണാൻ എന്റെ ചരിത്രം ടാബ് തുറക്കുക.",
        "dash_rhythm_showing": "നിങ്ങളുടെ {total} എൻട്രികളിൽ ഏറ്റവും പുതിയ {shown} എണ്ണം കാണിക്കുന്നു.",
    },
    "kn": {
        "dash_title": "ನಿಮ್ಮ ಮೂಡ್ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್",
        "dash_limit_label": "ಲೈನ್ ಚಾರ್ಟ್‌ನಲ್ಲಿರುವ ನಮೂದುಗಳು",
        "dash_card_entries": "ಜರ್ನಲ್ ನಮೂದುಗಳು",
        "dash_card_avg": "ಸರಾಸರಿ ಸೆಂಟಿಮೆಂಟ್",
        "dash_card_sent": "ಅತ್ಯಂತ ಸಾಮಾನ್ಯ ಸೆಂಟಿಮೆಂಟ್",
        "dash_card_emotion": "ಅತ್ಯಂತ ಸಾಮಾನ್ಯ ಭಾವನೆ",
        "dash_rhythm_title": "ಭಾವನಾತ್ಮಕ ಲಯ",
        "dash_include": "ತಟಸ್ಥ ಮತ್ತು 'ಸ್ಪಷ್ಟ ಭಾವನೆ ಇಲ್ಲ' ಸೇರಿಸಿ",
        "dash_tab_mix": "ಭಾವನೆಗಳ ಮಿಶ್ರಣ",
        "dash_tab_counts": "ಭಾವನೆಗಳ ಎಣಿಕೆ",
        "dash_tab_sentiment": "ಸೆಂಟಿಮೆಂಟ್ ಮಿಶ್ರಣ",
        "dash_emotions_title": "ಪತ್ತೆಯಾದ ಭಾವನೆಗಳು",
        "dash_recent_title": "ಇತ್ತೀಚಿನ ಜರ್ನಲ್ ನಮೂದುಗಳು",
        "dash_col_date": "ದಿನಾಂಕ",
        "dash_col_text": "ಪಠ್ಯ",
        "dash_col_emotion": "ಭಾವನೆ",
        "dash_col_sentiment": "ಸೆಂಟಿಮೆಂಟ್",
        "dash_col_compound": "ಕಾಂಪೌಂಡ್",
        "dash_entry_one": "ನಮೂದು",
        "dash_entry_many": "ನಮೂದುಗಳು",
        "dash_tie": "ಸಮಾನ",
        "sent_positive": "ಧನಾತ್ಮಕ",
        "sent_neutral": "ತಟಸ್ಥ",
        "sent_negative": "ಋಣಾತ್ಮಕ",
        "dash_empty": "ನಿಮ್ಮಲ್ಲಿ ಇನ್ನೂ ಉಳಿಸಿದ ವಿಶ್ಲೇಷಣೆಗಳಿಲ್ಲ. ಇತರ ಟ್ಯಾಬ್‌ಗಳಲ್ಲಿ ಸ್ವಲ್ಪ ಪಠ್ಯವನ್ನು ವಿಶ್ಲೇಷಿಸಿ; ನಿಮ್ಮ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್ ಇಲ್ಲಿ ತುಂಬುತ್ತದೆ.",
        "dash_history_hint": "ಪ್ರತಿ ನಮೂದನ್ನು ಅದರ ಪೂರ್ಣ ವರದಿಯೊಂದಿಗೆ ನೋಡಲು ನನ್ನ ಇತಿಹಾಸ ಟ್ಯಾಬ್ ತೆರೆಯಿರಿ.",
        "dash_rhythm_showing": "ನಿಮ್ಮ {total} ನಮೂದುಗಳಲ್ಲಿ ಇತ್ತೀಚಿನ {shown} ತೋರಿಸಲಾಗುತ್ತಿದೆ.",
    },
    "mr": {
        "dash_title": "तुमचा मूड डॅशबोर्ड",
        "dash_limit_label": "लाइन चार्टमधील नोंदी",
        "dash_card_entries": "जर्नल नोंदी",
        "dash_card_avg": "सरासरी सेंटिमेंट",
        "dash_card_sent": "सर्वात सामान्य सेंटिमेंट",
        "dash_card_emotion": "सर्वात सामान्य भावना",
        "dash_rhythm_title": "भावनिक लय",
        "dash_include": "तटस्थ आणि 'स्पष्ट भावना नाही' समाविष्ट करा",
        "dash_tab_mix": "भावनांचे मिश्रण",
        "dash_tab_counts": "भावनांची संख्या",
        "dash_tab_sentiment": "सेंटिमेंटचे मिश्रण",
        "dash_emotions_title": "ओळखलेल्या भावना",
        "dash_recent_title": "अलीकडील जर्नल नोंदी",
        "dash_col_date": "तारीख",
        "dash_col_text": "मजकूर",
        "dash_col_emotion": "भावना",
        "dash_col_sentiment": "सेंटिमेंट",
        "dash_col_compound": "कंपाउंड",
        "dash_entry_one": "नोंद",
        "dash_entry_many": "नोंदी",
        "dash_tie": "बरोबरी",
        "sent_positive": "सकारात्मक",
        "sent_neutral": "तटस्थ",
        "sent_negative": "नकारात्मक",
        "dash_empty": "तुमच्याकडे अजून जतन केलेली विश्लेषणे नाहीत. इतर टॅबमध्ये काही मजकुराचे विश्लेषण करा, म्हणजे तुमचा डॅशबोर्ड येथे भरेल.",
        "dash_history_hint": "प्रत्येक नोंद तिच्या पूर्ण अहवालासह पाहण्यासाठी माझा इतिहास टॅब उघडा.",
        "dash_rhythm_showing": "तुमच्या {total} नोंदींपैकी सर्वात नवीन {shown} दाखवल्या जात आहेत.",
    },
}


def placeholders(text):
    return set(re.findall(r"\{(\w+)\}", text))


def check_texts():
    """Stop before writing anything if the table above has a mistake."""
    english = TEXTS["en"]
    problems = []
    for code, texts in TEXTS.items():
        if set(texts) != set(english):
            problems.append(f"{code}: keys differ from English")
            continue
        for key, text in texts.items():
            if not text.strip():
                problems.append(f"{code}.{key}: empty")
            if placeholders(text) != placeholders(english[key]):
                problems.append(f"{code}.{key}: {{placeholders}} do not match English")
    return problems


def main():
    problems = check_texts()
    if problems:
        print("Nothing was changed. Fix these first:")
        for problem in problems:
            print("  " + problem)
        sys.exit(1)

    for code, texts in TEXTS.items():
        path = LOCALES / f"{code}.json"
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        added = 0
        for key, text in texts.items():
            if key in data:
                if data[key] != text:
                    print(f"  {code}: kept your existing text for '{key}'")
                continue
            data[key] = text
            added += 1
        if added:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{code}: {added} added")


if __name__ == "__main__":
    main()