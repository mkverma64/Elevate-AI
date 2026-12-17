(() => {
  const form = document.querySelector('#mock-interview-form');
  const countdown = document.querySelector('#interview-countdown');
  const status = document.querySelector('#interview-status');
  if (!form || !countdown || !status) return;

  const deadline = Number(form.dataset.deadline);
  const autoSubmit = form.dataset.autoSubmit === 'true';
  const submitButton = form.querySelector('button[type="submit"]');
  let submitted = false;

  const updateTimer = () => {
    const remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    const minutes = Math.floor(remaining / 60);
    const seconds = remaining % 60;
    countdown.textContent = `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
    countdown.classList.toggle('is-urgent', remaining <= 60);

    if (remaining === 0 && autoSubmit && !submitted) {
      submitted = true;
      status.textContent = "Time's up — submitting your answers now.";
      form.requestSubmit();
    }
  };

  form.addEventListener('submit', () => {
    submitted = true;
    if (submitButton) {
      submitButton.disabled = true;
      submitButton.textContent = 'Submitting answers…';
    }
  });

  updateTimer();
  window.setInterval(updateTimer, 1000);
})();
