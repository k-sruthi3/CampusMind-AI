document.querySelectorAll('.control input[type="password"]').forEach(input => {
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'reveal';
  const label = input.labels[0]?.textContent.trim() || 'password';
  toggle.setAttribute('aria-controls', input.id);
  function display(visible) {
    input.type = visible ? 'text' : 'password';
    toggle.textContent = visible ? 'Hide' : 'Show';
    toggle.setAttribute('aria-label', toggle.textContent + ' ' + label);
  }
  toggle.addEventListener('click', () => display(input.type === 'password'));
  window.addEventListener('pageshow', () => display(false));
  input.form.addEventListener('submit', () => display(false));
  input.classList.add('revealable');
  input.after(toggle);
  display(false);
});
