import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from otp_voucher_client.services.issuer_client import IssuerClient, IssuerUnavailable
from otp_voucher_client.services.sync_queue import SyncQueue, enqueue_after_rollback

# Set only by a verified redemption (SMS code or voucher ID). The cashier may clear them, never set them.
LOCKED_FIELDS = ("voucher_redemption", "voucher_id", "voucher_amount", "voucher_mobile")


class InvoiceVoucher:
	"""Voucher rules for one Sales Invoice: a locked additional discount on the
	grand total, allowed only while the sale total exceeds the voucher amount."""

	def __init__(self, doc):
		self.doc = doc

	@property
	def sale_ref(self):
		return f"{self.doc.doctype}:{self.doc.name}"

	@property
	def applies(self):
		return bool(self.doc.get("voucher_redemption"))

	def eligible_total(self):
		"""Sale total before the voucher discount."""
		total = flt(self.doc.grand_total)
		return total + flt(self.doc.discount_amount) if self.applies else total

	# Requests from the cashier ---------------------------------------------

	def assert_can_redeem(self):
		doc = self.doc
		if doc.docstatus != 0:
			frappe.throw(_("A voucher can be redeemed only on a draft sale."))
		if doc.get("is_return"):
			frappe.throw(_("A voucher cannot be redeemed on a return."))
		if self.applies:
			frappe.throw(_("A voucher is already applied to this sale."))
		if flt(doc.discount_amount) or flt(doc.additional_discount_percentage):
			frappe.throw(_("Remove the additional discount before redeeming a voucher."))

	def apply(self, reply):
		doc = self.doc
		doc.apply_discount_on = "Grand Total"
		doc.additional_discount_percentage = 0
		doc.discount_amount = flt(reply.amount)
		doc.update(
			{
				"voucher_redemption": reply.redemption,
				"voucher_id": reply.voucher,
				"voucher_amount": flt(reply.amount),
				"voucher_mobile": reply.masked_mobile_no,
				"voucher_status": "Reserved",
			}
		)
		for payment in doc.get("payments") or []:
			payment.amount = 0
		doc.flags.voucher_applying = True
		doc.save()

	# Document events --------------------------------------------------------

	def validate(self):
		self._block_return_of_voucher_sale()
		self._guard_locked_fields()
		if not self.applies:
			return
		self._assert_discount_locked()
		if self.eligible_total() <= flt(self.doc.voucher_amount):
			self._remove_for_low_total()

	def before_submit(self):
		if not self.applies:
			return
		try:
			reply = IssuerClient().start_submission(
				redemption=self.doc.voucher_redemption,
				sale_ref=self.sale_ref,
				sale_total=self.eligible_total(),
			)
		except IssuerUnavailable:
			frappe.throw(_("The voucher issuer cannot be reached. Check the connection and submit again."))
		if not reply.ok:
			frappe.throw(
				_("{0} Remove the voucher to continue without it.").format(reply.message),
				title=_("Voucher not accepted"),
			)
		self.doc.voucher_status = "Pending Confirmation"
		# If anything later in this submit fails, hand the voucher back to Reserved.
		frappe.db.after_rollback.add(
			lambda: enqueue_after_rollback("Abort", self.doc, self.doc.voucher_redemption)
		)

	def on_submit(self):
		if self.applies:
			SyncQueue.add("Confirm", self.doc, self.doc.voucher_redemption)

	def on_trash(self):
		if self.applies and self.doc.docstatus == 0:
			SyncQueue.add("Release", self.doc, self.doc.voucher_redemption, reason="Draft sale deleted")

	def before_cancel(self):
		if self.applies:
			frappe.throw(_("A sale paid with a voucher cannot be cancelled in this release."))

	# Helpers ----------------------------------------------------------------

	def _block_return_of_voucher_sale(self):
		doc = self.doc
		if not doc.get("is_return") or not doc.get("return_against"):
			return
		if frappe.db.get_value(doc.doctype, doc.return_against, "voucher_redemption"):
			frappe.throw(_("A sale paid with a voucher cannot be returned in this release."))

	def _guard_locked_fields(self):
		before = self.doc.get_doc_before_save()
		previous = before.get("voucher_redemption") if before else None
		changed = [f for f in LOCKED_FIELDS if self.doc.get(f) != (before.get(f) if before else None)]
		if changed and self.doc.get("voucher_redemption") and not self.doc.flags.voucher_applying:
			frappe.throw(_("Voucher details are set only by OTP verification."))
		if previous and previous != self.doc.get("voucher_redemption"):
			SyncQueue.add("Release", self.doc, previous, reason="Voucher removed from sale")
		if previous and not self.doc.get("voucher_redemption"):
			self._drop_voucher_discount(before.get("voucher_amount"))

	def _assert_discount_locked(self):
		doc = self.doc
		if (
			doc.apply_discount_on != "Grand Total"
			or flt(doc.additional_discount_percentage)
			or flt(doc.discount_amount) != flt(doc.voucher_amount)
		):
			frappe.throw(
				_("The voucher discount is locked at {0}.").format(
					fmt_money(doc.voucher_amount, currency=doc.currency)
				)
			)

	def _remove_for_low_total(self):
		message = _("The sale total is no longer more than the voucher amount of {0}.").format(
			fmt_money(self.doc.voucher_amount, currency=self.doc.currency)
		)
		if self.doc._action == "submit":
			frappe.throw(message + " " + _("Remove the voucher or add items."))
		SyncQueue.add("Release", self.doc, self.doc.voucher_redemption, reason="Sale total too low")
		self._drop_voucher_discount(self.doc.voucher_amount)
		frappe.msgprint(message + " " + _("The voucher was removed."), indicator="orange", alert=True)

	def _drop_voucher_discount(self, voucher_amount):
		for fieldname in (*LOCKED_FIELDS, "voucher_status"):
			self.doc.set(fieldname, None)
		if flt(voucher_amount) and flt(self.doc.discount_amount) == flt(voucher_amount):
			self.doc.discount_amount = 0
			self.doc.calculate_taxes_and_totals()


def handle_event(doc, method):
	handler = getattr(InvoiceVoucher(doc), method, None)
	if handler:
		handler()
