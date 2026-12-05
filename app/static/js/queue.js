/* ZahanatiPulse – queue: view, add, call next, move through statuses */
(function () {
  var grid = document.getElementById('queue-grid');
  var state = document.getElementById('state');
  var err = document.getElementById('page-error');
  var updated = document.getElementById('updated');
  var dlg = document.getElementById('queue-dialog');
  var form = document.getElementById('queue-form');
  var formErr = document.getElementById('form-error');
  var items = [];

  // Allowed next steps (the backend still validates every jump).
  var NEXT = {
    'waiting':    [['Called', 'Call', 'btn-primary'], ['Cancelled', 'Cancel', 'btn-secondary']],
    'called':     [['In Service', 'Start service', 'btn-primary'], ['Cancelled', 'Cancel', 'btn-secondary']],
    'in service': [['Completed', 'Complete', 'btn-primary']]
  };

  function render() {
    var active = items.filter(function (q) { var s = String(q.status).toLowerCase(); return s !== 'completed' && s !== 'cancelled'; });
    document.getElementById('call-next').disabled = !items.some(function (q) { return String(q.status).toLowerCase() === 'waiting'; });
    if (!active.length) { grid.innerHTML = ''; ZP.empty(state, 'Nobody is waiting', 'New patients appear here as soon as they are added to the queue.'); return; }
    state.innerHTML = '';
    grid.innerHTML = active.map(function (q) {
      var s = String(q.status).toLowerCase();
      var btns = (NEXT[s] || []).map(function (n) {
        return '<button class="btn ' + n[2] + ' btn-sm" data-id="' + ZP.esc(q.id) + '" data-status="' + n[0] + '">' + n[1] + '</button>';
      }).join('');
      var who = ZP.pick(q, 'patient_name', 'full_name') || ZP.pick(q, 'patient_number') || ('Patient #' + ZP.pick(q, 'patient_id'));
      return '<article class="card q-card ' + (s === 'called' || s === 'in service' ? 'is-called' : '') + '">' +
        '<div class="q-top"><div class="q-number" aria-label="Queue number">' + ZP.esc(ZP.pick(q, 'queue_number', 'number', 'id')) + '</div>' + ZP.badge(q.status) + '</div>' +
        '<div><div class="q-name">' + ZP.esc(who) + '</div><div class="q-meta">' + ZP.esc(ZP.pick(q, 'department') || 'General') + '</div></div>' +
        '<div class="q-actions">' + btns + '</div></article>';
    }).join('');
  }

  async function load(silent) {
    if (!silent) ZP.loading(state, 'Loading queue…');
    try {
      items = ZP.list(await ZP.api('/api/queue'), ['queue', 'entries', 'data', 'results']);
      ZP.alert(err, ''); render();
      updated.textContent = 'Updated ' + new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch (e) { if (!silent) state.innerHTML = ''; ZP.alert(err, e.message); }
  }

  async function setStatus(id, status, btn) {
    if (btn) btn.disabled = true;
    try {
      await ZP.api('/api/queue/' + encodeURIComponent(id), { method: 'PUT', body: { status: status } });
      ZP.toast('Status changed to ' + status, 'success'); load(true);
    } catch (ex) { ZP.toast(ex.message, 'error'); if (btn) btn.disabled = false; }
  }

  grid.addEventListener('click', function (e) {
    var b = e.target.closest('button[data-status]'); if (!b) return;
    if (b.dataset.status === 'Cancelled' && !window.confirm('Remove this patient from the queue?')) return;
    setStatus(b.dataset.id, b.dataset.status, b);
  });

  document.getElementById('call-next').addEventListener('click', function (e) {
    var first = items.filter(function (q) { return String(q.status).toLowerCase() === 'waiting'; })[0];
    if (first) setStatus(first.id, 'Called', e.currentTarget);
  });
  document.getElementById('refresh').addEventListener('click', function () { load(false); });
  setInterval(function () { if (!document.hidden) load(true); }, 30000);

  if (dlg) {
    ZP.wireDialog(dlg);
    document.getElementById('add-queue').addEventListener('click', async function () {
      form.reset(); ZP.alert(formErr, ''); ZP.openDialog(dlg);
      try {
        var pts = ZP.list(await ZP.api('/api/patients'), ['patients', 'data', 'results']);
        form.patient_id.innerHTML = '<option value="">Select patient…</option>' + pts.map(function (p) {
          return '<option value="' + ZP.esc(p.id) + '">' + ZP.esc(ZP.patientName(p)) + ' (' + ZP.esc(ZP.pick(p, 'patient_number')) + ')</option>';
        }).join('');
      } catch (ex) { ZP.alert(formErr, ex.message); }
    });
    form.addEventListener('submit', async function (e) {
      e.preventDefault(); ZP.alert(formErr, '');
      if (!form.patient_id.value) { ZP.alert(formErr, 'Choose a patient.'); return; }
      var body = { patient_id: Number(form.patient_id.value) || form.patient_id.value };
      if (form.department.value.trim()) body.department = form.department.value.trim();
      var btn = document.getElementById('save-queue'); ZP.busy(btn, true, 'Adding…');
      try {
        await ZP.api('/api/queue', { method: 'POST', body: body });
        dlg.close(); ZP.toast('Patient added to queue', 'success'); load(true);
      } catch (ex) { ZP.alert(formErr, ex.message); }
      ZP.busy(btn, false);
    });
  }
  load(false);
})();
