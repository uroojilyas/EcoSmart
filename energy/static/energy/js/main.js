/* main.js: shared toolkit (window.Eco): API, formatters, counters, animations, icons, nav. */
(function () {
  /* ------------------------------------------------------------ API */
  const csrf = () => (document.querySelector('meta[name="csrf-token"]') || {}).content || '';

  // GET when no body is given, POST (with CSRF token) otherwise. Errors carry the server's message.
  async function api(url, body) {
    const opts = body === undefined
      ? { headers: { Accept: 'application/json' } }
      : { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': csrf() },
          body: JSON.stringify(body) };
    let res;
    try { res = await fetch(url, opts); } catch (e) { throw new Error('Cannot reach the server.'); }
    let data = null;
    try { data = await res.json(); } catch (e) { /* non-JSON error page */ }
    if (!res.ok) throw new Error((data && data.error) || `Request failed (${res.status}).`);
    return data;
  }

  /* ------------------------------------------------------- formatters */
  const nf = (v, d = 0) => (v == null || !isFinite(v)) ? '—'
    : Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
  const rs = v => (v == null || !isFinite(v)) ? '—' : 'Rs ' + nf(v, 0);
  const hour = h => {                                   // 2.3 -> "02:18"
    if (h == null || !isFinite(h)) return '—';
    h = ((h % 24) + 24) % 24;
    let H = Math.floor(h), M = Math.round((h - H) * 60);
    if (M === 60) { H = (H + 1) % 24; M = 0; }
    return String(H).padStart(2, '0') + ':' + String(M).padStart(2, '0');
  };
  // Errors span many magnitudes (1e-13 ... 0.5), so tiny/huge values use scientific notation.
  const sci = v => (v == null || !isFinite(v)) ? '—' : v === 0 ? '0'
    : (Math.abs(v) < 1e-3 || Math.abs(v) >= 1e6) ? Number(v).toExponential(2) : nf(v, 4);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const badge = (text, kind = 'ok') => `<span class="badge badge-${kind}">${esc(text)}</span>`;

  /* ----------------------------------------------------- CountUp numbers */
  const last = new WeakMap();                           // remembers each element's previous value
  function countTo(el, value, o = {}) {
    if (!el) return;
    const { decimals = 0, prefix = '', suffix = '', duration = 1.4 } = o;
    if (value == null || !isFinite(value)) { el.textContent = '—'; return; }
    const plain = prefix + nf(value, decimals) + suffix;
    if (!window.countUp) { el.textContent = plain; return; }
    const cu = new countUp.CountUp(el, value, { startVal: last.get(el) || 0, decimalPlaces: decimals,
                                                prefix, suffix, duration, separator: ',' });
    if (cu.error) el.textContent = plain; else cu.start();
    last.set(el, value);
  }

  /* ------------------------------------------------------- GSAP motion */
  // After an animation ends we drop the .reveal class and clear GSAP's inline styles, otherwise
  // the leftover inline transform would block the CSS :hover lift on cards.
  function finish(els) {
    els.forEach(e => { e.classList.remove('reveal'); gsap.set(e, { clearProps: 'opacity,transform' }); });
  }
  function reveal(scope = document) {
    const els = [...scope.querySelectorAll('.reveal')].filter(e => !e.dataset.queued);
    if (!els.length) return;
    if (!window.gsap) { els.forEach(e => e.classList.remove('reveal')); return; }
    els.forEach(e => (e.dataset.queued = '1'));
    const run = batch => gsap.to(batch, { opacity: 1, y: 0, duration: 0.8, ease: 'power3.out', stagger: 0.08,
                                          overwrite: true, onComplete: () => finish(batch) });
    if (window.ScrollTrigger) {
      gsap.registerPlugin(ScrollTrigger);
      ScrollTrigger.batch(els, { start: 'top 92%', once: true, onEnter: run });
    } else run(els);
  }
  // Fade/slide freshly inserted nodes (table rows, list items) in one by one.
  function stagger(nodes) {
    nodes = [...nodes];
    if (!window.gsap || !nodes.length) return;
    gsap.from(nodes, { opacity: 0, y: 12, duration: 0.45, stagger: 0.04, ease: 'power2.out',
                       clearProps: 'opacity,transform' });
  }
  // Grow every progress bar (<div class="bar"><span data-w="63"></span></div>) to its data-w percent.
  function bars(scope = document) {
    requestAnimationFrame(() => scope.querySelectorAll('.bar > span[data-w]').forEach(s => {
      s.style.width = Math.max(0, Math.min(100, parseFloat(s.dataset.w) || 0)) + '%';
    }));
  }

  /* ----------------------------------------------------------- UI bits */
  const icons = () => { if (window.lucide) lucide.createIcons(); };
  let toastTimer;
  function toast(msg) {
    const t = document.getElementById('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 4500);
  }
  const busy = on => { const b = document.getElementById('refreshBtn'); if (b) { b.classList.toggle('loading', on); b.disabled = on; } };

  /* --------------------------------------------------------------- init */
  function init() {
    icons();
    const today = document.getElementById('todayLabel');
    if (today) today.textContent = new Date().toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });

    // soft spotlight that follows the cursor inside cards (drives the ::after glow in CSS)
    document.addEventListener('pointermove', e => {
      const c = e.target.closest && e.target.closest('.card');
      if (!c) return;
      const r = c.getBoundingClientRect();
      c.style.setProperty('--mx', (e.clientX - r.left) + 'px');
      c.style.setProperty('--my', (e.clientY - r.top) + 'px');
    });

    // mobile sidebar
    const sidebar = document.getElementById('sidebar');
    const menu = document.getElementById('menuBtn');
    if (menu) menu.addEventListener('click', () => sidebar.classList.toggle('open'));
    document.querySelectorAll('#nav a').forEach(a => a.addEventListener('click', () => sidebar.classList.remove('open')));

    // highlight the nav link of the section currently in view
    const links = [...document.querySelectorAll('#nav .nav-link')];
    const sections = [...document.querySelectorAll('main section[id]')];
    if (sections.length && 'IntersectionObserver' in window) {
      const io = new IntersectionObserver(entries => {
        entries.forEach(en => {
          if (!en.isIntersecting) return;
          links.forEach(l => l.classList.toggle('active', l.getAttribute('href') === '#' + en.target.id));
        });
      }, { rootMargin: '-35% 0px -60% 0px' });
      sections.forEach(s => io.observe(s));
    }

    // the Recalculate button just announces itself; dashboard.js does the work
    const refresh = document.getElementById('refreshBtn');
    if (refresh) refresh.addEventListener('click', () => document.dispatchEvent(new CustomEvent('eco:refresh')));

    // entrance animation
    if (window.gsap) {
      gsap.from('.nav-link', { x: -22, opacity: 0, duration: 0.55, stagger: 0.05, ease: 'power2.out', clearProps: 'opacity,transform' });
      gsap.from('.topbar', { y: -30, opacity: 0, duration: 0.6, ease: 'power3.out', clearProps: 'opacity,transform' });
    }
    reveal();
  }

  window.Eco = { api, nf, rs, hour, sci, esc, badge, countTo, reveal, stagger, bars, icons, toast, busy };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();