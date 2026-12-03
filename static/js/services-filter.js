// Filters the services table by name, tag and institution (no server needed).
(function () {
  var form = document.querySelector('.service-filters');
  if (!form) return;
  var rows = document.querySelectorAll('.services-table tbody tr');
  var empty = document.querySelector('.no-results');
  function value(name) { return form.querySelector('[data-filter="' + name + '"]').value; }
  function apply() {
    var name = value('name').trim().toLowerCase();
    var tag = value('tag');
    var inst = value('institution');
    var shown = 0;
    rows.forEach(function (row) {
      var ok = (!name || row.dataset.name.indexOf(name) !== -1) &&
               (!tag || row.dataset.tags.split('|').indexOf(tag) !== -1) &&
               (!inst || row.dataset.institutions.split('|').indexOf(inst) !== -1);
      row.hidden = !ok;
      if (ok) shown++;
    });
    empty.hidden = shown > 0;
  }
  form.addEventListener('input', apply);
  form.addEventListener('change', apply);
})();
