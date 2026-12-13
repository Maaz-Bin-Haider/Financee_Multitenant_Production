/* The Attach to stock button on a voucher screen. The screen's own navigation
   owns the hidden record number; this only follows it. */
document.addEventListener("DOMContentLoaded", () => {
    const icons = { unattached: "fa-boxes-stacked", partial: "fa-circle-half-stroke", attached: "fa-check",
                    bill: "fa-truck-fast" };
    for (const link of document.querySelectorAll("[data-landed-cost-lookup]")) {
        const input = document.getElementById(link.dataset.landedCostInput);
        if (!input) continue;
        const label = link.querySelector("span");
        const icon = link.querySelector("i");
        const names = {
            unattached: link.dataset.landedCostUnattached, partial: link.dataset.landedCostPartial,
            attached: link.dataset.landedCostAttached, bill: link.dataset.landedCostBill,
        };
        const linked = window.FinanceeRecordLink.take(["landed_cost_entry", "landed_cost_offer"]);
        const selected = window.FinanceeRecordLink.number(linked.landed_cost_entry);
        let offer = selected && linked.landed_cost_offer === "1" ? selected : null;
        let request;
        const refresh = async () => {
            if (request) request.abort();
            const id = input.value;
            link.style.display = "none";
            if (!/^[1-9]\d*$/.test(id)) return;
            const url = link.dataset.landedCostLookup.replace(/0\/$/, id + "/");
            request = new AbortController();
            try {
                const response = await fetch(url + "?availability=1", { signal: request.signal });
                const data = response.ok ? await response.json() : {};
                if (input.value !== id || !data.available) return;
                link.href = url;
                link.dataset.landedCostStatus = data.status || "";
                label.textContent = data.editable || data.status !== "unattached"
                    ? names[data.status] || link.dataset.landedCostView : link.dataset.landedCostView;
                // A voucher that is a bill's shipping names its bill.
                if (data.status === "bill" && data.bill_id) label.textContent += " \u2066#" + data.bill_id + "\u2069";
                if (icon) icon.className = `fa-solid ${icons[data.status] || icons.unattached}`;
                link.style.removeProperty("display");
                if (offer === id && data.editable && data.status === "unattached") {
                    offer = null;
                    const yes = await window.Alerts.confirm({
                        icon: "question", title: link.dataset.landedCostOfferTitle,
                        text: link.dataset.landedCostOfferText,
                        confirmText: link.dataset.landedCostOfferYes, cancelText: link.dataset.landedCostOfferNo,
                    });
                    if (yes) window.location.href = url;
                }
            } catch (error) {
                if (error.name !== "AbortError" && input.value === id) link.style.display = "none";
            }
        };
        new MutationObserver(refresh).observe(input, { attributes: true, attributeFilter: ["value"] });
        window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
        if (selected) {
            input.value = selected;
            const navigate = window[link.dataset.landedCostNavigate];
            if (typeof navigate === "function") navigate("current");
        }
        refresh();
    }
});
