# OTP Voucher Client

Frappe/ERPNext v15 app for store sites. A cashier uses it to redeem a central OTP voucher on a Sales Invoice.

Use the branch that matches the store site: `version-15-hotfix` for v15 sites and `version-16-hotfix` for v16 sites. The issuer can run a different version from the stores, because they talk only through the HTTP API.

The voucher issuer runs the companion app [otp_voucher](https://github.com/Aakvatech-Limited/otp_voucher). This app keeps no vouchers. It sends each step to the issuer and shows the reply. The customer receives a one-time code by SMS from the issuer and reads the code to the cashier.

This release covers Phase 1: a voucher is used in full on one sale.

## Functional coverage

- **Redeem Voucher** and **Remove Voucher** buttons on the draft Sales Invoice. The dialog has two methods:
  - **Mobile Number and SMS Code.** The dialog asks for the mobile number, sends the code and verifies it. It shows a countdown before a new code can be sent.
  - **Voucher ID.** The cashier scans the voucher card or types the voucher ID, for example `VCH-7K3Q-9XPM`. The issuer checks the ID and reserves the voucher in one step, with no SMS. A handheld scanner types into the field. The scan button uses the camera.
- **Voucher fields on Sales Invoice.** Voucher, Voucher Amount, Voucher Mobile (masked), Voucher Redemption and Voucher Status. These fields are read-only and are not copied to a new invoice.
- **A locked discount.** The voucher amount is set as Additional Discount on the Grand Total. The cashier cannot change the discount fields while the invoice has a voucher.
- **OTP Voucher Client Settings.** The issuer URL, the API key and secret, the timeout and a **Test Connection** button.
- **Voucher Sync Queue.** It keeps each Confirm, Release or Abort message until the issuer accepts it.

Navigation includes a Dock item on the ERPNext Desktop, the module Sidebar and the **OTP Voucher Client** workspace.

## How it works

These steps are for the SMS Code method. For the Voucher ID method, steps 2 to 6 are one step: the cashier scans or types the voucher ID and clicks **Apply Voucher**. Steps 7 to 10 are the same.

1. The cashier saves a draft Sales Invoice.
2. The cashier clicks **Redeem Voucher** and enters the mobile number of the customer.
3. The store site sends the number, the sale total and the invoice reference to the issuer.
4. The issuer checks the voucher and sends a 6-digit code by SMS.
5. The cashier enters the code that the customer reads out.
6. If the code is correct, the issuer reserves the voucher for 10 minutes.
7. The store site applies the voucher amount as a locked discount.
8. The cashier collects the balance and submits the invoice.
9. Before the submit is saved, the store site asks the issuer to move the voucher to Pending Sale.
10. After the submit is saved, the store site confirms the sale. The invoice **Voucher Status** then changes to **Redeemed**.

The grand total must be more than the voucher amount. A voucher cannot pay a whole sale in this release.

### When something goes wrong

| Case | Result |
| --- | --- |
| The basket changes and the total is no longer more than the voucher amount | On save, the voucher is removed and released. On submit, the app stops the submit. |
| The cashier removes the voucher or deletes the draft | The voucher is released on the issuer. |
| A draft with a voucher is not changed for 1 hour | A job every 15 minutes releases the voucher. |
| The issuer cannot be reached at submit | The app stops the submit. The voucher stays reserved for this sale. |
| The invoice submit fails after the voucher moved to Pending Sale | The app sends an Abort. The voucher returns to Reserved. |
| The issuer cannot be reached after the submit | The invoice is saved with **Voucher Status** = Pending Confirmation. The Confirm message stays in the Voucher Sync Queue. A job retries it every minute. |
| The issuer rejects a Confirm | The queue row is set to **Failed**. The invoice **Voucher Status** is set to Confirmation Failed. |
| The user tries to cancel or return a sale paid with a voucher | The app stops the action. |

## Installation

```sh
bench get-app --branch version-15-hotfix https://github.com/Aakvatech-Limited/otp_voucher_client.git
bench --site YOUR_SITE install-app otp_voucher_client
bench --site YOUR_SITE migrate
bench --site YOUR_SITE enable-scheduler
```

The app needs ERPNext. The install and each migrate add the voucher fields to Sales Invoice.

The scheduler must run. It sends the queued messages and releases the old drafts.

## Setup

Do these steps on the issuer site first:

1. Create a **User** for this store and give it the **Voucher Store Client** role only.
2. In the user, open **Settings > API Access** and click **Generate Keys**.
3. Copy the API Key and the API Secret. Frappe shows the secret one time only.
4. Create a **Voucher Store** for this store. Set **API User** to the new user and select **Enabled**.

Then do these steps on the store site:

1. Open **OTP Voucher Client Settings**.
2. Select **Enabled**.
3. Set **Issuer Site URL** to the address of the issuer site. The URL must start with `https://`.
4. Set the **API Key** and the **API Secret** from the issuer.
5. Save, then click **Test Connection**. The result shows the store name.

Use one key pair for each store. Do not use the same key pair on two stores.

Only a System Manager can open the settings. The API secret is kept encrypted with the `encryption_key` of the site. Back up `site_config.json` together with the database. The store site sends the secret only to the issuer, in the `Authorization` header.

Cashiers need the normal permissions to create and submit a Sales Invoice. They need no voucher role.

If **Selling Settings > Enable Discount Accounting** is on, set the discount account for the voucher discount.

## Daily check

Open **Voucher Sync Queue**. A **Pending** row is a message that the issuer did not receive yet. It retries by itself. A **Failed** row is a message that the issuer rejected. Look at its **Last Error** and the matching voucher on the issuer site.

## Not in this release

- Partial redemption of a voucher on more than one sale (Phase 2).
- The cancellation or the return of a sale paid with a voucher.
- The Point of Sale page. Use the Sales Invoice form.

The [Product backlog](docs/backlog.md) tracks the delivery status and the acceptance of each item, including the work that is not in this release.

## Development

```sh
cd apps/otp_voucher_client
bash scripts/setup-git-hooks.sh
bench --site TEST_SITE set-config allow_tests true
bench --site TEST_SITE run-tests --app otp_voucher_client
```

The pre-commit hooks run ruff, the Frappe Semgrep rules and commitlint. A full repository check runs before each push. The GitHub workflows run the same checks on each pull request.

## License

MIT
