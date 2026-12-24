(() => {
  if (window.__rx || window.top !== window) return;
  const SEL = 'a,button,input,select,textarea,[role=button],[role=link],[role=checkbox],[role=tab],[role=menuitem],[onclick],[contenteditable]';
  const OWN = '[data-rx-overlay]';
  // Ids survive same-origin navigation so an id is never reused within a session.
  let next = 1;
  try { next = +(sessionStorage.__rxNext || 1); } catch {}
  const clean = s => (s || '').replace(/\s+/g, ' ').trim().slice(0, 80);
  const label = e => {
    let t = e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].innerText) || '';
    if (!t && e.tagName !== 'SELECT') t = e.innerText || e.placeholder || e.title || e.name;
    t = clean(t);
    if (e.tagName === 'SELECT') t += ' (options: ' + [...e.options].map(o => clean(o.text)).join(', ').slice(0, 200) + '; selected: ' + clean(e.selectedOptions[0]?.text) + ')';
    else if (e.type === 'checkbox' || e.type === 'radio') t += e.checked ? ' (checked)' : ' (unchecked)';
    else if ((e.tagName === 'INPUT' || e.tagName === 'TEXTAREA') && e.value) t += ' (value: ' + (e.type === 'password' ? 'hidden' : clean(e.value)) + ')';
    return t;
  };
  const center = e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; };
  const hits = (e, x, y) => { const h = document.elementFromPoint(x, y); return !!h && (h === e || e.contains(h)); };
  const scan = () => {
    const out = [];
    for (const e of document.querySelectorAll(SEL)) {
      if (e.closest(OWN) || e.disabled || e.type === 'hidden') continue;
      const r = e.getBoundingClientRect();
      if (r.width < 2 || r.height < 2 || getComputedStyle(e).visibility !== 'visible') continue;
      const [x, y] = center(e);
      if (x < 0 || y < 0 || x > innerWidth || y > innerHeight || !hits(e, x, y)) continue;
      if (!e.dataset.agentId) { e.dataset.agentId = next++; try { sessionStorage.__rxNext = next; } catch {} }
      out.push({id: +e.dataset.agentId, role: e.getAttribute('role') || (e.tagName === 'INPUT' ? 'input:' + e.type : e.tagName.toLowerCase()),
        label: label(e), bbox: [r.x, r.y, r.width, r.height].map(Math.round)});
    }
    return out;
  };
  let last = '', timer = 0;
  const push = () => {
    timer = 0;
    const el = scan();
    const m = {url: location.href, scrollY: Math.round(scrollY), maxScroll: Math.max(0, document.documentElement.scrollHeight - innerHeight), elements: el};
    const s = JSON.stringify(m);
    if (s !== last) { last = s; window.rxPush(s); }
  };
  const bump = () => { clearTimeout(timer); timer = setTimeout(push, 50); };
  window.__rx = {
    scan,
    // Live lookup used right before dispatch.
    resolve(id) {
      const e = document.querySelector(`[data-agent-id="${id}"]`);
      if (!e) return {ok: false, why: 'gone'};
      const r = e.getBoundingClientRect();
      if (r.width < 2 || r.height < 2 || getComputedStyle(e).visibility !== 'visible') return {ok: false, why: 'hidden'};
      const [x, y] = center(e);
      if (!hits(e, x, y)) return {ok: false, why: 'covered'};
      return {ok: true, x, y, tag: e.tagName};
    },
    // What is under a point, and is it one of the task's expected targets?
    probe(x, y, expect) {
      const h = document.elementFromPoint(x, y);
      return {tag: h && h.tagName, id: h && h.id, hit: expect ? !!(h && h.closest(expect)) : null};
    },
    pick(x, y, text) {
      const e = document.elementFromPoint(x, y)?.closest('select');
      if (!e) return false;
      const want = text.trim().toLowerCase();
      const o = [...e.options].find(o => o.text.trim().toLowerCase() === want);
      if (!o) return false;
      e.focus(); e.value = o.value;
      e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true}));
      return true;
    },
    ping(x, y) {
      const d = document.createElement('div'); d.dataset.rxOverlay = 1;
      d.style.cssText = `position:fixed;left:${x - 14}px;top:${y - 14}px;width:28px;height:28px;border:3px solid #e8590c;border-radius:50%;pointer-events:none;z-index:2147483647`;
      document.documentElement.append(d); setTimeout(() => d.remove(), 1500);
    },
  };
  const start = () => {
    new MutationObserver(ms => {
      if (ms.some(m => !(m.target.closest && m.target.closest(OWN)) &&
        ![...m.addedNodes, ...m.removedNodes].some(n => n.dataset && n.dataset.rxOverlay))) bump();
    }).observe(document, {subtree: true, childList: true, characterData: true, attributes: true,
      attributeFilter: ['class', 'style', 'hidden', 'disabled', 'value', 'checked', 'aria-label', 'aria-hidden', 'open']});
    for (const ev of ['scroll', 'resize', 'input', 'change', 'load', 'transitionend', 'animationend']) addEventListener(ev, bump, true);
    push();
  };
  document.readyState === 'loading' ? addEventListener('DOMContentLoaded', start) : start();
})();
