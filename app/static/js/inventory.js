/* ZahanatiPulse – inventory: stock list, search, low/out-of-stock alerts */
(function () {
  var rows = document.getElementById('rows');
  var state = document.getElementById('state');
  var err = document.getElementById('page-error');
  var search = document.getElementById('search');
  var summary = document.getElementById('summary');
  var alerts = document.getElementById('alerts');
  var DEFAULT_LOW = 10; // used only when the API sends no reorder level
  var all = [];

  function info(i) {
    var qty = Number(ZP.pick(i, 'quantity', 'stock', 'quantity_on_hand')) || 0;
    var level = Number(ZP.pick(i, 'reorder_level', 'low_stock_threshold', 'min_quantity')) || DEFAULT_LOW;
    var st = qty <= 0 ? 'out' : (qty <= level ? 'low' : 'ok');
    return { qty: qty, level: level, st: st, name: ZP.pick(i, 'medicine_name', 'name', 'medicine') || '—' };
  }

  function render() {
    var q = search.value.trim().toLowerCase();
    var data = all.map(info);
    var low = data.filter(function (d) { return d.st === 'low'; }).length;
    var out = data.filter(function (d) { return d.st === 'out'; }).length;

    summary.innerHTML =
      '<div class="card stat"><div class="stat-label">Medicines tracked</div><div class="stat-value">' + data.length + '</div></div>' +
      '<div class="card stat warn"><div class="stat-label">Low stock</div><div class="stat-value">' + low + '</div></div>' +
      '<div class="card stat bad"><div class="stat-label">Out of stock</div><div class="stat-value">' + out + '</div></div>';

    var msgs = [];
    if (out) msgs.push('<div class="alert alert-error"><strong>' + out + '</strong> medicine' + (out > 1 ? 's are' : ' is') + ' out of stock.</div>');
    if (low) msgs.push('<div class="alert alert-warning"><strong>' + low + '</strong> medicine' + (low > 1 ? 's are' : ' is') + ' running low.</div>');
    alerts.innerHTML = msgs.join('');

    var shown = data.filter(function (d) { return !q || d.name.toLowerCase().indexOf(q) > -1; });
    if (!shown.length) { rows.innerHTML = ''; ZP.empty(state, all.length ? 'No medicines match' : 'No stock recorded', all.length ? 'Try a different name.' : 'Stock will appear here once medicines are added.'); return; }
    state.innerHTML = '';
    rows.innerHTML = shown.map(function (d) {
      var pct = Math.min(100, Math.round(d.qty / Math.max(d.level * 3, 1) * 100));
      var label = d.st === 'out' ? '<span class="badge badge-danger">Out of stock</span>' : d.st === 'low' ? '<span class="badge badge-warning">Low stock</span>' : '<span class="badge badge-success">In stock</span>';
      return '<tr><td><strong>' + ZP.esc(d.name) + '</strong></td><td>' + d.qty + '</td>' +
        '<td><div class="stock-bar ' + d.st + '"><span style="width:' + pct + '%"></span></div></td><td>' + label + '</td></tr>';
    }).join('');
  }

  async function load() {
    ZP.loading(state, 'Loading inventory…'); rows.innerHTML = '';
    try {
      all = ZP.list(await ZP.api('/api/inventory'), ['inventory', 'items', 'data', 'results']);
      ZP.alert(err, ''); render();
    } catch (e) { state.innerHTML = ''; summary.innerHTML = ''; ZP.alert(err, e.message); }
  }
  search.addEventListener('input', ZP.debounce(render, 200));
  load();
})();
