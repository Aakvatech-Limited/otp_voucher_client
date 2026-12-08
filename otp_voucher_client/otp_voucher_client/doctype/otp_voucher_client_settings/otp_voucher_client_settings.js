// Copyright (c) 2026, Aakvatech and contributors
// For license information, please see license.txt

frappe.ui.form.on("OTP Voucher Client Settings", {
	test_connection(frm) {
		if (frm.is_dirty()) {
			frappe.msgprint(__("Save the settings first."));
			return;
		}
		frm.call({ doc: frm.doc, method: "test_connection", freeze: true });
	},
});
