# OTP Voucher Client — Product backlog

Single source of truth for generic store-side voucher redemption on the ERPNext Sales Invoice and implementation readiness. Target: Frappe/ERPNext v16 (`version-16-hotfix`) and v15 (`version-15-hotfix`). The issuer app [otp_voucher](https://github.com/Aakvatech-Limited/otp_voucher) keeps its own backlog with OV IDs. No tenant-specific defaults or commercial commitments.

## Tracking rules

Stable OVC IDs; statuses: Pending assessment, Pending, In progress, Partial, Reported implemented (unverified), Verified, Blocked, Deferred. Existing roadmap checkmarks are historical claims, not verified completion. Additional items may overlap existing capabilities: inspect and reuse before coding; cross-link duplicates instead of implementing twice. For each item maintain priority (initially unassigned), owner, dependencies, PR/commit, test evidence, limitations and acceptance outcome in the item or linked tracking record. No item is Verified without evidence. Configurable policies must be approved before financial posting. Separate reusable app features from site configuration and optional integrations.

## Existing delivery commitments (migrated)

## Phase 1 — Single-use redemption
- **OVC-001** — Reported implemented; verification pending — Redeem Voucher and Remove Voucher buttons on the draft Sales Invoice; the dialog asks for the mobile number, sends the code, verifies it and shows a countdown before a new code. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-002** — Reported implemented; verification pending — Voucher fields on Sales Invoice (Voucher, Voucher Amount, masked Voucher Mobile, Voucher Redemption, Voucher Status), read-only and not copied to a new invoice. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-003** — Reported implemented; verification pending — The voucher amount is applied as a locked Additional Discount on the Grand Total. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-004** — Reported implemented; verification pending — Eligibility is checked again on save and on submit; when the total is no longer more than the voucher amount, save removes and releases the voucher and submit is stopped. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-005** — Reported implemented; verification pending — Submit moves the voucher to Pending Sale before the invoice is saved, sends Abort if the submit fails and confirms after the submit; an unreachable issuer at submit stops the submit. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-006** — Reported implemented; verification pending — Voucher Sync Queue keeps each Confirm, Release or Abort message and retries it every minute; a rejected Confirm sets the row to Failed and the invoice to Confirmation Failed. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-007** — Reported implemented; verification pending — The voucher is released when the cashier removes it or deletes the draft, and by a 15-minute job for a draft not changed for 1 hour. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-008** — Reported implemented; verification pending — Cancellation and return of a sale paid with a voucher are blocked. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-009** — Reported implemented; verification pending — OTP Voucher Client Settings with an https issuer URL (http only in developer mode), API key, encrypted API secret, timeout and Test Connection. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-010** — Reported implemented; verification pending — Only the store server calls the issuer, with the store's own key; the browser never receives the credentials. Cashiers need no voucher role. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-011** — Reported implemented; verification pending — Dock item, module Sidebar and OTP Voucher Client workspace (v16); workspace only on v15. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-012** — Reported implemented; verification pending — `version-15-hotfix` branch for v15 store sites, which works with a v16 issuer over the store API; the form freezes during voucher calls. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-013** — Reported implemented; verification pending — Pre-commit with ruff, Frappe Semgrep rules and commitlint, and pull request workflows. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-014** — Deferred — The OTP Voucher section is inserted after the Additional Discount Account field, so the Additional Discount Percentage and Discount Amount fields fall inside the collapsed voucher section. Deferred by the product owner: cashiers do not use these fields. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.

## Phase 2 — Partial redemption
- **OVC-015** — Pending — The cashier enters the amount to redeem from the voucher balance; the amount is locked on the invoice after verification (see OV-021 to OV-024). Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.
- **OVC-016** — Pending — The dialog shows the remaining balance before and after the redemption. Acceptance: demonstrate the stated capability with positive, negative and permission tests as applicable; attach exact commit and test evidence.

## Additional requirements

### Transactions

- **OVC-017** — Pending assessment — **Point of Sale page.** Acceptance: Redeem, verify and remove a voucher on the Point of Sale page with the same locked discount, release and confirmation rules as the Sales Invoice form.
- **OVC-018** — Pending assessment — **Discount accounting modes.** Acceptance: Submit voucher sales with Selling Settings > Enable Discount Accounting off and on; show the expected ledger entries in each mode and document the discount account setup.
- **OVC-019** — Pending assessment — **Invoice replication compatibility.** Acceptance: Replicate a voucher-paid invoice to a site without this app; the invoice saves with the same totals and the voucher fields are dropped without error.

### Operations

- **OVC-020** — Pending assessment — **Sync Queue alerts.** Acceptance: Notify a store supervisor when a queue row is Failed or Pending for longer than a configured age; resolve one row with an audit record.

### Deployment and acceptance

- **OVC-021** — Pending assessment — **Store rollout.** Acceptance: Install the correct branch on each store site, set an https issuer URL and the store key, pass Test Connection and complete a first live redemption on each store.
- **OVC-022** — Pending assessment — **Scheduler health check.** Acceptance: Show in the settings when the queue job last ran; demonstrate a warning when the scheduler is off or the job has not run for a configured time.

### Voucher ID redemption

- **OVC-023** — Reported implemented (unverified) — **Voucher ID in the Redeem Voucher window.** Acceptance: The cashier chooses Mobile Number and SMS Code or Voucher ID; with Voucher ID, a scanned or typed ID is applied as the locked discount in one step (see OV-042), and the issuer's refusal is shown in the window. Works on the v16 and v15 branches. Evidence: branches `version-16-hotfix` and `version-15-hotfix`, 2026-12-22; store suite 18/18 on v16 and on v15, live redemption from a v16 and a v15 store.

## Mandatory end-to-end acceptance suite

- UAT-01: A cashier redeems a voucher on a qualifying draft invoice; the locked discount shows, the balance is collected, the invoice submits and the Voucher Status becomes Redeemed.
- UAT-02: The cashier tries to change the discount fields of an invoice with a voucher; the change is rejected.
- UAT-03: A basket change below the voucher amount removes and releases the voucher on save, and stops a submit.
- UAT-04: Remove Voucher, a deleted draft and a stale draft each release the voucher on the issuer.
- UAT-05: The issuer is unreachable at submit (submit stops) and after submit (Pending Confirmation, one redemption after retry).
- UAT-06: A failed submit after Pending Sale sends Abort and the voucher returns to Reserved.
- UAT-07: Cancellation and return of a voucher-paid sale are blocked.
- UAT-08: A v15 store and a v16 store redeem against the same v16 issuer.
- UAT-09: A cashier scans a Voucher ID card, the discount is applied with no SMS and the sale is confirmed; a reused or unknown ID shows the issuer's message.
- UAT-10: Unauthorized modifications, a wrong store key and approval bypasses are rejected.
- UAT-11: Cancellation, concurrent use, clean install, upgrade migration and regression testing.

## Scope boundaries

Offline redemption, automatic voucher reissue after a return, cash-out of a voucher and the issuer-side features (see the OV backlog) are excluded by default. Point of Sale page support needs separate approval. Site-specific commercial terms and support commitments remain outside this public product backlog.

## Release gates

Verify dependency metadata, Python/runtime compatibility, module and controller packaging, clean install and upgrade migration at exact head; role-aware navigation and analytics; CI, permission and concurrency tests; documented onboarding and successful first use; UAT and reconciliation evidence. No claim of deployment readiness from documentation alone.
