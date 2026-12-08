import frappe
from frappe.utils import add_to_date, now_datetime

from otp_voucher_client.services.issuer_client import IssuerClient, IssuerUnavailable

MAX_BATCH = 50
ACTIONS = {
	"Confirm": "confirm_redemption",
	"Release": "release_redemption",
	"Abort": "abort_submission",
}


class SyncQueue:
	"""Durable follow-up calls to the issuer.

	The row is written in the same transaction as the sale, so a committed sale
	always has its Confirm or Release queued. The call itself runs after commit
	and is retried every minute until the issuer gives a definite answer.
	"""

	@classmethod
	def add(cls, action, doc, redemption, reason=None):
		entry = frappe.get_doc(
			{
				"doctype": "Voucher Sync Queue",
				"action": action,
				"status": "Pending",
				"redemption": redemption,
				"sale_ref": f"{doc.doctype}:{doc.name}",
				"invoice_doctype": doc.doctype,
				"invoice": doc.name,
				"reason": reason,
			}
		).insert(ignore_permissions=True)
		frappe.enqueue(
			"otp_voucher_client.services.sync_queue.process_entry",
			name=entry.name,
			queue="short",
			enqueue_after_commit=True,
		)
		return entry.name

	@classmethod
	def process(cls, name):
		# Locking read: a plain read could see a stale "Pending" and call the issuer twice.
		entry = frappe.get_doc("Voucher Sync Queue", name, for_update=True)
		if entry.status != "Pending":
			return
		try:
			reply = cls._call(entry)
		except (IssuerUnavailable, frappe.PermissionError) as e:
			entry.db_set(
				{"attempts": entry.attempts + 1, "last_attempt_at": now_datetime(), "last_error": str(e)}
			)
			return
		cls._finish(entry, reply)

	@classmethod
	def _call(cls, entry):
		method = getattr(IssuerClient(), ACTIONS[entry.action])
		payload = {"redemption": entry.redemption, "sale_ref": entry.sale_ref}
		if entry.action == "Confirm":
			payload["invoice"] = entry.invoice
		if entry.action == "Release":
			payload["reason"] = entry.reason
		return method(**payload)

	@staticmethod
	def _finish(entry, reply):
		entry.db_set(
			{
				"status": "Done" if reply.ok else "Failed",
				"attempts": entry.attempts + 1,
				"last_attempt_at": now_datetime(),
				"last_error": None if reply.ok else f"{reply.code}: {reply.message}",
			}
		)
		if entry.action == "Confirm" and frappe.db.exists(entry.invoice_doctype, entry.invoice):
			status = "Redeemed" if reply.ok else "Confirmation Failed"
			frappe.db.set_value(
				entry.invoice_doctype, entry.invoice, "voucher_status", status, update_modified=False
			)


def process_entry(name):
	SyncQueue.process(name)


def process_pending():
	"""Scheduler: retry every pending follow-up."""
	for name in frappe.get_all(
		"Voucher Sync Queue",
		filters={"status": "Pending"},
		pluck="name",
		order_by="creation asc",
		limit=MAX_BATCH,
	):
		SyncQueue.process(name)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- keep each issuer outcome even if a later one fails


def enqueue_after_rollback(action, doc, redemption, reason=None):
	"""Queue a follow-up from a job, because the failed request's own transaction is gone."""
	frappe.enqueue(
		"otp_voucher_client.services.sync_queue.add_after_rollback",
		queue="short",
		action=action,
		doctype=doc.doctype,
		name=doc.name,
		redemption=redemption,
		reason=reason,
	)


def add_after_rollback(action, doctype, name, redemption, reason=None):
	# A retry may have submitted the sale meanwhile; its redemption must stay.
	if frappe.db.get_value(doctype, name, "docstatus") == 1:
		return
	SyncQueue.add(action, frappe._dict(doctype=doctype, name=name), redemption, reason=reason)


def release_stale_drafts():
	"""Scheduler: release vouchers held by draft sales nobody has touched for an hour.

	The invoice row lock makes this wait for a submit already in progress.
	"""
	cutoff = add_to_date(now_datetime(), hours=-1)
	for name in frappe.get_all(
		"Sales Invoice",
		filters={"docstatus": 0, "voucher_status": "Reserved", "modified": ["<", cutoff]},
		pluck="name",
	):
		row = frappe.db.get_value(
			"Sales Invoice", name, ["docstatus", "voucher_redemption"], as_dict=True, for_update=True
		)
		if row.docstatus == 0 and row.voucher_redemption:
			sale = frappe._dict(doctype="Sales Invoice", name=name)
			SyncQueue.add("Release", sale, row.voucher_redemption, "Draft sale left open")
			frappe.db.set_value("Sales Invoice", name, "voucher_status", "Released", update_modified=False)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- release each invoice lock promptly
