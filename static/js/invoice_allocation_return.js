/* Preview the allocation releases before an ordinary return posts. */
window.InvoiceAllocationReturn = (() => {
    let reviewing = false;
    async function confirm(kind, serials, returnId, currentSelection) {
        if (reviewing) return false;
        reviewing = true;
        try {
            const csrf = document.cookie.split(";").map(value => value.trim())
                .find(value => value.startsWith("csrftoken="));
            const response = await fetch("/invoice-allocations/return-preview/" + kind + "/", {
                method: "POST",
                headers: {"Content-Type": "application/json", "X-CSRFToken": csrf ? decodeURIComponent(csrf.slice(10)) : ""},
                // A company that keeps some items by quantity sends its lines by quantity too.
                body: JSON.stringify(window.AutoSerialItemReturns
                    ? AutoSerialItemReturns.withLines({serials, return_id: returnId}) : {serials, return_id: returnId}),
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || financeeGettext("Unable to preview affected allocations."));
            if (!currentSelection()) return false;
            if (!result.releases.length) return true;
            const text = result.releases.map(row => {
                const labels = {receipt: "Receipt", payment: "Payment", contra: "Contra"};
                return financeeGettext(labels[row.voucher_kind]) + " #" + row.voucher + " · " +
                    row.amount + " · " + financeeGettext("Document") + " #" + row.document;
            }).join("\n");
            const confirmed = await Alerts.confirm({
                title: financeeGettext("This return releases existing allocations"),
                text, confirmText: financeeGettext("Continue with return"),
            });
            return confirmed && currentSelection();
        } catch (error) {
            Alerts.error(error.message);
            return false;
        } finally {
            reviewing = false;
        }
    }
    return {confirm};
})();
