# backend/api.py
# Final version with Age-aware thresholds, improved temp parsing, safer entity extraction,
# enhanced emergency rules with age-specific thresholds, and detailed triage output.
# UPDATED: Added full support for English, Spanish, Hindi, and Kannada.

from flask import session
from werkzeug.security import generate_password_hash, check_password_hash
from flask import Flask, request, jsonify
from flask_cors import CORS
import joblib
import pandas as pd
import re
import logging
import os
import subprocess
import json
# from spellchecker import SpellChecker # REMOVED: English-only spell checker removed for multilingual support
import datetime

logging.basicConfig(level=logging.INFO)
app = Flask(__name__)
app.secret_key = "supersecurekey123"

CORS(app)

# SPELL = SpellChecker() # REMOVED

# -------------------- Load Model -----------------------
MODEL_FILENAME = 'disease_model.pkl'
try:
    disease_model = joblib.load(MODEL_FILENAME)
    logging.info("Model loaded successfully.")
except Exception:
    disease_model = None
    logging.warning("Model not loaded. Using rules only.")

# -------------------- Diagnosis Map ---------------------
# Advice is now provided in English (_en), Spanish (_es), Hindi (_hi), and Kannada (_ka)
DIAGNOSIS_MAP = {
    'Normal': {
        'level': 'Low', 'color': '#10b981',
        'advice_en': 'Vitals look normal.',
        'advice_es': 'Los signos vitales parecen normales.',
        'advice_hi': 'महत्वपूर्ण लक्षण सामान्य दिखते हैं।',
        'advice_ka': 'ಪ್ರಮುಖ ಲಕ್ಷಣಗಳು ಸಾಮಾನ್ಯವಾಗಿದೆ.',
    },
    'Common Cold': {
        'level': 'Low', 'color': '#10b981',
        'advice_en': 'Likely common cold. Rest & hydrate.',
        'advice_es': 'Probablemente resfriado común. Descanse e hidrátese.',
        'advice_hi': 'संभवतः सामान्य सर्दी। आराम करें और खूब पानी पीएं।',
        'advice_ka': 'ಸಾಮಾನ್ಯ ಶೀತದ ಸಾಧ್ಯತೆ. ವಿಶ್ರಾಂತಿ ಮತ್ತು ಹೈಡ್ರೇಟ್ ಆಗಿರಿ.',
    },
    'Flu': {
        'level': 'Medium', 'color': '#f59e0b',
        'advice_en': 'Likely flu. Rest & increase fluids.',
        'advice_es': 'Probablemente gripe. Descanse y aumente los líquidos.',
        'advice_hi': 'संभवतः फ्लू। आराम करें और तरल पदार्थों का सेवन बढ़ाएँ।',
        'advice_ka': 'ಫ್ಲೂ ಸಾಧ್ಯತೆ ಇದೆ. ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ ಮತ್ತು ಹೆಚ್ಚು ದ್ರವ ಪದಾರ್ಥಗಳನ್ನು ಸೇವಿಸಿ.',
    },
    'Migraine': {
        'level': 'Medium',
        'color': '#f59e0b',
        'advice_en': 'Likely migraine. Rest in a dark quiet room, hydrate, and consider migraine medication.',
        'advice_es': 'Probablemente migraña. Descanse en un cuarto oscuro y tranquilo, hidrátese y considere medicamentos para la migraña.',
        'advice_hi': 'संभवतः माइग्रेन। अंधेरे, शांत कमरे में आराम करें, हाइड्रेट रहें और माइग्रेन की दवा पर विचार करें।',
        'advice_ka': 'ಮೈಗ್ರೇನ್ ಸಾಧ್ಯತೆ. ಗಾಢ, ಶಾಂತ ಕೋಣೆಯಲ್ಲಿ ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ, ನೀರು ಕುಡಿಯಿರಿ ಮತ್ತು ಮೈಗ್ರೇನ್ ಔಷಧಿ ತೆಗೆದುಕೊಳ್ಳಿ.',
    },
    'Dengue': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Possible dengue. Seek testing & medical care.',
        'advice_es': 'Posible dengue. Busque pruebas y atención médica.',
        'advice_hi': 'डेंगू की संभावना। परीक्षण और चिकित्सा देखभाल प्राप्त करें।',
        'advice_ka': 'ಡೆಂಗ್ಯೂ ಸಾಧ್ಯತೆ. ತಪಾಸಣೆ ಮತ್ತು ವೈದ್ಯಕೀಯ ಆರೈಕೆಯನ್ನು ಪಡೆಯಿರಿ.',
    },
    'Malaria': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Possible malaria. Blood test recommended.',
        'advice_es': 'Posible malaria. Se recomienda análisis de sangre.',
        'advice_hi': 'मलेरिया की संभावना। रक्त परीक्षण की सलाह दी जाती है।',
        'advice_ka': 'ಮಲೇರಿಯಾ ಸಾಧ್ಯತೆ. ರಕ್ತ ಪರೀಕ್ಷೆ ಅಗತ್ಯವಿದೆ.',
    },
    'Typhoid': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Possible typhoid. Seek evaluation.',
        'advice_es': 'Posible tifoidea. Busque evaluación médica.',
        'advice_hi': 'टाइफाइड की संभावना। मूल्यांकन प्राप्त करें।',
        'advice_ka': 'ಟೈಫಾಯ್ಡ್ ಸಾಧ್ಯತೆ. ವೈದ್ಯಕೀಯ ಮೌಲ್ಯಮಾಪನವನ್ನು ಪಡೆಯಿರಿ.',
    },
    'Diarrhea': {
        'level': 'Medium', 'color': '#f59e0b',
        'advice_en': 'Hydrate. Seek help if persistent.',
        'advice_es': 'Hidrátese. Busque ayuda si es persistente.',
        'advice_hi': 'हाइड्रेट रहें। यदि यह लगातार बना रहे तो मदद लें।',
        'advice_ka': 'ನೀರು ಕುಡಿಯಿರಿ. ನಿರಂತರವಾಗಿದ್ದರೆ ವೈದ್ಯರ ಸಲಹೆ ಪಡೆಯಿರಿ.',
    },
    'Constipation': {
        'level': 'Low', 'color': '#10b981',
        'advice_en': 'Increase fiber & fluids.',
        'advice_es': 'Aumente la fibra y los líquidos.',
        'advice_hi': 'फाइबर और तरल पदार्थ बढ़ाएँ।',
        'advice_ka': 'ಫೈಬರ್ ಮತ್ತು ದ್ರವಗಳನ್ನು ಹೆಚ್ಚಿಸಿ.',
    },
    'Food Poisoning': {
        'level': 'Medium', 'color': '#f59e0b',
        'advice_en': 'Rest & hydrate. Avoid solid foods initially.',
        'advice_es': 'Descanse e hidrátese. Evite los alimentos sólidos inicialmente.',
        'advice_hi': 'आराम करें और हाइड्रेट रहें। शुरुआत में ठोस खाद्य पदार्थों से बचें।',
        'advice_ka': 'ವಿಶ್ರಾಂತಿ ಮತ್ತು ನೀರು ಕುಡಿಯಿರಿ. ಪ್ರಾರಂಭದಲ್ಲಿ ಘನ ಆಹಾರಗಳನ್ನು ತಪ್ಪಿಸಿ.',
    },
    'Hypertension': {
        'level': 'Medium', 'color': '#f59e0b',
        'advice_en': 'BP elevated. Monitor & consult doctor.',
        'advice_es': 'PA elevada. Monitoree y consulte al médico.',
        'advice_hi': 'बीपी बढ़ा हुआ है। निगरानी करें और डॉक्टर से सलाह लें।',
        'advice_ka': 'ಬಿಪಿ ಹೆಚ್ಚಾಗಿದೆ. ನಿಗಾ ವಹಿಸಿ ಮತ್ತು ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ.',
    },
    'Diabetes': {
        'level': 'Medium', 'color': '#f59e0b',
        'advice_en': 'Glucose high. Adjust diet & meds.',
        'advice_es': 'Glucosa alta. Ajuste la dieta y los medicamentos.',
        'advice_hi': 'ग्लूकोज उच्च है। आहार और दवाओं को समायोजित करें।',
        'advice_ka': 'ಗ್ಲೂಕೋಸ್ ಅಧಿಕವಾಗಿದೆ. ಆಹಾರ ಮತ್ತು ಔಷಧಿಗಳನ್ನು ಹೊಂದಿಸಿ.',
    },
    'Hyperglycemia': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Dangerously high sugar. Emergency care may be needed.',
        'advice_es': 'Azúcar peligrosamente alta. Puede ser necesaria atención de emergencia.',
        'advice_hi': 'खतरनाक रूप से उच्च शर्करा। आपातकालीन देखभाल की आवश्यकता हो सकती है।',
        'advice_ka': 'ಅಪಾಯಕಾರಿಯಾಗಿ ಅಧಿಕ ಸಕ್ಕರೆ. ತುರ್ತು ಆರೈಕೆ ಅಗತ್ಯವಿರಬಹುದು.',
    },
    'Hypoglycemia': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Low sugar. Eat carbs immediately.',
        'advice_es': 'Azúcar baja. Consuma carbohidratos inmediatamente.',
        'advice_hi': 'निम्न शर्करा। तुरंत कार्बोहाइड्रेट खाएं।',
        'advice_ka': 'ಕಡಿಮೆ ಸಕ್ಕರೆ. ತಕ್ಷಣ ಕಾರ್ಬೋಹೈಡ್ರೇಟ್ಸ್ ತಿನ್ನಿರಿ.',
    },
    'COVID-19': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Possible COVID-19. Test & isolate immediately.',
        'advice_es': 'Posible COVID-19. Pruebe y aíslese inmediatamente.',
        'advice_hi': 'संभवतः COVID-19। तुरंत परीक्षण करें और अलग रहें।',
        'advice_ka': 'ಕೋವಿಡ್-19 ಸಾಧ್ಯತೆ. ತಕ್ಷಣ ಪರೀಕ್ಷಿಸಿ ಮತ್ತು ಪ್ರತ್ಯೇಕವಾಗಿರಿ.',
    },
    'Asthma Exacerbation': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Asthma flare. Use inhaler & seek urgent care.',
        'advice_es': 'Crisis de asma. Use inhalador y busque atención urgente.',
        'advice_hi': 'अस्थमा का भड़कना। इनहेलर का उपयोग करें और तत्काल देखभाल लें।',
        'advice_ka': 'ಆಸ್ತಮಾ ಉಲ್ಬಣ. ಇನ್ಹೇಲರ್ ಬಳಸಿ ಮತ್ತು ತುರ್ತು ಆರೈಕೆಯನ್ನು ಪಡೆಯಿರಿ.',
    },
    'COPD Flare / Respiratory Failure': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Breathing failure. Emergency.',
        'advice_es': 'Fallo respiratorio. Emergencia.',
        'advice_hi': 'श्वसन विफलता। आपातकाल।',
        'advice_ka': 'ಉಸಿರಾಟದ ವೈಫಲ್ಯ. ತುರ್ತು ಪರಿಸ್ಥಿತಿ.',
    },
    'Pneumonia': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Potential pneumonia. Clinical evaluation needed.',
        'advice_es': 'Neumonía potencial. Se necesita evaluación clínica.',
        'advice_hi': 'निमोनिया की संभावना। नैदानिक ​​मूल्यांकन आवश्यक है।',
        'advice_ka': 'ನ್ಯುಮೋನಿಯಾ ಸಾಧ್ಯತೆ. ಕ್ಲಿನಿಕಲ್ ಮೌಲ್ಯಮಾಪನ ಅಗತ್ಯವಿದೆ.',
    },
    'Kidney Risk': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Possible kidney stress. Check hydration & kidney function.',
        'advice_es': 'Posible estrés renal. Revise la hidratación y la función renal.',
        'advice_hi': 'गुर्दे पर तनाव की संभावना। जलयोजन और गुर्दे के कार्य की जाँच करें।',
        'advice_ka': 'ಮೂತ್ರಪಿಂಡದ ಒತ್ತಡ ಸಾಧ್ಯತೆ. ಹೈಡ್ರೇಶನ್ ಮತ್ತು ಮೂತ್ರಪಿಂಡದ ಕಾರ್ಯವನ್ನು ಪರಿಶೀಲಿಸಿ.',
    },
    'Heart Attack': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Signs of heart attack. Emergency immediately.',
        'advice_es': 'Signos de ataque cardíaco. Emergencia inmediatamente.',
        'advice_hi': 'दिल के दौरे के लक्षण। तुरंत आपातकाल।',
        'advice_ka': 'ಹೃದಯಾಘಾತದ ಲಕ್ಷಣಗಳು. ತಕ್ಷಣ ತುರ್ತು ಸೇವೆಗೆ ಸಂಪರ್ಕಿಸಿ.',
    },
    'Stroke': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Possible stroke. Go to emergency hospital.',
        'advice_es': 'Posible accidente cerebrovascular. Vaya al hospital de emergencia.',
        'advice_hi': 'स्ट्रोक की संभावना। आपातकालीन अस्पताल जाएँ।',
        'advice_ka': 'ಸ್ಟ್ರೋಕ್ ಸಾಧ್ಯತೆ. ತುರ್ತು ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ.',
    },
    'Emergency': {
        'level': 'High', 'color': '#ef4444',
        'advice_en': 'Medical emergency. Seek immediate care.',
        'advice_es': 'Emergencia médica. Busque atención inmediata.',
        'advice_hi': 'चिकित्सा आपातकाल। तुरंत देखभाल प्राप्त करें।',
        'advice_ka': 'ವೈದ್ಯಕೀಯ ತುರ್ತು ಪರಿಸ್ಥಿತಿ. ತಕ್ಷಣದ ಆರೈಕೆಯನ್ನು ಪಡೆಯಿರಿ.',
    },
}

# -------------------- Age-Based Tips ---------------------
def get_age_based_tips(age):
    try:
        age = int(age)
    except Exception:
        en = "General health: stay hydrated and seek care when unsure."
        es = "Salud general: manténgase hidratado y busque atención si no está seguro."
        hi = "सामान्य स्वास्थ्य: हाइड्रेटेड रहें और अनिश्चित होने पर देखभाल लें।"
        ka = "ಸಾಮಾನ್ಯ ಆರೋಗ್ಯ: ಹೈಡ್ರೇಟೆಡ್ ಆಗಿರಿ ಮತ್ತು ಖಚಿತವಿಲ್ಲದಿದ್ದರೆ ವೈದ್ಯಕೀಯ ಆರೈಕೆ ಪಡೆಯಿರಿ."
        return {'en': en, 'es': es, 'hi': hi, 'ka': ka}

    if age < 5:
        en = "Ensure safe sleep, vaccinations, and adequate hydration. Watch for poor feeding or lethargy."
        es = "Asegure un sueño seguro, vacunas e hidratación adecuada. Esté atento a la alimentación deficiente o letargo."
        hi = "सुरक्षित नींद, टीकाकरण और पर्याप्त जलयोजन सुनिश्चित करें। खराब भोजन या सुस्ती पर ध्यान दें।"
        ka = "ಸುರಕ್ಷಿತ ನಿದ್ರೆ, ಲಸಿಕೆಗಳು ಮತ್ತು ಸಾಕಷ್ಟು ಹೈಡ್ರೇಶನ್ ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ. ಸರಿಯಾಗಿ ಆಹಾರ ಸೇವಿಸದಿರುವುದು ಅಥವಾ ನಿರಾಸಕ್ತಿಯ ಬಗ್ಗೆ ಗಮನವಿರಲಿ."
    elif age < 18:
        en = "Get 8-10 hours sleep, limit screen time, and stay active."
        es = "Duerma de 8 a 10 horas, limite el tiempo frente a la pantalla y manténgase activo."
        hi = "8-10 घंटे की नींद लें, स्क्रीन टाइम सीमित करें और सक्रिय रहें।"
        ka = "8-10 ಗಂಟೆಗಳ ನಿದ್ರೆ ಮಾಡಿ, ಸ್ಕ್ರೀನ್ ಸಮಯವನ್ನು ಮಿತಿಗೊಳಿಸಿ ಮತ್ತು ಸಕ್ರಿಯವಾಗಿರಿ."
    elif age < 50:
        en = "Exercise regularly, manage stress, and stay hydrated."
        es = "Haga ejercicio regularmente, maneje el estrés y manténgase hidratado."
        hi = "नियमित रूप से व्यायाम करें, तनाव को प्रबंधित करें और हाइड्रेटेड रहें।"
        ka = "ನಿಯಮಿತವಾಗಿ ವ್ಯಾಯಾಮ ಮಾಡಿ, ಒತ್ತಡವನ್ನು ನಿರ್ವಹಿಸಿ ಮತ್ತು ಹೈಡ್ರೇಟೆಡ್ ಆಗಿರಿ."
    elif age < 70:
        en = "Focus on balance exercises, screenings, and social engagement."
        es = "Concéntrese en ejercicios de equilibrio, exámenes de detección y participación social."
        hi = "संतुलन व्यायाम, स्क्रीनिंग और सामाजिक जुड़ाव पर ध्यान दें।"
        ka = "ಸಮತೋಲನ ವ್ಯಾಯಾಮ, ಸ್ಕ್ರೀನಿಂಗ್ ಮತ್ತು ಸಾಮಾಜಿಕ ತೊಡಗಿಸಿಕೊಳ್ಳುವಿಕೆಯ ಮೇಲೆ ಗಮನ ಹರಿಸಿ."
    else:
        en = "Prevent falls, maintain medication routine, and stay mentally active."
        es = "Prevenga caídas, mantenga la rutina de medicamentos y manténgase mentalmente activo."
        hi = "गिरने से रोकें, दवा की दिनचर्या बनाए रखें और मानसिक रूप से सक्रिय रहें।"
        ka = "ಬೀಳದಂತೆ ತಡೆಯಿರಿ, ಔಷಧಿಗಳನ್ನು ಸರಿಯಾಗಿ ತೆಗೆದುಕೊಳ್ಳಿ ಮತ್ತು ಮಾನಸಿಕವಾಗಿ ಸಕ್ರಿಯವಾಗಿರಿ."

    return {'en': en, 'es': es, 'hi': hi, 'ka': ka}

# -------------------- Spelling Correction ---------------------
# REMOVED: English-only spell_correct_text is no longer needed.
# def spell_correct_text(text):
#     if not text:
#         return ""
#     words = text.split()
#     corrected = [SPELL.correction(w) or w for w in words]
#     return " ".join(corrected)

# -------------------- Entity Extraction ---------------------
# Updated section in backend/api.py

# -------------------- Entity Extraction ---------------------
def extract_entities(text):
    # Use raw text (no spell correction) for multilingual input
    text_l = text.lower()

    entities = {
        'age': 35,
        'temp': None,
        'systolic': 120,
        'glucose': None,
        'spo2': None,

        # ... (all symptom keys remain the same) ...
        'headache': 0, 'throbbing': 0, 'aura': 0, 'light_sensitivity': 0, 'sound_sensitivity': 0,
        'fatigue': 0, 'nausea': 0, 'vomiting': 0,
        'cough': 0, 'sore_throat': 0,
        'loss_smell': 0, 'chills': 0, 'sweating': 0,
        'abdominal_pain': 0, 'diarrhea': 0, 'constipation': 0, 'body_ache': 0, 'rash': 0,
        'blood_in_stool': 0, 'reduced_urine': 0, 'swelling': 0,
        'wheezing': 0, 'shortness_breath': 0,
        'dizziness': 0, 'weakness': 0, 'slurred_speech': 0,
    }

    # ... (Age, Temp, SPO2, BP, Glucose detection logic remains the same) ...

    # Symptoms detection (using flexible regex for better voice recognition tolerance)
    keywords = {
        # English/Spanish (for context)
        'headache': r'head\s?ache|migrain|dolor de cabeza',
        'throbbing': r'throbbing|pulsating',
        'aura': r'aura|flashing\s?lights',
        'light_sensitivity': r'photophobia|light\s?sensitivit(y|e)',
        'sound_sensitivity': r'phonophobia|sound\s?sensitivit(y|e)',
        'fatigue': r'fatigue|tired|thakan|suttike|sutkike',
        'nausea': r'nausea|nauseas|waakari(ke|khe)', # Added common kannada variation
        'vomiting': r'vomit|ulti|vanti|waanti', # Added Hindi/Kannada variations
        'cough': r'cough|khansi|kansi|kemmu', # Added Hindi/Kannada variations
        'sore_throat': r'sore\s?throat|dolor de garganta|gala dukhna|ganta novu|gantalu novu', # Added Hindi/Kannada variations
        'loss_smell': r'loss\s?of\s?smell|cant\s?smell',
        'chills': r'chills', 'sweating': r'sweating',
        'abdominal_pain': r'abdominal\s?pain|stomach\s?pain|dolor abdominal',
        'diarrhea': r'diarrhea|dast|dhasth|bhedi|bedi', # Added Hindi/Kannada variations
        'constipation': r'constipation|estreñimiento',
        'body_ache': r'body\s?ache|bodyache|dolor de cuerpo|badan dard|maikai novu|kai novu', # Added Hindi/Kannada variations
        'rash': r'rash',
        'blood_in_stool': r'blood\s?in\s?stool',
        'reduced_urine': r'not\s?peeing|reduced\s?urine',
        'swelling': r'swelling',
        'wheezing': r'wheezing',
        'shortness_breath': r'breathless|cant\s?breathe|falta de aliento|saans\s?ki\s?kami|usirāṭada\s?tondare|usira\s?taqleef', # Added Hindi/Kannada variations
        'dizziness': r'dizzy', 'weakness': r'weak|debilidad',
        'slurred_speech': r'slurred\s?speech',
        
        # Fever keywords need separate handling if temp is missing
        'temp_fever_kw': r'fever|fiebre|bukhar|bukhaar|jwara|taapamana|tapman',
    }

    # 1. Check for symptoms
    for key, pattern in keywords.items():
        if key == 'temp_fever_kw':
            # This is a special keyword list, handled in step 2
            continue
        
        if re.search(pattern, text_l):
            # Check if the key is a symptom key (not a meta key)
            if key in entities:
                entities[key] = 1

    # 2. Check for fever keywords and update temp if no number was found
    if entities['temp'] is None and re.search(keywords['temp_fever_kw'], text_l):
        entities['temp'] = 100.4 # Default fever value to trigger triage rules

    return entities

    # Age detection (Handles numbers followed by common terms in multiple languages)
    age_match = re.search(r'(\b\d{1,3})\s*(?:years? old|y/o|y old|y|old|años|varsha|saal|sāl)\b', text_l)
    if age_match:
        try:
            age_val = int(age_match.group(1))
            if 0 <= age_val <= 120:
                entities['age'] = age_val
        except Exception:
            pass

    # Temperature detection - prefer explicit temperature mentions
    temp_patterns = [
        r'temp(?:erature)?\D{0,10}(\d{2,3}(?:\.\d+)?)',
        r'fever\D{0,10}(\d{2,3}(?:\.\d+)?)',
        r'(\d{2,3}(?:\.\d+)?)\s?(?:f|c)\b'
    ]
    temp_val = None
    for p in temp_patterns:
        m = re.search(p, text_l)
        if m:
            try:
                temp_val = float(m.group(1))
                break
            except Exception:
                continue

    # Validate temp range
    if temp_val and 30 <= temp_val <= 115:
        entities['temp'] = temp_val

    # SPO2 detection
    spo = re.search(r'(?:spo2|oxygen|oxy)\D{0,6}(\d{2,3})', text_l)
    if spo:
        try:
            entities['spo2'] = int(spo.group(1))
        except Exception:
            pass

    # BP detection (systolic)
    bp = re.search(r'(\b\d{2,3})\s*(?:/|over)\s*(\d{2,3})\b', text_l)
    if bp:
        try:
            entities['systolic'] = int(bp.group(1))
        except Exception:
            pass

    # Glucose detection
    gl = re.search(r'(?:glucose|sugar|blood sugar)\D{0,6}(\d{2,3})', text_l)
    if gl:
        try:
            entities['glucose'] = int(gl.group(1))
        except Exception:
            pass

    # Symptoms detection (simple substring match for EN, ES, HI, KA)
    keywords = {
        # English
        'headache': 'headache', 'migraine': 'headache', 'throbbing': 'throbbing', 'pulsating': 'throbbing',
        'aura': 'aura', 'flashing lights': 'aura', 'photophobia': 'light_sensitivity', 'light sensitivity': 'light_sensitivity',
        'phonophobia': 'sound_sensitivity', 'sound sensitivity': 'sound_sensitivity', 'fatigue': 'fatigue', 'tired': 'fatigue',
        'nausea': 'nausea', 'vomit': 'vomiting', 'cough': 'cough', 'sore throat': 'sore_throat',
        'loss of smell': 'loss_smell', "can't smell": 'loss_smell', 'cant smell': 'loss_smell',
        'chills': 'chills', 'sweating': 'sweating', 'abdominal pain': 'abdominal_pain', 'stomach pain': 'abdominal_pain',
        'diarrhea': 'diarrhea', 'constipation': 'constipation', 'body ache': 'body_ache', 'bodyache': 'body_ache', 'rash': 'rash',
        'blood in stool': 'blood_in_stool', 'not peeing': 'reduced_urine', 'reduced urine': 'reduced_urine',
        'swelling': 'swelling', 'wheezing': 'wheezing', 'breathless': 'shortness_breath', "can't breathe": 'shortness_breath',
        'cant breathe': 'shortness_breath', 'dizzy': 'dizziness', 'weak': 'weakness', 'slurred speech': 'slurred_speech',

        # Spanish (Español)
        'dolor de cabeza': 'headache', 'dolor de cuerpo': 'body_ache', 'dolor abdominal': 'abdominal_pain',
        'fiebre': 'temp', 'náuseas': 'nausea', 'vómito': 'vomiting', 'diarrea': 'diarrhea', 'estreñimiento': 'constipation',
        'dolor de garganta': 'sore_throat', 'falta de aliento': 'shortness_breath', 'debilidad': 'weakness',

        # Hindi (Romanized - common terms for symptoms, using 'temp' to link to fever logic)
        'bukhar': 'temp', 'tapman': 'temp', 'sirdard': 'headache', 'sir dard': 'headache',
        'khansi': 'cough', 'gala dukhna': 'sore_throat', 'badan dard': 'body_ache',
        'thakan': 'fatigue', 'ulti': 'vomiting', 'dast': 'diarrhea',
        'saans lene mein takleef': 'shortness_breath', 'saans ki kami': 'shortness_breath',

        # Kannada (Romanized - common terms for symptoms, using 'temp' to link to fever logic)
        'jwara': 'temp', 'taapamana': 'temp', 'talenovu': 'headache', 'tale novu': 'headache',
        'kemmu': 'cough', 'ganta novu': 'sore_throat', 'maikai novu': 'body_ache',
        'suttike': 'fatigue', 'vanti': 'vomiting', 'bhedi': 'diarrhea',
        'usirāṭada tondare': 'shortness_breath', 'usira taqleef': 'shortness_breath',
    }

    for kw, key in keywords.items():
        if key == 'temp':
            # If the user says a fever keyword (like 'bukhar' or 'jwara') but provides no number,
            # set a default temperature value to allow the triage rules to check for fever.
            if kw in text_l and entities['temp'] is None:
                entities['temp'] = 100.4
        elif kw in text_l:
            entities[key] = 1

    return entities

# ------------------- Emergency & Disease Logic ----------------------
# (emergency_rules remains unchanged, as it only needs to check the 'e' dictionary)
def emergency_rules(utter, e):
    u = utter.lower()
    age = e.get('age', 35)
    temp = e.get('temp')
    spo2 = e.get('spo2')

    # Helper: age-aware fever emergency thresholds
    # - children under 5: fever >= 100 F -> emergency (per user request)
    # - age >=5 : fever >= 102 F -> emergency
    # Keep absolute very high fever as emergency for all (>=103.5)
    try:
        if temp is not None:
            if temp >= 103.5:
                return "Emergency"
            if age < 5 and temp >= 100:
                return "Emergency"
            if age >= 5 and temp >= 102:
                return "Emergency"
    except Exception:
        pass

    # Stroke: slurred speech OR older patient with weakness+headache
    if e.get('slurred_speech') or (e.get('weakness') and e.get('headache') and age >= 60):
        return "Stroke"

    # Heart attack: chest pain radiating to left arm/jaw in older adults
    if re.search(r'chest pain|radiating|left arm|jaw pain', u) and age >= 50:
        return "Heart Attack"

    # COVID handling
    if re.search(r'\bcovid\b|corona|tested positive', u):
        if e.get('shortness_breath') or (spo2 and spo2 < 95) or age >= 65:
            return "Emergency"
        return "COVID-19"

    # Immunosuppressed or serious infections keywords
    if re.search(r'\bhiv\b|\baids\b|immunodeficiency|cd4', u):
        return "Emergency"
    if re.search(r'\btb\b|tuberculosis', u):
        return "Emergency"

    # Pneumonia: cough + fever + shortness of breath OR low spo2
    # Be slightly more conservative for young children (use spo2 < 95 for <5)
    if ((temp and temp >= 100 and e.get('cough') and e.get('shortness_breath'))
            or (spo2 and ((age < 5 and spo2 < 95) or (age >= 5 and spo2 < 94)))):
        return "Pneumonia"

    # Dengue: fever + body ache + (rash or nausea) - children may present atypically,
    # but here we keep same logic and previously high-temp checks already handled above
    if temp and temp >= 100 and e.get('body_ache') and (e.get('rash') or e.get('nausea')):
        return "Dengue"

    # Malaria: fever with chills/sweating in endemic setting
    if temp and temp >= 100 and e.get('chills') and e.get('sweating'):
        return "Malaria"

    # Typhoid: fever + abdominal pain + (diarrhea or constipation)
    if temp and temp >= 100 and e.get('abdominal_pain') and (e.get('diarrhea') or e.get('constipation')):
        return "Typhoid"

    # Food poisoning: vomiting + diarrhea
    if e.get('vomiting') and e.get('diarrhea'):
        return "Food Poisoning"

    # Asthma exacerbation
    if e.get('wheezing') and e.get('shortness_breath'):
        return "Asthma Exacerbation"

    # COPD flare / respiratory failure
    if spo2 and spo2 < 92:
        return "COPD Flare / Respiratory Failure"

    # Glucose emergencies
    if e.get('glucose') and e.get('glucose') >= 350:
        return "Hyperglycemia"
    if e.get('glucose') and e.get('glucose') <= 60:
        return "Hypoglycemia"

    # Kidney risk
    if e.get('reduced_urine') and (e.get('diarrhea') or e.get('vomiting')):
        return "Kidney Risk"

    # Migraine
    if e.get('headache') and (e.get('throbbing') or e.get('aura') or e.get('light_sensitivity') or e.get('sound_sensitivity')):
        return "Migraine"

    # High but non-emergent fever -> Flu
    if temp and 100 <= temp < 103.5 and (e.get('body_ache') or e.get('fatigue') or e.get('cough')):
        return "Flu"

    return None

# -------------------- ANALYZE (UPDATED WITH MULTILINGUAL OUTPUT) ---------------------
@app.route('/analyze', methods=['POST'])
def analyze():
    data = request.json or {}
    utterance = data.get('utterance', '')
    e = extract_entities(utterance)

    predicted = emergency_rules(utterance, e)

    if not predicted:
        if disease_model:
            try:
                # The model requires the features it was trained on
                df = pd.DataFrame([{
                    'age': e['age'], 'temp': e['temp'] or 0,
                    'systolic': e['systolic'],
                    'glucose': e['glucose'] or 0,
                    'headache': e['headache'], 'fatigue': e['fatigue'],
                    'nausea': e['nausea'], 'cough': e['cough'],
                    'diarrhea': e['diarrhea'], 'constipation': e['constipation'],
                    'body_ache': e['body_ache']
                }])
                predicted = disease_model.predict(df)[0]
            except Exception:
                predicted = "Normal"
        else:
            predicted = "Normal"

    diag = DIAGNOSIS_MAP.get(predicted, DIAGNOSIS_MAP['Normal'])
    age_tips = get_age_based_tips(e['age'])

    # Default verbal response remains in English
    verbal = (
        f"My analysis suggests: {predicted}. {diag['advice_en']} "
        f"Additionally, here is an age-appropriate health tip: {age_tips['en']}"
    )

    # -------------------- AUTO-TRIAGE LOGGING (UPDATED FIELDS) --------------------
    triage_entry = {
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "utterance": utterance,
        "diagnosis": predicted,
        "risk": diag['level'],
        "color": diag['color'],
        # Log all language advice and tips for review
        "advice_en": diag['advice_en'],
        "advice_es": diag['advice_es'],
        "advice_hi": diag['advice_hi'],
        "advice_ka": diag['advice_ka'],
        "age_tip_en": age_tips['en'],
        "age_tip_es": age_tips['es'],
        "age_tip_hi": age_tips['hi'],
        "age_tip_ka": age_tips['ka'],
        "vitals": e
    }

    try:
        with open("triage_log.json", "a", encoding="utf-8") as f:
            f.write(json.dumps(triage_entry) + "\n")
    except Exception as ex:
        logging.warning(f"Failed to write triage log: {ex}")
    # -------------------------------------------------------------

    return jsonify({
        "prognosis": predicted,
        "level": diag['level'],
        # Multilingual Advice Messages
        "message_en": diag['advice_en'],
        "message_es": diag['advice_es'],
        "message_hi": diag['advice_hi'],
        "message_ka": diag['advice_ka'],
        "verbal": verbal,
        # Multilingual Age Tips
        "age_tip_en": age_tips['en'],
        "age_tip_es": age_tips['es'],
        "age_tip_hi": age_tips['hi'],
        "age_tip_ka": age_tips['ka'],
        "vitals": e
    })

# -------------------- LOG ENDPOINTS ---------------------
@app.route('/logs', methods=['GET'])
def logs():
    if not os.path.exists("triage_log.json"):
        return jsonify([])

    try:
        with open("triage_log.json", "r", encoding="utf-8") as f:
            return jsonify([json.loads(line) for line in f.read().splitlines()])
    except Exception as ex:
        logging.warning(f"Failed to read triage_log.json: {ex}")
        return jsonify([])

@app.route('/save_log', methods=['POST'])
def save_log():
    entry = request.json
    try:
        with open("triage_log.json", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception as ex:
        logging.warning(f"Failed to save log: {ex}")
        return jsonify({"status": "error", "message": str(ex)}), 500
    return jsonify({"status": "ok"})

@app.route('/preload', methods=['GET'])
def preload():
    if not os.path.exists("triage_log.json"):
        return jsonify([])

    try:
        with open("triage_log.json", "r", encoding="utf-8") as f:
            return jsonify([json.loads(line) for line in f.read().splitlines()])
    except Exception as ex:
        logging.warning(f"Failed to preload triage_log.json: {ex}")
        return jsonify([])

# ----------------------- FEEDBACK --------------------------
@app.route('/feedback', methods=['POST'])
def feedback():
    fb = request.json or {}
    logfile = 'feedback_log.csv'
    write_header = not os.path.exists(logfile)

    try:
        with open(logfile, "a", encoding="utf-8") as f:
            if write_header:
                f.write("utterance,predicted,corrected,confirmed,age,temp,systolic,glucose,spo2\n")

            f.write(
                f'"{fb.get("utterance","")}",{fb.get("predicted","")},{fb.get("corrected","")},'
                f'{fb.get("confirmed",True)},{fb.get("vitals",{}).get("age","")},'
                f'{fb.get("vitals",{}).get("temp","")},{fb.get("vitals",{}).get("systolic","")},'
                f'{fb.get("vitals",{}).get("glucose","")},{fb.get("vitals",{}).get("spo2","")}\n'
            )
    except Exception as ex:
        logging.warning(f"Failed to write feedback: {ex}")

    try:
        subprocess.Popen(['python', 'voicecare_training.py'])
    except Exception as e:
        logging.warning(f"Training spawn failed: {e}")

    return jsonify({"status": "ok", "message": "Feedback saved."})

# ----------------------- RUN SERVER --------------------------
if __name__ == '__main__':
    app.run(debug=True, port=5000)