(() => {
  const root = document.documentElement;
  const button = document.querySelector('#theme-toggle');
  function apply(theme) {
    root.dataset.theme = theme;
    root.style.colorScheme = theme;
    button.querySelector('.theme-icon').textContent = theme === 'dark' ? '🌥' : '☀';
    button.querySelector('.theme-label').textContent = theme === 'dark' ? 'Modo oscuro' : 'Modo claro';
    button.setAttribute('aria-label', theme === 'dark' ? 'Activar modo claro' : 'Activar modo oscuro');
    button.setAttribute('aria-pressed', String(theme === 'dark'));
  }
  apply(root.dataset.theme === 'dark' ? 'dark' : 'light');
  button.addEventListener('click', () => {
    const theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('oribay-theme', theme); } catch (e) { /* Storage may be disabled. */ }
    apply(theme);
  });
})();
