(() => {
  const form = document.querySelector('#coding-generate-form');
  if (!form) return;
  const feedback = document.querySelector('#generate-feedback');
  const button = form.querySelector('button[type="submit"]');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (button.disabled) return;
    button.disabled = true;
    feedback.textContent = 'Generating a new problem and checking its tests in the sandbox…';
    const payload = Object.fromEntries(new FormData(form).entries());
    try {
      const response = await fetch('/api/coding/generate', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        credentials: 'same-origin', body: JSON.stringify(payload)
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || `Could not generate a problem (${response.status}).`);
      window.location.assign(data.url);
    } catch (error) {
      feedback.textContent = error.message;
      button.disabled = false;
    }
  });
})();
