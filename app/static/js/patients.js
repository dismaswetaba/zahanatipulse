/* ZahanatiPulse – patients: search, list, register */
(function () {
  var rows = document.getElementById('rows');
  var state = document.getElementById('state');
  var err = document.getElementById('page-error');
  var search = document.getElementById('search');
  var dlg = document.getElementById('patient-dialog');
  var form = document.getElementById('patient-form');
  var formErr = document.getElementById('form-error');

  async function load(q) {
    ZP.loading(state, 'Loading patients…'); rows.innerHTML = '';
    try {
      var url = '/api/patients' + (q ? '?search=' + encodeURIComponent(q) : '');
      var list = ZP.list(await ZP.api(url), ['patients', 'data', 'results']);
      ZP.alert(err, '');
      if (!list.length) {
        ZP.empty(state, q ? 'No patients match your search' : 'No patients yet', q ? 'Check the spelling or try the patient number.' : 'Register the first patient to get started.');
        return;
      }
      state.innerHTML = '';
      rows.innerHTML = list.map(function (p) {
        return '<tr><td><strong>' + ZP.esc(ZP.pick(p, 'patient_number', 'patient_no')) + '</strong></td>' +
          '<td>' + ZP.esc(ZP.patientName(p)) + '</td>' +
          '<td>' + ZP.esc(ZP.pick(p, 'gender', 'sex') || '—') + '</td>' +
          '<td>' + ZP.fmtDate(ZP.pick(p, 'date_of_birth', 'dob')) + '</td>' +
          '<td>' + ZP.esc(ZP.pick(p, 'phone', 'phone_number') || '—') + '</td></tr>';
      }).join('');
    } catch (e) {
      state.innerHTML = ''; ZP.alert(err, e.message);
    }
  }

  search.addEventListener('input', ZP.debounce(function () { load(search.value.trim()); }, 350));

  if (dlg) {
    ZP.wireDialog(dlg);
    document.getElementById('new-patient').addEventListener('click', function () {
      form.reset(); ZP.alert(formErr, ''); ZP.openDialog(dlg); form.first_name.focus();
    });
    form.addEventListener('submit', async function (e) {
      e.preventDefault();
      ZP.alert(formErr, '');
      var body = {
        first_name: form.first_name.value.trim(), last_name: form.last_name.value.trim(),
        date_of_birth: form.date_of_birth.value, gender: form.gender.value, phone: form.phone.value.trim()
      };
      if (!body.first_name || !body.last_name || !body.date_of_birth || !body.gender) {
        ZP.alert(formErr, 'Enter first name, last name, date of birth and gender.'); return;
      }
      var btn = document.getElementById('save-patient');
      ZP.busy(btn, true, 'Registering…');
      try {
        await ZP.api('/api/patients', { method: 'POST', body: body });
        dlg.close(); ZP.toast('Patient registered', 'success'); load(search.value.trim());
      } catch (ex) { ZP.alert(formErr, ex.message); }
      ZP.busy(btn, false);
    });
  }
  load('');
})();
