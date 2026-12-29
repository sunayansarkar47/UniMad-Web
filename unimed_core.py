"""Core backend logic, SQLite persistence, and HTTP handler for UniMed."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import mimetypes
import os
import random
import re
import secrets
import smtplib
import sqlite3
import string
import sys
import time
from contextlib import contextmanager
from email.message import EmailMessage
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qs, urlparse
import urllib.request

from bd_universities import BANGLADESH_UNIVERSITIES
from health_content import FIRST_AID_GUIDES, SEASONAL_ALERTS, SEASONS_META, get_season_for_month
from supabase_store import SupabaseError, SupabaseStore, is_supabase_configured

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
DB_PATH = Path("/tmp/unimed.db") if IS_VERCEL else (BASE_DIR / "unimed.db")
DEFAULT_SENDER_EMAIL = "xrainbow47@gmail.com"
DEFAULT_ADMIN_PASSCODE = "UNIMED-CHIEF-2026"
OTP_TTL_SECONDS = 600
SESSION_TTL_SECONDS = 60 * 60 * 12

NATIONAL_EMERGENCY_HOTLINES: list[dict[str, str]] = [
    {"name": "Bangladesh National Emergency Service", "kind": "National Emergency", "phone": "999", "availability": "24/7 Toll-Free Nationwide", "address": "Police, Ambulance & Fire Dispatch"},
    {"name": "Shastho Batayon (DGHS Health Line)", "kind": "Health Helpline", "phone": "16263", "availability": "24/7 Doctor Consultation & Ambulance", "address": "Directorate General of Health Services"},
    {"name": "Bangladesh Fire Service & Civil Defence", "kind": "Fire & Rescue", "phone": "16163", "availability": "24/7 Emergency Rescue", "address": "Fire & Ambulance Support Nationwide"},
    {"name": "National Helpline for Women & Children", "kind": "Safety Helpline", "phone": "109", "availability": "24/7 Confidential Support", "address": "Ministry of Women & Children Affairs"},
    {"name": "IEDCR Outbreak & Disease Control", "kind": "Health Helpline", "phone": "10655", "availability": "24/7 Epidemic & Dengue Info", "address": "Mohakhali, Dhaka"},
    {"name": "Red Crescent Emergency Blood & Ambulance", "kind": "Ambulance", "phone": "+880-2-49354246", "availability": "24/7 Blood Bank & Ambulance", "address": "BDRCS, Dhaka & District Units"},
]

HEALTH_KNOWLEDGE_BASE: list[dict[str, Any]] = [
    {
        "keywords": ["dengue", "ডেঙ্গু", "platelet", "mosquito", "মশা", "rash"],
        "title": "Dengue Fever Guidance (ডেঙ্গু সতর্কতা)",
        "reply": (
            "Dengue symptoms include sudden high fever, severe headache, pain behind the eyes, body/joint aches, and skin rash.\n"
            "• Immediate care: Rest completely, drink plenty of fluids (ORS, coconut water, soup), and use ONLY Paracetamol (Napa) for fever.\n"
            "• AVOID Aspirin, Ibuprofen, Naproxen, or NSAID painkillers (they increase bleeding risk).\n"
            "• Warning signs (go to hospital immediately): Severe abdominal pain, persistent vomiting, gum/nose bleeding, or extreme weakness."
        ),
        "actions": [{"label": "Open First Aid & Alerts", "tab": "general"}, {"label": "Book Doctor", "tab": "appointments"}],
    },
    {
        "keywords": ["fever", "জ্বর", "jor", "temperature", "chills", "shivering"],
        "title": "Fever Management (জ্বর হলে করণীয়)",
        "reply": (
            "For mild-to-moderate fever:\n"
            "• Stay hydrated with water, ORS, or warm soup, and get full rest.\n"
            "• Use a lukewarm (not ice-cold) wet cloth sponge on forehead and armpits.\n"
            "• Paracetamol (500mg) can reduce fever if advised; avoid self-medicating antibiotics.\n"
            "• Visit your campus medical center if fever exceeds 102°F (39°C), lasts over 48 hours, or comes with rash/severe headache."
        ),
        "actions": [{"label": "Book Doctor", "tab": "appointments"}, {"label": "Open First Aid", "tab": "general"}],
    },
    {
        "keywords": ["headache", "migraine", "মাথাব্যথা", "matha", "mathabyatha"],
        "title": "Headache & Migraine Relief (মাথাব্যথা)",
        "reply": (
            "Common campus causes are dehydration, screen strain, lack of sleep, or skipped meals:\n"
            "• Drink 1–2 glasses of water and rest in a quiet, dim room away from screens.\n"
            "• Apply a cool compress on the forehead or warm compress on a stiff neck.\n"
            "• Seek immediate medical care if headache is sudden & thunderclap-like, follows a head injury, or occurs with stiff neck/blurred vision."
        ),
        "actions": [{"label": "Book Doctor", "tab": "appointments"}],
    },
    {
        "keywords": ["gastric", "acidity", "gas", "গ্যাস্ট্রিক", "পেট ব্যথা", "stomach", "ulcer", "heartburn", "indigestion"],
        "title": "Gastric / Acidity Care (গ্যাস্ট্রিক ও অ্যাসিডিটি)",
        "reply": (
            "For acidity or gastric discomfort:\n"
            "• Avoid oily, spicy, or fried canteen food, caffeine, and skipping meals.\n"
            "• Sip plain water slowly and avoid lying flat immediately after eating.\n"
            "• Campus pharmacies usually stock Omeprazole (Seclo) / Esomeprazole (Sergel) — consult the campus doctor if pain is sharp or persistent."
        ),
        "actions": [{"label": "Check Medicine", "tab": "medicines"}, {"label": "Book Doctor", "tab": "appointments"}],
    },
    {
        "keywords": ["diarrhea", "loose motion", "ডায়রিয়া", "পাতলা পায়খানা", "pet kharap", "food poison", "vomit", "বমি", "ors", "saline"],
        "title": "Diarrhea & Food Poisoning (ডায়রিয়া ও ফুড পয়জনিং)",
        "reply": (
            "Dehydration is the biggest risk — act fast:\n"
            "• Mix 1 packet of Orsaline-N (ORS) in 500ml of safe boiled/filtered water and sip after every loose stool.\n"
            "• Eat light bland food (soft rice, banana, toast) and avoid dairy/spicy/street food.\n"
            "• Visit the medical center immediately if you cannot keep fluids down, have blood in stool, high fever, or dizziness."
        ),
        "actions": [{"label": "Open First Aid", "tab": "general"}, {"label": "Check Medicine", "tab": "medicines"}],
    },
    {
        "keywords": ["cold", "cough", "flu", "সর্দি", "কাশি", "sordi", "kashi", "sore throat", "গলা ব্যথা", "runny nose"],
        "title": "Cold, Cough & Sore Throat (সর্দি-কাশি ও গলা ব্যথা)",
        "reply": (
            "For seasonal cold, cough, or sore throat:\n"
            "• Gargle with warm salt water 2–3 times daily and drink warm water/ginger tea with honey.\n"
            "• Wear a mask in classrooms/halls to avoid spreading infection and wash hands often.\n"
            "• See a doctor if you have chest pain, shortness of breath, wheezing, or fever lasting more than 3 days."
        ),
        "actions": [{"label": "Book Doctor", "tab": "appointments"}, {"label": "Seasonal Alerts", "tab": "general"}],
    },
    {
        "keywords": ["burn", "পুড়ে", "pure", "pora", "agun", "scald", "boiling"],
        "title": "Burn First Aid (পুড়ে গেলে প্রাথমিক চিকিৎসা)",
        "reply": (
            "For minor burns:\n"
            "• Hold the burned area under cool (not ice-cold) running tap water for 15–20 minutes immediately.\n"
            "• Remove rings/watches gently before swelling starts and cover loosely with sterile gauze.\n"
            "• NEVER apply toothpaste, ice, butter, oil, or raw egg — they trap heat and cause infection.\n"
            "• For large, deep, facial, chemical, or electrical burns, call 999 or rush to DMCH Burn Unit immediately."
        ),
        "actions": [{"label": "Open First Aid", "tab": "general"}, {"label": "Emergency 999", "tab": "emergency"}],
    },
    {
        "keywords": ["bleed", "cut", "wound", "রক্ত", "rokto", "কেটে", "kete", "injury", "accident"],
        "title": "Cuts & Bleeding Control (কেটে গেলে বা রক্তপাত হলে)",
        "reply": (
            "To control bleeding safely:\n"
            "• Apply firm, continuous direct pressure with a clean cloth or sterile gauze for 10–15 minutes.\n"
            "• Elevate the injured limb above heart level if possible.\n"
            "• Once stopped, rinse gently with clean water, apply antiseptic (Savlon), and bandage cleanly.\n"
            "• If bleeding doesn't stop or the wound is deep/dirty (rusty metal), visit the medical center immediately for stitches/tetanus shot."
        ),
        "actions": [{"label": "Open First Aid", "tab": "general"}, {"label": "Emergency Directory", "tab": "emergency"}],
    },
    {
        "keywords": ["asthma", "breathing", "শ্বাসকষ্ট", "shashkosto", "hapani", "inhaler", "wheez", "shortness of breath"],
        "title": "Asthma & Breathing Difficulty (শ্বাসকষ্ট)",
        "reply": (
            "If experiencing breathing difficulty or an asthma flare:\n"
            "• Sit upright calmly (do NOT lie flat), loosen tight clothing, and take your prescribed reliever inhaler (Salbutamol/Ventolin).\n"
            "• Move away from dust, smoke, or strong fumes.\n"
            "• If lips/fingernails turn bluish or breathing doesn't improve after inhaler use, call 999 or your campus emergency desk immediately!"
        ),
        "actions": [{"label": "Emergency Directory", "tab": "emergency"}, {"label": "Book Doctor", "tab": "appointments"}],
    },
    {
        "keywords": ["stress", "anxiety", "depression", "exam", "sleep", "insomnia", "ঘুম", "ghum", "মানসিক", "mental", "panic"],
        "title": "Student Mental Health, Exam Stress & Sleep",
        "reply": (
            "University exams and deadlines can feel overwhelming — you are not alone:\n"
            "• Try 4-7-8 breathing (inhale 4s, hold 7s, exhale 8s) for 2 minutes to calm sudden anxiety.\n"
            "• Maintain a consistent sleep schedule (7–8 hours), limit late-night caffeine, and take 10-minute breaks every hour.\n"
            "• Talk to a campus physician or university counseling unit — confidential support is available."
        ),
        "actions": [{"label": "Book Consultation", "tab": "appointments"}],
    },
    {
        "keywords": ["dog", "cat", "bite", "rabies", "কুকুর", "kukur", "বিড়াল", "biral", "কামড়", "kamor", "scratch", "animal"],
        "title": "Animal Bite / Rabies First Aid (কুকুর বা বিড়ালের কামড়)",
        "reply": (
            "Treat ANY dog, cat, or stray animal bite/scratch seriously:\n"
            "• Immediately wash the wound thoroughly with soap and running water for at least 15 minutes.\n"
            "• Apply antiseptic (Povidone-iodine / Savlon) and DO NOT tightly stitch or cover with herbal pastes.\n"
            "• Visit your medical center or nearest hospital the SAME DAY for Rabies vaccination (PEP) & tetanus evaluation."
        ),
        "actions": [{"label": "Emergency Directory", "tab": "emergency"}, {"label": "Book Doctor", "tab": "appointments"}],
    },
    {
        "keywords": ["sprain", "twist", "মচকে", "ankle", "football", "cricket", "sports", "swelling"],
        "title": "Sprain & Sports Injury (মচকে গেলে — R.I.C.E.)",
        "reply": (
            "Follow the R.I.C.E. method for sprains:\n"
            "• Rest: Stop putting weight on the injured joint.\n"
            "• Ice: Apply a cloth-wrapped ice pack for 15–20 minutes every 2–3 hours.\n"
            "• Compression: Wrap gently with an elastic bandage (not too tight).\n"
            "• Elevation: Keep the limb raised above heart level. Visit a doctor if you cannot walk or hear a pop."
        ),
        "actions": [{"label": "Book Doctor", "tab": "appointments"}],
    },
    {
        "keywords": ["heatstroke", "heat", "হিটস্ট্রোক", "গরম", "gorom", "faint", "অজ্ঞান", "oggyan", "dizzy", "dehydrat"],
        "title": "Heatstroke & Fainting (হিটস্ট্রোক ও অজ্ঞান হয়ে গেলে)",
        "reply": (
            "If someone feels faint or has heat exhaustion:\n"
            "• Move them to shade/AC immediately, loosen tight clothing, and lay them flat with legs slightly elevated.\n"
            "• Cool the body with wet cloths on neck, armpits, and forehead; give sips of ORS/water ONLY if fully conscious.\n"
            "• If unconscious, confused, or skin is hot & dry, call 999 immediately!"
        ),
        "actions": [{"label": "Emergency 999", "tab": "emergency"}, {"label": "Open First Aid", "tab": "general"}],
    },
]


def _try_optional_llm_reply(message: str, context_summary: str) -> str | None:
    """Use Gemini API if GEMINI_API_KEY is configured in environment; otherwise return None."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
        system_prompt = (
            "You are UniMed Smart Assistant, a helpful, accurate, and friendly digital healthcare assistant "
            "for Bangladeshi university students, teachers, and staff. Reply concisely in the same language "
            "the user used (English, Bangla, or Banglish). Use the live campus context below when relevant. "
            "Never invent medicine stock if the user is not logged into that university. Always advise consulting "
            "a doctor or calling 999 for serious emergencies.\n\n"
            f"Live Campus Context:\n{context_summary}"
        )
        payload = json.dumps(
            {
                "contents": [{"role": "user", "parts": [{"text": f"{system_prompt}\n\nUser Question: {message}"}]}],
                "generationConfig": {"temperature": 0.4, "maxOutputTokens": 350},
            }
        ).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except Exception:
        return None


def _build_smart_assistant_reply(
    conn: sqlite3.Connection,
    message: str,
    uni_id: int,
    user_session: dict[str, Any] | None,
    admin_session: dict[str, Any] | None,
) -> dict[str, Any]:
    """Answer any campus healthcare, university, medicine, appointment, or general health question."""
    raw = message.strip()
    q = raw.lower()
    active_identity = admin_session or user_session
    is_logged_in = bool(active_identity)
    user_uni_id = active_identity.get("university_id") if active_identity else None
    is_own_uni = bool(user_uni_id is not None and int(user_uni_id) == int(uni_id))

    uni_row = conn.execute("SELECT * FROM universities WHERE id = ?", (uni_id,)).fetchone()
    uni = dict(uni_row) if uni_row else {"id": uni_id, "code": "DU", "name": "University", "medical_center_name": "Medical Center", "hotline": "999", "hours": "8:30 AM - 8:00 PM", "email": "", "city": "Bangladesh"}
    if uni_row:
        _ensure_university_defaults(conn, uni_row)

    staff = [dict(r) for r in conn.execute("SELECT * FROM staff WHERE university_id = ? ORDER BY id", (uni_id,)).fetchall()]
    emergencies = [dict(r) for r in conn.execute("SELECT * FROM emergencies WHERE university_id = ? ORDER BY kind, name", (uni_id,)).fetchall()]
    meds = (
        [dict(r, status=stock_status(r["quantity"])) for r in conn.execute("SELECT * FROM medicines WHERE university_id = ? ORDER BY name", (uni_id,)).fetchall()]
        if is_own_uni
        else []
    )
    services = (
        [dict(r) for r in conn.execute("SELECT * FROM services WHERE university_id = ? ORDER BY is_veterinary, name", (uni_id,)).fetchall()]
        if is_logged_in
        else []
    )

    # 1. Appointment Token lookup (e.g., UM-DU-1001)
    token_match = re.search(r"UM-[A-Z0-9-]+", raw, flags=re.IGNORECASE)
    if token_match:
        tok = token_match.group(0).upper()
        row = conn.execute(
            """
            SELECT a.*, u.code AS university_code, s.name AS doctor_name, s.room AS doctor_room
            FROM appointments a
            JOIN universities u ON u.id = a.university_id
            JOIN staff s ON s.id = a.staff_id
            WHERE UPPER(a.token) = ?
            LIMIT 1
            """,
            (tok,),
        ).fetchone()
        if row:
            return {
                "reply": (
                    f"Appointment Found ({row['token']}):\n"
                    f"• Patient: {row['patient_name']} ({row['user_type']})\n"
                    f"• Doctor: {row['doctor_name']} ({row['doctor_room']})\n"
                    f"• Schedule: {row['appointment_date']} at {row['time_slot']}\n"
                    f"• Status: {row['status']}"
                ),
                "actions": [{"label": "Open Appointments", "tab": "appointments"}],
            }
        return {
            "reply": f"No appointment found for token {tok}. Please double-check the token code or check the Appointments tab.",
            "actions": [{"label": "Track Appointment", "tab": "appointments"}],
        }

    # 2. Emergency / Ambulance / 999 / 16263
    if re.search(r"(emerg|ambul|999|16263|urgent|accident|joruri|জরুরি|অ্যাম্বুলেন্স|hospital|হাসপাতাল)", q):
        lines = [
            f"Emergency Contacts for {uni['name']} ({uni['code']}):",
            "• National Emergency: 999 (24/7 Police, Fire & Ambulance)",
            "• Shastho Batayon (24/7 Doctor Line): 16263",
            f"• Campus Medical Hotline: {uni['hotline']} ({uni['hours']})",
        ]
        for em in emergencies[:2]:
            lines.append(f"• {em['name']}: {em['phone']} ({em['availability']})")
        clean_campus = re.sub(r"[^\d+]", "", str(uni["hotline"]))
        actions = [{"label": "Call 999", "href": "tel:999"}]
        if clean_campus:
            actions.append({"label": f"Call {uni['code']} Hotline", "href": f"tel:{clean_campus}"})
        actions.append({"label": "Full Emergency Directory", "tab": "emergency"})
        return {"reply": "\n".join(lines), "actions": actions}

    # 3. Cross-University Lookup (e.g., "BUET hotline", "NSU hours", "veterinary university")
    if re.search(r"(veterinary|vet|পশু|প্রাণী)", q) and not re.search(r"(fee|service)", q):
        vet_unis = conn.execute("SELECT code, name, city, hotline FROM universities WHERE has_veterinary = 1 ORDER BY name LIMIT 8").fetchall()
        lines = ["Universities with Campus Veterinary Services:"] + [
            f"• {u['name']} ({u['code']}, {u['city']}) — Hotline: {u['hotline']}" for u in vet_unis
        ]
        return {"reply": "\n".join(lines), "actions": [{"label": "View Services", "tab": "services"}]}

    all_unis = conn.execute("SELECT id, code, name, city, medical_center_name, hotline, email, hours FROM universities").fetchall()
    mentioned_uni = None
    for u in all_unis:
        code_l = u["code"].lower()
        name_l = u["name"].lower()
        if (len(code_l) >= 2 and re.search(rf"\b{re.escape(code_l)}\b", q)) or (len(name_l) > 6 and name_l in q):
            mentioned_uni = dict(u)
            break
    if mentioned_uni and re.search(r"(hotline|phone|number|call|email|hours|time|open|close|kothay|location|address|কোথায়|নাম্বার|হটলাইন|সময়)", q):
        clean_num = re.sub(r"[^\d+]", "", str(mentioned_uni["hotline"]))
        return {
            "reply": (
                f"{mentioned_uni['name']} ({mentioned_uni['code']}):\n"
                f"• Medical Center: {mentioned_uni['medical_center_name']}\n"
                f"• Location: {mentioned_uni['city']}\n"
                f"• Hours: {mentioned_uni['hours']}\n"
                f"• Hotline: {mentioned_uni['hotline']}\n"
                f"• Email: {mentioned_uni['email']}"
            ),
            "actions": [
                {"label": f"Call {mentioned_uni['code']}", "href": f"tel:{clean_num}"},
                {"label": "Emergency Directory", "tab": "emergency"},
            ],
        }

    # 4. Doctors & Staff queries
    if re.search(r"(doctor|daktar|ডাক্তার|duty|staff|specialist|nurse|dentist|dental|gyne|ke ache|কে আছে|available)", q) and not re.search(r"(medicine|oshudh|ওষুধ|pharmacy|stock)", q):
        on_duty = [s for s in staff if s["status"] == "On Duty"]
        # Filter by specialty keyword if mentioned
        spec_hits = [s for s in staff if any(w in f"{s['name']} {s['role']} {s['specialization']}".lower() for w in q.split() if len(w) > 3)]
        chosen = spec_hits or on_duty or staff[:4]
        lines = [f"Medical Staff at {uni['medical_center_name']} ({uni['code']}):"]
        for s in chosen[:5]:
            lines.append(f"• {s['name']} ({s['specialization']}) — {s['status']} | {s['room']} | {s['schedule']}")
        return {
            "reply": "\n".join(lines),
            "actions": [{"label": "View All Doctors", "tab": "doctors"}, {"label": "Book Appointment", "tab": "appointments"}],
        }

    # 5. Medicine & Pharmacy queries (Strictly respects Own-University Login Privacy!)
    if re.search(r"(medicine|oshudh|ওষুধ|pharmacy|ফার্মেসি|stock|স্টক|napa|নাপা|paracetamol|seclo|sergel|ors|saline|alatrol|fexo|azith|monas|ceevit|savlon|burnol|inhaler|tablet)", q):
        if not is_logged_in:
            return {
                "reply": "Campus pharmacy medicine stock is private to each university. Please login with your university account to check medicine availability for your own campus.",
                "actions": [{"label": "Login Now", "openLogin": "user"}],
            }
        if not is_own_uni:
            return {
                "reply": f"You are logged into {active_identity.get('university_name')}. For campus privacy, you can only view pharmacy stock for your own university.",
                "actions": [{"label": "Check My University Medicine", "tab": "medicines"}],
            }
        matched = [
            m for m in meds
            if any(w in f"{m['name']} {m['generic_name']} {m['category']}".lower() for w in q.split() if len(w) > 2)
        ]
        show = matched if matched else [m for m in meds if m["status"] != "Out of Stock"][:6]
        lines = [f"{uni['code']} Campus Pharmacy Stock ({len(meds)} medicines tracked):"]
        for m in show[:6]:
            fee_txt = f"৳{int(m['fee_bdt'])}" if m["fee_bdt"] > 0 else "Free"
            lines.append(f"• {m['name']} ({m['generic_name']}): {m['quantity']} {m['unit']} — {m['status']} ({fee_txt})")
        return {"reply": "\n".join(lines), "actions": [{"label": "Open Check Medicine", "tab": "medicines"}]}

    # 6. Services & Fees queries (Respects Login Gate!)
    if re.search(r"(fee|cost|taka|টাকা|koto|কত|price|service|সার্ভিস|test|x-ray|ecg|cbc|blood test|dental)", q):
        if not is_logged_in:
            return {
                "reply": "Please login with your university account to view Medical & Veterinary Services and Fee Schedules.",
                "actions": [{"label": "Login Now", "openLogin": "user"}],
            }
        lines = [f"Services & Fees at {uni['code']}:"]
        for srv in services[:6]:
            st_fee = f"৳{int(srv['fee_student_bdt'])}" if srv["fee_student_bdt"] > 0 else "Free"
            sf_fee = f"৳{int(srv['fee_staff_bdt'])}" if srv["fee_staff_bdt"] > 0 else "Free"
            lines.append(f"• {srv['name']} ({srv['category']}): Student {st_fee} | Staff {sf_fee}")
        return {"reply": "\n".join(lines), "actions": [{"label": "View All Services", "tab": "services"}]}

    # 7. Appointment / Booking / Serial queries
    if re.search(r"(book|appoint|অ্যাপয়েন্টমেন্ট|serial|সিরিয়াল|slot|visit|token)", q):
        if not is_logged_in:
            return {
                "reply": "To book an appointment, please login to your own university account first. Once logged in, you can book a slot and get an instant token (e.g., UM-DU-XXXX).",
                "actions": [{"label": "Login to Book", "openLogin": "user"}],
            }
        return {
            "reply": f"You can book an online appointment at {active_identity.get('university_name')} Medical Center right now and receive an instant queue token!",
            "actions": [{"label": "Book Appointment Now", "tab": "appointments"}],
        }

    # 8. Login / Admin / Theme / How-to Platform Questions
    if re.search(r"(admin|chief|প্রধান|dashboard|login|লগইন|otp|passcode|password|register|theme|dark|light)", q):
        if re.search(r"(admin|chief|প্রধান|dashboard|passcode)", q):
            return {
                "reply": (
                    "Medical Center Chief (Admin) Login:\n"
                    "• Open the 'Admin Dashboard' tab or click 'Login' → 'Medical Center Chief'.\n"
                    "• Select your university, enter your Chief Name, Official Email, and Chief Passcode.\n"
                    "• Once logged in, you can update your university's medical center info, doctors, duty schedules, medicine stock, services, and emergency hotlines."
                ),
                "actions": [{"label": "Open Admin Dashboard", "tab": "admin"}, {"label": "Chief Login", "openLogin": "admin"}],
            }
        if re.search(r"(theme|dark|light|color)", q):
            return {
                "reply": "You can switch between Dark Mode and Light Mode anytime using the Light/Dark toggle button in the top-right corner of the header!",
                "actions": [],
            }
        return {
            "reply": (
                "UniMed has 2 login options:\n"
                "1. General User Login (Students, Teachers, Officers, Staff): Verify with your University, Real ID, and 6-digit Email OTP.\n"
                "2. Medical Center Chief Login: For university medical center heads to manage their own campus data."
            ),
            "actions": [{"label": "Open Login Portal", "openLogin": "user"}],
        }

    # 9. Built-in Clinical / Health / Symptom / First Aid Knowledge Base (Bangla + English + Banglish)
    for topic in HEALTH_KNOWLEDGE_BASE:
        if any(kw in q for kw in topic["keywords"]):
            return {
                "reply": f"{topic['title']}\n{topic['reply']}",
                "actions": topic.get("actions", []),
            }

    # 10. Seasonal Health Alerts query
    if re.search(r"(season|winter|summer|monsoon|শীত|গ্রীষ্ম|বর্ষা|weather|alert|awareness)", q):
        season_key = get_season_for_month()
        meta = SEASONS_META[season_key]
        alerts = SEASONAL_ALERTS[season_key]
        lines = [f"Current Bangladesh Health Season — {meta['label']} ({meta['label_bn']}): {meta['headline']}"]
        for a in alerts[:3]:
            lines.append(f"• {a['title']} ({a['severity']}): {a['summary']}")
        return {
            "reply": "\n".join(lines),
            "actions": [{"label": "Open General Health & First Aid", "tab": "general"}],
        }

    # 11. Optional Live Gemini LLM fallback (if GEMINI_API_KEY is set in .env)
    context_summary = (
        f"Selected University: {uni['name']} ({uni['code']}), Medical Center: {uni['medical_center_name']}, "
        f"Hours: {uni['hours']}, Hotline: {uni['hotline']}, City: {uni['city']}. "
        f"On-duty staff count: {len([s for s in staff if s['status'] == 'On Duty'])}. "
        f"User logged in: {is_logged_in}."
    )
    llm_text = _try_optional_llm_reply(raw, context_summary)
    if llm_text:
        return {"reply": llm_text, "actions": [{"label": "Book Doctor", "tab": "appointments"}]}

    # 12. Friendly Smart Greeting / General Catch-All
    if re.search(r"^(hi|hello|hey|salam|assalam|হ্যালো|সালাম|কেমন|help|সাহায্য)", q):
        return {
            "reply": (
                f"Assalamu Alaikum! 👋 I am the UniMed Smart Assistant for {uni['name']} ({uni['code']}).\n"
                "Ask me anything in English, বাংলা, or Banglish:\n"
                "• Doctors on duty or specialist schedules\n"
                "• Symptoms & First Aid (fever, dengue, gastric, burns, cuts, headache, asthma, stress)\n"
                "• Your university's pharmacy stock & service fees\n"
                "• Any Bangladeshi university's medical hotline or 999 / 16263\n"
                "• Track appointment tokens (e.g., UM-DU-1001)"
            ),
            "actions": [
                {"label": "Doctors On Duty", "tab": "doctors"},
                {"label": "Emergency 999", "tab": "emergency"},
            ],
        }

    return {
        "reply": (
            f"Thanks for asking! For '{raw}', here's how UniMed can help you at {uni['code']}:\n"
            f"• Campus Medical Hotline: {uni['hotline']} ({uni['hours']})\n"
            "• For any medical symptom or health advice, try mentioning your symptom (e.g., fever, dengue, headache, gastric, burn, cold, allergy, stress) or book a campus doctor.\n"
            "• For 24/7 doctor phone advice anywhere in Bangladesh, call Shastho Batayon 16263 (or 999 in an emergency)."
        ),
        "actions": [
            {"label": "Book Campus Doctor", "tab": "appointments"},
            {"label": "Call 16263 Health Line", "href": "tel:16263"},
            {"label": "First Aid & Alerts", "tab": "general"},
        ],
    }


def _load_local_env() -> None:
    """Load key=value pairs from .env if present (never overriding real env vars)."""
    env_file = BASE_DIR / ".env"
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_local_env()
_RUNTIME_FALLBACK_SECRET = secrets.token_hex(32)


def _auth_secret() -> bytes:
    """Return signing key for OTP challenge and session tokens."""
    secret = os.environ.get("UNIMED_AUTH_SECRET") or os.environ.get("SMTP_APP_PASSWORD") or _RUNTIME_FALLBACK_SECRET
    return secret.encode("utf-8")


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(token: str) -> bytes:
    padding = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode((token + padding).encode("ascii"))


def sign_payload(payload: dict[str, Any]) -> str:
    """Create an HMAC-SHA256 signed token."""
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = hmac.new(_auth_secret(), raw, hashlib.sha256).digest()
    return f"{_b64u_encode(raw)}.{_b64u_encode(sig)}"


def verify_signed_payload(token: str) -> dict[str, Any] | None:
    """Verify HMAC signature and expiration timestamp of a signed token."""
    try:
        raw_part, sig_part = token.split(".", 1)
        raw = _b64u_decode(raw_part)
        sig = _b64u_decode(sig_part)
        expected = hmac.new(_auth_secret(), raw, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(raw.decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection, committing on success and always closing it."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create database tables and populate realistic Bangladeshi university seed data."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS universities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                type TEXT NOT NULL CHECK (type IN ('Public', 'Private')),
                city TEXT NOT NULL,
                medical_center_name TEXT NOT NULL,
                hotline TEXT NOT NULL,
                email TEXT NOT NULL,
                has_veterinary INTEGER NOT NULL DEFAULT 0,
                hours TEXT NOT NULL DEFAULT '8:00 AM - 10:00 PM'
            );

            CREATE TABLE IF NOT EXISTS staff (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                university_id INTEGER NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                specialization TEXT NOT NULL,
                schedule TEXT NOT NULL,
                room TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('On Duty', 'In Consultation', 'Off Duty'))
            );

            CREATE TABLE IF NOT EXISTS medicines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                university_id INTEGER NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                generic_name TEXT NOT NULL,
                category TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                unit TEXT NOT NULL,
                fee_bdt REAL NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                university_id INTEGER NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                is_veterinary INTEGER NOT NULL DEFAULT 0,
                fee_student_bdt REAL NOT NULL DEFAULT 0,
                fee_staff_bdt REAL NOT NULL DEFAULT 0,
                description TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token TEXT NOT NULL UNIQUE,
                university_id INTEGER NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
                staff_id INTEGER NOT NULL REFERENCES staff(id) ON DELETE CASCADE,
                patient_name TEXT NOT NULL,
                university_member_id TEXT NOT NULL,
                user_type TEXT NOT NULL,
                phone TEXT NOT NULL,
                appointment_date TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (status IN ('Pending', 'Confirmed', 'Completed', 'Cancelled')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS emergencies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                university_id INTEGER NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('Ambulance', 'Hospital', 'Campus Emergency')),
                phone TEXT NOT NULL,
                distance TEXT NOT NULL,
                address TEXT NOT NULL,
                availability TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS otp_verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL,
                university_name TEXT NOT NULL,
                member_id TEXT NOT NULL,
                otp_hash TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                verified INTEGER NOT NULL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        conn.executemany(
            """
            INSERT OR IGNORE INTO universities (code, name, type, city, medical_center_name, hotline, email, has_veterinary, hours)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            BANGLADESH_UNIVERSITIES,
        )

        existing_staff = conn.execute("SELECT COUNT(*) FROM staff").fetchone()[0]
        if existing_staff == 0:
            _seed_data(conn)


def _ensure_university_defaults(conn: sqlite3.Connection, uni: sqlite3.Row) -> None:
    """Lazily populate default medical center records for any university without custom rows yet."""
    uni_id = uni["id"]
    if conn.execute("SELECT COUNT(*) FROM staff WHERE university_id = ?", (uni_id,)).fetchone()[0] > 0:
        return

    code = uni["code"]
    city = uni["city"]
    hotline = uni["hotline"]
    has_vet = bool(uni["has_veterinary"])

    starter_staff = [
        (uni_id, f"Dr. Chief Medical Officer ({code})", "Chief Medical Officer", "General & Primary Medicine", "Sun-Thu, 9:00 AM - 3:00 PM", "Medical Room 101", "On Duty"),
        (uni_id, f"Senior Staff Nurse ({code})", "Senior Staff Nurse", "First Aid & Triage", "Sun-Thu, 8:30 AM - 4:30 PM", "Triage Desk", "On Duty"),
    ]
    if has_vet:
        starter_staff.append(
            (uni_id, f"Dr. Campus Veterinary Officer ({code})", "Veterinary Officer", "Animal Health & Vaccination", "Sun-Thu, 9:00 AM - 4:00 PM", "Vet Clinic Unit", "On Duty")
        )
    conn.executemany(
        """
        INSERT INTO staff (university_id, name, role, specialization, schedule, room, status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        starter_staff,
    )

    starter_meds = [
        (uni_id, "Napa 500mg", "Paracetamol", "Analgesic / Fever", 320, "Tablets", 0, "Free with valid University ID"),
        (uni_id, "Napa Extra", "Paracetamol + Caffeine", "Headache / Pain", 180, "Tablets", 0, "Free at Campus Pharmacy"),
        (uni_id, "Seclo 20mg", "Omeprazole", "Gastric / Antacid", 210, "Capsules", 0, "Campus Pharmacy"),
        (uni_id, "Sergel 20mg", "Esomeprazole", "Acidity / Ulcer", 160, "Capsules", 0, "Free for students"),
        (uni_id, "Orsaline-N (ORS)", "Glucose Electrolytes", "Rehydration", 260, "Sachets", 0, "Available at Triage Desk"),
        (uni_id, "Alatrol 10mg", "Cetirizine", "Antihistamine / Allergy", 90, "Tablets", 0, "Seasonal allergy relief"),
        (uni_id, "Fexo 120mg", "Fexofenadine", "Allergy / Rhinitis", 65, "Tablets", 5, "Non-drowsy antihistamine"),
        (uni_id, "Monas 10mg", "Montelukast", "Respiratory / Asthma", 50, "Tablets", 10, "Prescription advised"),
        (uni_id, "Azithrocin 500mg", "Azithromycin", "Antibiotic", 45, "Tablets", 15, "Doctor prescription required"),
        (uni_id, "Ceevit 250mg", "Vitamin C", "Immunity / Supplement", 200, "Chewable Tabs", 0, "Free for students"),
        (uni_id, "Algin 50mg", "Tiemonium Methylsulphate", "Abdominal Cramp", 75, "Tablets", 5, "Campus Pharmacy"),
        (uni_id, "Savlon Antiseptic 100ml", "Chlorhexidine + Cetrimide", "First Aid", 40, "Bottles", 0, "Dressing & wound care"),
        (uni_id, "Burnol Cream 20g", "Aminacrine + Cetrimide", "Burn First Aid", 28, "Tubes", 0, "Low stock - emergency burns"),
        (uni_id, "Sterile Bandage & Gauze Roll", "Cotton Surgical Gauze", "First Aid Dressing", 110, "Rolls", 0, "Triage & trauma kit"),
    ]
    if has_vet:
        starter_meds.extend([
            (uni_id, "Rabies Vaccine (Vet)", "Inactivated Rabies", "Veterinary Vaccine", 20, "Vials", 120, "Cold-chain stored at Vet Clinic"),
            (uni_id, "Oxytetracycline Vet 100ml", "Oxytetracycline", "Veterinary Antibiotic", 25, "Bottles", 85, "Livestock & campus animal care"),
        ])
    conn.executemany(
        """
        INSERT INTO medicines (university_id, name, generic_name, category, quantity, unit, fee_bdt, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        starter_meds,
    )

    starter_services = [
        (uni_id, "General OPD Consultation", "Consultation", 0, 0, 50, "Primary physician checkup and prescription."),
        (uni_id, "First Aid & Blood Pressure Screening", "Emergency Care", 0, 0, 0, "Immediate dressing, BP check, and triage."),
    ]
    if has_vet:
        starter_services.append(
            (uni_id, "Campus Veterinary Consultation & Vaccination", "Veterinary Care", 1, 80, 150, "Animal checkup and vaccination at university veterinary unit.")
        )
    conn.executemany(
        """
        INSERT INTO services (university_id, name, category, is_veterinary, fee_student_bdt, fee_staff_bdt, description)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        starter_services,
    )

    starter_emergencies = [
        (uni_id, f"{code} Campus Medical Hotline", "Campus Emergency", hotline, "On Campus", f"{uni['medical_center_name']}, {city}", uni["hours"]),
        (uni_id, f"{city} District / Sadar Referral Hospital", "Hospital", "999", "Nearby", f"{city}, Bangladesh", "24/7 Emergency"),
    ]
    conn.executemany(
        """
        INSERT INTO emergencies (university_id, name, kind, phone, distance, address, availability)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        starter_emergencies,
    )


def _seed_data(conn: sqlite3.Connection) -> None:
    """Populate rich sample doctors, medicines, services, and emergency contacts for featured universities."""
    uni_ids = {
        row["code"]: row["id"]
        for row in conn.execute("SELECT id, code FROM universities").fetchall()
    }

    staff_rows = [
        (uni_ids["DU"], "Dr. Mahfuzur Rahman", "Chief Medical Officer", "Internal Medicine", "Sun-Thu, 9:00 AM - 3:00 PM", "Room 101", "On Duty"),
        (uni_ids["DU"], "Dr. Nusrat Jahan", "Senior Medical Officer", "Gynecology & Primary Care", "Sun-Thu, 10:00 AM - 4:00 PM", "Room 104", "In Consultation"),
        (uni_ids["DU"], "Dr. Tanvir Ahmed", "Dental Surgeon", "Dental & Oral Care", "Sun-Wed, 9:00 AM - 2:00 PM", "Dental Unit", "On Duty"),
        (uni_ids["DU"], "Farhana Yasmin", "Senior Staff Nurse", "Emergency & Triage", "Daily Shift, 8:00 AM - 4:00 PM", "Triage Desk", "On Duty"),
        (uni_ids["BUET"], "Dr. Kamrul Hasan", "Chief Medical Officer", "General Medicine", "Sun-Thu, 8:30 AM - 2:30 PM", "Room 201", "On Duty"),
        (uni_ids["BUET"], "Dr. Farzana Kabir", "Medical Officer", "ENT & Respiratory Care", "Sun-Thu, 2:00 PM - 8:00 PM", "Room 203", "On Duty"),
        (uni_ids["BUET"], "Md. Rafiqul Islam", "Head Pharmacist", "Pharmacy & Dispensing", "Sun-Thu, 8:30 AM - 5:00 PM", "Pharmacy Counter", "On Duty"),
        (uni_ids["BAU"], "Dr. Shafiqul Alam", "Principal Medical Officer", "General & Rural Medicine", "Sun-Thu, 8:30 AM - 3:00 PM", "Block A - 02", "On Duty"),
        (uni_ids["BAU"], "Dr. Tasnim Sultana", "Veterinary Officer", "Small Animal & Livestock Care", "Sun-Thu, 9:00 AM - 4:00 PM", "Vet Clinic Bay 1", "On Duty"),
        (uni_ids["BAU"], "Dr. Mahmudul Haque", "Veterinary Surgeon", "Veterinary Surgery & Vaccination", "Sun-Wed, 10:00 AM - 3:00 PM", "Vet Clinic Bay 2", "In Consultation"),
        (uni_ids["NSU"], "Dr. Sabrina Chowdhury", "Campus Physician", "General & Adolescent Medicine", "Sun-Thu, 9:00 AM - 5:00 PM", "SAC 4th Floor", "On Duty"),
        (uni_ids["NSU"], "Tariq Mahmud", "Paramedic & First Aid Officer", "Trauma & First Aid", "Sun-Thu, 8:30 AM - 6:00 PM", "SAC First Aid", "On Duty"),
        (uni_ids["BRACU"], "Dr. Ashraful Karim", "Senior Campus Physician", "Primary Care & Cardiology", "Sun-Thu, 9:00 AM - 5:00 PM", "Medical Suite 2B", "On Duty"),
        (uni_ids["BRACU"], "Nadia Afrin", "Registered Nurse", "Student Wellness & Triage", "Sun-Thu, 8:30 AM - 5:30 PM", "Medical Suite 2A", "Off Duty"),
    ]
    conn.executemany(
        """
        INSERT INTO staff (university_id, name, role, specialization, schedule, room, status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        staff_rows,
    )

    medicines_rows = [
        # DU
        (uni_ids["DU"], "Napa 500mg", "Paracetamol", "Analgesic / Fever", 420, "Tablets", 0, "Free with valid Student ID"),
        (uni_ids["DU"], "Napa Extra", "Paracetamol + Caffeine", "Headache / Migraine", 210, "Tablets", 0, "Free with valid Student ID"),
        (uni_ids["DU"], "Seclo 20mg", "Omeprazole", "Gastric / Antacid", 180, "Capsules", 0, "Free for registered students"),
        (uni_ids["DU"], "Sergel 20mg", "Esomeprazole", "Acidity / GERD", 140, "Capsules", 0, "Campus Pharmacy"),
        (uni_ids["DU"], "Alatrol 10mg", "Cetirizine", "Antihistamine", 28, "Tablets", 0, "Restock requested"),
        (uni_ids["DU"], "Fexo 120mg", "Fexofenadine", "Allergy Relief", 95, "Tablets", 5, "Non-drowsy"),
        (uni_ids["DU"], "Orsaline-N (ORS)", "Glucose Electrolytes", "Rehydration", 250, "Sachets", 0, "Available at Triage & Pharmacy"),
        (uni_ids["DU"], "Azithrocin 500mg", "Azithromycin", "Antibiotic", 60, "Tablets", 15, "Prescription required"),
        (uni_ids["DU"], "Monas 10mg", "Montelukast", "Respiratory / Asthma", 55, "Tablets", 10, "Prescription required"),
        (uni_ids["DU"], "Ceevit 250mg", "Vitamin C", "Supplement", 220, "Chewable Tabs", 0, "Free for students"),
        (uni_ids["DU"], "Algin 50mg", "Tiemonium Methylsulphate", "Abdominal Pain", 85, "Tablets", 5, "Campus Pharmacy"),
        (uni_ids["DU"], "Savlon Antiseptic 100ml", "Chlorhexidine", "First Aid", 45, "Bottles", 0, "Dressing room stock"),
        (uni_ids["DU"], "Burnol Cream 20g", "Aminacrine + Cetrimide", "Burn First Aid", 24, "Tubes", 0, "Emergency burn care"),
        (uni_ids["DU"], "Ventolin Inhaler", "Salbutamol", "Respiratory", 15, "Inhalers", 0, "Emergency asthma support"),
        # BUET
        (uni_ids["BUET"], "Napa Extend 665mg", "Paracetamol", "Analgesic / Fever", 310, "Tablets", 0, "Free for BUET students"),
        (uni_ids["BUET"], "Napa 500mg", "Paracetamol", "Analgesic / Fever", 290, "Tablets", 0, "Counter 1"),
        (uni_ids["BUET"], "Sergel 20mg", "Esomeprazole", "Gastric", 145, "Capsules", 0, "Available at Counter 1"),
        (uni_ids["BUET"], "Seclo 20mg", "Omeprazole", "Gastric", 130, "Capsules", 0, "Free with ID"),
        (uni_ids["BUET"], "Orsaline-N (ORS)", "Glucose Electrolytes", "Rehydration", 220, "Sachets", 0, "Triage Desk"),
        (uni_ids["BUET"], "Fexo 120mg", "Fexofenadine", "Allergy", 22, "Tablets", 5, "Low stock alert"),
        (uni_ids["BUET"], "Monas 10mg", "Montelukast", "Respiratory", 65, "Tablets", 10, "Prescription required"),
        (uni_ids["BUET"], "Azithrocin 500mg", "Azithromycin", "Antibiotic", 40, "Tablets", 15, "Prescription required"),
        (uni_ids["BUET"], "Ceevit 250mg", "Vitamin C", "Supplement", 190, "Chewable Tabs", 0, "Free for students"),
        (uni_ids["BUET"], "Savlon Antiseptic 100ml", "Chlorhexidine", "First Aid", 40, "Bottles", 0, "Dressing room stock"),
        (uni_ids["BUET"], "Sterile Bandage & Gauze", "Surgical Gauze", "First Aid", 95, "Rolls", 0, "Trauma kit"),
        # BAU
        (uni_ids["BAU"], "Napa 500mg", "Paracetamol", "Analgesic", 360, "Tablets", 0, "Human Health Wing"),
        (uni_ids["BAU"], "Seclo 20mg", "Omeprazole", "Gastric", 160, "Capsules", 0, "Human Health Wing"),
        (uni_ids["BAU"], "Orsaline-N (ORS)", "Glucose Electrolytes", "Rehydration", 240, "Sachets", 0, "Free at OPD"),
        (uni_ids["BAU"], "Alatrol 10mg", "Cetirizine", "Allergy", 110, "Tablets", 0, "Available"),
        (uni_ids["BAU"], "Ceevit 250mg", "Vitamin C", "Supplement", 180, "Tablets", 0, "Free for students"),
        (uni_ids["BAU"], "Savlon Antiseptic 100ml", "Chlorhexidine", "First Aid", 50, "Bottles", 0, "Dressing unit"),
        (uni_ids["BAU"], "Rabies Vaccine (Vet)", "Inactivated Rabies", "Veterinary Vaccine", 18, "Vials", 120, "Cold-chain stored at Vet Clinic"),
        (uni_ids["BAU"], "Oxytetracycline Vet 100ml", "Oxytetracycline", "Veterinary Antibiotic", 24, "Bottles", 85, "Livestock & farm unit"),
        # NSU
        (uni_ids["NSU"], "Ace Plus", "Paracetamol + Caffeine", "Pain / Fever", 200, "Tablets", 0, "Free emergency dose"),
        (uni_ids["NSU"], "Napa 500mg", "Paracetamol", "Analgesic / Fever", 280, "Tablets", 0, "SAC Medical Center"),
        (uni_ids["NSU"], "Losectil 20mg", "Omeprazole", "Gastric", 95, "Capsules", 0, "Available"),
        (uni_ids["NSU"], "Orsaline-N (ORS)", "Glucose Electrolytes", "Rehydration", 180, "Sachets", 0, "Available at SAC"),
        (uni_ids["NSU"], "Fexo 120mg", "Fexofenadine", "Allergy", 75, "Tablets", 0, "Student Wellness"),
        (uni_ids["NSU"], "Algin 50mg", "Tiemonium", "Abdominal Cramp", 60, "Tablets", 0, "Available"),
        (uni_ids["NSU"], "Burnol Cream 20g", "Antiseptic Burn Cream", "First Aid", 25, "Tubes", 0, "First Aid Station"),
        # BRACU
        (uni_ids["BRACU"], "Napa 500mg", "Paracetamol", "Analgesic", 240, "Tablets", 0, "Student Wellness Wing"),
        (uni_ids["BRACU"], "Sergel 20mg", "Esomeprazole", "Gastric", 130, "Capsules", 0, "Medical Suite 2B"),
        (uni_ids["BRACU"], "Orsaline-N (ORS)", "Glucose Electrolytes", "Rehydration", 200, "Sachets", 0, "Free at Desk"),
        (uni_ids["BRACU"], "Alatrol 10mg", "Cetirizine", "Allergy", 90, "Tablets", 0, "Available"),
        (uni_ids["BRACU"], "Ceevit 250mg", "Vitamin C", "Supplement", 150, "Tablets", 0, "Free for students"),
        (uni_ids["BRACU"], "Ventolin Inhaler", "Salbutamol", "Respiratory", 12, "Inhalers", 0, "Emergency asthma support"),
        (uni_ids["BRACU"], "Savlon Antiseptic 100ml", "Chlorhexidine", "First Aid", 35, "Bottles", 0, "Dressing room"),
    ]
    conn.executemany(
        """
        INSERT INTO medicines (university_id, name, generic_name, category, quantity, unit, fee_bdt, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        medicines_rows,
    )

    services_rows = [
        (uni_ids["DU"], "General OPD Consultation", "Consultation", 0, 0, 50, "Primary medical consultation and prescription."),
        (uni_ids["DU"], "Complete Blood Count (CBC)", "Diagnostics", 0, 80, 150, "Automated hematology test with same-day report."),
        (uni_ids["DU"], "Dental Scaling & Checkup", "Dental", 0, 100, 250, "Basic oral examination and scaling."),
        (uni_ids["DU"], "ECG & Blood Pressure Check", "Diagnostics", 0, 50, 120, "12-lead ECG screening."),
        (uni_ids["BUET"], "General & Emergency Consultation", "Consultation", 0, 0, 50, "Walk-in and scheduled doctor checkups."),
        (uni_ids["BUET"], "Blood Glucose & Lipid Profile", "Diagnostics", 0, 70, 180, "Fasting blood sugar and cholesterol panel."),
        (uni_ids["BUET"], "Physiotherapy Session", "Therapy", 0, 50, 150, "Sports and posture injury rehabilitation."),
        (uni_ids["BAU"], "General Medical Consultation", "Consultation", 0, 0, 40, "Campus medical checkup for students and employees."),
        (uni_ids["BAU"], "Pet & Livestock Vaccination", "Veterinary Care", 1, 100, 150, "Rabies, PPR, and FMD immunization at BAU Vet Clinic."),
        (uni_ids["BAU"], "Veterinary Clinical Checkup & Surgery", "Veterinary Care", 1, 80, 150, "Diagnostic evaluation and minor surgical care for animals."),
        (uni_ids["NSU"], "Primary Physician Consultation", "Consultation", 0, 0, 0, "Covered under NSU student & staff wellness."),
        (uni_ids["NSU"], "First Aid & Nebulization", "Emergency Care", 0, 0, 0, "Immediate respiratory and minor trauma care."),
        (uni_ids["BRACU"], "General Health Checkup", "Consultation", 0, 0, 0, "Walk-in and appointment-based physician care."),
        (uni_ids["BRACU"], "Mental Health & Wellness Referral", "Counseling", 0, 0, 0, "Coordinated support with BRACU Counseling Unit."),
    ]
    conn.executemany(
        """
        INSERT INTO services (university_id, name, category, is_veterinary, fee_student_bdt, fee_staff_bdt, description)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        services_rows,
    )

    emergencies_rows = [
        (uni_ids["DU"], "DU Medical Centre Ambulance 1", "Ambulance", "+880-1711-000101", "On Campus", "Nilkhet Road, Dhaka 1000", "24/7 Active"),
        (uni_ids["DU"], "Dhaka Medical College Hospital (DMCH)", "Hospital", "+880-2-55165088", "0.6 km", "Secretariat Rd, Dhaka 1000", "24/7 Emergency & Trauma"),
        (uni_ids["DU"], "Bangabandhu Sheikh Mujib Medical University (BSMMU)", "Hospital", "+880-2-55165760", "1.4 km", "Shahbagh, Dhaka 1000", "24/7 Multi-Specialty"),
        (uni_ids["BUET"], "BUET Emergency Ambulance", "Ambulance", "+880-1711-000202", "On Campus", "Polashi Gate, BUET, Dhaka", "24/7 Active"),
        (uni_ids["BUET"], "Dhaka Medical College Hospital (DMCH)", "Hospital", "+880-2-55165088", "0.5 km", "Secretariat Rd, Dhaka 1000", "24/7 Emergency & Burn Unit"),
        (uni_ids["BAU"], "BAU Campus & Vet Emergency Desk", "Campus Emergency", "+880-1712-334455", "On Campus", "BAU Medical Wing, Mymensingh", "24/7 On-Call"),
        (uni_ids["BAU"], "Mymensingh Medical College Hospital", "Hospital", "+880-91-66063", "4.8 km", "Charpara, Mymensingh", "24/7 Emergency"),
        (uni_ids["NSU"], "Evercare Hospital Dhaka", "Hospital", "10678", "1.1 km", "Plot 81, Block E, Bashundhara R/A", "24/7 Emergency & Cardiac"),
        (uni_ids["NSU"], "NSU Campus Rapid Response", "Ambulance", "+880-1713-000404", "On Campus", "Bashundhara Gate 2, Dhaka", "8:00 AM - 10:00 PM"),
        (uni_ids["BRACU"], "AMZ Hospital & Emergency", "Hospital", "+880-1847-331010", "0.9 km", "Cha-80/3, Progoti Sarani, Badda", "24/7 Emergency"),
        (uni_ids["BRACU"], "BRACU Medical Rapid Desk", "Campus Emergency", "+880-1714-000505", "On Campus", "Merul Badda Campus, Dhaka", "8:30 AM - 8:00 PM"),
    ]
    conn.executemany(
        """
        INSERT INTO emergencies (university_id, name, kind, phone, distance, address, availability)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        emergencies_rows,
    )

    staff_map = {
        (row["university_id"], row["name"]): row["id"]
        for row in conn.execute("SELECT id, university_id, name FROM staff").fetchall()
    }
    sample_appointments = [
        ("UM-DU-1001", uni_ids["DU"], staff_map[(uni_ids["DU"], "Dr. Mahfuzur Rahman")], "Ariful Islam", "DU-2021-4102", "Student", "01711-223344", "2026-12-15", "10:00 AM", "Seasonal fever and sore throat", "Confirmed"),
        ("UM-BUET-2001", uni_ids["BUET"], staff_map[(uni_ids["BUET"], "Dr. Kamrul Hasan")], "Tasnim Chowdhury", "BUET-1905042", "Student", "01819-556677", "2026-12-15", "11:30 AM", "Routine blood pressure checkup", "Pending"),
        ("UM-BAU-3001", uni_ids["BAU"], staff_map[(uni_ids["BAU"], "Dr. Tasnim Sultana")], "Prof. Rezaul Karim", "BAU-FAC-089", "Faculty", "01715-889900", "2026-12-16", "09:30 AM", "Veterinary vaccination appointment for dairy unit", "Confirmed"),
    ]
    conn.executemany(
        """
        INSERT INTO appointments (token, university_id, staff_id, patient_name, university_member_id, user_type, phone, appointment_date, time_slot, reason, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_appointments,
    )


def stock_status(quantity: int) -> str:
    """Compute stock status label from medicine quantity."""
    if quantity <= 0:
        return "Out of Stock"
    if quantity <= 30:
        return "Low Stock"
    return "In Stock"


def generate_token(uni_code: str) -> str:
    """Generate a readable unique appointment token such as UM-DU-4821."""
    suffix = "".join(random.choices(string.digits, k=4))
    return f"UM-{uni_code.upper()}-{suffix}"


_BLOCKED_ID_WORDS = {"TEST", "DEMO", "FAKE", "ADMIN", "USER", "STUDENT", "NONE", "NULL", "SAMPLE", "QWERTY", "ABCD", "XXXX"}
_BLOCKED_SEQUENCES = {"1234", "12345", "123456", "1234567", "12345678", "123456789", "012345", "654321", "987654"}


def validate_member_id(role: str, member_id: str) -> str | None:
    """Validate that a Student / Faculty / Officer / Staff ID looks like a real university ID."""
    cleaned = member_id.strip()
    if len(cleaned) < 6 or len(cleaned) > 22:
        return f"Please enter a valid real {role} ID (6–22 characters, e.g., 2021-1-60-042, 1905042, or DU-2022-1045)."
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-/_]{4,20}[A-Za-z0-9]", cleaned):
        return f"Invalid {role} ID format. Use only letters, numbers, hyphens (-), or slashes (/)."

    digits = re.findall(r"\d", cleaned)
    if len(digits) < 4:
        return f"A real {role} ID must contain at least 4 numeric digits (batch/roll/employee number)."

    digits_str = "".join(digits)
    if len(set(digits)) == 1 or digits_str in _BLOCKED_SEQUENCES:
        return f"Placeholder or sequential IDs like '{cleaned}' are not accepted. Please enter your real university {role} ID."

    upper = cleaned.upper()
    if any(word in upper for word in _BLOCKED_ID_WORDS):
        return f"Dummy/test IDs like '{cleaned}' are not allowed. Please enter your real {role} ID."

    return None


def _hash_otp(email: str, otp_code: str) -> str:
    """Hash OTP with email and auth secret so plain OTPs are never stored."""
    raw = f"{email.strip().lower()}:{otp_code.strip()}".encode("utf-8")
    return hmac.new(_auth_secret(), raw, hashlib.sha256).hexdigest()


def send_otp_email(
    recipient_email: str,
    recipient_name: str,
    user_role: str,
    university_name: str,
    member_id: str,
    otp_code: str,
) -> dict[str, Any]:
    """Send 6-digit verification OTP via real Gmail SMTP (demo mode disabled)."""
    sender_email = os.environ.get("SMTP_EMAIL", DEFAULT_SENDER_EMAIL).strip() or DEFAULT_SENDER_EMAIL
    app_password = os.environ.get("SMTP_APP_PASSWORD", "").strip()

    if not app_password:
        raise RuntimeError(
            f"Real Email OTP is required, but SMTP_APP_PASSWORD is not configured for {sender_email}."
        )

    msg = EmailMessage()
    msg["Subject"] = f"UniMed Verification Code: {otp_code}"
    msg["From"] = f"UniMed Bangladesh <{sender_email}>"
    msg["To"] = recipient_email
    msg.set_content(
        f"Hello {recipient_name},\n\n"
        f"Your UniMed General Health & First Aid verification code is: {otp_code}\n\n"
        f"Details:\n"
        f"- Role: {user_role}\n"
        f"- University: {university_name}\n"
        f"- ID: {member_id}\n\n"
        f"This code expires in 10 minutes.\n"
        f"— UniMed Digital Healthcare Network"
    )
    msg.add_alternative(
        f"""
        <div style="font-family:Segoe UI,Arial,sans-serif;max-width:520px;margin:auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;">
          <h2 style="color:#0f766e;margin-top:0;">UniMed Verification Code</h2>
          <p>Hello <strong>{html.escape(recipient_name)}</strong>,</p>
          <p>Use the verification code below to access the <strong>General Health, First Aid &amp; Seasonal Disease Awareness</strong> portal:</p>
          <div style="font-size:28px;font-weight:700;letter-spacing:6px;background:#f0fdfa;color:#0f766e;padding:14px 20px;border-radius:8px;text-align:center;margin:16px 0;">
            {html.escape(otp_code)}
          </div>
          <p style="font-size:13px;color:#475569;">
            <strong>Role:</strong> {html.escape(user_role)}<br/>
            <strong>University:</strong> {html.escape(university_name)}<br/>
            <strong>ID:</strong> {html.escape(member_id)}
          </p>
          <p style="font-size:12px;color:#64748b;">This code expires in 10 minutes.</p>
        </div>
        """,
        subtype="html",
    )

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
        server.starttls()
        server.login(sender_email, app_password)
        server.send_message(msg)

    return {
        "sent": True,
        "mode": "smtp",
        "sender": sender_email,
    }


def resolve_route(raw_path: str) -> tuple[str, dict[str, list[str]]]:
    """Resolve both direct paths and Vercel rewrite __path query parameters."""
    parsed = urlparse(raw_path)
    query = parse_qs(parsed.query)
    path = parsed.path
    if "__path" in query and query["__path"]:
        override = query.pop("__path")[0]
        if not override.startswith("/"):
            override = "/" + override
        path = override
    return path, query


class UniMedHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving static UI files and REST API endpoints."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Keep console logging concise."""
        sys.stdout.write(f"[UniMed] {self.address_string()} - {format % args}\n")

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _extract_session(self) -> dict[str, Any] | None:
        token = (self.headers.get("X-UniMed-Session") or "").strip()
        if not token:
            auth = (self.headers.get("Authorization") or "").strip()
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip()
        data = verify_signed_payload(token) if token else None
        if data and data.get("is_admin"):
            return None
        return data

    def _extract_admin_session(self) -> dict[str, Any] | None:
        token = (self.headers.get("X-UniMed-Admin-Session") or "").strip()
        data = verify_signed_payload(token) if token else None
        if data and data.get("is_admin"):
            return data
        return None

    def _require_admin_for_university(self, target_uni_id: int) -> dict[str, Any] | None:
        admin = self._extract_admin_session()
        if not admin:
            self._send_json(
                HTTPStatus.UNAUTHORIZED,
                {"error": "Medical Center Chief login required to update university records."},
            )
            return None
        if int(admin.get("university_id", -1)) != int(target_uni_id):
            self._send_json(
                HTTPStatus.FORBIDDEN,
                {"error": f"Access denied. You can only modify records for {admin.get('university_name', 'your university')}."},
            )
            return None
        return admin

    def _ensure_storage_ready(self) -> bool:
        if is_supabase_configured():
            try:
                SupabaseStore().ensure_seeded()
                return True
            except SupabaseError as exc:
                self._send_json(
                    HTTPStatus.BAD_GATEWAY,
                    {"error": f"Supabase error ({exc.status}): {exc.message}"},
                )
                return False
        init_db()
        return True

    def do_GET(self) -> None:  # noqa: N802
        path, query = resolve_route(self.path)
        if path.startswith("/api/"):
            if not self._ensure_storage_ready():
                return
            self._handle_api_get(path, query)
            return
        self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        path, _ = resolve_route(self.path)
        if not path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        if not self._ensure_storage_ready():
            return
        try:
            body = self._read_json_body()
        except json.JSONDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON payload"})
            return
        self._handle_api_post(path, body)

    def do_PATCH(self) -> None:  # noqa: N802
        path, _ = resolve_route(self.path)
        if not path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        if not self._ensure_storage_ready():
            return
        try:
            body = self._read_json_body()
        except json.JSONDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON payload"})
            return
        self._handle_api_patch(path, body)

    def do_DELETE(self) -> None:  # noqa: N802
        path, _ = resolve_route(self.path)
        if not path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        if not self._ensure_storage_ready():
            return
        self._handle_api_delete(path)

    def _serve_static(self, req_path: str) -> None:
        rel_path = "index.html" if req_path in ("/", "") else req_path.lstrip("/")
        target = (PUBLIC_DIR / rel_path).resolve()
        if not str(target).startswith(str(PUBLIC_DIR.resolve())) or not target.is_file():
            target = PUBLIC_DIR / "index.html"
        if target.name == "manifest.json":
            content_type = "application/manifest+json; charset=utf-8"
        elif target.suffix.lower() == ".png":
            content_type = "image/png"
        elif target.suffix.lower() == ".svg":
            content_type = "image/svg+xml; charset=utf-8"
        else:
            guessed, _ = mimetypes.guess_type(str(target))
            content_type = f"{guessed or 'application/octet-stream'}; charset=utf-8"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if target.name == "sw.js":
            self.send_header("Service-Worker-Allowed", "/")
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _handle_api_get(self, path: str, query: dict[str, list[str]]) -> None:
        if path == "/api/auth/session":
            session = self._extract_session()
            admin = self._extract_admin_session()
            smtp_ready = bool(os.environ.get("SMTP_APP_PASSWORD", "").strip())
            self._send_json(
                HTTPStatus.OK,
                {
                    "authenticated": session is not None,
                    "user": session,
                    "admin_authenticated": admin is not None,
                    "admin": admin,
                    "sender_email": os.environ.get("SMTP_EMAIL", DEFAULT_SENDER_EMAIL),
                    "smtp_configured": smtp_ready,
                    "storage": "supabase" if is_supabase_configured() else "sqlite",
                },
            )
            return

        if path == "/api/auth/admin-session":
            admin = self._extract_admin_session()
            self._send_json(HTTPStatus.OK, {"authenticated": admin is not None, "admin": admin})
            return

        if path == "/api/general-health":
            session = self._extract_session()
            if not session:
                self._send_json(
                    HTTPStatus.UNAUTHORIZED,
                    {"error": "Verification required to access the General Health & First Aid page."},
                )
                return
            auto_season = get_season_for_month()
            requested = (query.get("season", [auto_season])[0]).strip().lower()
            season_key = requested if requested in SEASONAL_ALERTS else auto_season
            self._send_json(
                HTTPStatus.OK,
                {
                    "user": session,
                    "auto_season": auto_season,
                    "active_season": season_key,
                    "seasons_meta": SEASONS_META,
                    "seasonal_alerts": SEASONAL_ALERTS[season_key],
                    "first_aid": FIRST_AID_GUIDES,
                },
            )
            return

        if is_supabase_configured():
            self._handle_supabase_get(path, query)
            return

        with get_connection() as conn:
            if path == "/api/overview":
                unis = [dict(r) for r in conn.execute("SELECT * FROM universities ORDER BY name").fetchall()]
                stats = {
                    "universities": len(unis),
                    "doctors_on_duty": conn.execute("SELECT COUNT(*) FROM staff WHERE status = 'On Duty'").fetchone()[0],
                    "medicines_tracked": conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0],
                    "appointments_total": conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0],
                }
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "universities": unis,
                        "stats": stats,
                        "national_hotlines": NATIONAL_EMERGENCY_HOTLINES,
                        "storage": "sqlite",
                    },
                )
                return

            if path == "/api/university-data":
                uni_id = int(query.get("university_id", ["1"])[0])
                uni = conn.execute("SELECT * FROM universities WHERE id = ?", (uni_id,)).fetchone()
                if not uni:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "University not found"})
                    return
                _ensure_university_defaults(conn, uni)

                user_session = self._extract_session()
                admin_session = self._extract_admin_session()
                is_logged_in = bool(user_session or admin_session)
                active_identity = admin_session or user_session
                user_uni_id = active_identity.get("university_id") if active_identity else None
                is_own_uni = bool(user_uni_id is not None and int(user_uni_id) == uni_id)

                staff = [dict(r) for r in conn.execute("SELECT * FROM staff WHERE university_id = ? ORDER BY id", (uni_id,)).fetchall()]
                meds: list[dict[str, Any]] = []
                if is_own_uni:
                    for r in conn.execute("SELECT * FROM medicines WHERE university_id = ? ORDER BY name", (uni_id,)).fetchall():
                        item = dict(r)
                        item["status"] = stock_status(item["quantity"])
                        meds.append(item)
                services = (
                    [dict(r) for r in conn.execute("SELECT * FROM services WHERE university_id = ? ORDER BY is_veterinary, name", (uni_id,)).fetchall()]
                    if is_logged_in
                    else []
                )
                emergencies = [dict(r) for r in conn.execute("SELECT * FROM emergencies WHERE university_id = ? ORDER BY kind, name", (uni_id,)).fetchall()]
                appointments = (
                    [
                        dict(r)
                        for r in conn.execute(
                            """
                            SELECT a.*, s.name AS doctor_name, s.room AS doctor_room
                            FROM appointments a
                            JOIN staff s ON s.id = a.staff_id
                            WHERE a.university_id = ?
                            ORDER BY a.id DESC
                            """,
                            (uni_id,),
                        ).fetchall()
                    ]
                    if is_own_uni
                    else []
                )
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "university": dict(uni),
                        "staff": staff,
                        "medicines": meds,
                        "services": services,
                        "emergencies": emergencies,
                        "appointments": appointments,
                        "access": {
                            "authenticated": is_logged_in,
                            "is_admin": bool(admin_session),
                            "is_own_university": is_own_uni,
                            "medicines_allowed": is_own_uni,
                            "services_allowed": is_logged_in,
                            "appointments_allowed": is_own_uni,
                            "user_university_id": user_uni_id,
                            "user_university_code": active_identity.get("university_code") if active_identity else None,
                            "user_university_name": active_identity.get("university_name") if active_identity else None,
                        },
                    },
                )
                return

            if path == "/api/auth/session":
                session = self._extract_session()
                smtp_ready = bool(os.environ.get("SMTP_APP_PASSWORD", "").strip())
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "authenticated": session is not None,
                        "user": session,
                        "sender_email": os.environ.get("SMTP_EMAIL", DEFAULT_SENDER_EMAIL),
                        "smtp_configured": smtp_ready,
                    },
                )
                return

            if path == "/api/general-health":
                session = self._extract_session()
                if not session:
                    self._send_json(
                        HTTPStatus.UNAUTHORIZED,
                        {"error": "Verification required to access the General Health & First Aid page."},
                    )
                    return
                auto_season = get_season_for_month()
                requested = (query.get("season", [auto_season])[0]).strip().lower()
                season_key = requested if requested in SEASONAL_ALERTS else auto_season
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "user": session,
                        "auto_season": auto_season,
                        "active_season": season_key,
                        "seasons_meta": SEASONS_META,
                        "seasonal_alerts": SEASONAL_ALERTS[season_key],
                        "first_aid": FIRST_AID_GUIDES,
                    },
                )
                return

            if path == "/api/appointments/lookup":
                term = (query.get("q", [""])[0]).strip()
                if not term:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Search query required"})
                    return
                rows = conn.execute(
                    """
                    SELECT a.*, u.name AS university_name, u.code AS university_code,
                           s.name AS doctor_name, s.room AS doctor_room
                    FROM appointments a
                    JOIN universities u ON u.id = a.university_id
                    JOIN staff s ON s.id = a.staff_id
                    WHERE UPPER(a.token) = UPPER(?) OR UPPER(a.university_member_id) = UPPER(?)
                    ORDER BY a.id DESC
                    """,
                    (term, term),
                ).fetchall()
                self._send_json(HTTPStatus.OK, {"results": [dict(r) for r in rows]})
                return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint"})

    def _handle_supabase_get(self, path: str, query: dict[str, list[str]]) -> None:
        store = SupabaseStore()
        try:
            if path == "/api/overview":
                ov = store.get_overview()
                ov["national_hotlines"] = NATIONAL_EMERGENCY_HOTLINES
                self._send_json(HTTPStatus.OK, ov)
                return
            if path == "/api/university-data":
                uni_id = int(query.get("university_id", ["1"])[0])
                payload = store.get_university_data(uni_id, stock_status)
                if not payload:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "University not found"})
                    return
                user_session = self._extract_session()
                admin_session = self._extract_admin_session()
                is_logged_in = bool(user_session or admin_session)
                active_identity = admin_session or user_session
                user_uni_id = active_identity.get("university_id") if active_identity else None
                is_own_uni = bool(user_uni_id is not None and int(user_uni_id) == uni_id)
                if not is_own_uni:
                    payload["medicines"] = []
                    payload["appointments"] = []
                if not is_logged_in:
                    payload["services"] = []
                payload["access"] = {
                    "authenticated": is_logged_in,
                    "is_admin": bool(admin_session),
                    "is_own_university": is_own_uni,
                    "medicines_allowed": is_own_uni,
                    "services_allowed": is_logged_in,
                    "appointments_allowed": is_own_uni,
                    "user_university_id": user_uni_id,
                    "user_university_code": active_identity.get("university_code") if active_identity else None,
                    "user_university_name": active_identity.get("university_name") if active_identity else None,
                }
                self._send_json(HTTPStatus.OK, payload)
                return
            if path == "/api/appointments/lookup":
                term = (query.get("q", [""])[0]).strip()
                if not term:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Search query required"})
                    return
                self._send_json(HTTPStatus.OK, {"results": store.lookup_appointments(term)})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint"})
        except SupabaseError as exc:
            self._send_json(HTTPStatus.BAD_GATEWAY, {"error": f"Supabase error ({exc.status}): {exc.message}"})

    def _handle_api_post(self, path: str, body: dict[str, Any]) -> None:
        if is_supabase_configured():
            self._handle_supabase_post(path, body)
            return

        with get_connection() as conn:
            if path == "/api/assistant/chat":
                msg = str(body.get("message", "")).strip()
                if not msg:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message is required"})
                    return
                uni_id = int(body.get("university_id") or 1)
                result = _build_smart_assistant_reply(
                    conn,
                    msg,
                    uni_id,
                    self._extract_session(),
                    self._extract_admin_session(),
                )
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/auth/request-otp":
                required = ["role", "university_name", "full_name", "member_id", "email"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                role = str(body["role"]).strip()
                if role not in ("Student", "Teacher / Faculty", "Officer", "Staff / Employee"):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid role selected"})
                    return
                email = str(body["email"]).strip().lower()
                if "@" not in email or "." not in email.split("@")[-1]:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Please enter a valid email address"})
                    return

                university_name = str(body["university_name"]).strip()
                full_name = str(body["full_name"]).strip()
                member_id = str(body["member_id"]).strip()
                id_error = validate_member_id(role, member_id)
                if id_error:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": id_error})
                    return
                otp_code = f"{secrets.randbelow(900000) + 100000}"
                otp_hash = _hash_otp(email, otp_code)
                expires_at = int(time.time()) + OTP_TTL_SECONDS

                conn.execute(
                    """
                    INSERT INTO otp_verifications (email, full_name, role, university_name, member_id, otp_hash, expires_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (email, full_name, role, university_name, member_id, otp_hash, expires_at),
                )

                try:
                    delivery = send_otp_email(email, full_name, role, university_name, member_id, otp_code)
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.BAD_GATEWAY,
                        {"error": f"Failed to send email from {os.environ.get('SMTP_EMAIL', DEFAULT_SENDER_EMAIL)}: {exc}"},
                    )
                    return

                challenge_token = sign_payload(
                    {
                        "email": email,
                        "full_name": full_name,
                        "role": role,
                        "university_name": university_name,
                        "member_id": member_id,
                        "otp_hash": otp_hash,
                        "exp": expires_at,
                    }
                )
                resp: dict[str, Any] = {
                    "challenge_token": challenge_token,
                    "email": email,
                    "sender": delivery["sender"],
                    "mode": delivery["mode"],
                    "expires_in_seconds": OTP_TTL_SECONDS,
                }
                self._send_json(HTTPStatus.OK, resp)
                return

            if path == "/api/auth/verify-otp":
                challenge_token = str(body.get("challenge_token", "")).strip()
                otp_code = str(body.get("otp_code", "")).strip()
                if not challenge_token or not otp_code:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Verification challenge and code are required"})
                    return
                challenge = verify_signed_payload(challenge_token)
                if not challenge:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Verification code expired or invalid. Please request a new code."})
                    return
                candidate_hash = _hash_otp(challenge["email"], otp_code)
                if not hmac.compare_digest(candidate_hash, challenge["otp_hash"]):
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Incorrect verification code. Please try again."})
                    return

                conn.execute(
                    """
                    UPDATE otp_verifications
                    SET verified = 1
                    WHERE email = ? AND otp_hash = ?
                    """,
                    (challenge["email"], challenge["otp_hash"]),
                )
                matched_uni = conn.execute(
                    "SELECT id, code, name FROM universities WHERE LOWER(name) = LOWER(?) OR LOWER(code) = LOWER(?) LIMIT 1",
                    (challenge["university_name"], challenge["university_name"]),
                ).fetchone()
                session_payload = {
                    "email": challenge["email"],
                    "full_name": challenge["full_name"],
                    "role": challenge["role"],
                    "university_name": matched_uni["name"] if matched_uni else challenge["university_name"],
                    "university_id": matched_uni["id"] if matched_uni else None,
                    "university_code": matched_uni["code"] if matched_uni else None,
                    "member_id": challenge["member_id"],
                    "is_admin": False,
                    "exp": int(time.time()) + SESSION_TTL_SECONDS,
                }
                session_token = sign_payload(session_payload)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "verified": True,
                        "session_token": session_token,
                        "user": session_payload,
                    },
                )
                return

            if path == "/api/auth/admin-login":
                required = ["university_id", "chief_name", "email", "passcode"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                uni_id = int(body["university_id"])
                uni = conn.execute("SELECT id, code, name FROM universities WHERE id = ?", (uni_id,)).fetchone()
                if not uni:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Selected university not found"})
                    return
                expected_pass = os.environ.get("UNIMED_ADMIN_PASSCODE", DEFAULT_ADMIN_PASSCODE).strip()
                provided_pass = str(body["passcode"]).strip()
                if not hmac.compare_digest(provided_pass, expected_pass):
                    self._send_json(
                        HTTPStatus.UNAUTHORIZED,
                        {"error": "Invalid Medical Center Chief passcode. Please check your official admin code."},
                    )
                    return
                admin_payload = {
                    "is_admin": True,
                    "role": "Medical Center Chief",
                    "full_name": str(body["chief_name"]).strip(),
                    "email": str(body["email"]).strip().lower(),
                    "university_id": uni["id"],
                    "university_code": uni["code"],
                    "university_name": uni["name"],
                    "exp": int(time.time()) + SESSION_TTL_SECONDS,
                }
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "authenticated": True,
                        "admin_token": sign_payload(admin_payload),
                        "admin": admin_payload,
                    },
                )
                return

            if path == "/api/universities":
                required = ["code", "name", "type", "city", "medical_center_name", "hotline", "email"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                code = str(body["code"]).strip().upper()
                try:
                    cur = conn.execute(
                        """
                        INSERT INTO universities (code, name, type, city, medical_center_name, hotline, email, has_veterinary, hours)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            code,
                            str(body["name"]).strip(),
                            body["type"] if body["type"] in ("Public", "Private") else "Public",
                            str(body["city"]).strip(),
                            str(body["medical_center_name"]).strip(),
                            str(body["hotline"]).strip(),
                            str(body["email"]).strip(),
                            1 if body.get("has_veterinary") else 0,
                            str(body.get("hours") or "8:30 AM - 5:00 PM").strip(),
                        ),
                    )
                    new_id = cur.lastrowid
                    conn.execute(
                        """
                        INSERT INTO emergencies (university_id, name, kind, phone, distance, address, availability)
                        VALUES (?, ?, 'Campus Emergency', ?, 'On Campus', ?, '24/7 Campus Desk')
                        """,
                        (new_id, f"{code} Medical Center Hotline", str(body["hotline"]).strip(), str(body["city"]).strip()),
                    )
                    row = conn.execute("SELECT * FROM universities WHERE id = ?", (new_id,)).fetchone()
                    self._send_json(HTTPStatus.CREATED, {"university": dict(row)})
                except sqlite3.IntegrityError:
                    self._send_json(HTTPStatus.CONFLICT, {"error": f"University code '{code}' already exists"})
                return

            if path == "/api/appointments":
                session = self._extract_session() or self._extract_admin_session()
                if not session:
                    self._send_json(
                        HTTPStatus.UNAUTHORIZED,
                        {"error": "Please login with your university account first to book an appointment."},
                    )
                    return
                required = ["university_id", "staff_id", "patient_name", "university_member_id", "user_type", "phone", "appointment_date", "time_slot", "reason"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                target_uni_id = int(body["university_id"])
                if session.get("university_id") is not None and int(session["university_id"]) != target_uni_id:
                    self._send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": f"You can only book appointments at your own university ({session.get('university_name', 'your campus')})."},
                    )
                    return
                id_error = validate_member_id(str(body["user_type"]).strip(), str(body["university_member_id"]).strip())
                if id_error:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": id_error})
                    return
                uni = conn.execute("SELECT code FROM universities WHERE id = ?", (target_uni_id,)).fetchone()
                if not uni:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "University not found"})
                    return
                token = generate_token(uni["code"])
                while conn.execute("SELECT 1 FROM appointments WHERE token = ?", (token,)).fetchone():
                    token = generate_token(uni["code"])
                cur = conn.execute(
                    """
                    INSERT INTO appointments (token, university_id, staff_id, patient_name, university_member_id, user_type, phone, appointment_date, time_slot, reason, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending')
                    """,
                    (
                        token,
                        target_uni_id,
                        int(body["staff_id"]),
                        str(body["patient_name"]).strip(),
                        str(body["university_member_id"]).strip(),
                        str(body["user_type"]).strip(),
                        str(body["phone"]).strip(),
                        str(body["appointment_date"]).strip(),
                        str(body["time_slot"]).strip(),
                        str(body["reason"]).strip(),
                    ),
                )
                appt = conn.execute(
                    """
                    SELECT a.*, s.name AS doctor_name, s.room AS doctor_room
                    FROM appointments a
                    JOIN staff s ON s.id = a.staff_id
                    WHERE a.id = ?
                    """,
                    (cur.lastrowid,),
                ).fetchone()
                self._send_json(HTTPStatus.CREATED, {"appointment": dict(appt)})
                return

            if path == "/api/staff":
                required = ["university_id", "name", "role", "specialization", "schedule", "room"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                if not self._require_admin_for_university(int(body["university_id"])):
                    return
                status = body.get("status", "On Duty")
                if status not in ("On Duty", "In Consultation", "Off Duty"):
                    status = "On Duty"
                cur = conn.execute(
                    """
                    INSERT INTO staff (university_id, name, role, specialization, schedule, room, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(body["university_id"]),
                        str(body["name"]).strip(),
                        str(body["role"]).strip(),
                        str(body["specialization"]).strip(),
                        str(body["schedule"]).strip(),
                        str(body["room"]).strip(),
                        status,
                    ),
                )
                row = conn.execute("SELECT * FROM staff WHERE id = ?", (cur.lastrowid,)).fetchone()
                self._send_json(HTTPStatus.CREATED, {"staff": dict(row)})
                return

            if path == "/api/medicines":
                required = ["university_id", "name", "generic_name", "category", "unit"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                if not self._require_admin_for_university(int(body["university_id"])):
                    return
                qty = max(0, int(body.get("quantity", 0)))
                fee = max(0.0, float(body.get("fee_bdt", 0)))
                cur = conn.execute(
                    """
                    INSERT INTO medicines (university_id, name, generic_name, category, quantity, unit, fee_bdt, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(body["university_id"]),
                        str(body["name"]).strip(),
                        str(body["generic_name"]).strip(),
                        str(body["category"]).strip(),
                        qty,
                        str(body["unit"]).strip(),
                        fee,
                        str(body.get("notes", "")).strip(),
                    ),
                )
                item = dict(conn.execute("SELECT * FROM medicines WHERE id = ?", (cur.lastrowid,)).fetchone())
                item["status"] = stock_status(item["quantity"])
                self._send_json(HTTPStatus.CREATED, {"medicine": item})
                return

            if path == "/api/services":
                required = ["university_id", "name", "category", "description"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                if not self._require_admin_for_university(int(body["university_id"])):
                    return
                cur = conn.execute(
                    """
                    INSERT INTO services (university_id, name, category, is_veterinary, fee_student_bdt, fee_staff_bdt, description)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(body["university_id"]),
                        str(body["name"]).strip(),
                        str(body["category"]).strip(),
                        1 if body.get("is_veterinary") else 0,
                        max(0.0, float(body.get("fee_student_bdt", 0))),
                        max(0.0, float(body.get("fee_staff_bdt", 0))),
                        str(body["description"]).strip(),
                    ),
                )
                row = conn.execute("SELECT * FROM services WHERE id = ?", (cur.lastrowid,)).fetchone()
                self._send_json(HTTPStatus.CREATED, {"service": dict(row)})
                return

            if path == "/api/emergencies":
                required = ["university_id", "name", "kind", "phone", "distance", "address", "availability"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                if not self._require_admin_for_university(int(body["university_id"])):
                    return
                kind = str(body["kind"]).strip()
                if kind not in ("Ambulance", "Hospital", "Campus Emergency"):
                    kind = "Campus Emergency"
                cur = conn.execute(
                    """
                    INSERT INTO emergencies (university_id, name, kind, phone, distance, address, availability)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(body["university_id"]),
                        str(body["name"]).strip(),
                        kind,
                        str(body["phone"]).strip(),
                        str(body["distance"]).strip(),
                        str(body["address"]).strip(),
                        str(body["availability"]).strip(),
                    ),
                )
                row = conn.execute("SELECT * FROM emergencies WHERE id = ?", (cur.lastrowid,)).fetchone()
                self._send_json(HTTPStatus.CREATED, {"emergency": dict(row)})
                return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint"})

    def _handle_supabase_post(self, path: str, body: dict[str, Any]) -> None:
        store = SupabaseStore()
        try:
            if path == "/api/assistant/chat":
                msg = str(body.get("message", "")).strip()
                if not msg:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message is required"})
                    return
                uni_id = int(body.get("university_id") or 1)
                init_db()
                with get_connection() as conn:
                    result = _build_smart_assistant_reply(
                        conn, msg, uni_id, self._extract_session(), self._extract_admin_session()
                    )
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/auth/admin-login":
                required = ["university_id", "chief_name", "email", "passcode"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                uni = store.get_university_by_id(int(body["university_id"]))
                if not uni:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Selected university not found"})
                    return
                expected_pass = os.environ.get("UNIMED_ADMIN_PASSCODE", DEFAULT_ADMIN_PASSCODE).strip()
                if not hmac.compare_digest(str(body["passcode"]).strip(), expected_pass):
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid Medical Center Chief passcode."})
                    return
                admin_payload = {
                    "is_admin": True,
                    "role": "Medical Center Chief",
                    "full_name": str(body["chief_name"]).strip(),
                    "email": str(body["email"]).strip().lower(),
                    "university_id": uni["id"],
                    "university_code": uni["code"],
                    "university_name": uni["name"],
                    "exp": int(time.time()) + SESSION_TTL_SECONDS,
                }
                self._send_json(HTTPStatus.OK, {"authenticated": True, "admin_token": sign_payload(admin_payload), "admin": admin_payload})
                return

            if path == "/api/auth/request-otp":
                required = ["role", "university_name", "full_name", "member_id", "email"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                role = str(body["role"]).strip()
                if role not in ("Student", "Teacher / Faculty", "Officer", "Staff / Employee"):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid role selected"})
                    return
                email = str(body["email"]).strip().lower()
                if "@" not in email or "." not in email.split("@")[-1]:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Please enter a valid email address"})
                    return
                university_name = str(body["university_name"]).strip()
                full_name = str(body["full_name"]).strip()
                member_id = str(body["member_id"]).strip()
                id_error = validate_member_id(role, member_id)
                if id_error:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": id_error})
                    return
                otp_code = f"{secrets.randbelow(900000) + 100000}"
                otp_hash = _hash_otp(email, otp_code)
                expires_at = int(time.time()) + OTP_TTL_SECONDS
                store.record_otp(email, full_name, role, university_name, member_id, otp_hash, expires_at)
                try:
                    delivery = send_otp_email(email, full_name, role, university_name, member_id, otp_code)
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.BAD_GATEWAY,
                        {"error": f"Failed to send email from {os.environ.get('SMTP_EMAIL', DEFAULT_SENDER_EMAIL)}: {exc}"},
                    )
                    return
                challenge_token = sign_payload(
                    {
                        "email": email,
                        "full_name": full_name,
                        "role": role,
                        "university_name": university_name,
                        "member_id": member_id,
                        "otp_hash": otp_hash,
                        "exp": expires_at,
                    }
                )
                resp: dict[str, Any] = {
                    "challenge_token": challenge_token,
                    "email": email,
                    "sender": delivery["sender"],
                    "mode": delivery["mode"],
                    "expires_in_seconds": OTP_TTL_SECONDS,
                }
                self._send_json(HTTPStatus.OK, resp)
                return

            if path == "/api/auth/verify-otp":
                challenge_token = str(body.get("challenge_token", "")).strip()
                otp_code = str(body.get("otp_code", "")).strip()
                if not challenge_token or not otp_code:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Verification challenge and code are required"})
                    return
                challenge = verify_signed_payload(challenge_token)
                if not challenge:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Verification code expired or invalid. Please request a new code."})
                    return
                candidate_hash = _hash_otp(challenge["email"], otp_code)
                if not hmac.compare_digest(candidate_hash, challenge["otp_hash"]):
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Incorrect verification code. Please try again."})
                    return
                store.mark_otp_verified(challenge["email"], challenge["otp_hash"])
                matched_uni = store.find_university_by_name_or_code(challenge["university_name"])
                session_payload = {
                    "email": challenge["email"],
                    "full_name": challenge["full_name"],
                    "role": challenge["role"],
                    "university_name": matched_uni["name"] if matched_uni else challenge["university_name"],
                    "university_id": matched_uni["id"] if matched_uni else None,
                    "university_code": matched_uni["code"] if matched_uni else None,
                    "member_id": challenge["member_id"],
                    "is_admin": False,
                    "exp": int(time.time()) + SESSION_TTL_SECONDS,
                }
                self._send_json(
                    HTTPStatus.OK,
                    {"verified": True, "session_token": sign_payload(session_payload), "user": session_payload},
                )
                return

            if path == "/api/universities":
                required = ["code", "name", "type", "city", "medical_center_name", "hotline", "email"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                code = str(body["code"]).strip().upper()
                try:
                    uni = store.create_university(
                        {
                            "code": code,
                            "name": str(body["name"]).strip(),
                            "type": body["type"] if body["type"] in ("Public", "Private") else "Public",
                            "city": str(body["city"]).strip(),
                            "medical_center_name": str(body["medical_center_name"]).strip(),
                            "hotline": str(body["hotline"]).strip(),
                            "email": str(body["email"]).strip(),
                            "has_veterinary": 1 if body.get("has_veterinary") else 0,
                            "hours": str(body.get("hours") or "8:30 AM - 5:00 PM").strip(),
                        }
                    )
                    self._send_json(HTTPStatus.CREATED, {"university": uni})
                except SupabaseError as exc:
                    if exc.status == 409:
                        self._send_json(HTTPStatus.CONFLICT, {"error": f"University code '{code}' already exists"})
                    else:
                        raise
                return

            if path == "/api/appointments":
                session = self._extract_session() or self._extract_admin_session()
                if not session:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Please login with your university account first to book an appointment."})
                    return
                required = ["university_id", "staff_id", "patient_name", "university_member_id", "user_type", "phone", "appointment_date", "time_slot", "reason"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                uni_id = int(body["university_id"])
                if session.get("university_id") is not None and int(session["university_id"]) != uni_id:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": f"You can only book appointments at your own university ({session.get('university_name', 'your campus')})."})
                    return
                id_error = validate_member_id(str(body["user_type"]).strip(), str(body["university_member_id"]).strip())
                if id_error:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": id_error})
                    return
                uni_code = store.get_university_code(uni_id)
                if not uni_code:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "University not found"})
                    return
                token = generate_token(uni_code)
                while store.appointment_token_exists(token):
                    token = generate_token(uni_code)
                appt = store.create_appointment(
                    {
                        "token": token,
                        "university_id": uni_id,
                        "staff_id": int(body["staff_id"]),
                        "patient_name": str(body["patient_name"]).strip(),
                        "university_member_id": str(body["university_member_id"]).strip(),
                        "user_type": str(body["user_type"]).strip(),
                        "phone": str(body["phone"]).strip(),
                        "appointment_date": str(body["appointment_date"]).strip(),
                        "time_slot": str(body["time_slot"]).strip(),
                        "reason": str(body["reason"]).strip(),
                        "status": "Pending",
                    }
                )
                self._send_json(HTTPStatus.CREATED, {"appointment": appt})
                return

            if path == "/api/staff":
                required = ["university_id", "name", "role", "specialization", "schedule", "room"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                status = body.get("status", "On Duty")
                if status not in ("On Duty", "In Consultation", "Off Duty"):
                    status = "On Duty"
                row = store.create_staff(
                    {
                        "university_id": int(body["university_id"]),
                        "name": str(body["name"]).strip(),
                        "role": str(body["role"]).strip(),
                        "specialization": str(body["specialization"]).strip(),
                        "schedule": str(body["schedule"]).strip(),
                        "room": str(body["room"]).strip(),
                        "status": status,
                    }
                )
                self._send_json(HTTPStatus.CREATED, {"staff": row})
                return

            if path == "/api/medicines":
                required = ["university_id", "name", "generic_name", "category", "unit"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                item = store.create_medicine(
                    {
                        "university_id": int(body["university_id"]),
                        "name": str(body["name"]).strip(),
                        "generic_name": str(body["generic_name"]).strip(),
                        "category": str(body["category"]).strip(),
                        "quantity": max(0, int(body.get("quantity", 0))),
                        "unit": str(body["unit"]).strip(),
                        "fee_bdt": max(0.0, float(body.get("fee_bdt", 0))),
                        "notes": str(body.get("notes", "")).strip(),
                    },
                    stock_status,
                )
                self._send_json(HTTPStatus.CREATED, {"medicine": item})
                return

            if path == "/api/services":
                required = ["university_id", "name", "category", "description"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                row = store.create_service(
                    {
                        "university_id": int(body["university_id"]),
                        "name": str(body["name"]).strip(),
                        "category": str(body["category"]).strip(),
                        "is_veterinary": 1 if body.get("is_veterinary") else 0,
                        "fee_student_bdt": max(0.0, float(body.get("fee_student_bdt", 0))),
                        "fee_staff_bdt": max(0.0, float(body.get("fee_staff_bdt", 0))),
                        "description": str(body["description"]).strip(),
                    }
                )
                self._send_json(HTTPStatus.CREATED, {"service": row})
                return

            if path == "/api/emergencies":
                required = ["university_id", "name", "kind", "phone", "distance", "address", "availability"]
                missing = [k for k in required if not str(body.get(k, "")).strip()]
                if missing:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing fields: {', '.join(missing)}"})
                    return
                if not self._require_admin_for_university(int(body["university_id"])):
                    return
                kind = str(body["kind"]).strip()
                if kind not in ("Ambulance", "Hospital", "Campus Emergency"):
                    kind = "Campus Emergency"
                row = store.create_emergency(
                    {
                        "university_id": int(body["university_id"]),
                        "name": str(body["name"]).strip(),
                        "kind": kind,
                        "phone": str(body["phone"]).strip(),
                        "distance": str(body["distance"]).strip(),
                        "address": str(body["address"]).strip(),
                        "availability": str(body["availability"]).strip(),
                    }
                )
                self._send_json(HTTPStatus.CREATED, {"emergency": row})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint"})
        except SupabaseError as exc:
            self._send_json(HTTPStatus.BAD_GATEWAY, {"error": f"Supabase error ({exc.status}): {exc.message}"})

    def _handle_api_patch(self, path: str, body: dict[str, Any]) -> None:
        parts = [p for p in path.split("/") if p]
        if len(parts) != 3 or not parts[2].isdigit():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Invalid PATCH endpoint"})
            return
        resource, item_id = parts[1], int(parts[2])

        if is_supabase_configured():
            store = SupabaseStore()
            try:
                if resource == "universities":
                    if not self._require_admin_for_university(item_id):
                        return
                    uni = store.get_university_by_id(item_id)
                    if not uni:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "University not found"})
                        return
                    updated = store.update_university(
                        item_id,
                        {
                            "medical_center_name": str(body.get("medical_center_name") or uni["medical_center_name"]).strip(),
                            "hours": str(body.get("hours") or uni["hours"]).strip(),
                            "hotline": str(body.get("hotline") or uni["hotline"]).strip(),
                            "email": str(body.get("email") or uni["email"]).strip(),
                            "has_veterinary": 1 if body.get("has_veterinary", uni["has_veterinary"]) else 0,
                        },
                    )
                    self._send_json(HTTPStatus.OK, {"university": updated})
                    return
                if resource == "staff":
                    owner_uni = store.get_record_university_id("staff", item_id)
                    if owner_uni is None or not self._require_admin_for_university(owner_uni):
                        return
                    status = body.get("status")
                    if status not in ("On Duty", "In Consultation", "Off Duty"):
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid staff status"})
                        return
                    self._send_json(HTTPStatus.OK, {"staff": store.update_staff_status(item_id, status)})
                    return
                if resource == "medicines":
                    owner_uni = store.get_record_university_id("medicines", item_id)
                    if owner_uni is None or not self._require_admin_for_university(owner_uni):
                        return
                    if "quantity" not in body:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Quantity required"})
                        return
                    qty = max(0, int(body["quantity"]))
                    self._send_json(HTTPStatus.OK, {"medicine": store.update_medicine_qty(item_id, qty, stock_status)})
                    return
                if resource == "appointments":
                    owner_uni = store.get_record_university_id("appointments", item_id)
                    if owner_uni is None or not self._require_admin_for_university(owner_uni):
                        return
                    status = body.get("status")
                    if status not in ("Pending", "Confirmed", "Completed", "Cancelled"):
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid appointment status"})
                        return
                    self._send_json(HTTPStatus.OK, {"appointment": store.update_appointment_status(item_id, status)})
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown resource"})
            except SupabaseError as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": f"Supabase error ({exc.status}): {exc.message}"})
            return

        with get_connection() as conn:
            if resource == "universities":
                if not self._require_admin_for_university(item_id):
                    return
                uni = conn.execute("SELECT * FROM universities WHERE id = ?", (item_id,)).fetchone()
                if not uni:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "University not found"})
                    return
                conn.execute(
                    """
                    UPDATE universities
                    SET medical_center_name = ?, hours = ?, hotline = ?, email = ?, has_veterinary = ?
                    WHERE id = ?
                    """,
                    (
                        str(body.get("medical_center_name") or uni["medical_center_name"]).strip(),
                        str(body.get("hours") or uni["hours"]).strip(),
                        str(body.get("hotline") or uni["hotline"]).strip(),
                        str(body.get("email") or uni["email"]).strip(),
                        1 if body.get("has_veterinary", uni["has_veterinary"]) else 0,
                        item_id,
                    ),
                )
                updated = conn.execute("SELECT * FROM universities WHERE id = ?", (item_id,)).fetchone()
                self._send_json(HTTPStatus.OK, {"university": dict(updated)})
                return

            if resource == "staff":
                existing = conn.execute("SELECT * FROM staff WHERE id = ?", (item_id,)).fetchone()
                if not existing:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Staff member not found"})
                    return
                if not self._require_admin_for_university(existing["university_id"]):
                    return
                status = body.get("status", existing["status"])
                if status not in ("On Duty", "In Consultation", "Off Duty"):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid staff status"})
                    return
                schedule = str(body.get("schedule") or existing["schedule"]).strip()
                room = str(body.get("room") or existing["room"]).strip()
                conn.execute("UPDATE staff SET status = ?, schedule = ?, room = ? WHERE id = ?", (status, schedule, room, item_id))
                row = conn.execute("SELECT * FROM staff WHERE id = ?", (item_id,)).fetchone()
                self._send_json(HTTPStatus.OK, {"staff": dict(row)})
                return

            if resource == "medicines":
                existing = conn.execute("SELECT * FROM medicines WHERE id = ?", (item_id,)).fetchone()
                if not existing:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Medicine not found"})
                    return
                if not self._require_admin_for_university(existing["university_id"]):
                    return
                if "quantity" not in body:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Quantity required"})
                    return
                qty = max(0, int(body["quantity"]))
                conn.execute("UPDATE medicines SET quantity = ? WHERE id = ?", (qty, item_id))
                item = dict(conn.execute("SELECT * FROM medicines WHERE id = ?", (item_id,)).fetchone())
                item["status"] = stock_status(item["quantity"])
                self._send_json(HTTPStatus.OK, {"medicine": item})
                return

            if resource == "appointments":
                existing = conn.execute("SELECT * FROM appointments WHERE id = ?", (item_id,)).fetchone()
                if not existing:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Appointment not found"})
                    return
                if not self._require_admin_for_university(existing["university_id"]):
                    return
                status = body.get("status")
                if status not in ("Pending", "Confirmed", "Completed", "Cancelled"):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid appointment status"})
                    return
                conn.execute("UPDATE appointments SET status = ? WHERE id = ?", (status, item_id))
                row = conn.execute("SELECT * FROM appointments WHERE id = ?", (item_id,)).fetchone()
                self._send_json(HTTPStatus.OK, {"appointment": dict(row)})
                return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown resource"})

    def _handle_api_delete(self, path: str) -> None:
        parts = [p for p in path.split("/") if p]
        if len(parts) != 3 or not parts[2].isdigit():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Invalid DELETE endpoint"})
            return
        resource, item_id = parts[1], int(parts[2])
        if resource not in ("staff", "medicines", "services", "emergencies"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unsupported resource"})
            return

        if is_supabase_configured():
            store = SupabaseStore()
            try:
                owner_uni = store.get_record_university_id(resource, item_id)
                if owner_uni is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Record not found"})
                    return
                if not self._require_admin_for_university(owner_uni):
                    return
                store.delete_record(resource, item_id)
                self._send_json(HTTPStatus.OK, {"deleted": True, "resource": resource, "id": item_id})
            except SupabaseError as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": f"Supabase error ({exc.status}): {exc.message}"})
            return

        with get_connection() as conn:
            existing = conn.execute(f"SELECT id, university_id FROM {resource} WHERE id = ?", (item_id,)).fetchone()
            if not existing:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Record not found"})
                return
            if not self._require_admin_for_university(existing["university_id"]):
                return
            conn.execute(f"DELETE FROM {resource} WHERE id = ?", (item_id,))
            self._send_json(HTTPStatus.OK, {"deleted": True, "resource": resource, "id": item_id})
