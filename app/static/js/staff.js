/* ZahanatiPulse – staff list (facility-scoped by the backend; view only) */
(function () {
  var rows = document.getElementById('rows');
  var state = document.getElementById('state');
  var err = document.getElementById('page-error');

  function roleBadge(r) {
    var cls = { admin: 'badge-info', receptionist: 'badge-neutral', clinician: 'badge-success', pharmacist: 'badge-warning' }[String(r).toLowerCase()] || 'badge-neutral';
    return '<span class="badge ' + cls + '" style="text-transform:capitalize">' + ZP.esc(r || '—') + '</span>';
  }

  async function load() {
    ZP.loading(state, 'Loading staff…');
    try {
      var list = ZP.list(await ZP.api('/api/staff'), ['staff', 'users', 'data', 'results']);
      ZP.alert(err, '');
      if (!list.length) { ZP.empty(state, 'No staff found', 'Staff accounts for this facility will appear here.'); return; }
      state.innerHTML = '';
      rows.innerHTML = list.map(function (u) {
        var active = u.is_active === undefined && u.active === undefined ? null : (u.is_active !== undefined ? u.is_active : u.active);
        var status = active === null ? '<span class="muted">—</span>' : ZP.badge(active ? 'Active' : 'Inactive');
        return '<tr><td><strong>' + ZP.esc(ZP.pick(u, 'full_name', 'name') || '—') + '</strong></td>' +
          '<td>' + ZP.esc(ZP.pick(u, 'username', 'email') || '—') + '</td><td>' + roleBadge(u.role) + '</td><td>' + status + '</td></tr>';
      }).join('');
    } catch (e) { state.innerHTML = ''; ZP.alert(err, e.message); }
  }
  load();
})();
