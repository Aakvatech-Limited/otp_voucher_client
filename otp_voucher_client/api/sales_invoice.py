"""Endpoints for the Sales Invoice form. The browser talks only to this store
server; this server talks to the issuer with its own credentials."""

import frappe
from frappe import _

from otp_voucher_client.services.invoice_voucher import InvoiceVoucher
from otp_voucher_client.services.issuer_client import IssuerClient, IssuerUnavailable
from otp_voucher_client.services.sync_queue import enqueue_after_rollback


@frappe.whitelist(methods=["POST"])
def request_otp(invoice: str, mobile_no: str, request_id: str):
	voucher = InvoiceVoucher(get_draft(invoice))
	voucher.assert_can_redeem()
	return issuer_call(
		"request_otp",
		mobile_no=mobile_no,
		sale_total=voucher.eligible_total(),
		sale_ref=voucher.sale_ref,
		request_id=request_id,
		cashier=frappe.session.user,
	)


@frappe.whitelist(methods=["POST"])
def verify_otp(invoice: str, otp_request: str, otp: str):
	doc = get_draft(invoice)
	voucher = InvoiceVoucher(doc)
	voucher.assert_can_redeem()
	reply = issuer_call(
		"verify_otp",
		otp_request=otp_request,
		otp=otp,
		sale_total=voucher.eligible_total(),
		sale_ref=voucher.sale_ref,
		cashier=frappe.session.user,
	)
	return apply_reply(doc, voucher, reply)


@frappe.whitelist(methods=["POST"])
def redeem_voucher_id(invoice: str, voucher_id: str):
	"""Redeem a Voucher ID voucher: the issuer checks the ID and reserves it, with no SMS code."""
	doc = get_draft(invoice)
	voucher = InvoiceVoucher(doc)
	voucher.assert_can_redeem()
	reply = issuer_call(
		"redeem_voucher_id",
		voucher_id=voucher_id,
		sale_total=voucher.eligible_total(),
		sale_ref=voucher.sale_ref,
		cashier=frappe.session.user,
	)
	return apply_reply(doc, voucher, reply)


@frappe.whitelist(methods=["POST"])
def remove_voucher(invoice: str):
	"""Clear the voucher from a draft. Saving releases the reservation (see InvoiceVoucher.validate)."""
	doc = get_draft(invoice)
	if not doc.get("voucher_redemption"):
		return {"ok": True}
	for fieldname in (
		"voucher_redemption",
		"voucher_id",
		"voucher_amount",
		"voucher_mobile",
		"voucher_status",
	):
		doc.set(fieldname, None)
	doc.save()
	return {"ok": True}


def get_draft(invoice):
	doc = frappe.get_doc("Sales Invoice", invoice)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_("Vouchers can be changed only on a draft Sales Invoice."))
	return doc


def apply_reply(doc, voucher, reply):
	if not reply.ok:
		return reply
	# If the discount cannot be saved, the request rolls back; release the reservation then.
	frappe.db.after_rollback.add(
		lambda: enqueue_after_rollback("Release", doc, reply.redemption, "Could not apply discount to sale")
	)
	voucher.apply(reply)
	return frappe._dict(ok=True, amount=reply.amount, currency=reply.currency)


def issuer_call(method, **payload):
	try:
		return getattr(IssuerClient(), method)(**payload)
	except IssuerUnavailable:
		return frappe._dict(
			ok=False,
			code="UNREACHABLE",
			message=_("The voucher issuer cannot be reached. Check the connection and try again."),
		)
