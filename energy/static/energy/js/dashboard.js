/* dashboard.js: wires every section of the page to the JSON API. */
(function () {
  const { api, nf, rs, hour, sci, esc, badge, countTo, stagger, bars, icons, toast, busy } = Eco;
  const C = Charts.COLORS;
  const $ = id => document.getElementById(id);
  const state = { apps: [] };
  const DAY = { xaxis: { min: 0, max: 24, tickAmount: 8 } };      // pin 24 h charts to 00:00 to 24:00

  const html = (id, s) => { const el = $(id); if (el) el.innerHTML = s; };
  const text = (id, s) => { const el = $(id); if (el) el.textContent = s; };
  const table = (id, rows, empty = 'No data') => {
    const el = $(id); if (!el) return;
    el.innerHTML = rows.length
      ? rows.map(r => '<tr>' + r.map(c => `<td>${c}</td>`).join('') + '</tr>').join('')
      : `<tr><td colspan="9" class="hint">${empty}</td></tr>`;
    stagger(el.children);
  };
  const stat = (label, value, color, sub = '') =>
    `<div class="card"><p class="label">${label}</p><p class="stat ${color} mt-2" style="font-size:1.6rem">${value}</p><p class="hint mt-1">${sub}</p></div>`;
  const safe = (fn, arg) => { try { fn(arg); } catch (e) { console.error(fn.name, e); } };

  /* ---------------------------------------------------------- inputs */
  function renderInputs() {
    html('inputs-body', state.apps.map((a, i) => `<tr>
      <td>${esc(a.name)} ${a.shiftable ? badge('shiftable', 'warn') : ''}</td>
      <td><input class="field" style="max-width:100px" type="number" min="0" step="10" value="${a.power_w}" data-i="${i}" data-k="power_w"></td>
      <td><input class="field" style="max-width:90px" type="number" min="0" max="24" step="0.25" value="${a.hours_per_day}" data-i="${i}" data-k="hours_per_day"></td></tr>`).join(''));
    const sel = $('in-focus'), keep = sel.value;
    sel.innerHTML = state.apps.map(a => `<option>${esc(a.name)}</option>`).join('');
    if (keep) sel.value = keep;
  }
  function parseHistory() {
    const vals = $('in-history').value.split(/[\s,;]+/).filter(Boolean).map(Number);
    if (vals.some(v => !isFinite(v))) throw new Error('History must be numbers separated by commas.');
    return vals;
  }
  function requestBody() {
    const t = parseFloat($('in-target').value);
    return { appliances: state.apps, history: parseHistory(),
             target_bill: isFinite(t) && t > 0 ? t : null, focus: $('in-focus').value || null };
  }

  /* -------------------------------------------------------- overview */
  function renderOverview(r) {
    const a = r.analysis, f = r.forecast, s = r.schedule;
    countTo($('kpi-kwh'), a.total_kwh, { decimals: 1, suffix: ' kWh' });
    text('kpi-kwh-sub', `± ${nf(a.total_error_worst, 1)} kWh worst case, ± ${nf(a.total_error_rss, 1)} independent`);
    countTo($('kpi-bill'), a.bill.value, { prefix: 'Rs ' });
    text('kpi-bill-sub', `Likely between ${rs(a.bill.low)} and ${rs(a.bill.high)}`);
    countTo($('kpi-next'), f.next_kwh, { decimals: 1, suffix: ' kWh' });
    text('kpi-next-sub', `Bill next month ≈ ${rs(f.bill.value)} ± ${rs(f.bill.error)}`);
    countTo($('kpi-save'), s.total_saving_per_month, { prefix: 'Rs ', suffix: ' /mo' });
    text('kpi-save-sub', 'by moving shiftable appliances to cheap hours');

    Charts.donut({ id: 'ch-donut', height: 300, totalLabel: 'kWh / month',
                   series: a.appliances.map(x => +x.monthly_kwh.toFixed(1)),
                   labels: a.appliances.map(x => x.name), valueFormatter: v => nf(v, 0) });

    html('top-list', a.appliances.slice(0, 5).map(x => `<div class="mb-4">
      <div class="flex justify-between text-sm mb-1.5"><span class="font-medium">${esc(x.name)}</span>
      <span class="text-slate-400">${nf(x.monthly_kwh, 0)} kWh · ${rs(x.bill_share)}</span></div>
      <div class="bar"><span data-w="${x.share_percent.toFixed(1)}"></span></div></div>`).join(''));
    bars($('top-list'));

    html('tips-list', r.tips.map(t => `<div class="flex items-start justify-between gap-3 mb-3 text-sm">
      <span>Use <b>${esc(t.name)}</b> ${nf(t.cut_hours, 1)} h less per day</span>
      ${badge('save ' + rs(t.saving_per_month) + '/mo', 'ok')}</div>`).join('') || '<p class="hint">No tips available.</p>');
  }

  /* ------------------------------------------------------ appliances */
  function renderAppliances(r) {
    const a = r.analysis;
    table('err-body', a.appliances.map(x => [
      `<b>${esc(x.name)}</b>`, nf(x.monthly_kwh, 1), '± ' + nf(x.worst_error, 2), '± ' + nf(x.rss_error, 2),
      badge(x.dominant_input, x.dominant_input === 'rated power' ? 'warn' : 'ok'),
      `<div class="bar"><span data-w="${x.share_percent.toFixed(1)}"></span></div>`]));
    bars($('err-body'));
    text('err-total', `Total: ${nf(a.total_kwh, 1)} kWh. Worst-case ± ${nf(a.total_error_worst, 1)} kWh, independent (RSS) ± ${nf(a.total_error_rss, 1)} kWh. The bill error is that kWh error times the slab rate at this usage level.`);
    Charts.bar({ id: 'ch-err', height: 280, categories: a.appliances.map(x => x.name),
                 series: [{ name: 'Worst case', data: a.appliances.map(x => +x.worst_error.toFixed(2)) },
                          { name: 'RSS (independent)', data: a.appliances.map(x => +x.rss_error.toFixed(2)) }],
                 colors: [C.ember, C.volt], yTitle: '± kWh / month', yFormatter: v => nf(v, 1) });
  }

  /* ----------------------------------------------------- target bill */
  function renderTarget(r) {
    const t = r.target, v = t.ivt;
    html('tg-ivt', `<p class="label mb-2">Intermediate Value Theorem</p>
      <div class="text-sm space-y-1.5">
        <div class="flex justify-between"><span>f(0 h) = bill − target</span><b>${nf(v.fa, 0)}</b></div>
        <div class="flex justify-between"><span>f(24 h) = bill − target</span><b>${nf(v.fb, 0)}</b></div>
        <div class="pt-1">${badge(v.guaranteed ? 'Sign change: root guaranteed' : 'No sign change', v.guaranteed ? 'ok' : 'bad')}</div>
        <p class="hint pt-1">${esc(v.message)}</p></div>`);
    if (!t.achievable) {
      text('tg-hours', 'Not reachable');
      text('tg-sub', `The bill only ranges from ${rs(t.bill_at_0h)} (0 h) to ${rs(t.bill_at_24h)} (24 h) for ${t.focus}.`);
      table('tg-body', [], 'Pick a target inside that range.');
      Charts.destroy('ch-conv'); $('ch-conv').innerHTML = '';
      return;
    }
    countTo($('tg-hours'), t.hours, { decimals: 2, suffix: ' h/day' });
    text('tg-sub', `${t.focus}: now ${nf(t.current_hours, 2)} h/day. Reaching ${rs(t.target_bill)} needs ${nf(t.hours, 2)} h/day.`);
    const res = t.comparison.results;
    const fastest = Math.min(...res.filter(x => x.converged).map(x => x.iterations));
    table('tg-body', res.map(x => [`<b>${esc(x.method)}</b>`, nf(x.root, 6), x.iterations, sci(x.abs_error_vs_reference),
      sci(x.residual), x.converged ? (x.iterations === fastest ? badge('fastest', 'ok') : '') : badge('failed', 'bad')]));
    const series = res.map(x => ({ name: x.method, data: x.history.filter(h => isFinite(h.error))
                                    .map(h => [h.iteration, Math.max(h.error, 1e-16)]) }));
    Charts.line({ id: 'ch-conv', height: 300, series, markers: 3, xTitle: 'Iteration',
                  yTitle: 'Error', yFormatter: v => sci(v),
                  extra: { yaxis: { logarithmic: true }, xaxis: { decimalsInFloat: 0 },
                           tooltip: { y: { formatter: v => sci(v) } } } });
  }

  /* --------------------------------------------------------- forecast */
  function renderForecast(r) {
    const f = r.forecast, n = f.history.length, it = f.iterative;
    const hist = f.history.map((v, i) => [i + 1, v]), last = hist[n - 1];
    Charts.line({ id: 'ch-forecast', height: 320, markers: 5, tickAmount: n + 2, xTitle: 'Month',
                  yTitle: 'kWh', xFormatter: v => 'M' + Math.round(v), yFormatter: v => nf(v, 0),
                  series: [{ name: 'Actual', data: hist },
                           { name: 'Newton Backward', data: [last, [n + 1, f.next_kwh]] },
                           { name: 'Fixed-point (linear model)', data: [last, ...it.forecasts.map((v, i) => [n + 1 + i, v])] }],
                  colors: [C.volt, C.leaf, C.sun] });
    table('fc-body', f.methods.map(m => [esc(m.method), nf(m.value, 2), sci(m.error_estimate)]));
    html('fc-iter', `<p class="label mb-2">Fixed Point Iteration</p><div class="text-sm space-y-1.5">
      <div>Model: next = ${nf(it.c, 1)} + ${nf(it.r, 3)} · this</div>
      <div>${badge(it.contraction ? '|r| < 1: contraction' : '|r| ≥ 1: diverges', it.contraction ? 'ok' : 'bad')}</div>
      <div>Next 3 months: ${it.forecasts.map(v => nf(v, 0)).join(', ')} kWh</div>
      <p class="hint">The linear model keeps the old growth rate, so it overshoots a slowing trend. Newton follows the curvature.</p></div>`);

    const rd = r.readings;
    text('rd-label', `Estimated meter reading on day ${rd.query_day}`);
    countTo($('rd-value'), rd.value, { decimals: 1, suffix: ' kWh' });
    table('rd-body', rd.methods.map(m => [esc(m.method), nf(m.value, 3)]));
    Charts.line({ id: 'ch-rate', height: 260, area: true, markers: 5, xTitle: 'Day of month', yTitle: 'kWh per day',
                  yFormatter: v => nf(v, 1), colors: [C.iris],
                  series: [{ name: 'Daily rate', data: rd.rate_points.map(p => [p.day, +p.kwh_per_day.toFixed(3)]) }] });
  }

  /* ------------------------------------------------------- daily load */
  function renderLoad(r) {
    const l = r.load, e = l.energy_check;
    html('ld-stats',
      stat('Peak demand at', hour(l.peak_hour), 'text-sun', 'about an hour after the target peak') +
      stat('Peak power', nf(l.peak_kw, 2) + ' kW', 'text-ember', 'derivative of energy') +
      stat('Energy (ODE)', nf(e.ode_final, 2) + ' kWh', 'text-volt', 'Runge-Kutta 4') +
      stat('Energy (integration)', nf(e.simpson, 2) + ' kWh', 'text-leaf', `Trapezoidal ${nf(e.trapezoidal, 2)} kWh`));
    const xy = ys => l.t.map((t, i) => [t, ys[i]]);
    const common = { height: 300, area: true, xFormatter: v => hour(+v), extra: DAY };
    Charts.line({ ...common, id: 'ch-load', yTitle: 'kW', colors: [C.volt, C.leaf],
                  series: [{ name: 'Demand', data: xy(l.power_kw) }, { name: 'Target', data: xy(l.target_kw) }] });
    Charts.line({ ...common, id: 'ch-energy', yTitle: 'kWh', colors: [C.sun], yFormatter: v => nf(v, 1),
                  series: [{ name: 'Cumulative energy', data: xy(l.energy_kwh) }] });
    table('ld-body', l.ode_comparison.map(c => [`<b>${esc(c.method)}</b>`, nf(c.daily_kwh, 4), sci(c.abs_error_vs_reference)]));
  }

  /* --------------------------------------------------------- schedule */
  function renderSchedule(r) {
    const s = r.schedule;
    countTo($('sc-total'), s.total_saving_per_month, { prefix: 'Rs ', suffix: ' /mo' });
    Charts.line({ id: 'ch-tariff', height: 280, area: true, colors: [C.sun], yTitle: 'Rs / kWh',
                  xFormatter: v => hour(+v), yFormatter: v => nf(v, 0),
                  series: [{ name: 'Tariff', data: s.tariff.hours.map((h, i) => [h, s.tariff.rate[i]]) }],
                  extra: { ...DAY, annotations: { xaxis: s.appliances.map(a => ({ x: a.best_start, borderColor: C.leaf, strokeDashArray: 4 })) } } });
    table('sc-body', s.appliances.map(a => [`<b>${esc(a.name)}</b>`, hour(a.preferred_start),
      `${badge(hour(a.best_start) + ' – ' + hour(a.best_end), 'ok')}`, rs(a.preferred_cost), rs(a.best_cost),
      `<b class="text-leaf">${rs(a.saving_per_month)}</b>`, a.iterations]),
      'Mark an appliance as shiftable to see a schedule.');
  }

  /* ------------------------------------------------------ calibration */
  function renderCalibration(r) {
    const c = r.calibration;
    html('cal-stats',
      stat('Method', c.mode.split(' (')[0], 'text-volt', esc(c.mode)) +
      stat('Determinant', nf(c.det, 2), 'text-sun', 'near 0 means dependent readings') +
      stat('Condition number', nf(c.cond, 1), c.ill_conditioned ? 'text-ember' : 'text-leaf',
           c.ill_conditioned ? 'ill-conditioned: errors are amplified' : 'well-conditioned') +
      stat('Residual', sci(c.residual), 'text-iris', 'max |A·x − b|'));
    table('cal-body', c.names.map((n, i) => [`<b>${esc(n)}</b>`, nf(c.power_w[i], 0) + ' W',
      `${nf(c.low_kw[i] * 1000, 0)} – ${nf(c.high_kw[i] * 1000, 0)} W`]));
  }

  /* -------------------------------------------------------------- lab */
  function renderLab(lab) {
    const d = lab.differentiation, g = lab.integration, o = lab.ode, ip = lab.interpolation;
    text('lab-diff-note', `Rate of change of demand at ${hour(d.at_hour)}, step h = ${d.h} h. True value ${nf(d.true_value, 6)} kW/h.`);
    table('lab-diff', d.rows.map(x => [esc(x.method), nf(x.value, 6), sci(x.abs_error)]));
    text('lab-int-note', `Energy from ${hour(g.from)} to ${hour(g.to)} with n = ${g.n} intervals. True value ${nf(g.true_value, 4)} kWh.`);
    table('lab-int', g.rows.map(x => [esc(x.method), nf(x.value, 4), sci(x.abs_error), sci(x.estimated_error)]));
    table('lab-ode', o.rows.map(x => [esc(x.method), x.n, sci(x.error), x.observed_order == null ? '—' : nf(x.observed_order, 2)]));
        const names = [...new Set(o.rows.map(x => x.method))];
    const steps = [...new Set(o.rows.map(x => String(x.n)))];       // "12", "24", "48", "96"
    const fromLog = v => sci(Math.pow(10, v));                      // log10 value back to a readable error
    Charts.line({ id: 'ch-ode', height: 280, markers: 5, xTitle: 'Steps n', yTitle: 'Error (log scale)',
                  categories: steps,
                  yFormatter: fromLog,
                  series: names.map(m => ({ name: m,
                    data: o.rows.filter(x => x.method === m)
                           .map(x => +Math.log10(Math.max(x.error, 1e-16)).toFixed(4)) })),
                  colors: [C.ember, C.sun, C.leaf],
                  extra: { stroke: { curve: 'straight' }, tooltip: { y: { formatter: fromLog } } } });
    text('lab-ip-note', `Demand at ${hour(ip.query)}. True value ${nf(ip.true_value, 4)} kW. Equal spacing allows all four methods. Irregular spacing allows only Divided Differences and Lagrange.`);
    table('lab-ip', [...ip.equal.map(x => ['Equally spaced', ...cells(x)]), ...ip.irregular.map(x => ['Irregular', ...cells(x)])]);
    function cells(x) { return [esc(x.method), nf(x.value, 5), sci(x.abs_error)]; }
  }

  /* -------------------------------------------------------------- run */
  let running = false, again = false, timer;
    async function run() {
    if (running) { again = true; return; }
    running = true; busy(true);
    try {
      const r = await api('/api/report/', requestBody());
      document.body.classList.remove('is-loading');     // EDIT 2: turn the skeleton off
      [renderOverview, renderAppliances, renderTarget, renderForecast, renderLoad, renderSchedule, renderCalibration]
        .forEach(fn => safe(fn, r));
      if (!$('in-target').value) $('in-target').value = Math.round(r.target.target_bill);
      icons();
      api('/api/lab/', { appliances: state.apps }).then(l => safe(renderLab, l)).catch(e => toast(e.message));
    } catch (e) { toast(e.message); }
    finally { document.body.classList.remove('is-loading'); running = false; busy(false); if (again) { again = false; run(); } }   // EDIT 3
  }
  const soon = () => { clearTimeout(timer); timer = setTimeout(run, 600); };

  async function start() {
    document.body.classList.add('is-loading');          // EDIT 1: turn the skeleton on

    try {
      const d = await api('/api/defaults/');
      state.apps = JSON.parse(JSON.stringify(d.appliances));
      $('in-history').value = d.history.join(', ');
      renderInputs();
    } catch (e) { toast(e.message); return; }

    $('inputs-body').addEventListener('input', e => {
      const el = e.target, v = parseFloat(el.value);
      if (el.dataset.i == null || !isFinite(v)) return;
      state.apps[+el.dataset.i][el.dataset.k] = v;
      soon();
    });
    $('applyBtn').addEventListener('click', run);
    $('in-focus').addEventListener('change', run);
    ['in-target', 'in-history'].forEach(id => $(id).addEventListener('keydown', e => { if (e.key === 'Enter') run(); }));
    document.addEventListener('eco:refresh', run);
    $('printBtn').addEventListener('click', () => window.print());  
    run();
  }
  start();
})();