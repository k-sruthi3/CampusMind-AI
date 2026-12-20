(() => {
  const root = document.querySelector('.lumi');
  if (!root) return;
  const q = root.querySelector('#cm-question');
  const counter = root.querySelector('#cm-limit');
  const update = () => { counter.textContent = q.value.length + ' / ' + q.maxLength + ' characters'; };
  q.addEventListener('input', update);
  update();
  const quick = root.querySelector('.lu-quick');
  if (quick) {
    const select = quick.querySelector('select');
    quick.hidden = false;
    quick.querySelectorAll('[data-start]').forEach(button => {
      button.addEventListener('click', () => {
        const question = button.dataset.start + select.value + '?';
        if (q.value.trim() && q.value !== question && !window.confirm('Replace your current question?')) return;
        q.value = question;
        update();
        q.focus();
      });
    });
  }
  const wait = root.querySelector('.lu-wait');
  root.querySelectorAll('form').forEach(form => {
    form.addEventListener('submit', event => {
      if (!wait.hidden) { event.preventDefault(); return; }
      // Keep the clicked demo button enabled so its name/value is posted.
      wait.hidden = false;
    });
  });
  window.addEventListener('pageshow', () => { wait.hidden = true; update(); });
})();
