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

- Use the GitHub repository `Shirsho-Karmakar/chokher_alo`. The Django/Vite and
  customer-authentication changes are on `migration/django-react-vite`; deploy
  that branch as a preview first. Importing only `main` will use the older app.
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

Production was deployed on 2026-11-30 to `https://chokher-alo.vercel.app` in the
`chokher-alo` Vercel project, from commit `2bab95a` on
`migration/django-react-vite`. The existing Neon database was reused, and the
production build successfully applied `accounts.0004_phoneemailverificationreceipt`.
The migration flag was supplied only to that build and is not saved in the
project environment. Public production access is enabled; preview deployments
and direct deployment URLs retain Vercel authentication.

Live checks confirmed public home/shop/login/signup pages, hashed JavaScript
and CSS, product images, the 15-product database catalogue, anonymous session
status, enabled Phone.Email configuration, and authentication requirements for
checkout and order APIs. A real Phone.Email callback, online payment, and
authenticated prescription upload still require an end-to-end check. Razorpay
keys are not configured in the Vercel environment. The project's automatic
production Git branch remains `main`, which still contains the older app;
future releases must deploy the migration branch explicitly until that branch
is merged or Vercel's production branch is changed.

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
