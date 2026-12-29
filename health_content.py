"""First Aid guides and Bangladesh seasonal disease awareness content for UniMed."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def get_season_for_month(month: int | None = None) -> str:
    """Map calendar month (1-12) to Bangladesh health season key."""
    m = month or datetime.now().month
    if m in (11, 12, 1, 2):
        return "winter"
    if m in (3, 4, 5):
        return "summer"
    return "monsoon"


SEASONS_META: dict[str, dict[str, str]] = {
    "winter": {
        "key": "winter",
        "label": "Winter (Nov – Feb)",
        "label_bn": "শীতকাল (নভেম্বর – ফেব্রুয়ারি)",
        "headline": "Respiratory Infections, Seasonal Flu & Cold-Weather Care",
    },
    "summer": {
        "key": "summer",
        "label": "Summer (Mar – May)",
        "label_bn": "গ্রীষ্মকাল (মার্চ – মে)",
        "headline": "Heatstroke, Dehydration & Water/Foodborne Illness Alerts",
    },
    "monsoon": {
        "key": "monsoon",
        "label": "Monsoon & Post-Monsoon (Jun – Oct)",
        "label_bn": "বর্ষা ও শরৎকাল (জুন – অক্টোবর)",
        "headline": "Dengue, Mosquito-Borne Fevers & Monsoon Hygiene Alerts",
    },
}

SEASONAL_ALERTS: dict[str, list[dict[str, Any]]] = {
    "winter": [
        {
            "id": "win-flu",
            "title": "Seasonal Influenza & Common Cold",
            "title_bn": "মৌসুমি ইনফ্লুয়েঞ্জা ও সর্দি-কাশি",
            "severity": "High Alert",
            "summary": "Cold mornings and crowded classrooms/halls increase viral flu transmission across campuses.",
            "symptoms": [
                "Fever, sore throat, runny or blocked nose",
                "Dry cough, body aches, and fatigue",
            ],
            "prevention": [
                "Wear a mask in crowded lecture halls if you have cold symptoms",
                "Wash hands frequently and drink warm water",
                "Get adequate sleep and avoid sharing bottles or towels",
            ],
            "when_to_visit": "Visit your university medical center if fever lasts over 3 days or exceeds 102°F.",
        },
        {
            "id": "win-pneumonia",
            "title": "Pneumonia & Acute Respiratory Infections",
            "title_bn": "নিউমোনিয়া ও শ্বাসতন্ত্রের সংক্রমণ",
            "severity": "Seasonal Caution",
            "summary": "Untreated winter coughs and cold exposure can progress to lower respiratory infections.",
            "symptoms": [
                "High fever with chills and productive cough",
                "Chest pain while breathing or rapid/short breath",
            ],
            "prevention": [
                "Dress in warm layers during early morning and night commutes",
                "Avoid dusty campus areas or wear a protective mask",
            ],
            "when_to_visit": "Seek immediate medical assessment if you experience shortness of breath or chest tightness.",
        },
        {
            "id": "win-asthma",
            "title": "Winter Asthma & Allergy Flare-Ups",
            "title_bn": "শীতকালীন অ্যাজমা ও শ্বাসকষ্ট সতর্কতা",
            "severity": "Seasonal Caution",
            "summary": "Cold, dry air and winter fog trigger airway constriction and allergic rhinitis.",
            "symptoms": [
                "Wheezing, persistent night cough, chest tightness",
                "Sneezing fits and watery eyes in the morning",
            ],
            "prevention": [
                "Always carry your prescribed reliever inhaler (e.g., Salbutamol)",
                "Cover your nose and mouth with a scarf when stepping out into cold fog",
            ],
            "when_to_visit": "Go to the campus emergency desk immediately if your inhaler does not relieve wheezing.",
        },
        {
            "id": "win-skin",
            "title": "Winter Dehydration & Dry Skin Care",
            "title_bn": "শীতে পানিশূন্যতা ও ত্বকের সুরক্ষা",
            "severity": "Preventive Advisory",
            "summary": "People drink less water in winter, causing mild dehydration, headaches, and cracked skin.",
            "symptoms": [
                "Dry lips, flaky skin, mild afternoon headaches, dark urine",
            ],
            "prevention": [
                "Drink at least 2–2.5 liters of water daily even without feeling thirsty",
                "Use moisturizer after bathing and keep lip balm handy",
            ],
            "when_to_visit": "Consult a doctor if persistent skin rashes or eczema cracks bleed.",
        },
    ],
    "summer": [
        {
            "id": "sum-heatstroke",
            "title": "Heatstroke & Heat Exhaustion",
            "title_bn": "হিটস্ট্রোক ও অতিরিক্ত গরমে অসুস্থতা",
            "severity": "High Alert",
            "summary": "Intense midday heat on campus pathways and sports fields poses serious heatstroke risk.",
            "symptoms": [
                "Dizziness, throbbing headache, heavy sweating or hot dry skin",
                "Nausea, rapid pulse, confusion",
            ],
            "prevention": [
                "Avoid direct sun between 11:00 AM and 3:30 PM when possible",
                "Carry water with ORS/lemon-salt and wear light cotton clothes",
            ],
            "when_to_visit": "Move the person to shade, cool with wet cloths, and rush to the medical center if confused or fainting.",
        },
        {
            "id": "sum-diarrhea",
            "title": "Acute Diarrhea & Cholera Risk",
            "title_bn": "ডায়রিয়া ও পানিশূন্যতা সতর্কতা",
            "severity": "High Alert",
            "summary": "Food spoils faster in summer heat and unsafe roadside drinks trigger acute gastroenteritis.",
            "symptoms": [
                "Frequent watery stools, abdominal cramps, extreme thirst",
            ],
            "prevention": [
                "Drink only boiled or sealed safe water; avoid street ice/juices",
                "Wash hands with soap before meals and eat freshly cooked food",
            ],
            "when_to_visit": "Start Oral Saline (ORS) immediately and visit the medical center if unable to keep fluids down.",
        },
        {
            "id": "sum-typhoid",
            "title": "Typhoid & Foodborne Fever",
            "title_bn": "টাইফয়েড ও খাদ্যবাহিত জ্বর",
            "severity": "Seasonal Caution",
            "summary": "Contaminated food or water can cause prolonged step-ladder fever and weakness.",
            "symptoms": [
                "Rising fever over several days, stomach pain, loss of appetite",
            ],
            "prevention": [
                "Eat hot, hygienically prepared dining-hall meals; wash raw fruits thoroughly",
            ],
            "when_to_visit": "Get a medical checkup if fever continues beyond 48–72 hours.",
        },
    ],
    "monsoon": [
        {
            "id": "mon-dengue",
            "title": "Dengue & Chikungunya Prevention",
            "title_bn": "ডেঙ্গু ও চিকুনগুনিয়া প্রতিরোধ সতর্কতা",
            "severity": "High Alert",
            "summary": "Stagnant rainwater around halls, flowerpots, and construction sites breeds Aedes mosquitoes.",
            "symptoms": [
                "Sudden high fever, severe headache behind the eyes, joint/muscle pain",
                "Warning signs: abdominal pain, persistent vomiting, bleeding gums",
            ],
            "prevention": [
                "Empty stagnant water in dorm rooms, AC trays, and buckets every 3 days",
                "Use mosquito nets at night and repellent during daytime classes",
            ],
            "when_to_visit": "Never take NSAIDs (like Ibuprofen/Aspirin) without a test—visit your campus doctor on Day 1–2 of fever.",
        },
        {
            "id": "mon-water",
            "title": "Waterborne Diseases (Hepatitis A/E & Dysentery)",
            "title_bn": "পানিবাহিত রোগ ও জন্ডিস সতর্কতা",
            "severity": "Seasonal Caution",
            "summary": "Monsoon waterlogging increases the risk of contaminated drinking water lines.",
            "symptoms": [
                "Yellowing of eyes (jaundice), nausea, dark urine, diarrhea",
            ],
            "prevention": [
                "Boil or filter all drinking water and avoid wading barefoot in floodwater",
            ],
            "when_to_visit": "Visit the medical center promptly if you notice yellow eyes or persistent vomiting.",
        },
        {
            "id": "mon-eye",
            "title": "Conjunctivitis (Pink Eye) & Fungal Infections",
            "title_bn": "চোখ ওঠা ও বর্ষাকালীন চর্মরোগ",
            "severity": "Preventive Advisory",
            "summary": "High humidity spreads viral eye infections and fungal skin rashes quickly in hostels.",
            "symptoms": [
                "Red, itchy, watery eyes or itchy skin patches in damp areas",
            ],
            "prevention": [
                "Do not share towels, pillowcases, or eye drops; dry wet clothes completely",
            ],
            "when_to_visit": "See a campus physician for safe eye drops instead of self-medicating with steroid drops.",
        },
    ],
}

FIRST_AID_GUIDES: list[dict[str, Any]] = [
    {
        "id": "fa-bleeding",
        "title": "Cuts & Bleeding Control",
        "title_bn": "কাটা-ছেঁড়া ও রক্তপাত বন্ধ করা",
        "category": "Trauma & Wounds",
        "urgency": "Immediate Care",
        "steps": [
            "Wash your hands or wear clean gloves before touching the wound.",
            "Apply firm, steady direct pressure using clean gauze or a cloth for 5–10 minutes.",
            "Rinse minor cuts gently with clean running water and apply antiseptic.",
            "Elevate the injured limb above heart level if safe to do so.",
        ],
        "avoid": [
            "Do not apply toothpaste, turmeric, dirt, or unsterile powder to open wounds.",
            "Do not remove a deeply embedded object—stabilize around it and get emergency help.",
        ],
    },
    {
        "id": "fa-burns",
        "title": "Thermal & Scald Burns",
        "title_bn": "আগুন বা গরম পানিতে পুড়ে যাওয়া",
        "category": "Burns",
        "urgency": "Immediate Care",
        "steps": [
            "Hold the burned area under cool (not ice-cold) running tap water for 15–20 minutes.",
            "Gently remove tight rings, watches, or belts near the burn before swelling starts.",
            "Cover loosely with a clean, non-stick sterile dressing or cling film.",
        ],
        "avoid": [
            "Never apply ice, butter, oil, toothpaste, or ink onto a burn.",
            "Never pop burn blisters—they protect against infection.",
        ],
    },
    {
        "id": "fa-fainting",
        "title": "Fainting & Sudden Collapse",
        "title_bn": "হঠাৎ অজ্ঞান হয়ে যাওয়া",
        "category": "Circulation & Neuro",
        "urgency": "Urgent",
        "steps": [
            "Lay the person flat on their back in a safe, airy space and loosen tight collars.",
            "Raise their legs about 12 inches (30 cm) to restore blood flow to the brain.",
            "If breathing normally and unconscious, place them gently in the recovery (side) position.",
            "Call campus emergency / ambulance if they do not wake up within 1–2 minutes.",
        ],
        "avoid": [
            "Do not crowd around the person or block fresh airflow.",
            "Never force water or food into an unconscious person's mouth.",
        ],
    },
    {
        "id": "fa-ors",
        "title": "Dehydration & ORS Preparation",
        "title_bn": "পানিশূন্যতা ও খাবার স্যালাইন (ORS)",
        "category": "Hydration",
        "urgency": "Essential Care",
        "steps": [
            "Dissolve 1 full packet of standard Oral Saline (ORS) in exactly 500 ml (half liter) of clean, safe drinking water.",
            "Give small, frequent sips—especially after every loose stool or vomiting episode.",
            "Discard unused prepared ORS solution after 24 hours.",
        ],
        "avoid": [
            "Do not boil ORS water after mixing the powder, and do not mix ORS with milk or juice.",
            "Do not split one packet into partial cups—incorrect concentration reduces effectiveness.",
        ],
    },
    {
        "id": "fa-fracture",
        "title": "Sprains & Suspected Fractures",
        "title_bn": "হাড় ভাঙা বা মচকে যাওয়া",
        "category": "Orthopedic",
        "urgency": "Urgent",
        "steps": [
            "Keep the injured limb completely still and support it in the position found.",
            "Apply a wrapped cold pack or ice towel for 15 minutes to reduce swelling (for sprains).",
            "Use a simple splint (folded cardboard/magazine + cloth) if transport to the medical center is needed.",
        ],
        "avoid": [
            "Never try to pull, massage, or force a deformed bone back into place.",
        ],
    },
    {
        "id": "fa-choking",
        "title": "Choking Emergency (Adult)",
        "title_bn": "গলায় কিছু আটকে শ্বাসরোধ হওয়া",
        "category": "Airway Emergency",
        "urgency": "Critical",
        "steps": [
            "Ask 'Are you choking?'—if the person cannot cough or speak, act immediately.",
            "Deliver 5 firm back blows between the shoulder blades using the heel of your hand.",
            "If still blocked, perform 5 abdominal thrusts (Heimlich maneuver) inward and upward above the navel.",
            "Alternate 5 back blows and 5 abdominal thrusts while calling emergency services.",
        ],
        "avoid": [
            "Do not slap the back if the person is coughing forcefully—let them try to cough it out.",
        ],
    },
    {
        "id": "fa-bite",
        "title": "Insect Stings & Snakebite First Aid",
        "title_bn": "পোকামাকড় ও সাপে কাটার প্রাথমিক করণীয়",
        "category": "Environmental",
        "urgency": "Critical (Snakebite)",
        "steps": [
            "For insect stings: scrape out any stinger gently, wash with soap and water, and apply a cold compress.",
            "For snakebite: keep the victim calm and completely still, immobilize the limb below heart level, and rush immediately to a hospital with antivenom.",
        ],
        "avoid": [
            "For snakebite: NEVER cut the wound, suck out venom, tie a tight tourniquet, or waste time with traditional remedies.",
        ],
    },
]
