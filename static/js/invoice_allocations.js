document.addEventListener("DOMContentLoaded", () => {
    const form = document.querySelector("[data-allocation-editor]");
    if (!form) return;
    const output = form.querySelector("output");
    const inputs = [...form.querySelectorAll("[data-applied-amount]")];
    const cents = value => Math.round(Number(value || 0) * 100);
    const total = cents(form.dataset.voucherAmount);
    const elsewhere = cents(form.dataset.appliedElsewhere);
    const update = () => {
        const applied = inputs.reduce((sum, input) => sum + cents(input.value), elsewhere);
        output.value = ((total - applied) / 100).toFixed(2);
    };
    form.addEventListener("input", update);
    update();
});
