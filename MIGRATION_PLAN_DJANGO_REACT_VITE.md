# Migration plan: Next.js to Django + React + Vite

Prepared: 12 October 2026  
Updated: 15 October 2026  
Status: Implemented locally; deployment and external verification remain pending.

## Execution checkpoint

See [MIGRATION_PROGRESS.md](MIGRATION_PROGRESS.md) for the implementation and baseline failures.

| Phase | Current state |
|---|---|
| 0 | Source snapshot, branch, checks, and isolated test data prepared; live hosting-settings request returned HTTP 403 |
| 1–4 | URL separation, Vite, routing, sessions, CSRF, permissions, and file URLs implemented and tested locally |
| 5–8 | Existing commerce components migrated; desktop/mobile smoke tests cover catalogue, login, cart, COD, invoices, prescription upload/files, and wholesale document/access behavior; complete lens/wholesale-payment/provider journeys still require staging verification |
| 9 | Public HTML, initial React data, metadata, sitemap, robots, and 404s implemented; actual social-preview retrieval remains unverified |
| 10 | Local build/checks, 13 new Django tests, and 10 desktop/mobile browser checks passed; full PostgreSQL suite retains the same 44 baseline failures/errors |
| 11 | Not started: no Vercel deployment or live routing/provider changes |
| 12 | Active Next dependencies/configuration removed and local docs/scripts updated; previous release retirement waits for cutover |

The original task checkboxes below remain the acceptance checklist; this checkpoint distinguishes completed local work from external release work.

## 1. Objective and scope

Remove Next.js while preserving the existing design, customer URLs, Django business rules, and retail/wholesale journeys. Use Django to generate public-page HTML and metadata, React for interactions, and Vite to build frontend assets.

The recommended scope includes product link previews and initial public content for search engines. A smaller SPA-only scope is included in the estimates for comparison.

Preserve:

- Phone OTP authentication, Django sessions, CSRF protection, and account-mode separation.
- Catalogue, product details, filters, pagination, wishlist, and stock-alert subscriptions.
- Prescription upload/review status, file access, compatible lenses, and coatings.
- Retail and wholesale carts, pricing, stock validation, and checkout readiness.
- Saved addresses and West Bengal PIN-code serviceability.
- Razorpay checkout, payment confirmation, webhooks, retail COD, and wholesale bank transfers.
- Order history/details, tracking information, and invoice access.
- Django Admin, PostgreSQL, private file storage, and existing operational commands.

Do not combine this migration with a redesign, database migration, hosting-provider change, new payment/notification integration, or unrelated backlog fixes. Preserve current launch restrictions, including disabled customer cancellation. Record pre-existing problems separately.

## 2. Repository findings

The review identified 19 page routes, 33 components, and 59 application TypeScript files. Next-specific imports occur in 23 files for links, five for navigation hooks, and one for metadata types. There are 18 metadata exports and two browser environment variables.

No Next business API routes, Server Actions, server-side catalogue fetching, or Next image/font optimization were found. The frontend already calls Django through a shared browser API client.

Relevant files:

| File | Current responsibility | Required treatment |
|---|---|---|
| `frontend/app/` | Pages, layout, metadata, and 404 | Replace with React routes and Django document views |
| `frontend/components/` | Interface and shopping flows | Reuse; replace Next imports and check route lifecycle |
| `frontend/lib/api.ts` | Requests, cookies, CSRF, file/image URLs | Retain behavior; update configuration and URL normalization |
| `frontend/lib/demo-products.ts` | Demo flag and sample catalogue | Convert environment access; exclude demos from indexing |
| `frontend/next.config.mjs` | Backend proxy | Replace development proxy and production routing |
| `frontend/tsconfig.json` | TypeScript and Next integration | Remove Next plugin/types and configure Vite |
| `config/urls.py` | Django API/admin routes | Separate website routes from API routes |
| `apps/accounts/middleware.py` | Retail/wholesale isolation | Account for API prefix if Django receives it |
| `config/settings/development.py` | Trusted frontend origins | Match the chosen Vite/Django development arrangement |
| `config/settings/production.py` | HTTPS, database, and storage | Preserve security and storage; verify asset delivery |
| `scripts/verify-local.sh` | Local verification | Replace frontend build assumptions and include relevant tests |

The shared `AccountModeGuard` initially hides main content until a browser session request completes. Public HTML must remain visible in the new architecture rather than being replaced immediately with that loading screen.

## 3. Target architecture

### Responsibilities

| Layer | Responsibility |
|---|---|
| Django | APIs, permissions, sessions, commerce logic, public HTML, metadata, and HTTP statuses |
| React + React Router | Interactive UI, browser navigation, filters, forms, and account/checkout screens |
| Vite | Development tooling, TypeScript/JSX transpilation, asset bundling, and production manifest |
| Static hosting/CDN or web server | Production delivery of built CSS, JavaScript, and bundled images |

Node is needed for frontend development/builds, not as a production application server in this design. Do not use `vite preview` as the production server.

### Public URL contract

| URL | Handler |
|---|---|
| `/`, `/shop`, `/product/<sku>` | Django public HTML with content and metadata; React adds interactions |
| Other existing frontend routes | Django HTML shell; React renders the appropriate screen |
| `/backend/*` | Django API, protected downloads, catalogue images, and payment webhooks |
| `/admin/*` | Django Admin |
| Static asset paths | Static delivery; never a frontend fallback |
| `/robots.txt`, `/sitemap.xml` | Django/generated public resources |
| Unknown website URLs | Actual HTTP 404 response and matching interface |

Prefer an explicit Django `/backend/` API mount with website routes at the root. Extract API includes into a separate URLconf; keep Admin at `/admin/`. Preserve application namespaces and URL names where practical. Do not include the existing root URLconf recursively.

The current Next proxy strips `/backend` before Django sees the request. If hosting retains that stripping behavior, middleware normalization differs. Phase 0 must settle this with the deployed routing configuration. The plan below assumes Django receives `/backend/...` directly.

Keep existing public webhook URLs operational. If the provider currently calls unprefixed Django URLs, retain explicit aliases or update the provider configuration with a verified transition. Do not silently remove them.

### Runtime flow

```mermaid
flowchart TD
    A[Browser request] --> B{Requested path}
    B -->|Public page| C[Django loads public catalogue data]
    C --> D[HTML content, metadata, and initial public data]
    D --> E[Load Vite-built React assets]
    E --> F[React handles shopping interactions]
    F --> G[Same-origin /backend API requests]
    B -->|Account or checkout page| H[Django HTML shell]
    H --> E
    B -->|API, webhook, or download| I[Django endpoint]
    G --> I
    I --> J[Database, storage, and providers]
    B -->|Admin| K[Django Admin]
    B -->|Static asset| L[Static server or CDN]
```

### Rendering contract

- Django renders useful home/shop/product content on direct requests, including product names, images, prices where publicly visible, descriptions, and navigation links.
- Django also embeds the corresponding public data using safe JSON serialization such as `json_script`.
- React reads that data to populate its first render and avoid an immediate empty/loading state. It can then refresh public data when necessary.
- Django template output is not React server-rendered markup. Do not use React hydration against arbitrary Django templates. Use a deliberate `createRoot` mount that replaces the fallback, or separate React interaction regions where that is simpler.
- Share catalogue queries/serialization rather than maintaining separate pricing or availability rules. Templates and React should use the same CSS and equivalent content.
- Browser navigation can remain React-driven; direct requests must still receive correct Django HTML. Update document metadata when navigating between products without a document reload.
- Django-generated fallback and React-rendered output must not produce duplicate visible product content.
- Never embed prescriptions, addresses, orders, session secrets, or other private account data in public initial data.

## 4. Order of implementation

This chart describes dependencies, not parallel-agent assignments. Validation starts with each phase and is consolidated before release.

```mermaid
flowchart TD
    P0[0. Capture baseline and verify hosting] --> P1[1. Define URL and asset contracts]
    P1 --> P2[2. Set up Vite and Django HTML shell]
    P2 --> P3[3. Convert routing and shared layout]
    P3 --> P4[4. Verify sessions, CSRF, and account guards]
    P4 --> P5[5. Restore catalogue, products, and wishlist]
    P5 --> P6[6. Restore prescriptions and powered-lens cart]
    P6 --> P7[7. Restore retail checkout, payments, and orders]
    P4 --> P8[8. Restore wholesale journey]
    P5 --> P9[9. Add public HTML, SEO, and link previews]
    P7 --> P10[10. Production-like regression checks]
    P8 --> P10
    P9 --> P10
    P10 --> Q{Acceptance checks pass?}
    Q -->|No| R[Fix migration regressions]
    R --> P10
    Q -->|Yes| P11[11. Cut over and verify]
    P11 --> P12[12. Remove Next build files and update docs]
```

The minimum SPA migration can omit phase 9, while retaining basic titles and deliberate 404 handling. The recommended full scope includes phase 9.

## 5. Detailed action plan

### Phase 0 — Establish the baseline

- [ ] Inventory all frontend routes, public API URLs, webhook URLs, protected files, and static asset paths.
- [ ] Verify the actual hosting configuration, build commands, domain routing, backend runtime, and static delivery. Repository comments alone do not establish the live topology.
- [ ] Record desktop/mobile behavior for catalogue, authentication, prescription configuration, checkout, and wholesale flows.
- [ ] Run available baseline TypeScript, Django, and build checks in a configured environment. Record failures before making changes.
- [ ] Prepare test catalogue data, serviceable PIN codes, retail accounts, approved/pending wholesale accounts, and test payment configuration.
- [ ] Establish an isolated migration branch and a deployable reference to the current application. Preserve unrelated local changes, including the existing `.gitignore` edit.

Exit condition: A route/API inventory, reproducible baseline, chosen deployment arrangement, and recoverable current release exist.

### Phase 1 — Define Django routing and asset delivery

- [ ] Separate website document routes, API routes, Admin, and static assets.
- [ ] Mount existing API includes under `/backend/`, preserving the URLs already used by the browser.
- [ ] Review `reverse()` output, endpoint namespaces, login redirects, staff URLs, and webhook compatibility aliases.
- [ ] Update account-mode middleware to match API paths after the mount. Normalize the prefix only for API requests; do not accidentally block public document views or broaden API access.
- [ ] Define explicit document routes for all 19 pages and a genuine unknown-page 404. API/download/asset errors must not fall through to the React shell.
- [ ] Choose an asset namespace that coexists with Django Admin static files and retains existing product-image URLs.
- [ ] Ensure forwarded host/protocol handling generates the public HTTPS URLs rather than private upstream addresses.

Exit condition: A website route returns HTML, an API route returns its expected response, and their namespaces cannot collide.

### Phase 2 — Set up Vite and the Django HTML shell

- [ ] Add Vite and its React plugin, retaining compatible React and TypeScript dependencies.
- [ ] Create the React entry point, application root, Vite configuration, and production build manifest.
- [ ] Replace Next TypeScript plugin/types with Vite types; preserve `@/` aliases and explicit `tsc --noEmit` checks.
- [ ] Convert `NEXT_PUBLIC_API_PREFIX` and `NEXT_PUBLIC_DEMO_CATALOG` to browser configuration. Preserve the existing demo-flag semantics intentionally.
- [ ] Keep backend/provider credentials in Django configuration. Browser configuration contains public values only.
- [ ] Add a Django template/helper that selects development Vite assets or production manifest assets.
- [ ] For the recommended development flow, open the site through Django and load scripts/styles from Vite. Configure asset origins and React Fast Refresh accordingly.
- [ ] If supporting a standalone Vite frontend during development, configure its backend proxy and trusted origins separately.
- [ ] Preserve bundled product photography and CSS paths. Record missing asset references as baseline issues rather than silently substituting imagery.

Exit condition: Django serves the document, React mounts, styles/images load, development refresh works, and production assets resolve from the manifest.

### Phase 3 — Replace routing and shared navigation

- [ ] Convert all page wrappers to ordinary React components and define React Router routes.
- [ ] Replace `next/link`; preserve external/download links as ordinary anchors.
- [ ] Replace `usePathname`, `useRouter`, and `useSearchParams` with equivalents.
- [ ] Convert async route-parameter wrappers for product and order pages; preserve SKU/order encoding and avoid double decoding.
- [ ] Preserve filter query parameters, pagination, prescription/lens selections, browser back/forward, push/replace behavior, and scroll restoration.
- [ ] Reset or remount product/order state when route parameters change. Check in-flight requests for stale responses.
- [ ] Rebuild Header/Footer/layout integration, document titles, loading fallbacks, and route error UI.
- [ ] Use lazy loading so wholesale and checkout code need not load on every public-page visit.

Exit condition: All route wrappers resolve, browser navigation behaves consistently, and switching products/orders cannot display stale content.

### Phase 4 — Preserve authentication and API behavior

- [ ] Verify OTP request, resend cooldown, invalid/expired codes, verification, session refresh, and logout.
- [ ] Verify cookies, CSRF bootstrap, token rotation after login, and authenticated POSTs through the new API mount.
- [ ] Update development origins only as required by the chosen port/origin arrangement; retain production HTTPS protections.
- [ ] Verify unauthenticated, expired, retail, approved wholesale, and pending wholesale states.
- [ ] Keep public content visible while checking sessions. Restrict loading/redirect behavior to routes that need it.
- [ ] Verify Django still rejects cross-mode API requests independently of React guards.
- [ ] Handle API authentication failures consistently; distinguish them from network/provider failures. Review legacy HTML login redirects as part of the URL change.
- [ ] Normalize generated API/file URLs exactly once. `prescriptionFileUrl()` currently prepends the API prefix, while Django `reverse()` will include that prefix after mounting: prevent `/backend/backend/...` URLs.
- [ ] Check catalogue image URLs and both hardcoded invoice-download URLs against the final route contract.

Exit condition: Login, logout, access checks, and protected files work without changing the authentication model or weakening Django permissions.

### Phase 5 — Restore catalogue and product interactions

- [ ] Verify home featured products and retail catalogue search/filter/sort/pagination.
- [ ] Verify product details, availability, prices, imagery, direct add-to-cart, and serviceability checks.
- [ ] Verify wishlist storage and stock-alert subscriptions match baseline behavior.
- [ ] Verify mobile navigation/search and redirects to login from protected actions.
- [ ] Preserve journey query parameters while navigating from lens selection to product selection.

Exit condition: A customer can browse and choose the same products using the same public URLs.

### Phase 6 — Restore prescription and powered-eyewear flows

- [ ] Verify prescription upload, written values, review status/messages, removal, and private preview/download.
- [ ] Verify approved-prescription selection, compatible lenses, coatings, and configured-cart creation.
- [ ] Verify direct links with `prescription_id`/`lens_id`, modal behavior, and session-expiry handling.
- [ ] Verify frame-only and configured cart updates, validation messages, header counts, and checkout readiness.
- [ ] Preserve current backend pricing and stock rules; do not introduce browser-calculated authoritative prices.

Exit condition: Both frame-first and prescription-first flows reach a valid retail cart.

### Phase 7 — Restore retail checkout, payments, and orders

- [ ] Verify address create/edit/default behavior and PIN-code acceptance/rejection.
- [ ] Verify checkout preview, delivery charges, COD policy, and order creation.
- [ ] Verify Razorpay script loading, success confirmation, dismissal/failure messages, and order redirects using test mode.
- [ ] Verify webhook reachability, raw body/signature handling, duplicate delivery, and the existing payment lifecycle.
- [ ] Verify order list/detail, tracking information, and invoice access.
- [ ] Preserve existing customer-cancellation restrictions; do not enable cancellation as a migration side effect.

Exit condition: Frame-only, powered-eyewear, and COD journeys behave as before; online payments are confirmed through both browser and webhook paths.

### Phase 8 — Restore wholesale flows

- [ ] Verify wholesale OTP, pending approval guidance, approved dashboard, and retail/wholesale redirects.
- [ ] Verify catalogue selection, exact-power variants, box quantities, MOQ/multiples, bulk pricing, and cart readiness.
- [ ] Verify business profile, addresses, billing readiness, and checkout.
- [ ] Verify wholesale Razorpay and bank-transfer orders, staff confirmation, order details, and invoices.
- [ ] Preserve existing wholesale functionality; search enhancements and other backlog requests remain separate.

Exit condition: Pending accounts remain restricted and approved accounts complete both payment-method journeys.

### Phase 9 — Implement public HTML, SEO, and previews

- [ ] Add Django views/templates for home, catalogue, and product documents using shared public catalogue queries/data.
- [ ] Render useful initial content and feed equivalent public initial data to React.
- [ ] Ensure React's first render retains that content rather than replacing it with a session/loading screen.
- [ ] Add per-product title, description, canonical URL, and Open Graph/social-card metadata in the initial HTML response.
- [ ] Use absolute public HTTPS image URLs accessible without login. Keep private Blob objects behind their intended Django access views.
- [ ] Update metadata during React navigation; direct links must continue to return server-generated metadata.
- [ ] Define indexing rules for products, catalogue pagination, filters, demo items, and private/login pages. Avoid canonicalizing all pagination pages indiscriminately.
- [ ] Add sitemap/robots resources and genuine product-not-found HTTP responses. Distinguish unavailable products from nonexistent products and temporary backend failures.
- [ ] If product structured data is included, derive it from the same public prices/availability and validate it. Structured data does not guarantee enhanced search results.
- [ ] Check HTML responses without JavaScript, browser-rendered content, and actual share-preview retrieval in staging.

Exit condition: Direct public-page responses contain intended content/metadata; previews resolve; missing products return the intended status; private data is excluded.

### Phase 10 — Validate the integrated production build

- [ ] Run Django checks, migration consistency checks, relevant existing backend tests, TypeScript checks, and the Vite production build.
- [ ] Add focused automated coverage for route refresh, filter history, route-parameter changes, session boundaries, file URLs, and prefix handling.
- [ ] Run browser smoke checks on a production-like deployment, including mobile dimensions and payment-provider test callbacks.
- [ ] Verify static MIME types, hashed-asset caching, HTML refresh behavior, and an HTML release matching its asset manifest. Retain previous assets through cutover so old browser sessions do not reference deleted chunks.
- [ ] Verify private responses remain uncached and deployment rules preserve cookies, redirect behavior, request bodies, and file responses.
- [ ] Confirm Vercel Blob request credentials/OIDC still function if the Django runtime uses them. Removing Next does not imply removing that storage integration.
- [ ] Record new regressions separately from baseline failures. Fix migration regressions before release.

Exit condition: The acceptance matrix below passes, with unrelated baseline limitations explicitly documented.

### Phase 11 — Cut over and check the release

- [ ] Prepare the tested frontend build, Django deployment configuration, public-route handlers, and matching manifest together.
- [ ] Retain the previous release and hosting rules so rollback does not require reconstructing them.
- [ ] Switch document/API routing to the tested configuration; preserve webhook compatibility.
- [ ] Verify public pages, login, protected files, representative retail/wholesale orders, and webhook delivery immediately after cutover.
- [ ] Observe application errors, failed asset loads, API failures, and payment callback failures.
- [ ] Roll back the application/routing release if critical login, checkout, or callback paths fail. Do not restore an old database snapshot and discard orders created after cutover.

Exit condition: The deployed site passes the same critical checks as staging.

### Phase 12 — Remove obsolete Next integration and update documentation

- [ ] Remove active Next dependencies, lockfile entries, configuration, Next-only types, directives/imports, and obsolete page wrappers once Vite equivalents are verified.
- [ ] Update build/development commands, environment examples, verification scripts, README, frontend integration docs, and launch checklist.
- [ ] Document API mount semantics, static asset delivery, manifest handling, webhook addresses, and rollback procedure.
- [ ] Verify production has no dependency on a Next server or `.next` output. Keep rollback artifacts outside the active application configuration until the release is stable.

Exit condition: A clean setup can build and run the application using Django, React, and Vite only.

## 6. Route acceptance matrix

All routes must preserve their URLs, work when opened directly, and survive refresh. Parameterized routes below use React Router notation.

| Route | Required behavior |
|---|---|
| `/` | Public home content, catalogue links, featured products |
| `/shop` | Public catalogue; query filters, sort, pagination, browser history |
| `/product/:sku` | Correct product; availability; prescription/lens query context |
| `/wishlist` | Existing saved SKU behavior and product navigation |
| `/login` | Retail OTP, errors, resend, safe return navigation |
| `/cart` | Standard/configured items, quantity/removal, totals/readiness |
| `/checkout` | Addresses, serviceability, preview, Razorpay/COD |
| `/prescription` | Upload, review status, compatibility, private files |
| `/account` | Session summary, addresses, stock alerts, logout |
| `/account/orders` | Existing order-history behavior |
| `/account/orders/:orderNumber` | Correct order, tracking, invoice, current launch restrictions |
| `/wholesale/login` | Wholesale OTP and approval journey |
| `/wholesale/dashboard` | Pending/approved states and correct access restrictions |
| `/wholesale/catalogue` | Existing power/variant selection and quantity rules |
| `/wholesale/cart` | Box updates/removal, prices, checkout readiness |
| `/wholesale/profile` | Business details and addresses |
| `/wholesale/checkout` | Billing readiness, Razorpay, bank transfer |
| `/wholesale/orders` | Existing trade-order history |
| `/wholesale/orders/:orderNumber` | Correct order, fulfilment details, invoice |

Additional required checks:

- Unauthenticated/expired sessions cannot obtain private account, order, prescription, or file data.
- Retail and wholesale sessions cannot bypass API isolation through the new prefix.
- API 404/403/500 responses are not replaced by the frontend document.
- Webhooks receive the original body and signature headers and retain idempotent behavior.
- Admin/static URLs work independently of the React router.
- Unknown website URLs return 404; missing assets are not returned as HTML.
- Switching between two product/order URLs does not retain stale state.
- Public initial HTML includes content and share metadata in the full recommended scope.

## 7. Consolidated effort

Engineering hours for one developer familiar with this codebase. Test credentials, a usable test database, and hosting access are assumed available. Provider approvals, access delays, and unrelated baseline repairs are excluded.

| Work package | Hours |
|---|---:|
| Vite foundation, TypeScript, environment variables, and assets | 4–6 |
| Routes, links/hooks, parameters, redirects, state lifecycle, and history | 8–12 |
| Sessions, CSRF, permissions, API errors, and URL normalization | 6–10 |
| Django/production routing, asset manifest/delivery, callbacks, and downloads | 8–12 |
| Layout, titles, loading/error behavior, mobile parity, and route splitting | 4–6 |
| Regression coverage, production-like smoke tests, and migration fixes | 8–14 |
| Documentation, verification scripts, and Next cleanup | 2–4 |
| **Functional migration subtotal** | **40–64** |
| Public HTML, product previews, indexing rules, and associated validation | 20–36 |
| **Recommended scope subtotal** | **60–100** |
| Planning allowance, approximately 20% | 12–20 |
| **Recommended total** | **72–120 hours** |

Phase 0 discovery is included within these work packages. Validation specific to public HTML/previews is included in the public-page package; the broader migration regression checks are counted once. The phases are dependencies, not additional estimates to sum on top of this table.

| Scope option | Total budget with allowance | Eight-hour developer days |
|---|---:|---:|
| Existing functionality with a React SPA | 48–80 h | 6–10 |
| Existing functionality plus Django-generated product preview metadata | Approximately 56–90 h | 7–12 |
| Recommended: public HTML, SEO basics, and previews | 72–120 h | 9–15 |

The preview-only option adds 6–10 implementation hours to the functional subtotal. The full public-page package already includes preview work; do not add both options. Day estimates are rounded and represent effort, not promised calendar delivery.

For the recommended scope, use **96 hours / 12 developer days** as the working planning figure and **120 hours / 15 days** as the upper budget. Confidence is moderate until hosting and baseline behavior are verified. This replaces the earlier optimistic 21–35-hour estimate.

## 8. Main risks and controls

| Risk | Control |
|---|---|
| Frontend/API path collisions | Explicit Django document routes and a separate API mount |
| Cross-mode access after prefix changes | Normalize API paths and test Django rejection directly |
| Doubled prefixes on files/images | Normalize once; test both relative and generated prefixed URLs |
| Login redirects become HTML API responses | Verify unauthenticated requests and consistent client error handling |
| Stale product/order state | Deliberate route lifecycle and delayed-response checks |
| Public HTML disappears during session checks | Seed the first React render and avoid guarding public content with a loading-only screen |
| Django templates and React drift | Shared data rules/CSS and equivalent-content checks |
| Payment callbacks stop reaching Django | Preserve URLs, body/headers, and test provider delivery |
| Private Blob credentials fail | Keep Django storage/OIDC integration and verify uploads/downloads |
| Cached HTML references deleted bundles | Publish matching manifest/assets and retain previous hashed assets |
| Unknown hosting constraints expand effort | Resolve topology during phase 0 before committing to deployment implementation |

## 9. Completion criteria

The migration is complete when the active application builds without Next.js, all 19 routes pass the agreed acceptance checks, Django remains authoritative for permissions and commerce, public HTML/previews pass in the chosen scope, the deployed site passes smoke checks, and the setup/deployment documentation matches the new architecture.

Existing GitHub issues remain separate unless explicitly included in scope. Link-preview issue #3 overlaps the optional/public-page work and must not be counted again. Broader login-state improvements from issue #4 are not automatically included beyond preserving migration behavior.

## 10. Reference documentation

- [Vite integration with a traditional backend](https://vite.dev/guide/backend-integration.html)
- [Vite environment variables](https://vite.dev/guide/env-and-mode)
- [Vite development server and proxy](https://vite.dev/config/server-options)
- [Vite TypeScript behavior](https://vite.dev/guide/features.html#typescript)
- [Vite static deployment](https://vite.dev/guide/static-deploy.html)
- [React Router SPA deployment](https://reactrouter.com/how-to/spa) — the hosting principles apply; this plan does not require React Router Framework mode.
- [Google JavaScript SEO guidance](https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics)
- [Open Graph metadata](https://ogp.me/)
