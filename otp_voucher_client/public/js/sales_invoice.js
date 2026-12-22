// Redeem Voucher on the Sales Invoice form.
// Every rule here is also enforced on the server; this file only guides the cashier.

frappe.provide("otp_voucher_client");

const VOUCHER_API = "otp_voucher_client.api.sales_invoice";
const DISCOUNT_FIELDS = ["apply_discount_on", "additional_discount_percentage", "discount_amount"];

frappe.ui.form.on("Sales Invoice", {
	refresh(frm) {
		otp_voucher_client.setup_voucher(frm);
	},
});

otp_voucher_client.setup_voucher = function (frm) {
	const has_voucher = Boolean(frm.doc.voucher_redemption);
	frm.toggle_enable(DISCOUNT_FIELDS, !has_voucher);

	if (has_voucher) {
		frm.dashboard.add_comment(
			__("Voucher {0} applied as a locked discount of {1}. Status: {2}.", [
				frappe.utils.escape_html(frm.doc.voucher_id),
				format_currency(frm.doc.voucher_amount, frm.doc.currency),
				__(frm.doc.voucher_status || "Reserved"),
			]),
			"green",
			true
		);
	}
	if (frm.doc.docstatus !== 0 || frm.doc.is_return) return;

	if (has_voucher) {
		frm.add_custom_button(__("Remove Voucher"), () =>
			frappe.confirm(__("Remove the voucher from this sale?"), () =>
				otp_voucher_client
					.call_server("remove_voucher", { invoice: frm.doc.name })
					.then(() => frm.reload_doc())
			)
		);
	} else {
		frm.add_custom_button(__("Redeem Voucher"), () => otp_voucher_client.redeem(frm));
	}
};

// frappe.xcall in v15 takes no freeze option, so a double click could send twice.
otp_voucher_client.call_server = function (method, args) {
	return new Promise((resolve, reject) => {
		frappe.call({
			method: `${VOUCHER_API}.${method}`,
			args,
			freeze: true,
			callback: (r) => resolve(r.message),
			error: (r) => reject(r?.message),
		});
	});
};

otp_voucher_client.redeem = async function (frm) {
	if (!frm.doc.items.length) {
		frappe.msgprint(__("Add items before redeeming a voucher."));
		return;
	}
	if (frm.is_new() || frm.is_dirty()) {
		await frm.save();
	}
	new otp_voucher_client.RedeemDialog(frm).show();
};

otp_voucher_client.RedeemDialog = class RedeemDialog {
	constructor(frm) {
		this.frm = frm;
		this.otp_request = null;
		this.make();
	}

	make() {
		this.dialog = new frappe.ui.Dialog({
			title: __("Redeem Voucher"),
			fields: [
				{
					fieldname: "method",
					fieldtype: "Select",
					label: __("Redeem With"),
					options: [
						{ value: "mobile", label: __("Mobile Number and SMS Code") },
						{ value: "voucher_id", label: __("Voucher ID") },
					],
					default: "mobile",
					onchange: () => this.on_method_change(),
				},
				{
					fieldname: "mobile_no",
					fieldtype: "Data",
					label: __("Recipient Mobile Number"),
					depends_on: "eval:doc.method == 'mobile'",
				},
				{ fieldname: "otp", fieldtype: "Data", label: __("Code from SMS"), hidden: 1 },
				{
					fieldname: "voucher_id",
					fieldtype: "Data",
					options: "Barcode",
					label: __("Voucher ID"),
					description: __("Scan the voucher card or type the ID, for example VCH-7K3Q-9XPM."),
					depends_on: "eval:doc.method == 'voucher_id'",
				},
				{ fieldname: "status", fieldtype: "HTML" },
			],
			primary_action_label: __("Send Code"),
			primary_action: () => this.primary(),
			secondary_action_label: __("Resend Code"),
			secondary_action: () => this.send(),
		});
		this.dialog.get_secondary_btn().addClass("hide");
		this.dialog.$wrapper.on("hidden.bs.modal", () => clearInterval(this.timer));
	}

	show() {
		this.dialog.show();
	}

	primary() {
		if (this.dialog.get_value("method") === "voucher_id") return this.redeem_by_id();
		return this.otp_request ? this.verify() : this.send();
	}

	on_method_change() {
		const by_id = this.dialog.get_value("method") === "voucher_id";
		this.dialog.set_primary_action(by_id ? __("Apply Voucher") : __("Send Code"), () => this.primary());
		this.show_status("", "");
	}

	async send() {
		const mobile_no = this.dialog.get_value("mobile_no");
		if (!mobile_no) return this.show_status(__("Enter the mobile number."), "red");
		const reply = await this.call("request_otp", { mobile_no, request_id: frappe.utils.get_random(20) });
		if (!reply.ok) return this.show_status(reply.message, "red");
		this.otp_request = reply.otp_request;
		// One voucher per dialog: once a code is sent, the method and number stay fixed.
		this.dialog.set_df_property("method", "read_only", 1);
		this.dialog.set_df_property("mobile_no", "read_only", 1);
		this.dialog.set_df_property("otp", "hidden", 0);
		this.dialog.set_df_property("otp", "reqd", 1);
		this.dialog.set_primary_action(__("Verify"), () => this.verify());
		this.show_status(
			__("Code sent to {0} for a voucher of {1}.", [
				reply.masked_mobile_no,
				format_currency(reply.amount, reply.currency),
			]),
			"green"
		);
		this.start_resend_countdown(reply.resend_after);
	}

	async redeem_by_id() {
		const voucher_id = (this.dialog.get_value("voucher_id") || "").trim();
		if (!voucher_id) return this.show_status(__("Enter or scan the voucher ID."), "red");
		const reply = await this.call("redeem_voucher_id", { voucher_id });
		if (!reply.ok) return this.show_status(reply.message, "red");
		await this.applied(reply);
	}

	async verify() {
		const otp = this.dialog.get_value("otp");
		if (!otp) return;
		const reply = await this.call("verify_otp", { otp_request: this.otp_request, otp });
		if (!reply.ok) return this.show_status(reply.message, "red");
		await this.applied(reply);
	}

	async applied(reply) {
		this.dialog.hide();
		await this.frm.reload_doc();
		frappe.show_alert({
			message: __("Voucher applied: {0}", [format_currency(reply.amount, reply.currency)]),
			indicator: "green",
		});
	}

	call(method, args) {
		return otp_voucher_client.call_server(method, { invoice: this.frm.doc.name, ...args });
	}

	start_resend_countdown(seconds) {
		const $btn = this.dialog.get_secondary_btn().removeClass("hide").prop("disabled", true);
		let left = cint(seconds) || 60;
		clearInterval(this.timer);
		const tick = () => {
			if (left <= 0) {
				clearInterval(this.timer);
				$btn.prop("disabled", false).text(__("Resend Code"));
				return;
			}
			$btn.text(__("Resend in {0}s", [left]));
			left -= 1;
		};
		tick();
		this.timer = setInterval(tick, 1000);
	}

	show_status(message, color) {
		if (!message) return this.dialog.fields_dict.status.$wrapper.empty();
		this.dialog.fields_dict.status.$wrapper.html(
			`<div class="indicator-pill ${color}" style="white-space: normal; height: auto; padding: 6px 10px;">
				${frappe.utils.escape_html(message)}
			</div>`
		);
	}
};
