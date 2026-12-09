// Applies the saved theme before the page paints, so there is no flash of the wrong colours.
(function () {
  var mode;
  try { mode = JSON.parse(localStorage.getItem('orange-dots-prefs') || '{}').theme; } catch (e) {}
  if (mode === 'light' || mode === 'dark') document.documentElement.dataset.theme = mode;
})();
