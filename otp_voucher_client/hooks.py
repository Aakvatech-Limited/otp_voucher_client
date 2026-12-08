app_name = "otp_voucher_client"
app_title = "OTP Voucher Client"
app_publisher = "Aakvatech"
app_description = "Redeem central OTP vouchers on the ERPNext Sales Invoice"
app_email = "info@aakvatech.com"
app_license = "mit"

required_apps = ["frappe/erpnext"]

# A companion to ERPNext: its dock mounts on the ERPNext rail (see dock/), so it
# has no entry of its own on the apps screen.

doctype_js = {"Sales Invoice": "public/js/sales_invoice.js"}

after_install = "otp_voucher_client.setup.after_migrate"
after_migrate = "otp_voucher_client.setup.after_migrate"

doc_events = {
	"Sales Invoice": {
		event: "otp_voucher_client.services.invoice_voucher.handle_event"
		for event in ("validate", "before_submit", "on_submit", "on_trash", "before_cancel")
	},
}

scheduler_events = {
	"cron": {
		"* * * * *": ["otp_voucher_client.services.sync_queue.process_pending"],
		"*/15 * * * *": ["otp_voucher_client.services.sync_queue.release_stale_drafts"],
	},
}
