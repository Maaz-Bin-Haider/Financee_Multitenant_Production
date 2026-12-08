/* The existing document navigation owns the hidden record ID. */
document.addEventListener("DOMContentLoaded", () => {
    for (const link of document.querySelectorAll("[data-allocation-lookup]")) {
        const input = document.getElementById(link.dataset.allocationInput);
        if (!input) continue;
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
                    link.textContent = data.editable ? link.dataset.allocationEditLabel : link.dataset.allocationViewLabel;
                    link.style.removeProperty("display");
                }
            } catch (error) {
                if (error.name !== "AbortError" && input.value === id) link.style.display = "none";
            }
        };
        new MutationObserver(refresh).observe(input, { attributes: true, attributeFilter: ["value"] });
        const selected = window.FinanceeRecordLink.number(window.FinanceeRecordLink.take("allocation_entry").allocation_entry);
        if (selected) {
            input.value = selected;
            const navigate = window[link.dataset.allocationNavigate];
            if (typeof navigate === "function") navigate("current");
        }
        refresh();
    }
});
