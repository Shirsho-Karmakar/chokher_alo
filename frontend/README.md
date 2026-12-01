# Chokher Alo frontend

React + TypeScript + React Router, built with Vite. Django supplies website documents, public HTML/metadata, sessions, and APIs.

## Development

1. Install backend dependencies and configure a local PostgreSQL database.
2. Set `STOREFRONT_VITE_DEV_SERVER=http://localhost:5173` in the root `.env`.
3. Run Django at `http://localhost:8000`.
4. Run `npm ci` and `npm run dev` in this directory.
5. Open **http://localhost:8000**. The Vite URL supplies assets only.

Django injects the React Fast Refresh preamble and Vite modules. Its API mount is `/backend/`. Cookies and CSRF requests remain on the Django origin. No CORS-based authentication change is needed.

## Commands

- `npm run dev`: Vite development assets.
- `npm run build`: TypeScript checks and production assets/manifest in `dist/`.
- `npm run typecheck`: TypeScript checks only.
- `npm run test:e2e`: desktop/mobile Chromium checks against an automatically started isolated Django test server.

`vite preview` is not a production application server. This project uses a Django HTML entry rather than a standalone `index.html`; test the built application through Django.

## Owner dashboard

With the local Django server running, open `http://localhost:8000/admin-dashboard`.
Sign in using the existing Django superuser credentials. If the local database
has no owner account yet, create one with `python manage.py createsuperuser`
from the repository root using the project's virtual environment. Never use
browser-test credentials for an actual business account.

The dashboard uses Django templates and validated forms, with its own stylesheet
in `apps/dashboard/static/dashboard/`. It does not require Vite to render.
Its pages, file previews and actions all require an active staff superuser and
use the existing independent administrator session and CSRF cookies. Customer
OTP login does not grant dashboard access. Responses are private, uncached and
excluded from indexing.

- Overview: active orders, prescriptions awaiting review, packed orders and low stock.
  Includes pie charts for order status, payment methods and prescription review
  status, with today/7-day/30-day/all-time filters, counts and percentages. Paid
  order value and ordering-customer totals use the same period. Records are
  grouped by when orders were placed or prescriptions uploaded; statuses show
  their current state. Visitor/page-view traffic is not currently collected.
- Prescriptions: protected upload preview, right/left eye entry, approval,
  clarification or rejection, customer-visible messages and private owner notes.
  Delete unused prescriptions from the list or review page after confirming
  permanent deletion. The record, entered eye values and notification records
  are removed, and upload cleanup runs after the database transaction commits.
  Prescriptions referenced by a cart or order cannot be deleted. Stale delete
  confirmations are rejected; deletion is recorded in the activity history.
  Failed upload cleanup is shown as a warning and recorded in that audit entry.
- Orders: processing, lens production where applicable, packing, dispatch with
  carrier/tracking details, delivery, pickup readiness, store payment and collection.
- Products: designs, variants, physical stock, images, prices and catalogue attributes.
- Lenses: specifications, coatings, indices, supported powers and pricing rules.
- Settings: store/pickup locations, delivery PIN codes and checkout policies.
- Activity: recorded before/after values for dashboard edits. Order transitions
  retain the existing actor, timestamps and notes in the order's history.

Prescription reviews save both eyes and the review decision atomically. Stale
review/management forms cannot overwrite newer changes. Existing order price
and prescription snapshots remain unchanged. Quantity adjustments cannot go
below active stock reservations. Archive records through their available
status/active fields; the dashboard does not delete protected order data.
Disable an existing default pickup location or active checkout policy before
enabling a replacement, as required by the existing model constraints.

The customer order page displays a dated tracking timeline. Dispatch appears
as “Your order has left the shop.” Tracking refreshes every 30 seconds while
the page is visible and when the customer returns to the tab. It exposes no
operator identities or internal history notes. This is owner-updated tracking;
it does not fetch courier events or send SMS messages.

No database migration is needed for the dashboard: review audit entries use
Django's existing admin log, and order changes use existing history tables.
Tests use isolated databases and local test OTP delivery:

```bash
# Repository root
.venv/bin/python manage.py test apps.dashboard apps.accounts.tests.test_session_isolation apps.storefront --settings=config.settings.test --noinput
# frontend/
npm run test:e2e -- dashboard.spec.ts
```

The focused backend checks and desktop/mobile dashboard journeys pass. The
broader prescription/order/storefront suite was compared with an unchanged
checkout of commit `18ad1a6`: its 29 existing failures/errors are unchanged
(22 errors and 7 failures, primarily checkout fixtures using unsupported
delivery states and older authentication-response expectations).

## Configuration

| Variable | Owner | Purpose |
|---|---|---|
| `STOREFRONT_VITE_DEV_SERVER` | Django | Development asset origin; empty in production |
| `STOREFRONT_DEMO_CATALOG` | Django | Demo catalogue flag passed to React; false for real sales |
| `VITE_API_PREFIX` | Frontend build | Defaults to `/backend`; keep aligned with the Django mount |
| `VITE_DEMO_CATALOG` | Frontend build | Fallback only; Django document configuration takes precedence |

No provider secrets belong in Vite variables. Existing `NEXT_PUBLIC_*` values are no longer read.

## Rendering and routing

All 19 customer/trade routes retain their paths. React routes are in `App.tsx`; page wrappers are in `pages/`. Django document routes are explicit in `apps/storefront/urls.py`.

Home, shop, and product requests receive public content and metadata from Django using the same catalogue filtering/serialization as the API. Safe JSON supplies the first React render. React mounts over the Django fallback; it does not attempt to hydrate Django template markup.

Client navigation updates titles/canonical/social metadata. Direct requests get metadata in the original response for share previews. Private/login pages use `noindex`; filtered catalogue pages use `noindex`, while unfiltered pagination has page-specific canonicals. Draft/missing products return 404. Demo mode disables document indexing.

## Production and Vercel

The replacement unified project is `chokher-alo-store`. Deploy from the
repository root with the Django preset. Python is pinned by `.python-version`,
and the `vercel` Python SDK is pinned in `requirements.txt`; the build imports
the private storage adapter to catch SDK incompatibilities before release.
Production settings accept the exact deployment/branch/production hosts supplied
by Vercel in addition to explicitly configured custom domains.

The private Blob adapter uses the Python SDK's `BLOB_READ_WRITE_TOKEN` credential.
When connecting an existing store, include that server-only credential alongside
`BLOB_STORE_ID`; store-ID-only/OIDC configuration is not sufficient for this
SDK version. Keep database and private-store credentials scoped to production.
Before publishing a replacement, verify existing media and a temporary upload:

```bash
vercel env run --environment production --project chokher-alo-store -- python scripts/verify-hosted.py
```

This checks schema state, decodes every saved catalogue image, checks any saved
prescription uploads, and creates/reads/deletes a temporary storage object. It
does not create customers or send OTPs. Provider popup/SMS and customer sessions
still need checks against the actual deployment before retiring the old project.

- Use the GitHub repository `Shirsho-Karmakar/chokher_alo`. The unified
  Django/Vite application and customer authentication are on `main`, which is
  the replacement project's production branch. GitHub pushes to `main` deploy
  to `chokher-alo-store`. Preview builds are disabled; production database and
  storage credentials are scoped to production.
- Set the Root Directory to the repository root (leave it empty), Framework
  Preset to **Django**, Node.js to **24.x**, and leave Output Directory at its
  framework default. The browser assets in `frontend/dist` are part of the
  Django deployment, not a separate Vite project.
- Build/deploy from the repository root with the Django framework and `bash scripts/build-vercel.sh`.
- Configure `DJANGO_SETTINGS_MODULE=config.settings.production`, database/hosts/origins/provider settings, and `STOREFRONT_VITE_DEV_SERVER=` in the hosting environment. Turn demo mode off.
- The Vite build must finish before Django static collection, so `frontend/dist` is available in `STATICFILES_DIRS`.
- Keep `frontend/dist/.vite/manifest.json` in the Django deployment. It maps the HTML document to the matching hashed scripts/styles.
- Vercel's Django integration collects static files and serves them through its CDN. `vercel.json` preserves `/products/*` URLs by rewriting them to collected `/static/products/*` assets.
- Route `/backend/*` to Django **without stripping the prefix**. Remove old Next rewrites or frontend SPA catch-all rules.
- Django serves `/`, `/shop`, `/product/*`, account/trade documents, `/robots.txt`, `/sitemap.xml`, and Admin. Do not rewrite public product pages to a static HTML shell.
- Other hosts must serve `/static/*` from collected files and map `/products/*` to collected `products/`; route document/API requests to Django.
- Publish the manifest and its assets together. Retain previous hashed assets long enough for existing browser sessions.
- Preserve private-response cache headers, session/CSRF cookies, original webhook bodies/signatures, and file responses.

Required hosting environment values:

| Name | Value |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` |
| `DJANGO_SECRET_KEY` | The project's existing secure Django key, or a newly generated key for a new project |
| `DJANGO_DEBUG` | `False` |
| `DATABASE_URL` | The PostgreSQL/Neon URL for the deployment's database; no separate `DB_NAME`, `DB_USER`, or `DB_PASSWORD` is needed |
| `DJANGO_ALLOWED_HOSTS` | The deployment/custom hostnames, separated by commas, without `https://` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | The matching complete `https://` origins, separated by commas |
| `PHONE_EMAIL_CLIENT_ID` | `11801880840478663699` |
| `STOREFRONT_VITE_DEV_SERVER` | Empty, or remove an inherited development value |
| `STOREFRONT_DEMO_CATALOG` | `false` |

Keep existing Razorpay and private Blob integration values in the hosting
environment. Configure a private Blob store before using prescription uploads;
the local filesystem is not persistent cloud storage. Allow the deployment's
hostname in the Phone.Email dashboard if domain restrictions are enabled.

Apply pending database migrations to the selected database before testing
login. Ordinary builds do not migrate. When Vercel stores the database URL as
an unreadable Secret, run a controlled production deployment with
`vercel deploy --prod --skip-domain --build-env CHOKHER_ALO_MIGRATE_DATABASE=1`.
This explicitly opts that build into displaying the migration plan and applying
pending migrations using the hosted credentials. The build refuses this flag
outside production. Check that deployment before promoting it; do not save the
flag as a persistent project variable. Validate
the preview's public pages, hashed static assets, `/backend/auth/session/`,
account registration/login and file access before assigning a production domain.

The replacement production project was deployed on 2026-12-01 at
`https://chokher-alo-store.vercel.app`. The existing Neon database and private
Blob store were connected to the new project without replacing customer data
or media. The schema is current, including
`accounts.0004_phoneemailverificationreceipt`; the migration flag is not saved
in the project environment. The new project has its own Django secret. Public
production access is enabled; previews and direct deployment URLs retain
Vercel authentication.

The previous deployment's image errors came from an incompatible Python Blob
SDK. Pinning the SDK and checking the real storage import during the build
fixed the errors. Checks decoded all 15 stored catalogue images and verified a
temporary private Blob upload/read/delete. Live browser checks covered home,
shop, product pages, loaded images, mobile layout, the superuser dashboard
login boundary, and the real Phone.Email popup. The owner confirmed that an
incognito registration, OTP delivery, logout, and subsequent login worked.

Razorpay test credentials are configured for production and API authentication
was verified. Live charges and webhook delivery have not been verified; live
keys and a webhook secret must be configured before taking real payments.
No provider secrets belong in the repository or browser build.

The old `chokher-alo` and `chokher-alo-lzyc` projects are disconnected from
GitHub to prevent duplicate builds. They remain available as historical
fallbacks. Do not delete the Neon database or private Blob store when cleaning
up old projects: the replacement depends on those existing resources.

The existing 10 MB prescription allowance exceeds Vercel Functions' 4.5 MB
request limit; larger uploads need a separate direct-to-storage implementation.
This migration leaves that existing upload policy unchanged.

## Tests

Browser tests use `config.settings.smoke`, a dedicated database in the OS temporary directory, development-only OTP delivery, and fixtures created by `seed_storefront_smoke`. That command refuses normal settings. No real SMS, email, or online payment is sent.

```bash
npm run build
../.venv/bin/python ../manage.py test apps.storefront --settings=config.settings.test --noinput
npm run test:e2e
```

For PostgreSQL regression tests, use an isolated server/database with `config.settings.test` and `TEST_DATABASE_URL`. Known pre-migration failures and verification scope are in `../MIGRATION_PROGRESS.md`.


## Manual Razorpay test preview

For a built preview with sample products and the configured Razorpay test account, use `config.settings.preview` (see the root README). The automated `config.settings.smoke` profile intentionally blanks gateway credentials, so it cannot open a real Razorpay test checkout.

The payment-enabled preview uses a separate local sample database and accepts only `rzp_test_` credentials. The original checkout and payment gateway handlers are retained. It does not require a webhook secret merely to open the test popup; provider webhook delivery still needs its matching configured secret.

The announcement bar now continuously scrolls store details from left to right without hover pauses. Wishlist clicks animate the heart with a bounce/ring/spark effect. Reduced-motion preferences display the same details statically and disable the heart animation.

### Cart deployment checks

The header reads `/backend/cart/summary/` without creating a cart or acquiring
cart write locks. Full cart validation runs when the bag is opened or modified.
Price and validation timestamps update only their derived fields; new items
still receive model validation. PostgreSQL cart transactions have local lock,
statement, and idle-transaction deadlines. The frontend also bounds API waits
and offers a retry for a busy/unavailable bag without automatically repeating
an add request. Vercel execution is pinned to Singapore beside the database.

For an explicitly requested authenticated hosted check, a staged production
build may set `CHOKHER_ALO_CART_SMOKE_NONCE` to a random 32-character hex value
as a one-build variable. This creates an isolated non-staff account and a
10-minute session, stored only in private Blob at
`deployment-checks/cart-<nonce>.json`. Do not print or publish that credential.
After the check, delete that private object, its session, the test account and
its cart. Never persist the build flag as a project environment variable.
