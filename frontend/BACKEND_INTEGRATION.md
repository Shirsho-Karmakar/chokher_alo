# Chokher Alo frontend ↔ Django integration

This frontend is wired to the uploaded Django codebase. During this pass, the small API gaps that blocked a complete retail/wholesale experience were filled in rather than mocked in the UI.

## Authentication and session

- `GET /auth/csrf/` — CSRF-cookie bootstrap
- `GET /auth/session/` — current retail/wholesale session summary
- `POST /auth/logout/`
- `POST /auth/phone/request/`
- `POST /auth/phone/verify/`
- `POST /wholesale/auth/phone/request/`
- `POST /wholesale/auth/phone/verify/`

Retail and wholesale use Django session authentication. Django mounts these API routes under `/backend/` in development and production. Paths listed below are relative to that mount unless already prefixed. Django serves website documents on the same origin.

When `PHONE_EMAIL_CLIENT_ID` is configured, `GET /auth/phone/config/` enables
Phone.Email instead of the legacy OTP UI. `POST /auth/phone-email/start/` and
`POST /wholesale/auth/phone-email/start/` create browser/portal-bound attempts
valid for ten minutes and return an `attempt_token` and same-origin `widget_url`.
The widget forwards its `user_json_url` to React; React posts it with the attempt
token to the corresponding `phone-email/verify/` endpoint. The backend reads
`user_first_name` and `user_last_name` from the same verified provider response;
Phone.Email signup has no separate website name form and ignores a browser
`full_name` value.
Django accepts only HTTPS `user.phone.email/user_*.json` results, rejects redirects,
checks the Indian number server-side and consumes each result once across sessions.
The verification URL is a bearer credential: never log it or display it. Successful
verification uses the same customer accounts, session cookies and wholesale
approval rules as the legacy flow. No browser-created cookie authenticates Django.
Starting an attempt logs out the previous customer session and deletes the
website's legacy `ph_email_jwt` cookie; logout deletes it too. Phone.Email's own
remembered-number confirmation remains provider-controlled. Its documented
`user_json_url` payload does not prove that an OTP was entered during the current
attempt, so this integration cannot guarantee fresh SMS verification per login
without additional provider support.

Retail `/signup` (labelled **Sign in**) submits `auth_action=signup`; `/login`
(labelled **Log in**) submits `auth_action=login`. Registration rejects an
existing phone account after verification. Phone.Email names are normalized and
limited to 150 characters; missing provider names do not block phone verification
or clear an existing name. Login requires an existing account and preserves saved
names, filling an unnamed profile when a provider name is available. The legacy
OTP flow still collects `full_name` on signup when Phone.Email is disabled.
For Phone.Email, the action is bound to the browser's start attempt and cannot be changed by the
verification callback. For the legacy OTP flow, send the action alongside
`challenge_id` and `code`. Older API clients which omit the action retain the
combined flow; the storefront always sends an explicit action. Wholesale keeps
its existing registration/approval flow. The header/profile use saved name
fields, with “Customer” as the fallback for unnamed accounts. Retail sign-out
remains at the bottom of the profile and requires confirmation.

## Catalogue and prescriptions

- `GET /catalogue/filters/`
- `GET /catalogue/products/`
- `GET /catalogue/products/<sku>/`
- prescription list/upload endpoints under `/prescriptions/`
- `GET /lenses/compatible/?prescription_id=...`

The legacy customer-owned-frame add/configure routes have also been removed from the public retail-cart URL configuration for launch. The underlying historical models/services are left in place to avoid destructive schema rewrites.

## West Bengal delivery and addresses

Added under `apps.locations`:

- `GET /locations/serviceability/?postal_code=...`
- `GET /locations/addresses/`
- `POST /locations/addresses/`
- `POST /locations/addresses/<id>/`
- `POST /locations/addresses/<id>/deactivate/`

New/updated addresses are restricted to West Bengal for this launch. Retail checkout also enforces the West Bengal launch region server-side and requires an active `ServiceablePincode` row.

## Retail cart and checkout

Existing retail-cart endpoints are used for standard and powered eyewear.

Retail checkout uses:

- `POST /retail/checkout/preview/`
- `POST /retail/checkout/create/`
- `POST /retail/payments/razorpay/confirm/`
- `GET /retail/orders/`
- `GET /retail/orders/<order_number>/`
- `POST /retail/orders/<order_number>/cancel/`

### Cash on Delivery

A real `cod` retail payment method was added instead of relabelling `pay_at_store`.

Migration: `apps/retail_orders/migrations/0005_cod_support.py`

Changes include:

- `RetailCheckoutPolicy.cod_enabled`
- `RetailOrder.PaymentMethod.COD`
- COD stock-reservation reason
- COD restricted to delivery orders
- COD order creation as confirmed/unpaid
- staff delivery transition marks COD payment captured/paid

`pay_at_store` remains a separate store-pickup-only method in the backend and is not exposed by the launch storefront.

## Wholesale

Profile API added:

- `GET /wholesale/profile/`
- `POST /wholesale/profile/`

Wholesale cart HTTP API added on top of the existing service layer:

- `GET /wholesale/cart/`
- `POST /wholesale/cart/items/set/`
- `POST /wholesale/cart/items/<id>/remove/`

Wholesale ordering uses the existing `/api/wholesale/` endpoints for checkout, Razorpay confirmation, order history, order detail, cancellation and invoices.

## Intentionally not added

Google retail OAuth is still not implemented in the Django repository, so the production UI exposes the working phone-OTP method only. A Google button should be added only after a real OAuth backend flow exists.

## Catalogue image URLs

Django catalogue image URLs are normalized through the Django `/backend` API mount. This prevents production product images from pointing at a private Django upstream such as `127.0.0.1:8000`.

## Validation performed in the packaging environment

- Python `compileall` passes for `apps/`, `config/` and `manage.py`.
- All 57 frontend `.ts/.tsx` application files pass TypeScript syntax/transpile validation in the packaging environment.
- Full Django checks and `next build` could not be executed in the packaging environment because external dependency installation is blocked by DNS/network restrictions. Full semantic TypeScript/Django checks and `next build` could not be executed here because npm/Python dependencies cannot be downloaded in this sandbox. Run the commands below on a normal development machine before deployment:

```bash
python -m pip install -r requirements.txt
python manage.py check
python manage.py migrate

cd frontend
npm install
npm run typecheck
npm run build
```


## Migration URL contract

All endpoint paths above are relative to `/backend/`; do not prepend it twice to URLs generated by Django `reverse()`. For example, prescription download URLs now include `/backend/` already. Retail invoices are `/backend/retail/orders/<order_number>/invoice/`; wholesale invoices are `/backend/api/wholesale/orders/<order_number>/invoice/`.

Provider callbacks also retain explicit legacy aliases at `/retail/payments/razorpay/webhook/` and `/api/wholesale/payments/razorpay/webhook/`. Other API trees are not exposed unprefixed. Website routes such as `/cart` and `/wholesale/cart` serve HTML.

For migration verification results, see `../MIGRATION_PROGRESS.md`; the earlier packaging validation section above describes the original packaging environment, not current test results.
