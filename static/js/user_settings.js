/* Uses the same theme controller as the sidebar; no separate preference. */
(function () {
  'use strict';
  var options = document.querySelectorAll('input[name="display_theme"]');
  var status = document.getElementById('themeStatus');
  function sync() {
    var dark = document.documentElement.classList.contains('dark-mode');
    options.forEach(function (option) { option.checked = option.value === (dark ? 'dark' : 'light'); });
  }
  options.forEach(function (option) {
    option.addEventListener('change', function () {
      var saved = window.FinanceeTheme.set(option.value);
      status.textContent = saved ? gettext('Theme saved.') : gettext('Theme changed. Browser storage is unavailable, so this choice lasts for this page only.');
      sync();
    });
  });
  window.addEventListener('financee:theme-change', sync);
  sync();
})();
