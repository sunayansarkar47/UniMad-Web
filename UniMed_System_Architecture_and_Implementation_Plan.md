# UniMed — Final System Architecture & Implementation Plan

> **System:** UniMed – A Unified Digital Healthcare Platform for Universities in Bangladesh  
> **Codebase:** [UniMed](file:///c:/Users/Elitebook/Documents/UniMed) · **Backup:** [D:\Lab AR\UniMed](file:///D:/Lab%20AR/UniMed)  
> **Stack:** Python 3.14 (`http.server`, `sqlite3`, `smtplib`) · Vanilla HTML5 / CSS3 / ES6 · Vercel Serverless (`api/index.py` + `public/`)

---

## 1. Complete Feature List

### Implemented Features (Current Working Prototype)
1. **All-Bangladesh University Directory (162 Universities):** Preloaded UGC-recognized Public (56) and Private (106) universities across Bangladesh with live search/filtering by code, name, city, or type.
2. **University Medical Center Integration & Onboarding:** Individual portal view per university (medical center name, hours, hotline, email, veterinary badge) plus **+ Register University** form to onboard new institutions live.
3. **Real-Time Doctor & Staff Availability:** View active doctors, nurses, pharmacists, and veterinary officers with specialization, shift schedule, room, and live status (`On Duty`, `In Consultation`, `Off Duty`), plus search, status filter, and 1-click booking shortcut.
4. **Campus Pharmacy & Medicine Stock Tracking:** Live inventory table with generic name, category, quantity, unit, BDT fee (`Free` or subsidized), notes, and auto-computed stock status (`In Stock`, `Low Stock`, `Out of Stock`).
5. **Online Appointment Booking & Status Tracking:** Book consultations for Students, Teachers/Faculty, Officers, and Staff; generates unique token (`UM-<CODE>-XXXX`); track status by Token or University ID.
6. **Medical & Veterinary Services Fee Directory:** Transparent Student vs. Faculty/Staff fee schedule in BDT with dedicated **Veterinary Services** filtering for agricultural/veterinary campuses (e.g., BAU, CVASU, SAU, RU, HSTU, PSTU, BSMRAU, KAU, HAU, GB).
7. **Emergency Hospital & Ambulance Directory:** Per-university campus ambulance, emergency desk, nearby referral hospitals (distance, availability, 1-click copy hotline), and Bangladesh National Emergency **999** banner.
8. **University Medical Admin Dashboard:** Per-university management panel to approve/complete/cancel appointments, toggle doctor/staff duty status, adjust medicine stock (`-10` / `+25`), and add new staff, medicines, or medical/veterinary services.
9. **1-Click Top-Bar Login / Logout Portal:** Persistent top-bar **Login** button (or logged-in user badge + **Logout** button) opening a clean modal with 1-click Role Pills (`Student`, `Teacher`, `Officer`, `Staff`), searchable university selector (pre-selected to active campus), and 2-step email OTP verification.
10. **Real Student & Employee ID Validation:** Frontend and backend validation rejecting dummy/placeholder IDs (`123456`, `000000`, `TEST`, short strings) and enforcing realistic university ID format (6–22 chars, minimum 4 numeric digits).
11. **Gmail SMTP Verification Delivery:** Sends 6-digit HTML + plain-text verification codes from `xrainbow47@gmail.com` via `smtp.gmail.com:587` (STARTTLS), with automatic local preview fallback when `SMTP_APP_PASSWORD` is unset.
12. **Verified General Health, First Aid & Seasonal Awareness Page:** Identity-gated portal featuring auto-detected Bangladesh seasonal disease alerts (**Winter** Nov–Feb, **Summer** Mar–May, **Monsoon** Jun–Oct) with season switcher, plus searchable step-by-step **First Aid (প্রাথমিক চিকিৎসা)** cards (Do's & Don'ts).
13. **Auto-Updating Checklist & Backup Sync:** Workspace rule (`GEMINI.md`) + `sync_checklist.py` keeping `UniMed_Checklist.txt` and `D:\Lab AR\UniMed` synchronized in original file formats.

### Planned Production Features (Roadmap)
* Authenticated Admin/Doctor RBAC login with per-university tenant isolation
* Persistent cloud database (PostgreSQL via Neon / Supabase) for Vercel production
* Appointment confirmation & reminder emails / SMS notifications
* Digital prescriptions & Electronic Health Records (EHR) history per verified user
* Live Vercel production deployment with environment secrets configured

---

## 2. Module-wise Breakdown

| Module | Source File(s) | Core Responsibilities | Key Interfaces / Routes |
| :--- | :--- | :--- | :--- |
| **Local Server Entrypoint** | [server.py](file:///c:/Users/Elitebook/Documents/UniMed/server.py) | Starts `ThreadingHTTPServer` on `127.0.0.1:8080` and initializes SQLite DB | `run_server(port)` |
| **Vercel Serverless Entrypoint** | [api/index.py](file:///c:/Users/Elitebook/Documents/UniMed/api/index.py), [vercel.json](file:///c:/Users/Elitebook/Documents/UniMed/vercel.json) | Exposes `handler(UniMedHandler)` for Vercel Python runtime and rewrites `/api/*` | `/api/index?__path=/api/$1` |
| **Core API & Persistence** | [unimed_core.py](file:///c:/Users/Elitebook/Documents/UniMed/unimed_core.py) | SQLite schema, lazy university seeding, REST `GET`/`POST`/`PATCH` handlers, ID validation, HMAC tokens, Gmail SMTP OTP | `/api/overview`, `/api/university-data`, `/api/appointments*`, `/api/staff*`, `/api/medicines*`, `/api/services`, `/api/universities`, `/api/auth/*`, `/api/general-health` |
| **University Directory Dataset** | [bd_universities.py](file:///c:/Users/Elitebook/Documents/UniMed/bd_universities.py) | Stores 162 UGC-recognized Bangladeshi Public & Private universities | `BANGLADESH_UNIVERSITIES` |
| **General Health & First Aid Data** | [health_content.py](file:///c:/Users/Elitebook/Documents/UniMed/health_content.py) | Maps current month to Bangladesh health season; stores bilingual seasonal alerts & first-aid guides | `get_season_for_month()`, `SEASONS_META`, `SEASONAL_ALERTS`, `FIRST_AID_GUIDES` |
| **Frontend UI Shell** | [index.html](file:///c:/Users/Elitebook/Documents/UniMed/public/index.html), [styles.css](file:///c:/Users/Elitebook/Documents/UniMed/public/styles.css) | Multi-tab layout, KPI strip, university search/picker, Login/Logout modal, responsive clinical styling | Served at `/`, `/styles.css` |
| **Frontend Controller** | [app.js](file:///c:/Users/Elitebook/Documents/UniMed/public/app.js) | State management, live filters, OTP modal & session persistence (`localStorage`), booking, lookup, admin CRUD | Served at `/app.js` |
| **Checklist & Backup Automation** | [sync_checklist.py](file:///c:/Users/Elitebook/Documents/UniMed/sync_checklist.py), [GEMINI.md](file:///c:/Users/Elitebook/Documents/GEMINI.md) | Updates `UniMed_Checklist.txt` timestamps/items and mirrors original files to `D:\Lab AR\UniMed` | CLI `--done`, `--todo`, `--sync` |

---

## 3. User Role & Permission Matrix

> **Legend:** `R` = Read · `C` = Create · `U` = Update · `D` = Delete · `—` = No Access  
> *(Note: In the current prototype, Admin Dashboard and Register University are open for demo evaluation; production RBAC targets are marked with **`[Prod]`**.)*

| Feature / Resource | Guest (Unverified) | Verified Student | Verified Teacher / Officer / Staff | Medical Staff (Doctor / Nurse / Pharmacist) `[Prod]` | University Medical Admin `[Prod]` | Platform Super Admin `[Prod]` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Browse Universities, Doctors, Medicines, Services, Emergency | R | R | R | R | R | R |
| General Health, First Aid & Seasonal Alerts (`/api/general-health`) | — *(401)* | R | R | R | R | R |
| Email OTP Login / Logout (`/api/auth/*`) | C | C | C | C | C | C |
| Book Online Appointment (`POST /api/appointments`) | C *(Real ID req.)* | C | C | R | R / U | R / U |
| Track Own Appointment (`/api/appointments/lookup`) | R *(by Token/ID)* | R | R | R *(own campus)* | R *(own campus)* | R *(all)* |
| Update Appointment Status (`PATCH /api/appointments/:id`) | — `[Prod]` | — | — | U *(own queue)* | U *(own campus)* | U / D |
| Manage Doctors & Duty Status (`POST/PATCH /api/staff`) | — `[Prod]` | — | — | U *(own status)* | C / U / D *(own campus)* | C / U / D |
| Manage Medicine Stock (`POST/PATCH /api/medicines`) | — `[Prod]` | — | — | U *(dispense/stock)* | C / U / D *(own campus)* | C / U / D |
| Manage Services & Fees (`POST /api/services`) | — `[Prod]` | — | — | R | C / U / D *(own campus)* | C / U / D |
| Register New University (`POST /api/universities`) | — `[Prod]` | — | — | — | — | C / U / D |

---

## 4. Function Dependency Map

```mermaid
flowchart LR
    subgraph Frontend["Frontend (public/app.js)"]
        F1["loadOverview()"]
        F2["loadUniversityData()"]
        F3["openLoginModal() / otpRequestForm"]
        F4["otpVerifyForm / logoutUser()"]
        F5["refreshGeneralTab()"]
        F6["bookAppointmentForm"]
        F7["Admin CRUD Handlers"]
    end

    subgraph API["HTTP Router (UniMedHandler)"]
        A1["GET /api/overview"]
        A2["GET /api/university-data"]
        A3["POST /api/auth/request-otp"]
        A4["POST /api/auth/verify-otp"]
        A5["GET /api/general-health"]
        A6["POST /api/appointments"]
        A7["POST/PATCH /api/staff, medicines, services"]
    end

    subgraph Core["Backend Services (unimed_core.py)"]
        C1["init_db() + BANGLADESH_UNIVERSITIES"]
        C2["_ensure_university_defaults()"]
        C3["validate_member_id()"]
        C4["send_otp_email() -> Gmail SMTP"]
        C5["sign_payload() / verify_signed_payload()"]
        C6["get_season_for_month() + health_content"]
        C7["generate_token() / stock_status()"]
    end

    F1 --> A1 --> C1
    F2 --> A2 --> C2
    A2 --> C7
    F3 --> A3 --> C3
    A3 --> C4
    A3 --> C5
    F4 --> A4 --> C5
    F5 --> A5 --> C5
    A5 --> C6
    F6 --> A6 --> C3
    A6 --> C7
    F7 --> A7 --> C7
```

---

## 5. Complete Data Flow Diagram (DFD)

```mermaid
flowchart TD
    User["Campus User (Student / Faculty / Officer / Staff)"]
    Admin["University Medical Admin"]
    UI["UniMed Web SPA (public/index.html, app.js)"]
    Router["UniMedHandler (server.py local / api/index.py Vercel)"]
    Validator["Input & Real-ID Validator (validate_member_id)"]
    Auth["HMAC Token & OTP Engine (sign_payload / _hash_otp)"]
    SMTP["Gmail SMTP Server (smtp.gmail.com:587 · xrainbow47@gmail.com)"]
    DB[("SQLite DB (unimed.db local / /tmp/unimed.db Vercel)")]
    Content["Static Health Knowledge (health_content.py & bd_universities.py)"]
    Backup["Backup & Checklist Sync (sync_checklist.py -> D:\\Lab AR\\UniMed)"]

    User -->|"Search campus, book appt, login"| UI
    Admin -->|"Update duty, stock, appointments, services"| UI
    UI -->|"JSON REST Requests + X-UniMed-Session"| Router
    Router -->|"Validate ID & fields"| Validator
    Router -->|"Generate / verify OTP & session"| Auth
    Auth -->|"6-digit OTP email"| SMTP
    SMTP -->|"Verification code"| User
    Router <-->|"Parameterized SQL CRUD"| DB
    Router -->|"Seed 162 unis / load seasonal & first-aid"| Content
    Router -->|"JSON Response"| UI
    DB -.->|"Manual/Rule Sync"| Backup
```

---

## 6. Database Table & Relationship Structure

```mermaid
erDiagram
    UNIVERSITIES ||--o{ STAFF : "employs"
    UNIVERSITIES ||--o{ MEDICINES : "stocks"
    UNIVERSITIES ||--o{ SERVICES : "offers"
    UNIVERSITIES ||--o{ EMERGENCIES : "lists"
    UNIVERSITIES ||--o{ APPOINTMENTS : "hosts"
    STAFF ||--o{ APPOINTMENTS : "assigned_to"

    UNIVERSITIES {
        int id PK
        text code UK
        text name
        text type "Public | Private"
        text city
        text medical_center_name
        text hotline
        text email
        int has_veterinary "0 | 1"
        text hours
    }

    STAFF {
        int id PK
        int university_id FK
        text name
        text role
        text specialization
        text schedule
        text room
        text status "On Duty | In Consultation | Off Duty"
    }

    MEDICINES {
        int id PK
        int university_id FK
        text name
        text generic_name
        text category
        int quantity
        text unit
        real fee_bdt
        text notes
    }

    SERVICES {
        int id PK
        int university_id FK
        text name
        text category
        int is_veterinary "0 | 1"
        real fee_student_bdt
        real fee_staff_bdt
        text description
    }

    APPOINTMENTS {
        int id PK
        text token UK
        int university_id FK
        int staff_id FK
        text patient_name
        text university_member_id
        text user_type
        text phone
        text appointment_date
        text time_slot
        text reason
        text status "Pending | Confirmed | Completed | Cancelled"
        text created_at
    }

    EMERGENCIES {
        int id PK
        int university_id FK
        text name
        text kind "Ambulance | Hospital | Campus Emergency"
        text phone
        text distance
        text address
        text availability
    }

    OTP_VERIFICATIONS {
        int id PK
        text email
        text full_name
        text role
        text university_name
        text member_id
        text otp_hash
        int expires_at
        int verified "0 | 1"
        int attempts
        text created_at
    }
```

### Recommended Additional Tables for Production
* `admin_users` (`id`, `university_id FK`, `email UK`, `password_hash`, `role`, `is_active`) — for authenticated per-university admin & doctor login.
* `audit_logs` (`id`, `actor_id`, `university_id`, `action`, `resource`, `resource_id`, `created_at`) — for transparency and accountability tracking.
* `prescriptions` (`id`, `appointment_id FK`, `doctor_id FK`, `diagnosis`, `medicines_json`, `follow_up_date`) — for digital medical records.

---

## 7. Workflow & Status Diagrams

### A. Appointment Status Lifecycle
```mermaid
stateDiagram-v2
    [*] --> Pending : User books appointment (Real ID validated)
    Pending --> Confirmed : Admin approves slot
    Pending --> Cancelled : Admin or patient cancels
    Confirmed --> Completed : Consultation finished
    Confirmed --> Cancelled : No-show or cancellation
    Completed --> [*]
    Cancelled --> [*]
```

### B. Email OTP Authentication & General Health Gate Flow
```mermaid
sequenceDiagram
    participant U as Campus User
    participant UI as Login Modal (app.js)
    participant API as UniMed API (unimed_core.py)
    participant SMTP as Gmail SMTP (xrainbow47@gmail.com)

    U->>UI: Select Role, University, Name, Real ID, Email
    UI->>UI: Client-side validateRealMemberId()
    UI->>API: POST /api/auth/request-otp
    API->>API: validate_member_id() + generate 6-digit OTP + store hash
    API->>SMTP: STARTTLS login & send HTML OTP email
    SMTP-->>U: Email with 6-digit code (10 min TTL)
    API-->>UI: Return HMAC-signed challenge_token
    U->>UI: Enter 6-digit code
    UI->>API: POST /api/auth/verify-otp (challenge_token + otp_code)
    API->>API: Verify HMAC, expiry, constant-time hash match
    API-->>UI: Return signed session_token (12h TTL)
    UI->>API: GET /api/general-health (X-UniMed-Session)
    API-->>UI: Auto-detected season alerts + First Aid guides
```

### C. Medicine Stock & Staff Duty State Transitions
```mermaid
stateDiagram-v2
    state "Medicine Inventory" as Med {
        InStock : In Stock (qty > 30)
        LowStock : Low Stock (1 <= qty <= 30)
        OutOfStock : Out of Stock (qty == 0)
        InStock --> LowStock : Dispensed (-10)
        LowStock --> OutOfStock : Depleted (0)
        OutOfStock --> LowStock : Restocked (+25)
        LowStock --> InStock : Restocked (>30)
    }
```

---

## 8. Notification & Automation Map

| Trigger Event | Channel | Sender / Mechanism | Current Status | Notes |
| :--- | :--- | :--- | :---: | :--- |
| **General Health Login OTP Request** | Email (HTML + Plain Text) | `xrainbow47@gmail.com` via `smtp.gmail.com:587` | **Live (Local)** | Falls back to demo banner if `SMTP_APP_PASSWORD` is unset |
| **Seasonal Health Advisory Selection** | In-App Dynamic UI | `get_season_for_month()` (`health_content.py`) | **Live** | Auto-selects Winter (Nov–Feb), Summer (Mar–May), or Monsoon (Jun–Oct) |
| **New University Lazy Initialization** | Backend DB Automation | `_ensure_university_defaults()` | **Live** | Auto-populates starter doctors, medicines, services, and emergency desk on first visit |
| **User Actions & Errors** | In-App Toast | `showToast()` (`app.js`) | **Live** | Immediate feedback for bookings, stock updates, login/logout, and validation errors |
| **Checklist & `D:\Lab AR` Backup** | Workspace Rule + Script | `GEMINI.md` + `sync_checklist.py` | **Live** | Auto-updates `UniMed_Checklist.txt` and copies original files to `D:\Lab AR\UniMed` |
| **Appointment Confirmed / Cancelled** | Email / SMS | Gmail SMTP / SMS Gateway | *Planned* | Notify patient when admin updates appointment status |
| **Medicine Low-Stock Alert (`<= 30`)** | Admin Email / Badge | Threshold trigger on `PATCH /api/medicines/:id` | *Planned* | Alert campus pharmacist to restock |
| **Appointment Reminder (2h before)** | Scheduled Job | Vercel Schedules (`@vercel/schedules`) | *Planned* | Automated pre-visit reminder |

---

## 9. Security Requirements

### Currently Implemented Controls
1. **Signed Stateless Tokens:** HMAC-SHA256 signed `challenge_token` (10 min expiry) and `session_token` (12 hour expiry) verified with `hmac.compare_digest`.
2. **Hashed OTP Storage:** Raw 6-digit OTPs are never stored in SQLite; only salted HMAC-SHA256 `otp_hash` is persisted.
3. **Backend Access Gate Enforcement:** `/api/general-health` strictly validates `X-UniMed-Session` / `Authorization: Bearer` server-side and returns `401 Unauthorized` if missing or expired.
4. **Injection Prevention:** All SQLite queries use parameterized placeholders (`?`); frontend uses `escapeHtml()` for rendered data; email templates use `html.escape()`.
5. **Path Traversal Protection:** `_serve_static()` resolves paths and verifies they stay strictly inside `PUBLIC_DIR`.
6. **Secret Hygiene:** `.env` is excluded in `.gitignore` and `vercel.json` (`excludeFiles`).

### Mandatory Production Security Requirements
> [!IMPORTANT]
> Before public university rollout, the following controls must be completed:
1. **Rotate Gmail App Password:** Because the current App Password was pasted in chat during testing, revoke it in [Google App Passwords](https://myaccount.google.com/apppasswords) and generate a fresh one for `.env` and Vercel Environment Variables.
2. **Admin & Doctor Authentication (RBAC):** Protect `/api/staff`, `/api/medicines`, `/api/services`, `/api/appointments/:id`, and `/api/universities` with role-scoped admin sessions so unauthenticated visitors cannot modify hospital data.
3. **Rate Limiting & Brute-Force Lockout:** Limit `/api/auth/request-otp` (e.g., max 3 requests per email/IP per 15 min) and enforce max 5 failed attempts per OTP challenge (`otp_verifications.attempts`).
4. **Transport & Header Hardening:** Enforce HTTPS/HSTS (automatic on Vercel), add `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `HttpOnly; Secure; SameSite=Lax` cookies instead of `localStorage` for production session tokens.
5. **Audit Logging & Data Privacy:** Log all admin mutations and mask/minimize student PII exposure in public `/api/university-data` responses (do not expose full recent appointments list publicly in production).

---

## 10. Missing Features Report

| Priority | Missing Feature | Impact | Recommended Implementation Path |
| :---: | :--- | :--- | :--- |
| **P0 (Critical)** | **Admin Dashboard Authentication & Tenant Isolation** | Anyone can currently open the Admin tab and edit records in prototype mode | Add `admin_users` table, bcrypt/scrypt password auth, and JWT/cookie middleware scoped by `university_id` |
| **P0 (Critical)** | **Persistent Cloud Database for Vercel** | Vercel `/tmp/unimed.db` resets on cold starts, losing new bookings/stock edits | Migrate `unimed_core.py` DB adapter to Neon Postgres or Supabase Postgres via `DATABASE_URL` |
| **P0 (Critical)** | **Live Vercel Production Deployment Completion** | 5 of 8 files uploaded; final `upload_file` + `create_deployment` + Vercel env vars pending approval | Complete `upload_file` + `create_deployment` and add `SMTP_EMAIL`, `SMTP_APP_PASSWORD`, `UNIMED_AUTH_SECRET` via Vercel env vars |
| **P1 (High)** | **OTP Rate Limiting & Attempt Lockout** | Prevents email bombing (`xrainbow47@gmail.com` daily Gmail 500-email quota) and OTP guessing | Track per-email/IP timestamps and increment/check `attempts >= 5` in `otp_verifications` |
| **P1 (High)** | **Appointment Slot Double-Booking Prevention** | Multiple patients can currently book the same doctor at the exact same date & time slot | Add `UNIQUE(staff_id, appointment_date, time_slot)` for active (`Pending`/`Confirmed`) appointments |
| **P1 (High)** | **PII Protection on Public Appointments List** | `/api/university-data` currently returns campus appointments for the recent-appointments widget | Return appointments only to authenticated campus admins or match strictly by patient's own Token/ID |
| **P2 (Medium)** | **Appointment Email Confirmation & Status Alerts** | Patients must manually check token status instead of receiving automatic updates | Trigger `send_status_email()` via Gmail SMTP / Resend on booking and admin status change |
| **P2 (Medium)** | **Digital Prescriptions & Patient Medical History** | Doctors cannot record consultation notes or prescriptions | Add `prescriptions` table and patient history view inside verified user portal |
| **P3 (Low)** | **Full Bangla / English Language Switcher** | Currently bilingual in health guides/alerts but English-primary in UI labels | Add `i18n` dictionary toggle (`EN / বাংলা`) in top bar |

---

## 11. Edge Cases & Error Handling

| Scenario / Edge Case | Current Behavior | Status | Recommended Production Safeguard |
| :--- | :--- | :---: | :--- |
| **Fake / Placeholder Student ID (`123456`, `000000`, `TEST-1234`)** | Rejected on both client & server (`400 Bad Request`) with clear format guidance | Handled | Add optional per-university regex profiles (e.g., BUET 7-digit, NSU 10-digit, EWU `YYYY-S-DD-NNN`) |
| **Expired or Wrong 6-Digit OTP** | Returns `401 Unauthorized` with retry/resend prompt | Handled | Lock challenge after 5 failed guesses and force new OTP request |
| **Gmail SMTP Failure / Quota Exceeded / Invalid App Password** | Caught cleanly; returns `502 Bad Gateway` with diagnostic message | Handled | Add transactional email fallback (Resend / Brevo) when Gmail daily limit (~500/day) is approached |
| **Missing `SMTP_APP_PASSWORD` Locally** | Automatically enters local preview mode and shows demo OTP in UI | Handled | Disable demo OTP mode completely when `VERCEL_ENV=production` |
| **Duplicate University Code on Registration** | SQLite `UNIQUE` constraint caught; returns `409 Conflict` | Handled | Also normalize/check duplicate university names |
| **Selecting Any of 162 Universities With No Custom Records** | `_ensure_university_defaults()` lazily creates starter staff, medicines, services, and emergency hotline | Handled | Mark starter records with an `is_sample` flag so real campus admins can replace them cleanly |
| **Booking Appointment for University With 0 Staff** | `staff_id` select becomes empty; backend rejects missing `staff_id` (`400`) | Partial | Disable submit button in UI with message *"No doctors listed yet for this center"* |
| **Negative Medicine Stock or Invalid Quantity** | Clamped with `max(0, int(quantity))` in backend and `Math.max(0, ...)` in UI | Handled | Add atomic SQL `UPDATE medicines SET quantity = MAX(0, quantity + ?)` to avoid race conditions |
| **Invalid `university_id` Query Param (e.g., `?university_id=abc`)** | `int(...)` would raise `ValueError` (unhandled 500) | **Gap** | Wrap query parsing in `try/except ValueError` and return `400 Bad Request` |
| **Malformed JSON Body on `POST`/`PATCH`** | Caught via `json.JSONDecodeError`; returns `400 Bad Request` | Handled | Also enforce max payload size check (e.g., 64 KB) |
| **Concurrent SQLite Writes on Local Server** | `get_connection()` commits/closes per request, but default SQLite timeout may lock under heavy burst | Partial | Enable `PRAGMA journal_mode=WAL` and `timeout=15` locally; use Postgres in production |
| **Vercel Serverless Cold Start (`/tmp/unimed.db`)** | `init_db()` automatically recreates tables & 162 universities on every cold start | Handled (Demo) | Switch to managed Postgres so user-created bookings/changes persist permanently |
