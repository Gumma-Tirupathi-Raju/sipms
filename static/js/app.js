/* SIPMS client-side behaviour: navigation, form validation, live search, charts.
   Plain JavaScript (no libraries). Server-side validation is always repeated. */
(function () {
  'use strict';

  /* ---------- mobile navigation ---------- */
  var toggle = document.querySelector('[data-nav-toggle]');
  var nav = document.getElementById('nav');
  if (toggle && nav) {
    toggle.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      toggle.setAttribute('aria-expanded', String(open));
    });
  }

  /* ---------- confirm before deleting ---------- */
  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      if (!window.confirm(form.getAttribute('data-confirm'))) {
        event.preventDefault();
      }
    });
  });

  /* ---------- client-side form validation ---------- */
  function showError(input, message) {
    var slot = input.form.querySelector('[data-error-for="' + input.name + '"]');
    if (slot) { slot.textContent = message; }
  }

  function checkForm(form) {
    var valid = true;
    var pw = form.querySelector('input[name="password"]');
    var confirm = form.querySelector('input[name="confirm"]');
    if (pw && confirm) {
      confirm.setCustomValidity(pw.value === confirm.value ? '' : 'Passwords do not match.');
    }
    var start = form.querySelector('input[name="start_date"]');
    var end = form.querySelector('input[name="end_date"]');
    if (start && end) {
      end.setCustomValidity(start.value && end.value && end.value < start.value
        ? 'End date cannot be before the start date.' : '');
    }
    form.querySelectorAll('input, select, textarea').forEach(function (el) {
      if (!el.name || el.type === 'hidden') { return; }
      el.classList.add('touched');
      if (!el.checkValidity()) {
        valid = false;
        showError(el, el.validationMessage);
      } else {
        showError(el, '');
      }
    });
    return valid;
  }

  document.querySelectorAll('form[data-validate]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      if (!checkForm(form)) { event.preventDefault(); }
    });
    form.addEventListener('input', function (event) {
      if (event.target.classList.contains('touched')) { checkForm(form); }
    });
  });

  /* ---------- password strength meter (registration page) ---------- */
  var meter = document.getElementById('strength');
  var pwInput = document.getElementById('password');
  if (meter && pwInput) {
    pwInput.addEventListener('input', function () {
      var v = pwInput.value;
      var score = 0;
      if (v.length >= 8) { score++; }
      if (/[a-z]/.test(v) && /[A-Z]/.test(v)) { score++; }
      if (/\d/.test(v)) { score++; }
      if (/[^A-Za-z0-9]/.test(v)) { score++; }
      meter.hidden = v.length === 0;
      meter.value = score;
    });
  }

  /* ---------- coordinator: live student search (fetch + JSON API) ---------- */
  var body = document.getElementById('students-body');
  var search = document.getElementById('search');
  var dept = document.getElementById('department');
  var count = document.getElementById('result-count');
  if (body && search && dept) {
    var timer = null;
    var base = body.getAttribute('data-detail-url');

    var cell = function (row, text) {
      var td = document.createElement('td');
      td.textContent = text;
      row.appendChild(td);
    };

    var render = function (students) {
      body.textContent = '';
      students.forEach(function (s) {
        var tr = document.createElement('tr');
        [s.reg_no, s.name, s.email, s.department, s.year,
         s.internships, s.projects, s.skills].forEach(function (v) { cell(tr, v); });
        var td = document.createElement('td');
        var a = document.createElement('a');
        a.className = 'btn btn-small btn-ghost';
        a.textContent = 'View';
        a.href = base + '/' + encodeURIComponent(s.id);
        td.appendChild(a);
        tr.appendChild(td);
        body.appendChild(tr);
      });
      if (count) { count.textContent = students.length + ' student(s)'; }
    };

    var load = function () {
      var params = new URLSearchParams({ q: search.value, department: dept.value });
      fetch('/api/students?' + params.toString(), { headers: { 'Accept': 'application/json' } })
        .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
        .then(render)
        .catch(function () { if (count) { count.textContent = 'Could not load students.'; } });
    };

    search.addEventListener('input', function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(load, 250);
    });
    dept.addEventListener('change', load);
    var filterForm = document.getElementById('student-filter');
    if (filterForm) {
      filterForm.addEventListener('submit', function (e) { e.preventDefault(); load(); });
    }
  }

  /* ---------- coordinator: bar charts drawn on <canvas> ---------- */
  function drawBars(canvas, data) {
    var entries = Object.keys(data).map(function (k) { return [k, data[k]]; })
      .sort(function (a, b) { return b[1] - a[1] || a[0].localeCompare(b[0]); });
    var ctx = canvas.getContext('2d');
    var w = canvas.width, h = canvas.height;
    var css = getComputedStyle(document.documentElement);
    var color = css.getPropertyValue('--primary').trim() || '#1f3a8a';
    var text = css.getPropertyValue('--text').trim() || '#1b2333';
    var muted = css.getPropertyValue('--muted').trim() || '#5b667a';
    ctx.clearRect(0, 0, w, h);
    if (!entries.length) {
      ctx.fillStyle = muted; ctx.font = '14px sans-serif';
      ctx.fillText('No data yet', 10, 24);
      return;
    }
    var max = Math.max.apply(null, entries.map(function (e) { return e[1]; }));
    var rowH = Math.min(38, (h - 10) / entries.length);
    var labelW = 190, barMax = w - labelW - 50;
    ctx.font = '13px sans-serif';
    entries.forEach(function (e, i) {
      var y = 8 + i * rowH;
      var label = e[0].length > 26 ? e[0].slice(0, 25) + '…' : e[0];
      ctx.fillStyle = text; ctx.textBaseline = 'middle';
      ctx.fillText(label, 4, y + rowH / 2 - 3);
      var bw = Math.max(3, barMax * e[1] / max);
      ctx.fillStyle = color;
      ctx.fillRect(labelW, y + 4, bw, rowH - 14);
      ctx.fillStyle = text;
      ctx.fillText(String(e[1]), labelW + bw + 8, y + rowH / 2 - 3);
    });
  }

  var charts = document.querySelectorAll('canvas[data-chart-source]');
  if (charts.length) {
    fetch('/api/stats', { headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function (stats) {
        charts.forEach(function (c) {
          drawBars(c, stats[c.getAttribute('data-chart-source')] || {});
        });
      })
      .catch(function () { /* charts simply stay empty */ });
  }
})();
