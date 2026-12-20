// Display only. Django receives the original comma-separated text.
document.querySelectorAll('.wp-book textarea').forEach(input => {
  const tags = input.parentElement.querySelector('.wp-tags');
  if (!tags) return;
  function preview() {
    const values = [...new Set(input.value.split(',').map(s => s.trim()).filter(Boolean))];
    const labels = values.slice(0,12);
    if (values.length > 12) labels.push('+' + (values.length - 12) + ' more');
    tags.replaceChildren(...labels.map(label => {
      const chip = document.createElement('span');
      chip.textContent = label;
      return chip;
    }));
  }
  input.addEventListener('input',preview);
  window.addEventListener('pageshow',preview);
  preview();
});
