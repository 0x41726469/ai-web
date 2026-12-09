(function () {
  try {
    var t = localStorage.getItem('novachat_theme_v1');
    var root = document.documentElement;
    if (t === 'light') {
      root.classList.remove('dark');
    } else {
      root.classList.add('dark');
    }
  } catch {
    // Ignore storage access errors
  }
})();
