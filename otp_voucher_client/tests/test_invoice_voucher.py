from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from otp_voucher_client.services.invoice_voucher import InvoiceVoucher
from otp_voucher_client.services.issuer_client import IssuerUnavailable

QUEUE_ADD = "otp_voucher_client.services.invoice_voucher.SyncQueue.add"
CLIENT = "otp_voucher_client.services.invoice_voucher.IssuerClient"


class FakeInvoice(frappe._dict):
	"""Just enough of a Sales Invoice for the voucher rules."""

	def __init__(self, before=None, **values):
		base = {
			"doctype": "Sales Invoice",
			"name": "ACC-SINV-TEST-1",
			"docstatus": 0,
			"grand_total": 1,
			"discount_amount": 15000,
			"additional_discount_percentage": 0,
			"apply_discount_on": "Grand Total",
			"currency": "TZS",
			"voucher_redemption": "VRD-1",
			"voucher_id": "VCH-1",
			"voucher_amount": 15000,
			"voucher_mobile": "255******101",
			"voucher_status": "Reserved",
			"_action": "save",
		}
		base.update(values)
		super().__init__(base)
		self.flags = frappe._dict()
		self._before = before

	def set(self, key, value):
		self[key] = value

	def get_doc_before_save(self):
		return self._before

	def calculate_taxes_and_totals(self):
		self.grand_total = self.grand_total + 15000


def reply(ok=True, **values):
	return frappe._dict(ok=ok, **values)


class TestInvoiceVoucherRules(IntegrationTestCase):
	"""Acceptance tests 3 and 6 on the store side."""

	def test_locked_discount_cannot_be_edited(self):
		doc = FakeInvoice(before=FakeInvoice(), discount_amount=10000)
		with self.assertRaises(frappe.ValidationError):
			InvoiceVoucher(doc).validate()

	def test_voucher_fields_cannot_be_set_by_hand(self):
		doc = FakeInvoice(before=FakeInvoice(voucher_redemption=None, voucher_id=None, voucher_amount=None))
		with self.assertRaises(frappe.ValidationError):
			InvoiceVoucher(doc).validate()

	def test_verification_may_set_voucher_fields(self):
		doc = FakeInvoice(before=FakeInvoice(voucher_redemption=None, voucher_id=None, voucher_amount=None))
		doc.flags.voucher_applying = True
		with patch(QUEUE_ADD) as add:
			InvoiceVoucher(doc).validate()
		add.assert_not_called()

	def test_low_total_on_save_removes_voucher(self):
		doc = FakeInvoice(before=FakeInvoice(), grand_total=0)
		with patch(QUEUE_ADD) as add, patch("frappe.msgprint"):
			InvoiceVoucher(doc).validate()
		add.assert_called_once()
		self.assertEqual(add.call_args.args[0], "Release")
		self.assertIsNone(doc.voucher_redemption)
		self.assertEqual(doc.discount_amount, 0)

	def test_low_total_blocks_submit(self):
		doc = FakeInvoice(before=FakeInvoice(), grand_total=0, _action="submit")
		with self.assertRaises(frappe.ValidationError):
			InvoiceVoucher(doc).validate()

	def test_cleared_voucher_is_released(self):
		doc = FakeInvoice(
			before=FakeInvoice(), voucher_redemption=None, voucher_id=None, voucher_amount=None, grand_total=1
		)
		with patch(QUEUE_ADD) as add:
			InvoiceVoucher(doc).validate()
		self.assertEqual(add.call_args.args[2], "VRD-1")
		self.assertEqual(doc.discount_amount, 0)

	def test_eligible_total_adds_back_voucher(self):
		self.assertEqual(InvoiceVoucher(FakeInvoice(grand_total=1)).eligible_total(), 15001)

	def test_other_discount_blocks_redemption(self):
		doc = FakeInvoice(voucher_redemption=None, discount_amount=500)
		with self.assertRaises(frappe.ValidationError):
			InvoiceVoucher(doc).assert_can_redeem()

	def test_before_submit_starts_submission(self):
		doc = FakeInvoice(before=FakeInvoice())
		client = MagicMock()
		client.return_value.start_submission.return_value = reply()
		with patch(CLIENT, client), patch.object(frappe.db, "after_rollback") as on_rollback:
			InvoiceVoucher(doc).before_submit()
		on_rollback.add.assert_called_once()
		client.return_value.start_submission.assert_called_once_with(
			redemption="VRD-1", sale_ref="Sales Invoice:ACC-SINV-TEST-1", sale_total=15001
		)
		self.assertEqual(doc.voucher_status, "Pending Confirmation")

	def test_before_submit_blocks_when_issuer_refuses_or_is_down(self):
		client = MagicMock()
		client.return_value.start_submission.return_value = reply(
			False, code="NOT_RESERVED", message="Expired"
		)
		with patch(CLIENT, client), self.assertRaises(frappe.ValidationError):
			InvoiceVoucher(FakeInvoice()).before_submit()
		client.return_value.start_submission.side_effect = IssuerUnavailable("Timeout")
		with patch(CLIENT, client), self.assertRaises(frappe.ValidationError):
			InvoiceVoucher(FakeInvoice()).before_submit()

	def test_submit_queues_confirmation_and_cancel_is_blocked(self):
		doc = FakeInvoice(docstatus=1)
		with patch(QUEUE_ADD) as add:
			InvoiceVoucher(doc).on_submit()
		self.assertEqual(add.call_args.args[0], "Confirm")
		with self.assertRaises(frappe.ValidationError):
			InvoiceVoucher(doc).before_cancel()

	def test_deleting_draft_releases(self):
		with patch(QUEUE_ADD) as add:
			InvoiceVoucher(FakeInvoice()).on_trash()
		self.assertEqual(add.call_args.args[0], "Release")
