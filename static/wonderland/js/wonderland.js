(() => {
  const toggle = document.getElementById('wl-toggle');
  const panel = document.getElementById('wl-panel');
  if (!toggle || !panel) return;
  const mobile = window.matchMedia('(max-width: 52rem)');
  function expand(open) {
    panel.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    toggle.textContent = open ? 'Close menu' : 'Menu';
  }
  function resize() {
    toggle.hidden = !mobile.matches;
    expand(!mobile.matches);
  }
  toggle.addEventListener('click', () => expand(panel.hidden));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && mobile.matches && !panel.hidden) {
      expand(false);
      toggle.focus();
    }
  });
  mobile.addEventListener('change', resize);
  resize();
})();
