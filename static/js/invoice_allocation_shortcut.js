/* The existing document navigation owns the hidden record ID. */
document.addEventListener("DOMContentLoaded", () => {
    const icons = { unallocated: "fa-link", partial: "fa-circle-half-stroke", allocated: "fa-check" };
    for (const link of document.querySelectorAll("[data-allocation-lookup]")) {
        const input = document.getElementById(link.dataset.allocationInput);
        if (!input) continue;
        const label = link.querySelector("span");
        const icon = link.querySelector("i");
        const statusLabels = {
            unallocated: link.dataset.allocationUnallocated,
            partial: link.dataset.allocationPartial,
            allocated: link.dataset.allocationAllocated,
        };
        let request;
        const refresh = async () => {
            if (request) request.abort();
            const id = input.value;
            link.style.display = "none";
            if (!/^[1-9]\d*$/.test(id)) return;
            const url = link.dataset.allocationLookup.replace(/0\/$/, id + "/");
            request = new AbortController();
            try {
                const response = await fetch(url + "?availability=1", { signal: request.signal });
                const data = response.ok ? await response.json() : {};
                if (input.value === id && data.available) {
                    link.href = url;
                    link.dataset.allocationStatus = data.status || "";
                    label.textContent = statusLabels[data.status] ||
                        (data.editable ? link.dataset.allocationEditLabel : link.dataset.allocationViewLabel);
                    if (icon) icon.className = `fa-solid ${icons[data.status] || icons.unallocated}`;
                    link.style.removeProperty("display");
                }
            } catch (error) {
                if (error.name !== "AbortError" && input.value === id) link.style.display = "none";
            }
        };
        new MutationObserver(refresh).observe(input, { attributes: true, attributeFilter: ["value"] });
        window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
        const selected = window.FinanceeRecordLink.number(window.FinanceeRecordLink.take("allocation_entry").allocation_entry);
        if (selected) {
            input.value = selected;
            const navigate = window[link.dataset.allocationNavigate];
            if (typeof navigate === "function") navigate("current");
        }
        refresh();
    }
});
