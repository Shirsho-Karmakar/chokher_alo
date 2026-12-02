# Chokher Alo

Eyewear commerce platform using Django, React, TypeScript, and Vite. Django handles public-page HTML, metadata, authentication, catalogue, prescriptions, retail/wholesale orders, payments, and administration.

## Local setup

Requirements: Python with the packages in `requirements.txt`, PostgreSQL, and Node.js 22.12+.

```bash
cp .env.example .env
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 8000
```

Configure database/provider values in `.env`. For development, set `STOREFRONT_VITE_DEV_SERVER=http://localhost:5173`.

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open **http://localhost:8000**, not the Vite server. Django serves HTML and APIs; Vite serves frontend development assets. Admin is at `/admin/` and APIs are under `/backend/`.

Customer and admin logins are independent, including when both are open in the
same browser. They use separate session and CSRF cookies; the retail and
wholesale staff APIs use the admin session. Signing out of one leaves the other
logged in. Both session lifetimes default to 14 days and renew on successful
requests that use the session. Set `DJANGO_SESSION_COOKIE_AGE` and
`DJANGO_ADMIN_SESSION_COOKIE_AGE` (seconds) to configure them independently.
There is no background keepalive, so a genuinely idle session can still expire.
Cookies persist across browser restarts and keep the production HTTPS/HttpOnly
session-cookie protections.
Staff API POSTs must send the `chokher_alo_admin_csrf` cookie value in their
`X-CSRFToken` header; customer POSTs continue using `csrftoken`.

After updating from the old shared-session implementation, sign into the
customer site and admin once each. The old `sessionid` cookie is deliberately
ignored so a previously shared administrator login cannot become a customer
login. No order or account records are removed.

## Local sample preview with Razorpay test payments

Use this profile to inspect the site with sample data and your existing Razorpay **test** keys from `.env`:

```bash
npm --prefix frontend run build
.venv/bin/python manage.py migrate --settings=config.settings.preview
.venv/bin/python manage.py seed_storefront_smoke --settings=config.settings.preview
.venv/bin/python manage.py runserver 127.0.0.1:8000 --settings=config.settings.preview
```

Open `http://127.0.0.1:8000`. Retail login is `9876543211`; the development OTP is shown on screen. The delivery test PIN is `700001`. This profile has its own local sample database, separate from automated browser tests and the configured application database. Live Razorpay keys are not accepted.

`config.settings.smoke` is the automated-test profile and intentionally disables online payment credentials. Use `config.settings.preview` when checking the real Razorpay test popup yourself.

Retail and wholesale checkout load Razorpay before creating an online order.
Blocked or stalled scripts show an error after at most 15 seconds. The popup
opens without its opening animation and receives the customer's contact details.
For retail checkout, a failed or dismissed payment is reconciled with Razorpay,
marked **Payment failed**, and its stock reservation is released. Its bag reopens
when no newer bag exists; otherwise the newer bag is preserved. A retry creates
a fresh order and payment session. An awaiting payment never blocks a separate
bag or purchase. Payment details are verified by Django before an order is marked
paid. Uncertain bank authorization remains pending for verification, and late
captures on ended checkouts are recorded for refund review without changing a
newer order. Browser site
protections must permit Razorpay's external payment window to load.

Storefront HTML responses use `Cross-Origin-Opener-Policy:
same-origin-allow-popups` so Razorpay's Netbanking window can initialize and
navigate to the bank page. This applies to every storefront entry document,
including 404 pages, because client navigation retains the original document's
policy. Admin, API and asset responses retain Django's default `same-origin`
policy.

## Phone.Email login

Customer access has separate pages: `/signup` is labelled **Sign in** for new
customers and uses the name returned by Phone.Email; `/login` is labelled
**Log in** for registered customers and retains their saved name. Both pages link to each
other and keep the original checkout/account destination. Account existence is
checked only after phone verification. Registration rejects existing accounts;
login never creates an unknown account.

Set `PHONE_EMAIL_CLIENT_ID` in `.env` to your Phone.Email Client ID, then run
`python manage.py migrate` and restart Django. Retail and wholesale login will
use the Phone.Email widget. Test locally through `http://localhost:8000/login`
or `/wholesale/login`; allow the hostname in your Phone.Email dashboard if
domain restrictions are enabled. No frontend environment variable or secret
API key is needed. The manual `config.settings.preview` profile also reads
this setting; automated tests keep real SMS disabled.

Django fetches the provider's verified identity over HTTPS and uses its
`user_first_name` and `user_last_name` fields for new retail customers. The
website does not ask for the name again or accept a browser-supplied replacement.
Logins retain saved names and fill an unnamed profile when the provider supplies
a name. Older provider profiles without names can still verify their phone;
the existing Customer/profile-icon fallback remains available. Wholesale
approval and independent admin sessions are preserved.
Consumed verification URLs are recorded only as hashes to prevent replay. The
widget runs in a same-origin frame so its global handlers are cleaned up when
navigating. The legacy OTP UI remains available when the Client ID is empty.
Starting a new Phone.Email sign-in ends the previous customer session and deletes
the legacy `ph_email_jwt` cookie on this website. Logout also deletes that cookie.
This does not clear cookies on Phone.Email's domain: its remembered-number
confirmation may still complete verification without a new SMS. The supplied
widget has no documented option or server-side evidence for requiring a fresh
OTP on every login. Obtain a supported setting/integration from Phone.Email if
that is a launch requirement; clearing website cookies alone cannot enforce it.
Phone.Email covers login verification; order/stock-alert SMS delivery remains
a separate provider setup. Test real SMS receipt yourself before launch.

## Production build

### Guided lens selection

Frame **Add to bag** opens `/product/<sku>/lenses`. Customers choose With power,
Zero power, Progressive / Bifocals, or Frame only. Powered packages accept saved
prescriptions, manual powers, or an uploaded image/PDF for staff transcription.
Both new submission methods start pending review in the existing owner dashboard.
Customers may save their frame/package in the bag while waiting; checkout requires
approved, compatible powers. Refreshing the bag after review recalculates the final
quote without adding another item. Zero-power packages need no prescription.

Before offering lens packages, configure **Lens specifications** in Django Admin:

- Set **Package type** to Anti-glare, Blue ray cut, Regular Bifocal D, Circular
  Bifocal KT, Anti-glare Progressive, or Blue ray cut Progressive.
- Use **Is powered** to distinguish powered and zero-power Anti-glare/Blue ray cut
  products. Guided packages must use the **Pair of lenses** selling unit.
- Configure the lens offer's real price, availability, vision type, index, and
  prescription rules. Bifocal/progressive packages require ADD power for both eyes.
- All active coatings attached to a guided package are included. Their existing
  coating price rules, index rules and frame rules contribute to the displayed
  starting price; power surcharges are calculated after prescription approval.
- Enable **Supports powered lenses** on frames that support fitted lenses. Leave
  **Package type** blank to exclude a lens from the guided flow. Unconfigured or
  unavailable choices remain visible as unavailable; no placeholder price is used.

Apply the new migrations before serving the updated frontend. Existing lens
specifications start with a blank package type so their optional coatings are not
silently converted into a package. Existing carts and orders remain intact.

Targeted verification:

```bash
.venv/bin/python manage.py test apps.retail_cart.tests.test_lens_selection --settings=config.settings.test
npm --prefix frontend run test:e2e -- lens-selection.spec.ts
```

For an explicitly requested example catalogue setup, run
`python manage.py configure_example_lenses` to review the plan, then add
`--apply --enable-frames` to create missing packages and enable fitting on active
frame-only offers. Example GST-inclusive pair prices are: powered Anti-glare ₹499,
powered Blue ray cut ₹799, zero-power Anti-glare ₹399, zero-power Blue cut ₹599,
Bifocal D ₹999, Bifocal KT ₹1,199, Progressive Anti-glare ₹1,999, and Progressive
Blue ray cut ₹2,499. The frame is separate. New offers inherit the store's existing
configured GST rate. Owner-edited prices, availability, and package records are
preserved on repeat runs. These are catalogue values editable in Django Admin,
not hardcoded checkout prices.

For a one-time hosted setup using production-only credentials, a staged production
deployment may pass `--build-env CHOKHER_ALO_MIGRATE_DATABASE=1` and
`--build-env CHOKHER_ALO_EXAMPLE_LENSES=1`. Neither flag should be saved as a
persistent project environment variable.

```bash
npm --prefix frontend ci
npm --prefix frontend run build
python manage.py collectstatic --noinput
```

Use `config.settings.production`, HTTPS, an empty `STOREFRONT_VITE_DEV_SERVER`, and `STOREFRONT_DEMO_CATALOG=false`. Deploy Django and `frontend/dist/.vite/manifest.json` with matching assets. No Next.js or production Node server is required.

Vercel configuration is in `vercel.json`; build from the repository root with the Django framework, not a frontend-only project. See [frontend/README.md](frontend/README.md) for the complete deployment contract.

## Verification

```bash
./scripts/verify-local.sh
cd frontend
npm run test:e2e
```

Browser tests start their own Django server and isolated SQLite fixtures. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` when Chromium is installed outside the detected system path, or install Playwright Chromium with `npx playwright install chromium`.

The existing backend suite has baseline failures unrelated to this migration. See [MIGRATION_PROGRESS.md](MIGRATION_PROGRESS.md). Run the full suite against a dedicated test database using `config.settings.test` and `TEST_DATABASE_URL`; never point tests at production data.

Read [LAUNCH_CHECKLIST.md](LAUNCH_CHECKLIST.md), [frontend/BACKEND_INTEGRATION.md](frontend/BACKEND_INTEGRATION.md), and [MIGRATION_PLAN_DJANGO_REACT_VITE.md](MIGRATION_PLAN_DJANGO_REACT_VITE.md) for business launch requirements and migration details.

Overdue retail payment recovery can be reviewed with
`python manage.py reconcile_retail_payments` and applied with `--apply`. It checks
Razorpay before failing an unpaid attempt and preserves bank-authorized or
unverifiable payments. A one-time staged production build may opt in with
`--build-env CHOKHER_ALO_RECONCILE_PAYMENTS=1`; do not persist this flag on the
project. The command makes read-only provider requests and never sends a charge
or refund request.

For an explicitly requested cleanup of every awaiting online checkout, use
`python manage.py reconcile_retail_payments --all-awaiting` to review the count,
then add `--apply`. A one-time production build can run it with
`--build-env CHOKHER_ALO_RECONCILE_PAYMENTS=all`. This includes unexpired and
legacy failed attempts and reports the remaining awaiting-payment order count.
