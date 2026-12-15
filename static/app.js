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
  const rateInCents = Math.round(Number(bookingForm.dataset.rate) * 100);

  const updateEstimate = () => {
    end.min = start.value || start.min;
    if (!start.validity.valid || !end.validity.valid) {
      estimate.textContent = "—";
      return;
    }
    // Date inputs use UTC midnight, so daylight saving cannot shorten a rental.
    const days = (end.valueAsNumber - start.valueAsNumber) / 86400000 + 1;
    estimate.textContent = `${(days * rateInCents / 100).toFixed(2)} JD`;
  };

  bookingForm.addEventListener("input", updateEstimate);
  updateEstimate();
});
