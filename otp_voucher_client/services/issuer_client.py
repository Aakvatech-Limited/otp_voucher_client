import frappe
import requests
from frappe import _
from frappe.utils import cint

API = "otp_voucher.api.store."


class IssuerUnavailable(Exception):
	"""The issuer could not give a definite answer: network error, timeout or server error."""


class IssuerClient:
	"""Server-to-server calls to the central OTP Voucher site.

	Business replies come back as {"ok": bool, "code": ..., "message": ...}.
	Anything else raises IssuerUnavailable so the caller can retry safely.
	"""

	def __init__(self):
		settings = frappe.get_cached_doc("OTP Voucher Client Settings")
		if not settings.enabled:
			frappe.throw(_("OTP Voucher redemption is not enabled on this site."))
		self.base_url = (settings.issuer_url or "").rstrip("/")
		self.timeout = cint(settings.timeout_seconds) or 20
		self.token = f"token {settings.api_key}:{settings.get_password('api_secret')}"

	def ping(self):
		return self.call("ping")

	def request_otp(self, **payload):
		return self.call("request_otp", **payload)

	def verify_otp(self, **payload):
		return self.call("verify_otp", **payload)

	def redeem_voucher_id(self, **payload):
		return self.call("redeem_voucher_id", **payload)

	def start_submission(self, **payload):
		return self.call("start_submission", **payload)

	def abort_submission(self, **payload):
		return self.call("abort_submission", **payload)

	def confirm_redemption(self, **payload):
		return self.call("confirm_redemption", **payload)

	def release_redemption(self, **payload):
		return self.call("release_redemption", **payload)

	def call(self, method, **payload):
		try:
			response = requests.post(
				f"{self.base_url}/api/method/{API}{method}",
				json=payload,
				headers={"Authorization": self.token, "Accept": "application/json"},
				timeout=self.timeout,
			)
		except requests.RequestException as e:
			raise IssuerUnavailable(type(e).__name__) from None
		return self._reply(response)

	@staticmethod
	def _reply(response):
		if response.status_code in (401, 403):
			frappe.throw(_("The issuer site refused this store's API credentials."), frappe.PermissionError)
		if response.status_code != 200:
			raise IssuerUnavailable(f"HTTP {response.status_code}")
		try:
			message = response.json().get("message")
		except ValueError:
			raise IssuerUnavailable("Invalid JSON reply") from None
		if not isinstance(message, dict) or "ok" not in message:
			raise IssuerUnavailable("Unexpected reply")
		return frappe._dict(message)
