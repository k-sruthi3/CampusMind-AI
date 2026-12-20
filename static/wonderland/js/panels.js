(() => {
  const host = document.getElementById('wl-matches');
  const total = document.getElementById('cm-match-total');
  if (!host) return;
  function label(value) {
    if (!total) return;
    total.textContent = value;
    total.classList.toggle('cm-status', !/^\d+$/.test(value));
  }
  async function load() {
    host.setAttribute('aria-busy', 'true');
    host.textContent = 'Checking your matches…';
    label('…');
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 90000);
    try {
      const res = await fetch(host.dataset.endpoint, {
        credentials:'same-origin', mode:'same-origin', cache:'no-store',
        redirect:'error', signal:controller.signal
      });
      if (!res.ok) throw Error('Summary unavailable');
      const doc = new DOMParser().parseFromString(await res.text(),'text/html');
      const block = doc.querySelector('[data-cm-match-total]');
      const count = block?.dataset.cmMatchTotal;
      if (!/^(?:\d+|Unavailable|Set up profile)$/.test(count)) throw Error('Missing total');
      host.replaceChildren(block);
      label(count);
    } catch {
      label('Unavailable');
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.className = 'wl-button';
      retry.textContent = 'Try again';
      retry.onclick = () => { retry.disabled = true; load(); };
      host.replaceChildren('Could not load matches. ',retry);
    } finally {
      host.removeAttribute('aria-busy');
      clearTimeout(timeout);
    }
  }
  load();
})();
