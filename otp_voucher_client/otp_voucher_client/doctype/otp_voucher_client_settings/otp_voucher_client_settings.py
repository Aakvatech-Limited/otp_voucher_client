# Copyright (c) 2026, Aakvatech and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from otp_voucher_client.services.issuer_client import IssuerClient, IssuerUnavailable


class OTPVoucherClientSettings(Document):
	def validate(self):
		if self.issuer_url and not self.issuer_url.startswith("https://") and not frappe.conf.developer_mode:
			frappe.throw(_("The issuer URL must use https://."))

	@frappe.whitelist()
	def test_connection(self):
		frappe.only_for("System Manager")
		try:
			reply = IssuerClient().ping()
		except IssuerUnavailable as e:
			frappe.throw(_("The issuer cannot be reached: {0}").format(str(e)))
		frappe.msgprint(
			_("Connected to {0} as store {1}.").format(frappe.bold(reply.issuer), frappe.bold(reply.store)),
			indicator="green",
		)
