/* charts.js: ApexCharts helpers in the EcoSmart dark theme. No dependency on main.js. */
(function () {
  const COLORS = { volt: '#22d3ee', leaf: '#34d399', sun: '#fbbf24', ember: '#fb7185', iris: '#818cf8' };
  const PALETTE = Object.values(COLORS);
  const registry = {};                          // id -> chart, so a redraw destroys the old one

  const isObj = v => v && typeof v === 'object' && !Array.isArray(v);
  function merge(target, ...sources) {          // deep merge; arrays/functions replace; undefined is skipped
    for (const src of sources) {
      if (!src) continue;
      for (const k of Object.keys(src)) {
        const v = src[k];
        if (v === undefined) continue;
        target[k] = isObj(v) && isObj(target[k]) ? merge(target[k], v) : (isObj(v) ? merge({}, v) : v);
      }
    }
    return target;
  }

  function base() {
    return {
      chart: {
        background: 'transparent', foreColor: '#94a3b8', fontFamily: 'Inter, sans-serif',
        toolbar: { show: false }, zoom: { enabled: false },
        animations: { enabled: true, easing: 'easeinout', speed: 900,
                      animateGradually: { enabled: true, delay: 90 }, dynamicAnimation: { speed: 500 } }
      },
      theme: { mode: 'dark' },
      colors: PALETTE,
      grid: { borderColor: '#1c2540', strokeDashArray: 4 },
      tooltip: { theme: 'dark' },
      dataLabels: { enabled: false },
      stroke: { curve: 'smooth', width: 3 },
      legend: { labels: { colors: '#cbd5e1' }, markers: { radius: 12 } },
      xaxis: { axisBorder: { show: false }, axisTicks: { show: false } }
    };
  }

  function draw(id, opts) {
    const el = document.getElementById(id);
    if (!el) return null;
    if (registry[id]) registry[id].destroy();
    const chart = new ApexCharts(el, opts);
    chart.render();
    registry[id] = chart;
    return chart;
  }

  /* ---- line / area. series: [{name, data:[[x,y],...]}] (numeric x) or data:[y,...] with categories ---- */
  function line(o) {
    const numeric = !o.categories;
    const opts = merge(base(), {
      chart: { type: o.area ? 'area' : 'line', height: o.height || 300 },
      series: o.series,
      colors: o.colors || PALETTE,
      stroke: { width: o.width || 3, dashArray: o.dashArray },
      fill: o.area
        ? { type: 'gradient', gradient: { shadeIntensity: 1, opacityFrom: 0.45, opacityTo: 0.02, stops: [0, 95, 100] } }
        : { type: 'solid' },
      xaxis: numeric
        ? { type: 'numeric', tickAmount: o.tickAmount, title: { text: o.xTitle }, labels: { formatter: o.xFormatter } }
        : { categories: o.categories, title: { text: o.xTitle } },
      yaxis: { title: { text: o.yTitle }, labels: { formatter: o.yFormatter || (v => Number(v).toFixed(2)) } },
      markers: { size: o.markers || 0, hover: { size: 6 } },
      legend: { show: o.series.length > 1 },
      tooltip: { x: { formatter: o.tooltipX } }
    }, o.extra);
    return draw(o.id, opts);
  }

  /* ---- bar. series: [{name, data:[...]}], categories: [...]; horizontal and distributed colors optional ---- */
  function bar(o) {
    const opts = merge(base(), {
      chart: { type: 'bar', height: o.height || 300, stacked: !!o.stacked },
      series: o.series,
      colors: o.colors || PALETTE,
      plotOptions: { bar: { horizontal: !!o.horizontal, borderRadius: 6, distributed: !!o.distributed,
                            columnWidth: '55%', barHeight: '62%' } },
      xaxis: { categories: o.categories, title: { text: o.xTitle }, labels: { formatter: o.xFormatter } },
      yaxis: { title: { text: o.yTitle }, labels: { formatter: o.yFormatter } },
      grid: { strokeDashArray: 4, xaxis: { lines: { show: !!o.horizontal } }, yaxis: { lines: { show: !o.horizontal } } },
      dataLabels: { enabled: !!o.dataLabels, formatter: o.dataFormatter, style: { fontSize: '11px' } },
      legend: { show: !o.distributed && o.series.length > 1 },
      fill: { type: 'gradient', gradient: { shade: 'dark', type: 'vertical', opacityFrom: 1, opacityTo: 0.65 } },
      tooltip: { y: { formatter: o.tooltipY } }
    }, o.extra);
    return draw(o.id, opts);
  }

  /* ---- donut. series: [numbers], labels: [names]; the centre shows the total ---- */
  function donut(o) {
    const opts = merge(base(), {
      chart: { type: 'donut', height: o.height || 300 },
      series: o.series,
      labels: o.labels,
      colors: o.colors || PALETTE,
      stroke: { width: 2, colors: ['#0e1424'] },
      legend: { position: 'bottom' },
      plotOptions: { pie: { donut: { size: '70%', labels: {
        show: true,
        value: { color: '#e2e8f0', fontSize: '22px', fontWeight: 700, formatter: v => o.valueFormatter ? o.valueFormatter(+v) : v },
        total: { show: true, label: o.totalLabel || 'Total', color: '#94a3b8',
                 formatter: w => { const t = w.globals.seriesTotals.reduce((a, b) => a + b, 0);
                                   return o.valueFormatter ? o.valueFormatter(t) : t.toFixed(1); } }
      } } } },
      tooltip: { y: { formatter: o.valueFormatter } }
    }, o.extra);
    return draw(o.id, opts);
  }

  window.Charts = { COLORS, PALETTE, line, bar, donut, draw, merge, base,
                    destroy(id) { if (registry[id]) { registry[id].destroy(); delete registry[id]; } } };
})();