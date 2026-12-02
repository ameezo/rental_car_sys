document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  const bookingForm = document.querySelector("[data-booking-form]");
  if (!bookingForm) return;

  const start = bookingForm.querySelector("[name=start_date]");
  const end = bookingForm.querySelector("[name=end_date]");
  const estimate = bookingForm.querySelector("[data-estimate]");
  const rate = Number(bookingForm.dataset.rate);
  const today = new Date().toISOString().slice(0, 10);
  start.min = today;
  end.min = today;

  const updateEstimate = () => {
    if (!start.value || !end.value || end.value < start.value) {
      estimate.textContent = "—";
      return;
    }
    const days = Math.floor(
      (new Date(`${end.value}T00:00:00`) - new Date(`${start.value}T00:00:00`)) / 86400000
    ) + 1;
    estimate.textContent = `${(days * rate).toFixed(2)} JD`;
  };

  start.addEventListener("change", () => {
    end.min = start.value;
    updateEstimate();
  });
  end.addEventListener("change", updateEstimate);
});
