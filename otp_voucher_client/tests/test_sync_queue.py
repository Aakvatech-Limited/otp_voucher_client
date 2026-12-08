from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from otp_voucher_client.services.issuer_client import IssuerUnavailable
from otp_voucher_client.services.sync_queue import SyncQueue

CLIENT = "otp_voucher_client.services.sync_queue.IssuerClient"


class TestSyncQueue(IntegrationTestCase):
	"""Acceptance test 8: an uncertain confirmation is retried and recorded once."""

	def add(self, action="Confirm"):
		sale = frappe._dict(doctype="Sales Invoice", name="ACC-SINV-QUEUE-TEST")
		with patch("frappe.enqueue"):
			return SyncQueue.add(action, sale, "VRD-QUEUE-1", reason="test")

	def test_outage_keeps_entry_pending_then_confirms_once(self):
		name = self.add()
		client = MagicMock()
		client.return_value.confirm_redemption.side_effect = IssuerUnavailable("ConnectionError")
		with patch(CLIENT, client):
			SyncQueue.process(name)
		entry = frappe.get_doc("Voucher Sync Queue", name)
		self.assertEqual((entry.status, entry.attempts), ("Pending", 1))

		client = MagicMock()
		client.return_value.confirm_redemption.return_value = frappe._dict(ok=True)
		with patch(CLIENT, client):
			SyncQueue.process(name)
			SyncQueue.process(name)
		client.return_value.confirm_redemption.assert_called_once_with(
			redemption="VRD-QUEUE-1",
			sale_ref="Sales Invoice:ACC-SINV-QUEUE-TEST",
			invoice="ACC-SINV-QUEUE-TEST",
		)
		self.assertEqual(frappe.db.get_value("Voucher Sync Queue", name, "status"), "Done")

	def test_definite_rejection_is_marked_failed(self):
		name = self.add("Release")
		client = MagicMock()
		client.return_value.release_redemption.return_value = frappe._dict(
			ok=False, code="ALREADY_REDEEMED", message="Redeemed"
		)
		with patch(CLIENT, client):
			SyncQueue.process(name)
		entry = frappe.get_doc("Voucher Sync Queue", name)
		self.assertEqual(entry.status, "Failed")
		self.assertIn("ALREADY_REDEEMED", entry.last_error)
