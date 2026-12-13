/* Interactive part of the hotel capacity case. Plain JavaScript + Chart.js, from data.json
   (python -m scripts.export_app). Calculations that run live are in core.js. */
(function () {
  'use strict';
  var root = document.getElementById('lrm-app');
  if (!root || !window.LRM) return;
  var K = window.LRM;
  var PT = (document.documentElement.lang || '').toLowerCase().indexOf('pt') === 0 || /[?&]lang=pt/.test(location.search);
  var LOC = PT ? 'pt-BR' : 'en-US';
  var COL = { gross: '#8a8a8a', pred: '#257de0', band: 'rgba(37,125,224,.16)', act: '#00785a', cap: '#c2410c', price: '#257de0', floor: '#f2a600' };
  var POL = ['no_overbooking', 'fixed_10', 'overbook_model', 'emsr_b', 'network', 'network_no_overbooking'];

  var T = PT ? {
    loading: 'Carregando...', failed: 'Não foi possível carregar os dados. Recarregue a página para tentar de novo.',
    tabs: ['Uma noite enchendo', 'Até onde vender a mais', 'Preço do último quarto', 'Replay das reservas'],
    hotel: 'Hotel', hn: { 'City Hotel': 'Hotel urbano', 'Resort Hotel': 'Resort' }, night: 'Noite', days: 'Dias antes da noite',
    gross: 'Quartos reservados', pred: 'Hóspedes previstos entre eles', band: 'Faixa de 90%', act: 'Hóspedes que vieram', cap: 'Capacidade', rooms: 'Quartos',
    c1: ['Reservados 30 dias antes', 'Previstos', 'Vieram', 'Ocupação final'], c1s: 'com as reservas feitas depois',
    say1: 'Só as reservas que já existiam em cada data. A previsão usa modelos treinados com chegadas anteriores. A faixa foi calibrada em agosto a dezembro de 2016 e ficou larga demais em 2017 (cobre 95% ou mais).',
    capn: 'Quartos do hotel', show: 'Chance de a reserva virar hóspede', rate: 'Diária (€)', walk: 'Custo de realocar um hóspede (€)', block: 'Reservas que cancelam juntas',
    alone: 'independentes', limit: 'Vender até', over: 'Acima da capacidade', gain: 'Ganho por noite', gains: 'contra parar na capacidade', naive: 'Se ignorar os blocos',
    naives: 'perda por noite por usar esse limite', axN: 'Quartos vendidos', axV: 'Resultado esperado da noite (€)',
    say2: 'Há procura suficiente para vender até o limite. O custo de realocar se soma à diária devolvida. Quando grupos cancelam juntos, o número de hóspedes varia muito mais; se realocar custa caro, o melhor limite cai.',
    left: 'Quartos livres', ahead: 'Dias até a noite', dem: 'Pedidos esperados até lá, ao preço usual', usual: 'Preço usual (€)', el: 'Reação ao preço (sua hipótese)',
    els: 'um preço 1% maior corta {x}% dos pedidos', c3: ['Preço sugerido', 'Valor de guardar um quarto', 'Receita esperada'], c3s: ['para o próximo pedido', 'aceite um grupo só acima disto', 'com preço que se ajusta'],
    axD: 'Dias até a noite', axP: 'Preço (€)', lp: 'Preço com {n} quartos livres', lf: 'Valor de guardar o quarto',
    say3: 'A reação ao preço é escolhida por você: os dados só têm preços aceitos e não permitem estimá-la. O ritmo dos pedidos por antecedência é o do hotel em 2017. O gráfico mantém os quartos livres parados e mostra o preço caindo conforme a noite chega.',
    scar: 'Quartos à venda', mult: 'Custo de realocar (x diária média)', pol: { no_overbooking: 'Parar na capacidade', fixed_10: 'Vender 10% a mais, sempre', overbook_model: 'Overbooking pelo modelo', emsr_b: 'Overbooking + reserva por faixa de preço (EMSR-b)', network: 'Overbooking + preço mínimo por noite (rede)', network_no_overbooking: 'Preço mínimo por noite, sem overbooking' },
    short: [['Parar na', 'capacidade'], ['10% a mais,', 'sempre'], ['Overbooking', 'pelo modelo'], ['Overbooking', '+ EMSR-b'], ['Overbooking', '+ rede'], ['Só a rede']],
    axB: 'Receita, % do melhor possível', h4: ['Regra', 'Receita (€ mil)', '% do melhor', 'Ganho', 'Intervalo de 95%', 'Ocupação', 'Realocados', 'Recusados'],
    full: '{n} quartos (100%, como é)', part: '{n} quartos ({p}%)', ref: 'referência',
    say4: 'Pedidos reais, na ordem em que chegaram, para noites de janeiro a agosto de 2017. "Melhor possível" conhece todos os pedidos e cancelamentos de antemão. Ganho contra parar na capacidade; o intervalo sorteia semanas. Realocados em diárias.'
  } : {
    loading: 'Loading...', failed: 'Could not load the data. Reload the page to try again.',
    tabs: ['One night filling up', 'How far to oversell', 'Price of the last room', 'Replay of the bookings'],
    hotel: 'Hotel', hn: { 'City Hotel': 'City hotel', 'Resort Hotel': 'Resort' }, night: 'Night', days: 'Days before the night',
    gross: 'Rooms booked', pred: 'Guests predicted among them', band: '90% band', act: 'Guests who came', cap: 'Capacity', rooms: 'Rooms',
    c1: ['Booked 30 days before', 'Predicted', 'Came', 'Final occupancy'], c1s: 'with the bookings made later',
    say1: 'Only bookings that already existed on each date. The prediction uses models trained on earlier arrivals. The band was calibrated on August to December 2016 and turned out too wide in 2017 (it covers 95% or more).',
    capn: 'Rooms in the hotel', show: 'Chance that a booking becomes a guest', rate: 'Rate (€)', walk: 'Cost of turning a guest away (€)', block: 'Bookings that cancel together',
    alone: 'independent', limit: 'Sell up to', over: 'Past capacity', gain: 'Gain per night', gains: 'against stopping at capacity', naive: 'If blocks are ignored',
    naives: 'lost per night by using that limit', axN: 'Rooms sold', axV: 'Expected result of the night (€)',
    say2: 'Assumes enough demand to sell up to the limit. The cost of turning a guest away comes on top of the refunded rate. When groups cancel together the number of guests varies far more; if turning guests away is expensive, the best limit falls.',
    left: 'Rooms left', ahead: 'Days to the night', dem: 'Requests expected until then, at the usual price', usual: 'Usual price (€)', el: 'Response to price (your assumption)',
    els: 'a price 1% higher cuts requests by {x}%', c3: ['Suggested price', 'Value of keeping one room', 'Expected revenue'], c3s: ['for the next request', 'take a group only above this', 'with a price that adjusts'],
    axD: 'Days to the night', axP: 'Price (€)', lp: 'Price with {n} rooms left', lf: 'Value of keeping the room',
    say3: 'You choose the response to price: the data hold only accepted prices and cannot estimate it. The pace of requests by lead time is the hotel\'s in 2017. The chart holds the rooms left still and shows the price falling as the night approaches.',
    scar: 'Rooms for sale', mult: 'Cost of turning away (x average rate)', pol: { no_overbooking: 'Stop at capacity', fixed_10: 'Always sell 10% more', overbook_model: 'Overbooking by the model', emsr_b: 'Overbooking + rooms held by price band (EMSR-b)', network: 'Overbooking + minimum price per night (network)', network_no_overbooking: 'Minimum price per night, no overbooking' },
    short: [['Stop at', 'capacity'], ['10% more,', 'always'], ['Overbooking', 'by the model'], ['Overbooking', '+ EMSR-b'], ['Overbooking', '+ network'], ['Network only']],
    axB: 'Revenue, % of the best possible', h4: ['Rule', 'Revenue (€ thousand)', '% of best', 'Gain', '95% interval', 'Occupancy', 'Turned away', 'Refused'],
    full: '{n} rooms (100%, as it is)', part: '{n} rooms ({p}%)', ref: 'reference',
    say4: 'Real requests, in the order they came, for nights from January to August 2017. "Best possible" knows every request and cancellation in advance. Gain against stopping at capacity; the interval resamples weeks. Guests turned away are counted in room-nights.'
  };

  function nf(x, d) { if (x === null || x === undefined || !isFinite(x)) return '–'; var r = Number(Number(x).toFixed(d || 0)) || 0; return r.toLocaleString(LOC, { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }); }
  function eur(x, d) { return '€ ' + nf(x, d); }
  function sg(x, d) { return (x > 0 ? '+' : '') + nf(x, d); }
  function fill(s, o) { return s.replace(/\{(\w+)\}/g, function (_, k) { return o[k]; }); }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html !== undefined && html !== null) e.innerHTML = html; return e; }
  function cards(list) {
    var w = el('div', 'lrm-cards');
    list.forEach(function (c) { w.appendChild(el('div', 'lrm-card', '<div class="lrm-card-l">' + c[0] + '</div><div class="lrm-card-v">' + c[1] + '</div>' + (c[2] ? '<div class="lrm-card-s">' + c[2] + '</div>' : ''))); });
    return w;
  }
  function table(head, rows) {
    var h = '<thead><tr>' + head.map(function (x) { return '<th>' + x + '</th>'; }).join('') + '</tr></thead><tbody>';
    rows.forEach(function (r) { h += '<tr>' + r.map(function (x) { return '<td>' + x + '</td>'; }).join('') + '</tr>'; });
    return el('table', 'lrm-table', h + '</tbody>');
  }
  function select(label, opts, val, on) {
    var w = el('label', 'lrm-ctl'), s = el('select'); w.appendChild(el('span', null, label));
    opts.forEach(function (o) { var op = el('option', null, o[1]); op.value = o[0]; if (String(o[0]) === String(val)) op.selected = true; s.appendChild(op); });
    s.addEventListener('change', function () { on(s.value); }); w.appendChild(s); return w;
  }
  function slider(label, min, max, step, val, fmt, on) {
    var w = el('label', 'lrm-ctl'), sp = el('span', null, label + ': ' + fmt(val)), i = el('input');
    i.type = 'range'; i.min = min; i.max = max; i.step = step; i.value = val;
    i.addEventListener('input', function () { sp.textContent = label + ': ' + fmt(+i.value); on(+i.value); });
    w.appendChild(sp); w.appendChild(i); return w;
  }
  var charts = [];
  function chart(parent, cfg) {
    var box = el('div', 'lrm-chart'), cv = el('canvas'); box.appendChild(cv); parent.appendChild(box);
    var o = cfg.options || {};
    cfg.options = Object.assign({ responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: 'index', intersect: false } }, o,
      { plugins: Object.assign({ legend: { labels: { boxWidth: 14, font: { size: 11 } } } }, o.plugins || {}) });
    var c = new Chart(cv, cfg); charts.push(c); return c;
  }
  function wipe(out) { charts = charts.filter(function (c) { if (out.contains(c.canvas)) { c.destroy(); return false; } return true; }); out.innerHTML = ''; }
  function ax(text, extra) { return Object.assign({ title: { display: true, text: text }, grid: { color: 'rgba(127,127,127,.15)' } }, extra || {}); }
  function say(s) { return el('p', 'lrm-say', s); }
  function frame(p, note) { var c = el('div', 'lrm-ctls'), o = el('div'); p.appendChild(c); p.appendChild(o); p.appendChild(say(note)); return [c, o]; }
  function ln(label, data, col, extra) { return Object.assign({ label: label, data: data, borderColor: col, backgroundColor: col, borderWidth: 2, pointRadius: 3 }, extra || {}); }

  if (window.Chart) Chart.defaults.locale = LOC;
  var D, body, tabBar;
  function hotels(v, on) { return select(T.hotel, Object.keys(D.hotels).map(function (h) { return [h, T.hn[h]]; }), v, on); }
  function date(n) { var d = new Date(D.day0 + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toLocaleDateString(LOC, { day: 'numeric', month: 'short', year: 'numeric', weekday: 'short', timeZone: 'UTC' }); }

  function tabNight(p) {
    var s = { h: 'City Hotel', i: 129 }, f = frame(p, T.say1), out = f[1];
    f[0].appendChild(hotels(s.h, function (v) { s.h = v; draw(); }));
    f[0].appendChild(slider(T.night, 0, D.hotels[s.h].nights.length - 1, 1, s.i, date, function (v) { s.i = v; draw(); }));
    function draw() {
      wipe(out);
      var H = D.hotels[s.h], n = H.nights[s.i], P = n.p, at = P.filter(function (r) { return r[0] === 30; })[0] || P[0];
      out.appendChild(cards([[T.c1[0], nf(at[1])], [T.c1[1], nf(at[2]), '± ' + nf(at[3])], [T.c1[2], nf(at[4])], [T.c1[3], nf(n.occ) + ' / ' + H.capacity, T.c1s]]));
      chart(out, { type: 'line', data: { labels: P.map(function (r) { return r[0]; }), datasets: [
        ln(T.gross, P.map(function (r) { return r[1]; }), COL.gross, { borderDash: [5, 4], pointStyle: 'rect' }),
        ln(T.pred, P.map(function (r) { return r[2]; }), COL.pred),
        ln(T.band, P.map(function (r) { return r[2] + r[3]; }), COL.band, { pointRadius: 0, borderWidth: 0, fill: '+1' }),
        ln('', P.map(function (r) { return Math.max(0, r[2] - r[3]); }), COL.band, { pointRadius: 0, borderWidth: 0 }),
        ln(T.act, P.map(function (r) { return r[4]; }), COL.act, { pointStyle: 'triangle', pointRadius: 5 }),
        ln(T.cap, P.map(function () { return H.capacity; }), COL.cap, { pointRadius: 0, borderDash: [2, 3] })] },
        options: { scales: { x: ax(T.days), y: ax(T.rooms, { min: 0 }) }, plugins: { legend: { labels: { boxWidth: 14, font: { size: 11 }, filter: function (i) { return i.text; } } }, tooltip: { filter: function (i) { return i.datasetIndex < 2 || i.datasetIndex === 4; } } } } });
    }
    draw();
  }

  function tabOver(p) {
    var s = { c: 100, p: .8, r: 110, w: 220, b: 1 }, f = frame(p, T.say2), out = f[1], g = f[0];
    g.appendChild(slider(T.capn, 20, 250, 5, s.c, nf, function (v) { s.c = v; draw(); }));
    g.appendChild(slider(T.show, .5, 1, .01, s.p, function (v) { return nf(100 * v) + '%'; }, function (v) { s.p = v; draw(); }));
    g.appendChild(slider(T.rate, 30, 300, 5, s.r, nf, function (v) { s.r = v; draw(); }));
    g.appendChild(slider(T.walk, 0, 1000, 10, s.w, nf, function (v) { s.w = v; draw(); }));
    g.appendChild(slider(T.block, 1, 30, 1, s.b, function (v) { return v === 1 ? T.alone : nf(v); }, function (v) { s.b = v; draw(); }));
    function draw() {
      wipe(out);
      var v = function (n) { return K.limitValue(n, s.c, s.p, s.r, s.w, s.b); };
      var L = K.bestLimit(s.c, s.p, s.r, s.w, s.b), L1 = s.b === 1 ? L : K.bestLimit(s.c, s.p, s.r, s.w, 1);
      var list = [[T.limit, nf(L), T.over + ': ' + sg(100 * (L / s.c - 1), 0) + '%'], [T.gain, eur(v(L) - v(s.c)), T.gains]];
      if (s.b > 1) list.push([T.naive, nf(L1), eur(v(L) - v(L1)) + ' ' + T.naives]);
      out.appendChild(cards(list));
      var hi = Math.max(Math.round(s.c * 1.15), L + Math.round(s.c * .25)), xs = [], st = Math.max(1, Math.round((hi - s.c * .9) / 50));
      for (var n = Math.round(s.c * .9); n <= hi; n += st) xs.push(n);
      chart(out, { type: 'line', data: { datasets: [ln(T.axV, xs.map(function (n) { return { x: n, y: v(n) }; }), COL.price, { pointRadius: 0 }),
        ln(T.cap, [{ x: s.c, y: v(s.c) }], COL.cap, { pointRadius: 6, showLine: false }), ln(T.limit, [{ x: L, y: v(L) }], COL.act, { pointRadius: 7, pointStyle: 'triangle', showLine: false })] },
        options: { interaction: { mode: 'nearest', intersect: false }, scales: { x: ax(T.axN, { type: 'linear', ticks: { precision: 0 } }), y: ax(T.axV) } } });
    }
    draw();
  }

  function tabLast(p) {
    var s = { h: 'City Hotel', n: 10, d: 30, q: 12, u: 119, e: 1.5 }, f = frame(p, T.say3), out = f[1], g = f[0];
    g.appendChild(hotels(s.h, function (v) { s.h = v; draw(); }));
    g.appendChild(slider(T.left, 1, 60, 1, s.n, nf, function (v) { s.n = v; draw(); }));
    g.appendChild(slider(T.ahead, 1, 120, 1, s.d, nf, function (v) { s.d = v; draw(); }));
    g.appendChild(slider(T.dem, 1, 90, 1, s.q, nf, function (v) { s.q = v; draw(); }));
    g.appendChild(slider(T.usual, 40, 300, 1, s.u, nf, function (v) { s.u = v; draw(); }));
    g.appendChild(slider(T.el, 1, 4, .1, s.e, function (v) { return fill(T.els, { x: nf(v, 1) }); }, function (v) { s.e = v; draw(); }));
    function draw() {
      wipe(out);
      var pr = D.hotels[s.h].profile.slice(0, s.d + 1), tot = pr.reduce(function (a, b) { return a + b; }, 0);
      var r = K.solve(s.n, pr.map(function (x) { return x / tot * s.q; }), s.u, s.e), V = r.value, P = r.price;
      out.appendChild(cards([[T.c3[0], eur(P[s.d][s.n]), T.c3s[0]], [T.c3[1], eur(V[s.d][s.n] - V[s.d][s.n - 1]), T.c3s[1]], [T.c3[2], eur(V[s.d][s.n]), T.c3s[2]]]));
      var ds = []; for (var i = s.d; i >= 0; i--) ds.push(i);
      chart(out, { type: 'line', data: { labels: ds, datasets: [
        ln(fill(T.lp, { n: s.n }), ds.map(function (d) { return P[d][s.n]; }), COL.price, { pointRadius: 0 }),
        ln(T.lf, ds.map(function (d) { return V[d][s.n] - V[d][s.n - 1]; }), COL.floor, { pointRadius: 0, borderDash: [5, 4] })] },
        options: { scales: { x: ax(T.axD), y: ax(T.axP, { min: 0 }) } } });
    }
    draw();
  }

  function tabReplay(p) {
    var s = { h: 'City Hotel', f: .8, w: 1 }, f = frame(p, T.say4), out = f[1], g = f[0];
    function ctl() {
      g.innerHTML = '';
      g.appendChild(hotels(s.h, function (v) { s.h = v; ctl(); }));
      g.appendChild(select(T.scar, D.grid.filter(function (x) { return x.h === s.h && x.w === 1; }).map(function (x) { return [x.f, fill(x.f === 1 ? T.full : T.part, { n: x.cap, p: nf(100 * x.f) })]; }), s.f, function (v) { s.f = +v; draw(); }));
      g.appendChild(select(T.mult, [.5, 1, 2, 4].map(function (w) { return [w, nf(w, w < 1 ? 1 : 0) + 'x (' + eur(w * D.hotels[s.h].rate) + ')']; }), s.w, function (v) { s.w = +v; draw(); }));
      draw();
    }
    function draw() {
      wipe(out);
      var G = D.grid.filter(function (x) { return x.h === s.h && x.f === s.f && x.w === s.w; })[0], val = POL.map(function (k) { return 100 * G.r[k][0] / G.best; });
      chart(out, { type: 'bar', data: { labels: T.short, datasets: [{ label: T.axB, data: val, backgroundColor: POL.map(function (k) { return k === 'no_overbooking' ? COL.gross : COL.pred; }) }] },
        options: { indexAxis: 'y', scales: { x: ax(T.axB, { min: Math.min(70, Math.floor(Math.min.apply(null, val) / 10) * 10), max: 100 }), y: { ticks: { font: { size: 10 } }, grid: { display: false } } }, plugins: { legend: { display: false } } } });
      out.appendChild(table(T.h4, POL.map(function (k, i) { var r = G.r[k], b = k === 'no_overbooking';
        return [T.pol[k], nf(r[0] / 1000), nf(val[i], 1), b ? T.ref : sg(r[4], 1) + '%', b ? '' : sg(r[5], 1) + (PT ? ' a ' : ' to ') + sg(r[6], 1), nf(100 * r[1], 1) + '%', nf(r[2]), nf(r[3])]; })));
    }
    ctl();
  }

  var TABS = [tabNight, tabOver, tabLast, tabReplay];
  function open(i) {
    charts.forEach(function (c) { c.destroy(); }); charts = [];
    [].forEach.call(tabBar.children, function (b, j) { b.className = j === i ? 'on' : ''; b.setAttribute('aria-selected', j === i); });
    body.innerHTML = ''; TABS[i](body);
  }
  root.innerHTML = '<p class="lrm-note">' + T.loading + '</p>';
  fetch(root.getAttribute('data-src')).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
    D = d; root.innerHTML = '';
    tabBar = el('div', 'lrm-tabs'); tabBar.setAttribute('role', 'tablist');
    T.tabs.forEach(function (t, i) { var b = el('button', null, t); b.type = 'button'; b.setAttribute('role', 'tab'); b.addEventListener('click', function () { open(i); }); tabBar.appendChild(b); });
    body = el('div'); root.appendChild(tabBar); root.appendChild(body); open(0);
  }).catch(function (e) { root.innerHTML = '<p class="lrm-note">' + T.failed + '</p>'; if (window.console) console.error(e); });
})();
