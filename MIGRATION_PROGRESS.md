# Migration progress

Branch: `migration/django-react-vite`  
Baseline commit: `a5f6d0e`  
Original source snapshot: `/tmp/chokher-alo-migration-baseline.tar.gz`

## Baseline

- Django system check: passed.
- Next TypeScript and production build: passed before edits.
- Original PostgreSQL suite: 300 tests, 19 failures, 25 errors.
- Final comparison after migration: 313 tests, same 19 failures and 25 errors; no new failing test labels.
- New Django storefront/payment tests: 13 passed on SQLite and PostgreSQL.
- Vite build and TypeScript: passed after removing Next.js.
- Desktop/mobile browser checks: 8 main checks passed; 2 additional prescription upload/privacy checks passed.
- Django + Vite development integration: browser confirmed catalogue mounting, CSS, and no JavaScript errors.
- Local verification script and `git diff --check`: passed. SQLite reports its known unsupported null-distinct constraint warning; PostgreSQL checks also ran.
- Original stylesheet contents and pre-existing user `.gitignore` edits: confirmed preserved.

The PostgreSQL runs used an isolated temporary local instance, not the configured application database. Existing failures include disabled customer-owned-frame/cancellation routes, delivery fixtures outside West Bengal, and wholesale tests predating account-mode isolation. These are recorded rather than changing launch behavior to satisfy stale tests.

## Implementation

- Django API mount under `/backend/`; Admin remains `/admin/`.
- Existing unprefixed retail/wholesale payment webhook aliases retained.
- Account-mode middleware matches the new API prefix.
- Vite asset manifest, development integration, React Router, lazy routes, error boundary, and 19 page wrappers implemented.
- Shared catalogue data powers Django public HTML and React initial data.
- Public metadata, canonical URLs, robots rules, sitemap, and document 404 handling implemented.
- Existing commerce components and Django services retained.
- All active Next imports/dependencies/configuration removed; page wrappers moved to `frontend/pages/`.
- Vercel/Django build script and product-static rewrite prepared; root project settings still need external verification.
- Setup, API, launch, and testing documentation updated.

## Verified local journeys

The browser suite covers initial public HTML and 404s, query/history navigation, product changes and reloads, OTP and CSRF/session cookies, cart, COD order creation, PDF invoices, logout, wholesale document routes/API isolation, and prescription upload/private preview URLs. The payment integration test covers online checkout, real HMAC signature checking with test secrets, and duplicate signed webhooks with outbound gateway calls mocked.

Complete frame-first/prescription-first lens configuration, wholesale box checkout/bank-transfer fulfilment, real gateway modal/payment callbacks, and social-preview services are not claimed as browser-verified by this checkpoint. Existing components/services were retained and the complete backend suite was compared with its baseline.

## Continue from here

1. Review the implementation on `migration/django-react-vite` and use `./scripts/verify-local.sh` and `npm --prefix frontend run test:e2e` to reproduce local checks.
2. Configure a Vercel preview from the repository root with the Django framework, the documented build command, and production Django settings/environment values.
3. Verify matching Vite assets/manifest, document/API routing, cookies, private Blob/OIDC access, and public product HTML/previews in that deployment.
4. Complete the remaining lens, wholesale payment, and Razorpay test-mode end-to-end journeys using business test data.
5. Resolve or explicitly accept the recorded existing launch/test issues, then perform phase 11 cutover with the previous release retained.

No commits were made automatically. The work remains reviewable in the workspace.

## External verification still required

The local `.vercel` link and CLI authentication file exist. A read-only project-settings request to Vercel returned HTTP 403, so current access cannot verify the linked project configuration. No live project settings/domain routing or provider dashboards were changed. No deployment, live order, SMS, email, or live payment was performed. Vercel preview build/static delivery, private Blob/OIDC access, real Razorpay test callbacks, and release cutover remain separate verification steps. The existing 10 MB prescription allowance also exceeds the Vercel Function payload limit; that pre-existing upload restriction is not silently changed here.

## Original failing tests

- `test_customer_owned_frame_service_can_be_configured (apps.retail_cart.tests.test_views.RetailCartAPIViewTests.test_customer_owned_frame_service_can_be_configured)`
- `test_active_reservation_blocks_a_second_checkout (apps.retail_orders.tests.test_checkout_creation.RetailCheckoutCreationTests.test_active_reservation_blocks_a_second_checkout)`
- `test_checkout_started_blocks_creation_of_second_cart (apps.retail_orders.tests.test_checkout_creation.RetailCheckoutCreationTests.test_checkout_started_blocks_creation_of_second_cart)`
- `test_free_delivery_threshold_is_applied (apps.retail_orders.tests.test_checkout_creation.RetailCheckoutCreationTests.test_free_delivery_threshold_is_applied)`
- `test_online_delivery_creates_snapshots_and_reservation (apps.retail_orders.tests.test_checkout_creation.RetailCheckoutCreationTests.test_online_delivery_creates_snapshots_and_reservation)`
- `test_order_snapshots_do_not_change_with_source_records (apps.retail_orders.tests.test_checkout_creation.RetailCheckoutCreationTests.test_order_snapshots_do_not_change_with_source_records)`
- `test_backward_transition_is_rejected (apps.retail_orders.tests.test_operations.RetailOrderOperationTests.test_backward_transition_is_rejected)`
- `test_delivery_order_follows_full_flow (apps.retail_orders.tests.test_operations.RetailOrderOperationTests.test_delivery_order_follows_full_flow)`
- `test_expiry_command_releases_stock_and_reopens_cart (apps.retail_orders.tests.test_operations.RetailOrderOperationTests.test_expiry_command_releases_stock_and_reopens_cart)`
- `test_shipping_requires_carrier_and_tracking (apps.retail_orders.tests.test_operations.RetailOrderOperationTests.test_shipping_requires_carrier_and_tracking)`
- `test_superuser_can_explicitly_override_transition (apps.retail_orders.tests.test_operations.RetailOrderOperationTests.test_superuser_can_explicitly_override_transition)`
- `test_confirmed_payment_consumes_stock_and_cart (apps.retail_orders.tests.test_payment_transitions.RetailPaymentTransitionTests.test_confirmed_payment_consumes_stock_and_cart)`
- `test_expired_payment_releases_reservation (apps.retail_orders.tests.test_payment_transitions.RetailPaymentTransitionTests.test_expired_payment_releases_reservation)`
- `test_failed_payment_releases_stock_and_reopens_cart (apps.retail_orders.tests.test_payment_transitions.RetailPaymentTransitionTests.test_failed_payment_releases_stock_and_reopens_cart)`
- `test_invalid_signature_does_not_consume_stock (apps.retail_orders.tests.test_payment_transitions.RetailPaymentTransitionTests.test_invalid_signature_does_not_consume_stock)`
- `test_paid_order_cancellation_enters_refund_pending (apps.retail_orders.tests.test_payment_transitions.RetailPaymentTransitionTests.test_paid_order_cancellation_enters_refund_pending)`
- `test_refund_completion_updates_order_and_attempt (apps.retail_orders.tests.test_payment_transitions.RetailPaymentTransitionTests.test_refund_completion_updates_order_and_attempt)`
- `test_delivery_order_can_complete_through_api (apps.retail_orders.tests.test_staff_views.RetailStaffOrderAPIViewTests.test_delivery_order_can_complete_through_api)`
- `test_shipping_requires_tracking_fields (apps.retail_orders.tests.test_staff_views.RetailStaffOrderAPIViewTests.test_shipping_requires_tracking_fields)`
- `test_captured_webhook_is_idempotent (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_captured_webhook_is_idempotent)`
- `test_confirmation_endpoint_captures_payment (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_confirmation_endpoint_captures_payment)`
- `test_failed_payment_webhook_reopens_cart (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_failed_payment_webhook_reopens_cart)`
- `test_invalid_webhook_signature_is_rejected (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_invalid_webhook_signature_is_rejected)`
- `test_mismatched_webhook_does_not_consume_stock (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_mismatched_webhook_does_not_consume_stock)`
- `test_other_user_cannot_confirm_payment (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_other_user_cannot_confirm_payment)`
- `test_inactive_serviceable_pin_is_rejected (apps.retail_orders.tests.test_checkout_creation.RetailCheckoutCreationTests.test_inactive_serviceable_pin_is_rejected)`
- `test_cancellation_endpoint_restores_stock (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_cancellation_endpoint_restores_stock)`
- `test_checkout_preview_returns_current_totals (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_checkout_preview_returns_current_totals)`
- `test_gateway_failure_releases_reservation_and_cart (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_gateway_failure_releases_reservation_and_cart)`
- `test_online_checkout_creates_provider_order (apps.retail_orders.tests.test_views.RetailOrderAPIViewTests.test_online_checkout_creates_provider_order)`
- `test_status_includes_active_verification_contacts (apps.wholesale.tests.test_status_views.WholesaleStatusViewTests.test_status_includes_active_verification_contacts)`
- `test_status_works_when_no_contacts_are_active (apps.wholesale.tests.test_status_views.WholesaleStatusViewTests.test_status_works_when_no_contacts_are_active)`
- `test_approved_user_sees_only_matching_rows (apps.wholesale_catalog.tests.test_views.WholesaleCatalogueViewTests.test_approved_user_sees_only_matching_rows)`
- `test_bulk_quote_applies_matching_tier (apps.wholesale_catalog.tests.test_views.WholesaleCatalogueViewTests.test_bulk_quote_applies_matching_tier)`
- `test_nonmatching_variant_cannot_be_quoted (apps.wholesale_catalog.tests.test_views.WholesaleCatalogueViewTests.test_nonmatching_variant_cannot_be_quoted)`
- `test_other_users_prescription_returns_not_found (apps.wholesale_catalog.tests.test_views.WholesaleCatalogueViewTests.test_other_users_prescription_returns_not_found)`
- `test_pending_prescription_is_rejected (apps.wholesale_catalog.tests.test_views.WholesaleCatalogueViewTests.test_pending_prescription_is_rejected)`
- `test_quantity_above_stock_is_rejected (apps.wholesale_catalog.tests.test_views.WholesaleCatalogueViewTests.test_quantity_above_stock_is_rejected)`
- `test_customer_can_open_printable_invoice (apps.wholesale_orders.test_notifications_invoices.WholesaleNotificationInvoiceTests.test_customer_can_open_printable_invoice)`
- `test_other_customer_cannot_open_invoice (apps.wholesale_orders.test_notifications_invoices.WholesaleNotificationInvoiceTests.test_other_customer_cannot_open_invoice)`
- `test_checkout_create_endpoint_creates_bank_transfer_order (apps.wholesale_orders.test_views.WholesaleOrderViewTests.test_checkout_create_endpoint_creates_bank_transfer_order)`
- `test_customer_can_cancel_pending_checkout (apps.wholesale_orders.test_views.WholesaleOrderViewTests.test_customer_can_cancel_pending_checkout)`
- `test_customer_order_list_and_detail_are_scoped (apps.wholesale_orders.test_views.WholesaleOrderViewTests.test_customer_order_list_and_detail_are_scoped)`
- `test_non_staff_cannot_access_staff_orders (apps.wholesale_orders.test_views.WholesaleOrderViewTests.test_non_staff_cannot_access_staff_orders)`
