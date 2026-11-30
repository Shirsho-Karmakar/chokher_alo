# GitHub issue fixes

Updated: 16 November 2026. Changes are local on `migration/django-react-vite`, alongside the existing uncommitted migration. Nothing was pushed or deployed, and GitHub issues have not been closed.

## Status

| Issue | Local result | Remaining work |
|---|---|---|
| [#1 Message vendor application](https://github.com/Shirsho-Karmakar/chokher_alo/issues/1) | Added Meta WhatsApp Cloud API transport and an OTP provider for both retail and wholesale login, using the requested provider | Configure the Meta token, sender ID, approved authentication template, and language; verify actual delivery |
| [#2 Razorpay Implementation](https://github.com/Shirsho-Karmakar/chokher_alo/issues/2) | Existing Basic Auth integration verified with the configured real key pair using a read-only API request; added a setup-check command and authentication tests | `RAZORPAY_WEBHOOK_SECRET` is missing; configure the same secret in Django and Razorpay, then test callback delivery |
| [#3 Enable Link Preview](https://github.com/Shirsho-Karmakar/chokher_alo/issues/3) | Django-generated Open Graph previews from the migration retained; added complete Twitter title/description/image metadata and client-navigation updates | Deploy and verify a public URL in a sharing service |
| [#4 Dynamically update logged in status](https://github.com/Shirsho-Karmakar/chokher_alo/issues/4) | One shared session provider now drives the header, account screen, and route guard; login/logout invalidates state across tabs; stale requests cannot replace newer state; temporary network failures preserve the last known login state | Deploy |
| [#5 Tikler rotator](https://github.com/Shirsho-Karmakar/chokher_alo/issues/5) | Essential store details scroll continuously left to right in a seamless loop; separate retail/wholesale messages and a static reduced-motion version | Deploy |
| [#6 Change heart icon](https://github.com/Shirsho-Karmakar/chokher_alo/issues/6) | Shared SVG heart replaces text glyphs in the header and wishlist buttons; outline/filled states, click bounce/ring/spark animation, pressed state, and saved-state synchronization | Deploy |

## Meta WhatsApp setup

The connected use case is **login OTP delivery**, using the existing server-generated OTP and verification/throttling logic. A reusable template transport is also available. Transactional order/stock-alert notifications have not been silently changed from SMS/email to WhatsApp; a separate approved template and explicit channel/recipient configuration would be needed for those flows.

1. Configure a Meta WhatsApp Business sender and a token with `whatsapp_business_messaging` permission. Use the sender's numeric **phone-number ID**, not its phone number.
2. Create and approve an authentication template with a copy-code button. The code is sent as both the body parameter and the URL-button parameter. Match the template's language and expiry wording to the site's OTP settings.
3. Set these server-side values in `.env` locally and the Django hosting environment in production:

```dotenv
PHONE_OTP_PROVIDER=apps.accounts.otp.providers.whatsapp.MetaWhatsAppOTPProvider
WHATSAPP_ACCESS_TOKEN=<your Meta access token>
WHATSAPP_PHONE_NUMBER_ID=<your numeric phone-number ID>
WHATSAPP_API_VERSION=v27.0
WHATSAPP_OTP_TEMPLATE_NAME=<your approved authentication template name>
WHATSAPP_TEMPLATE_LANGUAGE=en_US
WHATSAPP_TIMEOUT_SECONDS=10
```

Use the Graph API version enabled for your Meta app. Never place access tokens in frontend/Vite variables or commit `.env`.

The provider normalizes Indian mobile numbers, sends template requests with Bearer authentication, requires a returned message ID before reporting acceptance, and uses safe error messages. Production OTP responses never include the raw code. The login screen identifies WhatsApp delivery when that provider is selected.

No real WhatsApp message was sent during implementation. HTTP tests mock Meta responses. Provider acceptance is not proof of final handset delivery; verify that with a business test recipient before switching production login.

References: [Meta WhatsApp overview](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview), [authentication-message payload example](https://aws.amazon.com/blogs/messaging-and-targeting/send-whatsapp-business-messages-with-aws-end-user-messaging-social/).

## Razorpay setup

The local key ID and key secret authenticated successfully on 16 November 2026. Verification fetched one order page; no orders or payments were created and no returned customer/order data was printed or saved.

Check configuration without making a network request:

```bash
.venv/bin/python manage.py check_payment_setup
```

Optionally verify credentials with a read-only request to the official Razorpay API:

```bash
.venv/bin/python manage.py check_payment_setup --verify-auth
```

Configure `RAZORPAY_WEBHOOK_SECRET` to match the webhook secret set in Razorpay. Existing public callback endpoints are:

- `/backend/retail/payments/razorpay/webhook/`
- `/backend/api/wholesale/payments/razorpay/webhook/`

The migration also retains their legacy unprefixed aliases. Do not use the Razorpay key secret as an assumed substitute for the webhook secret.

The setup command does not reveal credentials, create provider resources, rotate keys, or make payments. Payment activation is not complete until the missing secret and callback delivery are verified.

Reference: [Razorpay API authentication](https://razorpay.com/docs/api/authentication).

## Verification

- Frontend production build and TypeScript checks passed.
- All 20 desktop/mobile browser checks passed, including ten issue-specific checks for icons, announcement rotation/pause/reduced motion, cross-tab login/logout/network failure, and product previews.
- All 42 targeted account, payment-setup, and storefront tests passed.
- Full PostgreSQL suite: 321 tests, 19 failures and 25 errors. All 44 failing test labels match the pre-existing baseline recorded in `MIGRATION_PROGRESS.md`; no new failing labels.
- Django system checks and `git diff --check` passed.

Commands:

```bash
npm --prefix frontend run build
.venv/bin/python manage.py test apps.accounts.tests apps.retail_orders.tests.test_payment_setup apps.storefront --settings=config.settings.test --noinput
npm --prefix frontend run test:e2e
```

Browser tests use isolated local fixtures. Full PostgreSQL testing used an isolated temporary database, not the configured application database. Existing migration changes and unrelated user edits were preserved.


## Follow-up: motion and local payment preview

- Added a restartable heart-click animation for saving/removing favourites, with a ring/spark burst on save and reduced-motion support.
- Replaced the timed announcement changes with continuous left-to-right scrolling. Two equal content groups produce a seamless repeat, including delivery region, prescription requirements, catalogue details, and payment options.
- Kept the original Razorpay checkout/gateway implementation. The automated smoke profile disables payment keys; added `config.settings.preview` to use configured **test** credentials with its own sample database instead.
- Opened a real Razorpay test checkout against the configured account and confirmed its contact/payment-options interface loaded. No payment was submitted. Released the temporary diagnostic reservations used by that check.
- Added browser coverage for opening the checkout, dismissal/retry, and the success callback (provider responses mocked for automated tests), plus tests that the preview restores test credentials and refuses live keys.

Use the root README's `config.settings.preview` commands for manual payment testing. The preview remains available at `http://127.0.0.1:8023` for this session.


Follow-up verification: Vite build/typecheck passed; all 24 desktop/mobile browser checks passed, including the continuous ticker, heart effect, existing journeys, and checkout callback tests. The final run reported no SQLite lock errors. All 18 targeted storefront/payment settings tests passed; the six payment/profile checks were repeated after the local SQLite concurrency adjustment. A mobile screenshot check confirmed there is no horizontal page overflow.

The manual preview uses `chokher-alo-local-preview.sqlite3`; automated browser tests continue to use their own `chokher-alo-browser-tests.sqlite3`. Local SQLite write transactions start in IMMEDIATE mode to avoid competing cart/header requests failing while upgrading read locks. Production PostgreSQL and the original Razorpay gateway were not changed.
