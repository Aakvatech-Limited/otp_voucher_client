from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from otp_voucher_client.api import sales_invoice
from otp_voucher_client.services.issuer_client import IssuerUnavailable
from otp_voucher_client.tests.test_invoice_voucher import FakeInvoice, reply

API = "otp_voucher_client.api.sales_invoice"


def draft():
	"""A saved draft with no voucher yet: total 20000 before any discount."""
	doc = FakeInvoice(
		grand_total=20000,
		discount_amount=0,
		voucher_redemption=None,
		voucher_id=None,
		voucher_amount=None,
		voucher_mobile=None,
		voucher_status=None,
	)
	doc.save = MagicMock()
	return doc


class TestRedeemVoucherId(IntegrationTestCase):
	"""Voucher ID redemption on the store side: one call, no SMS code."""

	def call(self, doc, issuer):
		# The real rollback hook would queue a Release for the fake redemption when the test rolls back.
		self.after_rollback = MagicMock()
		with (
			patch(f"{API}.get_draft", return_value=doc),
			patch(f"{API}.IssuerClient", return_value=issuer),
			patch.object(frappe.db, "after_rollback", self.after_rollback),
		):
			return sales_invoice.redeem_voucher_id(doc.name, "vch-7k3q-9xpm")

	def test_applies_the_reserved_voucher_as_a_locked_discount(self):
		doc, issuer = draft(), MagicMock()
		issuer.redeem_voucher_id.return_value = reply(
			redemption="VRD-9",
			voucher="VCH-7K3Q-9XPM",
			amount=5000,
			currency="TZS",
			masked_mobile_no="",
			status="Reserved",
		)
		result = self.call(doc, issuer)
		self.assertTrue(result.ok)
		self.assertEqual(result.amount, 5000)
		sent = issuer.redeem_voucher_id.call_args.kwargs
		self.assertEqual(sent["voucher_id"], "vch-7k3q-9xpm")
		self.assertEqual(sent["sale_total"], 20000)
		self.assertEqual(sent["sale_ref"], "Sales Invoice:ACC-SINV-TEST-1")
		self.assertEqual(doc.voucher_redemption, "VRD-9")
		self.assertEqual(doc.voucher_id, "VCH-7K3Q-9XPM")
		self.assertEqual(doc.discount_amount, 5000)
		self.assertEqual(doc.voucher_status, "Reserved")
		self.assertTrue(doc.flags.voucher_applying)
		doc.save.assert_called_once()
		self.after_rollback.add.assert_called_once()

	def test_issuer_rejection_is_shown_and_the_sale_is_unchanged(self):
		doc, issuer = draft(), MagicMock()
		issuer.redeem_voucher_id.return_value = reply(
			ok=False, code="NOT_FOUND", message="No voucher has this ID. 4 attempts left."
		)
		result = self.call(doc, issuer)
		self.assertFalse(result.ok)
		self.assertEqual(result.code, "NOT_FOUND")
		self.assertIsNone(doc.voucher_redemption)
		self.assertEqual(doc.discount_amount, 0)
		doc.save.assert_not_called()
		self.after_rollback.add.assert_not_called()

	def test_unreachable_issuer_gives_a_clear_reply(self):
		doc, issuer = draft(), MagicMock()
		issuer.redeem_voucher_id.side_effect = IssuerUnavailable("ConnectionError")
		result = self.call(doc, issuer)
		self.assertEqual(result.code, "UNREACHABLE")
		doc.save.assert_not_called()

	def test_sale_that_already_has_a_voucher_is_refused(self):
		doc, issuer = FakeInvoice(), MagicMock()
		with self.assertRaises(frappe.ValidationError):
			self.call(doc, issuer)
		issuer.redeem_voucher_id.assert_not_called()
