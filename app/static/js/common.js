/* ZahanatiPulse – shared helpers (loaded on every page that extends base.html) */
(function () {
  'use strict';
  var ZP = window.ZP = {};

  ZP.esc = function (v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };

  // Calls the existing API. Redirects to /login on 401, throws Error(message) otherwise.
  ZP.api = async function (url, options) {
    options = options || {};
    var init = { method: options.method || 'GET', credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (options.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(options.body);
    }
    var res;
    try { res = await fetch(url, init); }
    catch (_) { throw new Error('Could not reach the server. Check your connection and try again.'); }
    var data = null;
    try { data = await res.json(); } catch (_) {}
    if (res.status === 401) { window.location.href = '/login'; throw new Error('Your session has ended. Sign in again.'); }
    if (res.status === 403) throw new Error((data && (data.error || data.message)) || 'You do not have permission to do that.');
    if (!res.ok) throw new Error((data && (data.error || data.message)) || 'Something went wrong (error ' + res.status + ').');
    return data;
  };

  // Accepts [..] or { key: [..] } and returns an array.
  ZP.list = function (data, keys) {
    if (Array.isArray(data)) return data;
    if (data && typeof data === 'object') {
      keys = keys || [];
      for (var i = 0; i < keys.length; i++) if (Array.isArray(data[keys[i]])) return data[keys[i]];
    }
    return [];
  };

  ZP.pick = function (obj) {
    for (var i = 1; i < arguments.length; i++) {
      var v = obj[arguments[i]];
      if (v !== undefined && v !== null && v !== '') return v;
    }
    return '';
  };

  ZP.patientName = function (p) {
    var full = ZP.pick(p, 'full_name', 'patient_name', 'name');
    return full || [p.first_name, p.last_name].filter(Boolean).join(' ') || '—';
  };

  ZP.fmtDate = function (v) {
    if (!v) return '—';
    var d = new Date(String(v).length <= 10 ? v + 'T00:00:00' : v);
    return isNaN(d) ? ZP.esc(v) : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
  };
  ZP.fmtTime = function (v) { return v ? String(v).slice(0, 5) : '—'; };

  // Status colours match the statuses the backend supports.
  var STATUS = {
    'scheduled': 'info', 'completed': 'success', 'cancelled': 'danger',
    'waiting': 'warning', 'called': 'info', 'in service': 'success',
    'active': 'success', 'inactive': 'neutral'
  };
  ZP.badge = function (status) {
    var cls = STATUS[String(status || '').toLowerCase()] || 'neutral';
    return '<span class="badge badge-' + cls + '">' + ZP.esc(status || '—') + '</span>';
  };

  ZP.toast = function (msg, type) {
    var host = document.getElementById('toast-host');
    if (!host) return;
    var t = document.createElement('div');
    t.className = 'toast toast-' + (type || 'info');
    t.textContent = msg;
    host.appendChild(t);
    setTimeout(function () { t.remove(); }, 4000);
  };

  ZP.alert = function (el, msg) {
    if (!el) return;
    if (!msg) { el.hidden = true; el.textContent = ''; return; }
    el.textContent = msg; el.hidden = false;
  };

  ZP.loading = function (el, text) { el.innerHTML = '<div class="loading"><span class="spinner"></span>' + ZP.esc(text || 'Loading…') + '</div>'; };
  ZP.empty = function (el, title, text) { el.innerHTML = '<div class="empty"><strong>' + ZP.esc(title) + '</strong>' + ZP.esc(text || '') + '</div>'; };

  ZP.debounce = function (fn, ms) { var t; return function () { var a = arguments, c = this; clearTimeout(t); t = setTimeout(function () { fn.apply(c, a); }, ms || 300); }; };

  ZP.busy = function (btn, on, label) {
    if (!btn) return;
    if (on) { btn.dataset.label = btn.textContent; btn.textContent = label || 'Saving…'; btn.disabled = true; }
    else { btn.textContent = btn.dataset.label || btn.textContent; btn.disabled = false; }
  };

  ZP.openDialog = function (dlg) { if (dlg && !dlg.open) dlg.showModal(); };
  ZP.wireDialog = function (dlg) {
    if (!dlg) return;
    dlg.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', function () { dlg.close(); }); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  };

  // Mobile menu + sign out
  var body = document.body;
  var menuBtn = document.getElementById('menu-btn');
  function setNav(open) { body.classList.toggle('nav-open', open); if (menuBtn) menuBtn.setAttribute('aria-expanded', String(open)); }
  if (menuBtn) menuBtn.addEventListener('click', function () { setNav(!body.classList.contains('nav-open')); });
  var backdrop = document.getElementById('backdrop');
  if (backdrop) backdrop.addEventListener('click', function () { setNav(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setNav(false); });

  var logout = document.getElementById('logout-btn');
  if (logout) logout.addEventListener('click', async function () {
    try { await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' }); } catch (_) {}
    window.location.href = '/login';
  });
})();
