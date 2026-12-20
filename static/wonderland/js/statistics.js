// Reuse the existing summary. No second ranking request or student data storage.
(() => {
  const total = document.getElementById('cm-match-total');
  if (!total) return;
  const seen = new WeakSet();
  function update(doc) {
    const marker = doc?.querySelector('[data-cm-match-total]');
    if (!marker) return;
    const text = marker.dataset.cmMatchTotal;
    if (!/^(?:[0-9]+|Unavailable|Set up profile)$/.test(text)) return;
    if (total.textContent !== text) total.textContent = text;
    total.classList.toggle('cm-status', !/^[0-9]+$/.test(text));
  }
  function sync() {
    update(document);
    document.querySelectorAll('main iframe').forEach(frame => {
      if (!seen.has(frame)) {
        seen.add(frame);
        frame.addEventListener('load', () => update(frame.contentDocument));
      }
      update(frame.contentDocument);
    });
  }
  sync();
  new MutationObserver(sync).observe(document.querySelector('main') || document.body,
                                     {childList:true, subtree:true});
})();
