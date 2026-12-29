"""Zero-dependency Supabase PostgREST persistence layer for UniMed.

Uses Python's standard library (urllib.request) so it works identically on
Windows localhost and Vercel Python Serverless with no native DB wheel issues.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bd_universities import BANGLADESH_UNIVERSITIES


class SupabaseError(RuntimeError):
    """Raised when a Supabase PostgREST call fails."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def is_supabase_configured() -> bool:
    """Return True when SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are set."""
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = (
        os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        or os.environ.get("SUPABASE_KEY", "").strip()
    )
    return bool(url and key)


class SupabaseStore:
    """REST client + UniMed repository backed by Supabase PostgreSQL."""

    _seeded_checked: bool = False

    def __init__(self) -> None:
        self.base_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
        self.api_key = (
            os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
            or os.environ.get("SUPABASE_KEY", "").strip()
        )

    def _request(
        self,
        method: str,
        table: str,
        *,
        params: dict[str, Any] | None = None,
        payload: Any = None,
        prefer: str | None = None,
        count_only: bool = False,
    ) -> Any:
        url = f"{self.base_url}/rest/v1/{table}"
        if params:
            url = f"{url}?{urlencode(params, doseq=True)}"

        headers = {
            "apikey": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if prefer:
            headers["Prefer"] = prefer
        if count_only:
            headers["Prefer"] = "count=exact"
            headers["Range"] = "0-0"

        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8")
                if count_only:
                    content_range = resp.headers.get("Content-Range", "")
                    if "/" in content_range:
                        total_part = content_range.split("/")[-1]
                        if total_part.isdigit():
                            return int(total_part)
                    parsed = json.loads(raw) if raw else []
                    return len(parsed) if isinstance(parsed, list) else 0
                return json.loads(raw) if raw else []
        except HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            try:
                err_json = json.loads(err_body)
                msg = err_json.get("message") or err_json.get("error") or err_body
            except Exception:
                msg = err_body or str(exc)
            raise SupabaseError(exc.code, msg) from exc

    def _count(self, table: str, filters: dict[str, str] | None = None) -> int:
        params = {"select": "id"}
        if filters:
            params.update(filters)
        return int(self._request("GET", table, params=params, count_only=True))

    def ensure_seeded(self) -> None:
        """Seed all 162 Bangladesh universities and featured medical centers if empty."""
        if SupabaseStore._seeded_checked:
            return
        uni_count = self._count("universities")
        if uni_count == 0:
            rows = [
                {
                    "code": u[0],
                    "name": u[1],
                    "type": u[2],
                    "city": u[3],
                    "medical_center_name": u[4],
                    "hotline": u[5],
                    "email": u[6],
                    "has_veterinary": u[7],
                    "hours": u[8],
                }
                for u in BANGLADESH_UNIVERSITIES
            ]
            # Insert in chunks of 60 for fast, reliable PostgREST writes
            for i in range(0, len(rows), 60):
                self._request(
                    "POST",
                    "universities",
                    params={"on_conflict": "code"},
                    payload=rows[i : i + 60],
                    prefer="resolution=ignore-duplicates,return=minimal",
                )

        if self._count("staff") == 0:
            self._seed_featured_data()

        SupabaseStore._seeded_checked = True

    def _seed_featured_data(self) -> None:
        unis = self._request("GET", "universities", params={"select": "id,code"})
        uni_ids = {u["code"]: u["id"] for u in unis}
        required_codes = ("DU", "BUET", "BAU", "NSU", "BRACU")
        if not all(code in uni_ids for code in required_codes):
            return

        staff_rows = [
            {"university_id": uni_ids["DU"], "name": "Dr. Mahfuzur Rahman", "role": "Chief Medical Officer", "specialization": "Internal Medicine", "schedule": "Sun-Thu, 9:00 AM - 3:00 PM", "room": "Room 101", "status": "On Duty"},
            {"university_id": uni_ids["DU"], "name": "Dr. Nusrat Jahan", "role": "Senior Medical Officer", "specialization": "Gynecology & Primary Care", "schedule": "Sun-Thu, 10:00 AM - 4:00 PM", "room": "Room 104", "status": "In Consultation"},
            {"university_id": uni_ids["DU"], "name": "Dr. Tanvir Ahmed", "role": "Dental Surgeon", "specialization": "Dental & Oral Care", "schedule": "Sun-Wed, 9:00 AM - 2:00 PM", "room": "Dental Unit", "status": "On Duty"},
            {"university_id": uni_ids["DU"], "name": "Farhana Yasmin", "role": "Senior Staff Nurse", "specialization": "Emergency & Triage", "schedule": "Daily Shift, 8:00 AM - 4:00 PM", "room": "Triage Desk", "status": "On Duty"},
            {"university_id": uni_ids["BUET"], "name": "Dr. Kamrul Hasan", "role": "Chief Medical Officer", "specialization": "General Medicine", "schedule": "Sun-Thu, 8:30 AM - 2:30 PM", "room": "Room 201", "status": "On Duty"},
            {"university_id": uni_ids["BUET"], "name": "Dr. Farzana Kabir", "role": "Medical Officer", "specialization": "ENT & Respiratory Care", "schedule": "Sun-Thu, 2:00 PM - 8:00 PM", "room": "Room 203", "status": "On Duty"},
            {"university_id": uni_ids["BUET"], "name": "Md. Rafiqul Islam", "role": "Head Pharmacist", "specialization": "Pharmacy & Dispensing", "schedule": "Sun-Thu, 8:30 AM - 5:00 PM", "room": "Pharmacy Counter", "status": "On Duty"},
            {"university_id": uni_ids["BAU"], "name": "Dr. Shafiqul Alam", "role": "Principal Medical Officer", "specialization": "General & Rural Medicine", "schedule": "Sun-Thu, 8:30 AM - 3:00 PM", "room": "Block A - 02", "status": "On Duty"},
            {"university_id": uni_ids["BAU"], "name": "Dr. Tasnim Sultana", "role": "Veterinary Officer", "specialization": "Small Animal & Livestock Care", "schedule": "Sun-Thu, 9:00 AM - 4:00 PM", "room": "Vet Clinic Bay 1", "status": "On Duty"},
            {"university_id": uni_ids["BAU"], "name": "Dr. Mahmudul Haque", "role": "Veterinary Surgeon", "specialization": "Veterinary Surgery & Vaccination", "schedule": "Sun-Wed, 10:00 AM - 3:00 PM", "room": "Vet Clinic Bay 2", "status": "In Consultation"},
            {"university_id": uni_ids["NSU"], "name": "Dr. Sabrina Chowdhury", "role": "Campus Physician", "specialization": "General & Adolescent Medicine", "schedule": "Sun-Thu, 9:00 AM - 5:00 PM", "room": "SAC 4th Floor", "status": "On Duty"},
            {"university_id": uni_ids["NSU"], "name": "Tariq Mahmud", "role": "Paramedic & First Aid Officer", "specialization": "Trauma & First Aid", "schedule": "Sun-Thu, 8:30 AM - 6:00 PM", "room": "SAC First Aid", "status": "On Duty"},
            {"university_id": uni_ids["BRACU"], "name": "Dr. Ashraful Karim", "role": "Senior Campus Physician", "specialization": "Primary Care & Cardiology", "schedule": "Sun-Thu, 9:00 AM - 5:00 PM", "room": "Medical Suite 2B", "status": "On Duty"},
            {"university_id": uni_ids["BRACU"], "name": "Nadia Afrin", "role": "Registered Nurse", "specialization": "Student Wellness & Triage", "schedule": "Sun-Thu, 8:30 AM - 5:30 PM", "room": "Medical Suite 2A", "status": "Off Duty"},
        ]
        inserted_staff = self._request("POST", "staff", payload=staff_rows, prefer="return=representation")
        staff_map = {(s["university_id"], s["name"]): s["id"] for s in inserted_staff}

        meds_rows = [
            {"university_id": uni_ids["DU"], "name": "Napa 500mg", "generic_name": "Paracetamol", "category": "Analgesic / Fever", "quantity": 420, "unit": "Tablets", "fee_bdt": 0, "notes": "Free with valid Student ID"},
            {"university_id": uni_ids["DU"], "name": "Seclo 20mg", "generic_name": "Omeprazole", "category": "Gastric / Antacid", "quantity": 180, "unit": "Capsules", "fee_bdt": 0, "notes": "Free for registered students"},
            {"university_id": uni_ids["DU"], "name": "Alatrol 10mg", "generic_name": "Cetirizine", "category": "Antihistamine", "quantity": 28, "unit": "Tablets", "fee_bdt": 0, "notes": "Restock requested"},
            {"university_id": uni_ids["DU"], "name": "Oral Saline (ORS)", "generic_name": "Glucose Electrolytes", "category": "Rehydration", "quantity": 250, "unit": "Sachets", "fee_bdt": 0, "notes": "Available at Triage & Pharmacy"},
            {"university_id": uni_ids["DU"], "name": "Azithrocin 500mg", "generic_name": "Azithromycin", "category": "Antibiotic", "quantity": 0, "unit": "Tablets", "fee_bdt": 15, "notes": "Prescription required"},
            {"university_id": uni_ids["BUET"], "name": "Napa Extend 665mg", "generic_name": "Paracetamol", "category": "Analgesic / Fever", "quantity": 310, "unit": "Tablets", "fee_bdt": 0, "notes": "Free for BUET students"},
            {"university_id": uni_ids["BUET"], "name": "Sergel 20mg", "generic_name": "Esomeprazole", "category": "Gastric", "quantity": 145, "unit": "Capsules", "fee_bdt": 0, "notes": "Available at Counter 1"},
            {"university_id": uni_ids["BUET"], "name": "Fexo 120mg", "generic_name": "Fexofenadine", "category": "Allergy", "quantity": 22, "unit": "Tablets", "fee_bdt": 5, "notes": "Low stock alert"},
            {"university_id": uni_ids["BUET"], "name": "Savlon Antiseptic 100ml", "generic_name": "Chlorhexidine", "category": "First Aid", "quantity": 40, "unit": "Bottles", "fee_bdt": 0, "notes": "Dressing room stock"},
            {"university_id": uni_ids["BAU"], "name": "Napa 500mg", "generic_name": "Paracetamol", "category": "Analgesic", "quantity": 360, "unit": "Tablets", "fee_bdt": 0, "notes": "Human Health Wing"},
            {"university_id": uni_ids["BAU"], "name": "Rabies Vaccine (Vet)", "generic_name": "Inactivated Rabies", "category": "Veterinary Vaccine", "quantity": 18, "unit": "Vials", "fee_bdt": 120, "notes": "Cold-chain stored at Vet Clinic"},
            {"university_id": uni_ids["BAU"], "name": "Oxytetracycline Vet 100ml", "generic_name": "Oxytetracycline", "category": "Veterinary Antibiotic", "quantity": 24, "unit": "Bottles", "fee_bdt": 85, "notes": "Livestock & farm unit"},
            {"university_id": uni_ids["NSU"], "name": "Ace Plus", "generic_name": "Paracetamol + Caffeine", "category": "Pain / Fever", "quantity": 200, "unit": "Tablets", "fee_bdt": 0, "notes": "Free emergency dose"},
            {"university_id": uni_ids["NSU"], "name": "Losectil 20mg", "generic_name": "Omeprazole", "category": "Gastric", "quantity": 95, "unit": "Capsules", "fee_bdt": 0, "notes": "Available"},
            {"university_id": uni_ids["BRACU"], "name": "Napa 500mg", "generic_name": "Paracetamol", "category": "Analgesic", "quantity": 240, "unit": "Tablets", "fee_bdt": 0, "notes": "Student Wellness Wing"},
            {"university_id": uni_ids["BRACU"], "name": "Ventolin Inhaler", "generic_name": "Salbutamol", "category": "Respiratory", "quantity": 12, "unit": "Inhalers", "fee_bdt": 0, "notes": "Emergency asthma support"},
        ]
        self._request("POST", "medicines", payload=meds_rows, prefer="return=minimal")

        services_rows = [
            {"university_id": uni_ids["DU"], "name": "General OPD Consultation", "category": "Consultation", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 50, "description": "Primary medical consultation and prescription."},
            {"university_id": uni_ids["DU"], "name": "Complete Blood Count (CBC)", "category": "Diagnostics", "is_veterinary": 0, "fee_student_bdt": 80, "fee_staff_bdt": 150, "description": "Automated hematology test with same-day report."},
            {"university_id": uni_ids["DU"], "name": "Dental Scaling & Checkup", "category": "Dental", "is_veterinary": 0, "fee_student_bdt": 100, "fee_staff_bdt": 250, "description": "Basic oral examination and scaling."},
            {"university_id": uni_ids["DU"], "name": "ECG & Blood Pressure Check", "category": "Diagnostics", "is_veterinary": 0, "fee_student_bdt": 50, "fee_staff_bdt": 120, "description": "12-lead ECG screening."},
            {"university_id": uni_ids["BUET"], "name": "General & Emergency Consultation", "category": "Consultation", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 50, "description": "Walk-in and scheduled doctor checkups."},
            {"university_id": uni_ids["BUET"], "name": "Blood Glucose & Lipid Profile", "category": "Diagnostics", "is_veterinary": 0, "fee_student_bdt": 70, "fee_staff_bdt": 180, "description": "Fasting blood sugar and cholesterol panel."},
            {"university_id": uni_ids["BUET"], "name": "Physiotherapy Session", "category": "Therapy", "is_veterinary": 0, "fee_student_bdt": 50, "fee_staff_bdt": 150, "description": "Sports and posture injury rehabilitation."},
            {"university_id": uni_ids["BAU"], "name": "General Medical Consultation", "category": "Consultation", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 40, "description": "Campus medical checkup for students and employees."},
            {"university_id": uni_ids["BAU"], "name": "Pet & Livestock Vaccination", "category": "Veterinary Care", "is_veterinary": 1, "fee_student_bdt": 100, "fee_staff_bdt": 150, "description": "Rabies, PPR, and FMD immunization at BAU Vet Clinic."},
            {"university_id": uni_ids["BAU"], "name": "Veterinary Clinical Checkup & Surgery", "category": "Veterinary Care", "is_veterinary": 1, "fee_student_bdt": 80, "fee_staff_bdt": 150, "description": "Diagnostic evaluation and minor surgical care for animals."},
            {"university_id": uni_ids["NSU"], "name": "Primary Physician Consultation", "category": "Consultation", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 0, "description": "Covered under NSU student & staff wellness."},
            {"university_id": uni_ids["NSU"], "name": "First Aid & Nebulization", "category": "Emergency Care", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 0, "description": "Immediate respiratory and minor trauma care."},
            {"university_id": uni_ids["BRACU"], "name": "General Health Checkup", "category": "Consultation", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 0, "description": "Walk-in and appointment-based physician care."},
            {"university_id": uni_ids["BRACU"], "name": "Mental Health & Wellness Referral", "category": "Counseling", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 0, "description": "Coordinated support with BRACU Counseling Unit."},
        ]
        self._request("POST", "services", payload=services_rows, prefer="return=minimal")

        emergencies_rows = [
            {"university_id": uni_ids["DU"], "name": "DU Medical Centre Ambulance 1", "kind": "Ambulance", "phone": "+880-1711-000101", "distance": "On Campus", "address": "Nilkhet Road, Dhaka 1000", "availability": "24/7 Active"},
            {"university_id": uni_ids["DU"], "name": "Dhaka Medical College Hospital (DMCH)", "kind": "Hospital", "phone": "+880-2-55165088", "distance": "0.6 km", "address": "Secretariat Rd, Dhaka 1000", "availability": "24/7 Emergency & Trauma"},
            {"university_id": uni_ids["DU"], "name": "Bangabandhu Sheikh Mujib Medical University (BSMMU)", "kind": "Hospital", "phone": "+880-2-55165760", "distance": "1.4 km", "address": "Shahbagh, Dhaka 1000", "availability": "24/7 Multi-Specialty"},
            {"university_id": uni_ids["BUET"], "name": "BUET Emergency Ambulance", "kind": "Ambulance", "phone": "+880-1711-000202", "distance": "On Campus", "address": "Polashi Gate, BUET, Dhaka", "availability": "24/7 Active"},
            {"university_id": uni_ids["BUET"], "name": "Dhaka Medical College Hospital (DMCH)", "kind": "Hospital", "phone": "+880-2-55165088", "distance": "0.5 km", "address": "Secretariat Rd, Dhaka 1000", "availability": "24/7 Emergency & Burn Unit"},
            {"university_id": uni_ids["BAU"], "name": "BAU Campus & Vet Emergency Desk", "kind": "Campus Emergency", "phone": "+880-1712-334455", "distance": "On Campus", "address": "BAU Medical Wing, Mymensingh", "availability": "24/7 On-Call"},
            {"university_id": uni_ids["BAU"], "name": "Mymensingh Medical College Hospital", "kind": "Hospital", "phone": "+880-91-66063", "distance": "4.8 km", "address": "Charpara, Mymensingh", "availability": "24/7 Emergency"},
            {"university_id": uni_ids["NSU"], "name": "Evercare Hospital Dhaka", "kind": "Hospital", "phone": "10678", "distance": "1.1 km", "address": "Plot 81, Block E, Bashundhara R/A", "availability": "24/7 Emergency & Cardiac"},
            {"university_id": uni_ids["NSU"], "name": "NSU Campus Rapid Response", "kind": "Ambulance", "phone": "+880-1713-000404", "distance": "On Campus", "address": "Bashundhara Gate 2, Dhaka", "availability": "8:00 AM - 10:00 PM"},
            {"university_id": uni_ids["BRACU"], "name": "AMZ Hospital & Emergency", "kind": "Hospital", "phone": "+880-1847-331010", "distance": "0.9 km", "address": "Cha-80/3, Progoti Sarani, Badda", "availability": "24/7 Emergency"},
            {"university_id": uni_ids["BRACU"], "name": "BRACU Medical Rapid Desk", "kind": "Campus Emergency", "phone": "+880-1714-000505", "distance": "On Campus", "address": "Merul Badda Campus, Dhaka", "availability": "8:30 AM - 8:00 PM"},
        ]
        self._request("POST", "emergencies", payload=emergencies_rows, prefer="return=minimal")

        sample_appointments = [
            {"token": "UM-DU-1001", "university_id": uni_ids["DU"], "staff_id": staff_map[(uni_ids["DU"], "Dr. Mahfuzur Rahman")], "patient_name": "Ariful Islam", "university_member_id": "DU-2021-4102", "user_type": "Student", "phone": "01711-223344", "appointment_date": "2026-12-15", "time_slot": "10:00 AM", "reason": "Seasonal fever and sore throat", "status": "Confirmed"},
            {"token": "UM-BUET-2001", "university_id": uni_ids["BUET"], "staff_id": staff_map[(uni_ids["BUET"], "Dr. Kamrul Hasan")], "patient_name": "Tasnim Chowdhury", "university_member_id": "BUET-1905042", "user_type": "Student", "phone": "01819-556677", "appointment_date": "2026-12-15", "time_slot": "11:30 AM", "reason": "Routine blood pressure checkup", "status": "Pending"},
            {"token": "UM-BAU-3001", "university_id": uni_ids["BAU"], "staff_id": staff_map[(uni_ids["BAU"], "Dr. Tasnim Sultana")], "patient_name": "Prof. Rezaul Karim", "university_member_id": "BAU-FAC-089", "user_type": "Faculty", "phone": "01715-889900", "appointment_date": "2026-12-16", "time_slot": "09:30 AM", "reason": "Veterinary vaccination appointment for dairy unit", "status": "Confirmed"},
        ]
        self._request(
            "POST",
            "appointments",
            params={"on_conflict": "token"},
            payload=sample_appointments,
            prefer="resolution=ignore-duplicates,return=minimal",
        )

    def _ensure_university_defaults(self, uni: dict[str, Any]) -> None:
        uni_id = uni["id"]
        if self._count("staff", {"university_id": f"eq.{uni_id}"}) > 0:
            return
        code = uni["code"]
        city = uni["city"]
        hotline = uni["hotline"]
        has_vet = bool(uni["has_veterinary"])

        starter_staff = [
            {"university_id": uni_id, "name": f"Dr. Chief Medical Officer ({code})", "role": "Chief Medical Officer", "specialization": "General & Primary Medicine", "schedule": "Sun-Thu, 9:00 AM - 3:00 PM", "room": "Medical Room 101", "status": "On Duty"},
            {"university_id": uni_id, "name": f"Senior Staff Nurse ({code})", "role": "Senior Staff Nurse", "specialization": "First Aid & Triage", "schedule": "Sun-Thu, 8:30 AM - 4:30 PM", "room": "Triage Desk", "status": "On Duty"},
        ]
        if has_vet:
            starter_staff.append(
                {"university_id": uni_id, "name": f"Dr. Campus Veterinary Officer ({code})", "role": "Veterinary Officer", "specialization": "Animal Health & Vaccination", "schedule": "Sun-Thu, 9:00 AM - 4:00 PM", "room": "Vet Clinic Unit", "status": "On Duty"}
            )
        self._request("POST", "staff", payload=starter_staff, prefer="return=minimal")

        starter_meds = [
            {"university_id": uni_id, "name": "Napa 500mg", "generic_name": "Paracetamol", "category": "Analgesic / Fever", "quantity": 320, "unit": "Tablets", "fee_bdt": 0, "notes": "Free with valid University ID"},
            {"university_id": uni_id, "name": "Napa Extra", "generic_name": "Paracetamol + Caffeine", "category": "Headache / Pain", "quantity": 180, "unit": "Tablets", "fee_bdt": 0, "notes": "Free at Campus Pharmacy"},
            {"university_id": uni_id, "name": "Seclo 20mg", "generic_name": "Omeprazole", "category": "Gastric / Antacid", "quantity": 210, "unit": "Capsules", "fee_bdt": 0, "notes": "Campus Pharmacy"},
            {"university_id": uni_id, "name": "Sergel 20mg", "generic_name": "Esomeprazole", "category": "Acidity / Ulcer", "quantity": 160, "unit": "Capsules", "fee_bdt": 0, "notes": "Free for students"},
            {"university_id": uni_id, "name": "Orsaline-N (ORS)", "generic_name": "Glucose Electrolytes", "category": "Rehydration", "quantity": 260, "unit": "Sachets", "fee_bdt": 0, "notes": "Available at Triage Desk"},
            {"university_id": uni_id, "name": "Alatrol 10mg", "generic_name": "Cetirizine", "category": "Antihistamine / Allergy", "quantity": 90, "unit": "Tablets", "fee_bdt": 0, "notes": "Seasonal allergy relief"},
            {"university_id": uni_id, "name": "Fexo 120mg", "generic_name": "Fexofenadine", "category": "Allergy / Rhinitis", "quantity": 65, "unit": "Tablets", "fee_bdt": 5, "notes": "Non-drowsy antihistamine"},
            {"university_id": uni_id, "name": "Monas 10mg", "generic_name": "Montelukast", "category": "Respiratory / Asthma", "quantity": 50, "unit": "Tablets", "fee_bdt": 10, "notes": "Prescription advised"},
            {"university_id": uni_id, "name": "Azithrocin 500mg", "generic_name": "Azithromycin", "category": "Antibiotic", "quantity": 45, "unit": "Tablets", "fee_bdt": 15, "notes": "Doctor prescription required"},
            {"university_id": uni_id, "name": "Ceevit 250mg", "generic_name": "Vitamin C", "category": "Immunity / Supplement", "quantity": 200, "unit": "Chewable Tabs", "fee_bdt": 0, "notes": "Free for students"},
            {"university_id": uni_id, "name": "Algin 50mg", "generic_name": "Tiemonium Methylsulphate", "category": "Abdominal Cramp", "quantity": 75, "unit": "Tablets", "fee_bdt": 5, "notes": "Campus Pharmacy"},
            {"university_id": uni_id, "name": "Savlon Antiseptic 100ml", "generic_name": "Chlorhexidine + Cetrimide", "category": "First Aid", "quantity": 40, "unit": "Bottles", "fee_bdt": 0, "notes": "Dressing & wound care"},
            {"university_id": uni_id, "name": "Burnol Cream 20g", "generic_name": "Aminacrine + Cetrimide", "category": "Burn First Aid", "quantity": 28, "unit": "Tubes", "fee_bdt": 0, "notes": "Low stock - emergency burns"},
            {"university_id": uni_id, "name": "Sterile Bandage & Gauze Roll", "generic_name": "Cotton Surgical Gauze", "category": "First Aid Dressing", "quantity": 110, "unit": "Rolls", "fee_bdt": 0, "notes": "Triage & trauma kit"},
        ]
        if has_vet:
            starter_meds.extend([
                {"university_id": uni_id, "name": "Rabies Vaccine (Vet)", "generic_name": "Inactivated Rabies", "category": "Veterinary Vaccine", "quantity": 20, "unit": "Vials", "fee_bdt": 120, "notes": "Cold-chain stored at Vet Clinic"},
                {"university_id": uni_id, "name": "Oxytetracycline Vet 100ml", "generic_name": "Oxytetracycline", "category": "Veterinary Antibiotic", "quantity": 25, "unit": "Bottles", "fee_bdt": 85, "notes": "Livestock & campus animal care"},
            ])
        self._request("POST", "medicines", payload=starter_meds, prefer="return=minimal")

        starter_services = [
            {"university_id": uni_id, "name": "General OPD Consultation", "category": "Consultation", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 50, "description": "Primary physician checkup and prescription."},
            {"university_id": uni_id, "name": "First Aid & Blood Pressure Screening", "category": "Emergency Care", "is_veterinary": 0, "fee_student_bdt": 0, "fee_staff_bdt": 0, "description": "Immediate dressing, BP check, and triage."},
        ]
        if has_vet:
            starter_services.append(
                {"university_id": uni_id, "name": "Campus Veterinary Consultation & Vaccination", "category": "Veterinary Care", "is_veterinary": 1, "fee_student_bdt": 80, "fee_staff_bdt": 150, "description": "Animal checkup and vaccination at university veterinary unit."}
            )
        self._request("POST", "services", payload=starter_services, prefer="return=minimal")

        starter_emergencies = [
            {"university_id": uni_id, "name": f"{code} Campus Medical Hotline", "kind": "Campus Emergency", "phone": hotline, "distance": "On Campus", "address": f"{uni['medical_center_name']}, {city}", "availability": uni["hours"]},
            {"university_id": uni_id, "name": f"{city} District / Sadar Referral Hospital", "kind": "Hospital", "phone": "999", "distance": "Nearby", "address": f"{city}, Bangladesh", "availability": "24/7 Emergency"},
        ]
        self._request("POST", "emergencies", payload=starter_emergencies, prefer="return=minimal")

    def get_overview(self) -> dict[str, Any]:
        unis = self._request("GET", "universities", params={"select": "*", "order": "name.asc"})
        stats = {
            "universities": len(unis),
            "doctors_on_duty": self._count("staff", {"status": "eq.On Duty"}),
            "medicines_tracked": self._count("medicines"),
            "appointments_total": self._count("appointments"),
        }
        return {"universities": unis, "stats": stats, "storage": "supabase"}

    def get_university_data(self, uni_id: int, stock_status_fn: Any) -> dict[str, Any] | None:
        unis = self._request("GET", "universities", params={"select": "*", "id": f"eq.{uni_id}"})
        if not unis:
            return None
        uni = unis[0]
        self._ensure_university_defaults(uni)
        staff = self._request("GET", "staff", params={"select": "*", "university_id": f"eq.{uni_id}", "order": "id.asc"})
        meds_raw = self._request("GET", "medicines", params={"select": "*", "university_id": f"eq.{uni_id}", "order": "name.asc"})
        meds = []
        for item in meds_raw:
            item["status"] = stock_status_fn(int(item["quantity"]))
            meds.append(item)
        services = self._request("GET", "services", params={"select": "*", "university_id": f"eq.{uni_id}", "order": "is_veterinary.asc,name.asc"})
        emergencies = self._request("GET", "emergencies", params={"select": "*", "university_id": f"eq.{uni_id}", "order": "kind.asc,name.asc"})
        appts_raw = self._request(
            "GET",
            "appointments",
            params={"select": "*,staff(name,room)", "university_id": f"eq.{uni_id}", "order": "id.desc"},
        )
        appointments = []
        for row in appts_raw:
            s_info = row.pop("staff", None) or {}
            row["doctor_name"] = s_info.get("name", "")
            row["doctor_room"] = s_info.get("room", "")
            appointments.append(row)

        return {
            "university": uni,
            "staff": staff,
            "medicines": meds,
            "services": services,
            "emergencies": emergencies,
            "appointments": appointments,
        }

    def lookup_appointments(self, term: str) -> list[dict[str, Any]]:
        safe_term = term.replace(",", "").replace("(", "").replace(")", "")
        rows = self._request(
            "GET",
            "appointments",
            params={
                "select": "*,universities(name,code),staff(name,room)",
                "or": f"(token.ilike.{safe_term},university_member_id.ilike.{safe_term})",
                "order": "id.desc",
            },
        )
        results = []
        for row in rows:
            u_info = row.pop("universities", None) or {}
            s_info = row.pop("staff", None) or {}
            row["university_name"] = u_info.get("name", "")
            row["university_code"] = u_info.get("code", "")
            row["doctor_name"] = s_info.get("name", "")
            row["doctor_room"] = s_info.get("room", "")
            results.append(row)
        return results

    def record_otp(self, email: str, full_name: str, role: str, university_name: str, member_id: str, otp_hash: str, expires_at: int) -> None:
        self._request(
            "POST",
            "otp_verifications",
            payload={
                "email": email,
                "full_name": full_name,
                "role": role,
                "university_name": university_name,
                "member_id": member_id,
                "otp_hash": otp_hash,
                "expires_at": expires_at,
            },
            prefer="return=minimal",
        )

    def mark_otp_verified(self, email: str, otp_hash: str) -> None:
        self._request(
            "PATCH",
            "otp_verifications",
            params={"email": f"eq.{email}", "otp_hash": f"eq.{otp_hash}"},
            payload={"verified": 1},
            prefer="return=minimal",
        )

    def create_university(self, data: dict[str, Any]) -> dict[str, Any]:
        inserted = self._request("POST", "universities", payload=data, prefer="return=representation")
        uni = inserted[0]
        self._request(
            "POST",
            "emergencies",
            payload={
                "university_id": uni["id"],
                "name": f"{uni['code']} Medical Center Hotline",
                "kind": "Campus Emergency",
                "phone": uni["hotline"],
                "distance": "On Campus",
                "address": uni["city"],
                "availability": "24/7 Campus Desk",
            },
            prefer="return=minimal",
        )
        return uni

    def get_university_code(self, uni_id: int) -> str | None:
        rows = self._request("GET", "universities", params={"select": "code", "id": f"eq.{uni_id}"})
        return rows[0]["code"] if rows else None

    def appointment_token_exists(self, token: str) -> bool:
        return self._count("appointments", {"token": f"eq.{token}"}) > 0

    def create_appointment(self, data: dict[str, Any]) -> dict[str, Any]:
        inserted = self._request("POST", "appointments", payload=data, prefer="return=representation")
        appt = inserted[0]
        staff_rows = self._request("GET", "staff", params={"select": "name,room", "id": f"eq.{appt['staff_id']}"})
        if staff_rows:
            appt["doctor_name"] = staff_rows[0]["name"]
            appt["doctor_room"] = staff_rows[0]["room"]
        return appt

    def create_staff(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "staff", payload=data, prefer="return=representation")[0]

    def create_medicine(self, data: dict[str, Any], stock_status_fn: Any) -> dict[str, Any]:
        item = self._request("POST", "medicines", payload=data, prefer="return=representation")[0]
        item["status"] = stock_status_fn(int(item["quantity"]))
        return item

    def create_service(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "services", payload=data, prefer="return=representation")[0]

    def update_staff_status(self, item_id: int, status: str) -> dict[str, Any]:
        return self._request(
            "PATCH",
            "staff",
            params={"id": f"eq.{item_id}"},
            payload={"status": status},
            prefer="return=representation",
        )[0]

    def update_medicine_qty(self, item_id: int, qty: int, stock_status_fn: Any) -> dict[str, Any]:
        item = self._request(
            "PATCH",
            "medicines",
            params={"id": f"eq.{item_id}"},
            payload={"quantity": qty},
            prefer="return=representation",
        )[0]
        item["status"] = stock_status_fn(int(item["quantity"]))
        return item

    def get_university_by_id(self, uni_id: int) -> dict[str, Any] | None:
        rows = self._request("GET", "universities", params={"select": "*", "id": f"eq.{uni_id}"})
        return rows[0] if rows else None

    def find_university_by_name_or_code(self, name_or_code: str) -> dict[str, Any] | None:
        safe = name_or_code.replace(",", "").replace("(", "").replace(")", "").strip()
        rows = self._request(
            "GET",
            "universities",
            params={"select": "id,code,name", "or": f"(name.ilike.{safe},code.ilike.{safe})", "limit": "1"},
        )
        return rows[0] if rows else None

    def update_university(self, uni_id: int, data: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "PATCH",
            "universities",
            params={"id": f"eq.{uni_id}"},
            payload=data,
            prefer="return=representation",
        )[0]

    def create_emergency(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "emergencies", payload=data, prefer="return=representation")[0]

    def get_record_university_id(self, table: str, item_id: int) -> int | None:
        rows = self._request("GET", table, params={"select": "id,university_id", "id": f"eq.{item_id}"})
        return int(rows[0]["university_id"]) if rows else None

    def delete_record(self, table: str, item_id: int) -> None:
        self._request("DELETE", table, params={"id": f"eq.{item_id}"}, prefer="return=minimal")

    def update_appointment_status(self, item_id: int, status: str) -> dict[str, Any]:
        return self._request(
            "PATCH",
            "appointments",
            params={"id": f"eq.{item_id}"},
            payload={"status": status},
            prefer="return=representation",
        )[0]
