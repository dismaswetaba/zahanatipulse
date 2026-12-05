/* ZahanatiPulse – dashboard (real values from GET /api/dashboard only) */
(function () {
  var role = document.body.dataset.role;
  var grid = document.getElementById('stat-grid');
  var err = document.getElementById('dash-error');

  // Cards per role. A value the API does not return shows "—", never a made-up number.
  var CARDS = {
    total_patients:        { label: 'Total patients',        note: 'Registered at this facility' },
    patients_waiting:      { label: 'Patients waiting',      note: 'In today\'s queue', tone: 'warn' },
    upcoming_appointments: { label: 'Upcoming appointments', note: 'Scheduled from today' },
    completed_today:       { label: 'Completed today',       note: 'Finished visits', tone: 'good' },
    low_stock_count:       { label: 'Low-stock medicines',   note: 'Need restocking', tone: 'bad' }
  };
  var BY_ROLE = {
    admin:        ['total_patients', 'patients_waiting', 'upcoming_appointments', 'completed_today', 'low_stock_count'],
    receptionist: ['total_patients', 'patients_waiting', 'upcoming_appointments'],
    clinician:    ['patients_waiting', 'upcoming_appointments', 'completed_today'],
    pharmacist:   ['low_stock_count']
  };

  function render(data) {
    var keys = BY_ROLE[role] || BY_ROLE.receptionist;
    grid.innerHTML = keys.map(function (k) {
      var c = CARDS[k], v = data ? data[k] : undefined;
      var shown = (v === undefined || v === null) ? '—' : ZP.esc(v);
      return '<div class="card stat ' + (c.tone || '') + '"><div class="stat-label">' + c.label +
             '</div><div class="stat-value">' + shown + '</div><div class="stat-note">' + c.note + '</div></div>';
    }).join('');
  }

  async function load() {
    ZP.loading(grid, 'Loading dashboard…');
    try {
      var data = await ZP.api('/api/dashboard');
      ZP.alert(err, '');
      render(data);
      window.__zpTotals = data;
    } catch (e) {
      grid.innerHTML = '';
      ZP.alert(err, e.message);
    }
  }
  load();

  // Optional AI summary (admin only). Core dashboard never depends on it.
  var btn = document.getElementById('ai-btn');
  if (btn) btn.addEventListener('click', async function () {
    var out = document.getElementById('ai-out');
    ZP.busy(btn, true, 'Generating…');
    try {
      var r = await ZP.api('/api/ai/summary', { method: 'POST', body: {} });
      var text = ZP.pick(r || {}, 'summary', 'text', 'message');
      out.innerHTML = text ? '<div class="ai-box">' + ZP.esc(text) + '</div>' : '<span class="muted">No summary returned.</span>';
    } catch (e) {
      out.innerHTML = '<div class="alert alert-warning" style="margin:0">The summary is not available right now. The dashboard numbers above are unaffected.</div>';
    }
    ZP.busy(btn, false);
  });
})();
