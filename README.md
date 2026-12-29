# YFC ShareCare — Complete Platform (Phase 1, Phase 2 & Phase 3)

**Give What You Don't Need. Get What You Truly Need.**

YFC ShareCare is a community donation and resource-sharing platform operated by **Youth For Change Foundation, Solapur, Maharashtra, India**. All donations are strictly free — no buying, selling, or payment gateways.

---

## Technology Stack

- **Backend**: Python 3.14, Django 6.x
- **Database**: SQLite (local dev) / PostgreSQL (production-ready via `config.settings_prod`)
- **Frontend**: HTML5, custom responsive CSS3 (forest green, white, light green), vanilla JavaScript
- **AI Module**: Optional provider-agnostic REST wrapper (`ai_services`) supporting Gemini or OpenAI via environment variables, with honest offline/fallback mode
- **Mobile Experience**: Progressive Web App (PWA) with Web App Manifest, PNG app icons, Service Worker, and offline fallback page
- **Internationalization**: Django `LocaleMiddleware` + compiled `.po`/`.mo` catalogs for **English (`en`)**, **Marathi (`mr`)**, and **Hindi (`hi`)**
- **Production Stack**: Gunicorn, WhiteNoise, PostgreSQL, configurable SMTP email, structured logging

---

## Summary of Implemented Phases

- **Phase 1 (Core Platform)**: Public pages (Home, Explore, How It Works, About, Contact), Auth (email/username login, POST-only CSRF logout, registration, edit profile), Donation & Request forms with Pillow image validation, privacy protection (donor phone/email/address never public), Django Admin, real-database homepage stats.
- **Phase 2 (AI & Smart Features)**: Optional AI Image Recognition & Multilingual Description Generator (EN/MR/HI), Smart Search with synonym expansion, availability & sort filters, Smart Donor–Receiver Matching (`DonationMatch`), AI Request Assistant (never judges eligibility), upgraded User Dashboard, Foundation Admin Overview, rate-limited AI endpoints, and **ShareCare Assistant** chat widget.
- **Phase 3 (Production Launch, Operations & PWA)**:
  - **Foundation Verification System**: `Not Verified`, `Pending Verification`, `Verified`, `Rejected` + timestamped `VerificationLog` + user request page (`/accounts/verification/`).
  - **Complete Donation & Request Lifecycles**: Full statuses (`Pending Approval`, `Approved`, `Available`, `Matched`, `Collection Scheduled`, `Collected`, `Ready for Distribution`, `Distributed`, `Completed`, `Rejected`, `Cancelled`, `Withdrawn` and request equivalents) with automatic `DonationStatusHistory` / `RequestStatusHistory`.
  - **Operations & Volunteer Management (`operations`)**: Volunteer registration & portal (`/operations/volunteer/register/`, `/operations/volunteer/dashboard/`), task assignments, `DistributionRecord` with admin handover confirmation, and `AuditLog`.
  - **Notifications (`notifications`)**: In-app Notification Centre (`/notifications/`) with navbar unread badge + configurable SMTP email delivery + separate disabled-by-default WhatsApp hook stub.
  - **Public Impact & Analytics Dashboard (`/impact/`)**: Real-database KPIs and charts (category-wise, monthly, city-wise) — zero fabricated statistics — plus staff-only CSV exports.
  - **PWA & Mobile**: `/manifest.webmanifest`, `/sw.js`, `/offline/`, PNG icons (`192`, `512`, maskable `512`), mobile-first responsive UI.
  - **Multilingual UI**: Language switcher in navbar for English, Marathi, and Hindi (user-generated content preserved in original language).
  - **Production Readiness**: `config/settings_prod.py`, `.env.example`, `Procfile`, updated `requirements.txt`, WhiteNoise static serving, HTTPS/HSTS cookies, and rotating error logs.

---

## Project Structure

```text
yfc_sharecare/
├── manage.py
├── requirements.txt
├── Procfile
├── .env.example
├── compile_locales.py     # Pure-Python .po/.mo compiler (no gettext needed)
├── config/
│   ├── settings.py        # Local dev defaults (SQLite, console email, optional AI)
│   ├── settings_prod.py   # Production settings (PostgreSQL, WhiteNoise, HTTPS, logs)
│   └── urls.py            # All routes incl. /i18n/, /ai/, /notifications/, /operations/, admin exports
├── core/                  # Public pages, /impact/, ContactMessage, PWA routes
├── accounts/              # UserProfile (+ verification), VerificationLog, Auth, Dashboard
├── donations/             # Category, Donation (+ lifecycle, keywords), DonationStatusHistory, Smart Search
├── requests_app/          # ItemRequest (+ lifecycle), DonationMatch, RequestStatusHistory
├── ai_services/           # Decoupled AI wrapper, smart search, matching, chat assistant, rate limiter
├── notifications/         # Notification model, SMTP email helper, Notification Centre
├── operations/            # VolunteerProfile, DistributionRecord, VolunteerTask, AuditLog, CSV exports
├── locale/                # English / Marathi (mr) / Hindi (hi) .po & compiled .mo files
├── templates/             # Reusable templates, admin Control Panel, PWA offline, chat widget
├── static/                # styles.css, main.js, PWA PNG icons
└── media/donations/       # Uploaded donation images (git-ignored)
```

---

## Local Setup Instructions

```powershell
cd yfc_sharecare
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_categories
python compile_locales.py
python manage.py createsuperuser
python manage.py runserver
```

Key URLs:
- Website: `http://127.0.0.1:8000/`
- Impact Dashboard: `http://127.0.0.1:8000/impact/`
- Volunteer Portal: `http://127.0.0.1:8000/operations/volunteer/register/`
- Notifications: `http://127.0.0.1:8000/notifications/`
- Django Admin: `http://127.0.0.1:8000/admin/`
- Foundation Control Panel: `http://127.0.0.1:8000/admin/foundation-dashboard/`

---

## Environment Variables & Optional AI / Email Config

Copy `.env.example` to `.env` (never commit secrets). Highlights:

- **AI (Optional)**: `AI_PROVIDER` (`auto`/`gemini`/`openai`/`none`), `GEMINI_API_KEY`, `OPENAI_API_KEY`, `AI_REQUEST_TIMEOUT`. Works cleanly in fallback mode without any paid key.
- **Email Notifications (Optional SMTP)**: `EMAIL_NOTIFICATIONS_ENABLED=True`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`.
- **Official Foundation Contact Details**: `FOUNDATION_CONTACT_EMAIL`, `FOUNDATION_CONTACT_PHONE`, `FOUNDATION_OFFICE_ADDRESS` (left blank by default until officially confirmed).
- **WhatsApp Hook**: `WHATSAPP_NOTIFICATIONS_ENABLED=False` (stub kept separate and disabled).

---

## Production Deployment Guide

*(Note: This project is prepared for deployment — it has **not** been deployed to a live public host yet.)*

1. Provision a Linux host / PaaS (e.g., Render, Railway, or VPS) with **PostgreSQL**.
2. Set all environment variables from `.env.example` (`DJANGO_SETTINGS_MODULE=config.settings_prod`, strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, PostgreSQL credentials).
3. Install dependencies, migrate, seed, compile locales, and collect static files:
   ```bash
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py seed_categories
   python compile_locales.py
   python manage.py collectstatic --noinput
   python manage.py createsuperuser
   ```
4. Serve with Gunicorn (`Procfile` included):
   ```bash
   gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60
   ```
5. Put Nginx / platform TLS terminator in front for HTTPS.
6. Configure persistent media storage (volume or S3-compatible bucket) for `media/donations/`.
7. **Database Backups**: Schedule daily `pg_dump` backups:
   ```bash
   pg_dump "$DATABASE_URL" | gzip > backup_yfc_$(date +%F).sql.gz
   ```

---

## PWA Installation (Android Mobile)

1. Serve the site over HTTPS in production (or `localhost` during development).
2. Open the site in Chrome on Android.
3. Tap the browser menu (`⋮`) → **Add to Home screen / Install app**.
4. The app launches standalone with the YFC ShareCare icon, forest-green theme, and `/offline/` fallback.

---

## Running Automated Tests

```bash
python manage.py test -v 2
```

Runs all Phase 1 (`core.tests`), Phase 2 (`ai_services.tests`), and Phase 3 (`operations.tests`) suites.
