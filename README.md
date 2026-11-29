# NEWAME Bazaar

**Tagline:** Global Shopping. Local Convenience.  
**Location:** Blantyre, Malawi  
**Currency:** Malawi Kwacha (MWK / MK)

A complete, mobile-first Django e-commerce website and installable PWA built for **NEWAME Bazaar** with local inventory & international pre-orders, PayChangu integration (Airtel Money, TNM Mpamba, Bank Transfer, Card), manual payment verification fallback, private cost/profit tracking, advertisements, and customer trust pages.

---

## Features

- **Customer Storefront & PWA**: Mobile-first design, search & category filters, special offers, new arrivals, trending products, image gallery, WhatsApp & social sharing, and installable PWA manifest/service worker.
- **Catalogue & Pre-Orders**: Supports `Available in Malawi`, `Pre-order / importing`, and `Out of stock`, with clear pre-order notices and optional deposit or full payment.
- **PayChangu Gateway + Manual Fallback**: Server-side PayChangu checkout initialization (`POST /payment`), server-side verification (`GET /verify-payment/{tx_ref}`), HMAC-SHA256 webhook verification, and a safe manual payment fallback where payments stay **unverified** until confirmed by the admin.
- **11-Step Order Tracking**: Protected by Order Number + Phone Number verification.
- **Admin Dashboard (`/dashboard/`)**: Manage products & private landed-cost/profit margins, orders, delivery fees, manual payment confirmations, promotional adverts, store settings (WhatsApp number, manual payment accounts), and editable info pages.

---

## Local Setup (Beginner Friendly)

1. **Create and activate a virtual environment** (inside the project folder):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
3. **Create your `.env` file** from `.env.example`:
   ```powershell
   copy .env.example .env
   ```
4. **Run database migrations & initialize categories/pages**:
   ```powershell
   python manage.py migrate
   python manage.py init_newame
   ```
5. **Create your administrator login**:
   ```powershell
   python manage.py createsuperuser
   ```
6. **Run the website locally**:
   ```powershell
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/` in your browser, and log into the admin dashboard at `http://127.0.0.1:8000/dashboard/login/`.

---

## PayChangu Configuration

Set these environment variables in `.env` (or in your hosting provider's dashboard):

- `PAYCHANGU_API_KEY`: Your PayChangu public key
- `PAYCHANGU_SECRET_KEY`: Your PayChangu secret key (never commit to GitHub!)
- `PAYCHANGU_WEBHOOK_SECRET`: Optional separate webhook secret (defaults to `PAYCHANGU_SECRET_KEY`)
- `PAYCHANGU_MODE`: `test` for sandbox or `live` for real payments
- `PAYCHANGU_ENABLED_METHODS`: `airtel_money,tnm_mpamba,bank_transfer,card`
- `PAYMENT_CALLBACK_URL`: `https://your-domain/payments/paychangu/webhook/`
- `PAYMENT_RETURN_URL`: `https://your-domain/payments/paychangu/return/`

Official documentation: https://developer.paychangu.com/docs/welcome

---

## Deploying to Render (with PostgreSQL)

1. Push this project to a private GitHub repository (make sure `.env` is NOT committed).
2. Create a new **Blueprint** or **Web Service + PostgreSQL** database on Render using the included `render.yaml` and `build.sh`.
3. Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`, and your `PAYCHANGU_*` environment variables in Render.
4. Once deployed, open the Render shell once and run:
   ```bash
   python manage.py createsuperuser
   ```
5. Note on media uploads on free hosting: Render's free disk is ephemeral on restarts. For production product photos, keep local backups or connect object storage (e.g. S3/Cloudflare R2) when your store grows.
