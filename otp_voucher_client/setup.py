from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

MODULE = "OTP Voucher Client"
STATUSES = "\nReserved\nPending Confirmation\nRedeemed\nConfirmation Failed\nReleased"


def voucher_fields(insert_after):
	common = {"module": MODULE, "read_only": 1, "no_copy": 1, "print_hide": 1}
	return [
		{
			**common,
			"fieldname": "otp_voucher_section",
			"label": "OTP Voucher",
			"fieldtype": "Section Break",
			"insert_after": insert_after,
			"collapsible": 1,
			"depends_on": "eval:doc.voucher_redemption",
		},
		{
			**common,
			"fieldname": "voucher_id",
			"label": "Voucher",
			"fieldtype": "Data",
			"insert_after": "otp_voucher_section",
		},
		{
			**common,
			"fieldname": "voucher_amount",
			"label": "Voucher Amount",
			"fieldtype": "Currency",
			"options": "currency",
			"insert_after": "voucher_id",
			"print_hide": 0,
		},
		{
			**common,
			"fieldname": "voucher_mobile",
			"label": "Voucher Mobile",
			"fieldtype": "Data",
			"insert_after": "voucher_amount",
		},
		{
			**common,
			"fieldname": "otp_voucher_column",
			"fieldtype": "Column Break",
			"insert_after": "voucher_mobile",
		},
		{
			**common,
			"fieldname": "voucher_redemption",
			"label": "Issuer Redemption",
			"fieldtype": "Data",
			"insert_after": "otp_voucher_column",
			"search_index": 1,
		},
		{
			**common,
			"fieldname": "voucher_status",
			"label": "Voucher Status",
			"fieldtype": "Select",
			"options": STATUSES,
			"insert_after": "voucher_redemption",
			"allow_on_submit": 1,
			"in_standard_filter": 1,
			"search_index": 1,
		},
	]


def after_migrate():
	create_custom_fields({"Sales Invoice": voucher_fields("additional_discount_account")}, update=True)
