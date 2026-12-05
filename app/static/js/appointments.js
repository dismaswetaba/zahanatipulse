/* ZahanatiPulse – appointments: list, filter, book, update status */
(function () {
  var rows = document.getElementById('rows');
  var state = document.getElementById('state');
  var err = document.getElementById('page-error');
  var search = document.getElementById('search');
  var statusSel = document.getElementById('status-filter');
  var dlg = document.getElementById('appt-dialog');
  var form = document.getElementById('appt-form');
  var formErr = document.getElementById('form-error');
  var canBook = !!dlg;
  var all = [];

  function render() {
    var q = search.value.trim().toLowerCase(), st = statusSel.value;
    var list = all.filter(function (a) {
      var hay = (ZP.pick(a, 'patient_name', 'full_name') + ' ' + ZP.pick(a, 'service') + ' ' + ZP.pick(a, 'patient_number')).toLowerCase();
      return (!q || hay.indexOf(q) > -1) && (!st || String(a.status).toLowerCase() === st.toLowerCase());
    });
    if (!list.length) { rows.innerHTML = ''; ZP.empty(state, all.length ? 'No appointments match' : 'No upcoming appointments', all.length ? 'Change the search or status filter.' : 'Book an appointment to see it here.'); return; }
    state.innerHTML = '';
    rows.innerHTML = list.map(function (a) {
      var scheduled = String(a.status).toLowerCase() === 'scheduled';
      var who = ZP.pick(a, 'patient_name', 'full_name') || ZP.pick(a, 'patient_number') || ('Patient #' + ZP.pick(a, 'patient_id'));
      var acts = scheduled
        ? '<button class="btn btn-secondary btn-sm" data-act="Completed" data-id="' + ZP.esc(a.id) + '">Mark completed</button>' +
          '<button class="btn btn-secondary btn-sm" data-act="Cancelled" data-id="' + ZP.esc(a.id) + '">Cancel</button>'
        : '';
      return '<tr><td>' + ZP.fmtDate(ZP.pick(a, 'date', 'appointment_date')) + '</td>' +
        '<td>' + ZP.esc(ZP.fmtTime(ZP.pick(a, 'time', 'appointment_time'))) + '</td>' +
        '<td>' + ZP.esc(who) + '</td><td>' + ZP.esc(ZP.pick(a, 'service') || '—') + '</td>' +
        '<td>' + ZP.badge(a.status) + '</td><td class="actions">' + acts + '</td></tr>';
    }).join('');
  }

  async function load() {
    ZP.loading(state, 'Loading appointments…'); rows.innerHTML = '';
    try {
      all = ZP.list(await ZP.api('/api/appointments'), ['appointments', 'data', 'results']);
      ZP.alert(err, ''); render();
    } catch (e) { state.innerHTML = ''; ZP.alert(err, e.message); }
  }

  rows.addEventListener('click', async function (e) {
    var b = e.target.closest('button[data-act]'); if (!b) return;
    var act = b.dataset.act;
    if (act === 'Cancelled' && !window.confirm('Cancel this appointment? This cannot be undone.')) return;
    b.disabled = true;
    try {
      await ZP.api('/api/appointments/' + encodeURIComponent(b.dataset.id), { method: 'PUT', body: { status: act } });
      ZP.toast('Appointment ' + act.toLowerCase(), 'success'); load();
    } catch (ex) { ZP.toast(ex.message, 'error'); b.disabled = false; }
  });

  search.addEventListener('input', ZP.debounce(render, 200));
  statusSel.addEventListener('change', render);

  if (canBook) {
    ZP.wireDialog(dlg);
    var today = new Date(); today.setMinutes(today.getMinutes() - today.getTimezoneOffset());
    form.date.min = today.toISOString().slice(0, 10);

    document.getElementById('new-appt').addEventListener('click', async function () {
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
      var body = { patient_id: Number(form.patient_id.value) || form.patient_id.value, date: form.date.value, time: form.time.value, service: form.service.value.trim() };
      if (!form.patient_id.value || !body.date || !body.time || !body.service) { ZP.alert(formErr, 'Choose a patient and enter the date, time and service.'); return; }
      var btn = document.getElementById('save-appt'); ZP.busy(btn, true, 'Booking…');
      try {
        await ZP.api('/api/appointments', { method: 'POST', body: body });
        dlg.close(); ZP.toast('Appointment booked', 'success'); load();
      } catch (ex) { ZP.alert(formErr, ex.message); }
      ZP.busy(btn, false);
    });
  }
  load();
})();
