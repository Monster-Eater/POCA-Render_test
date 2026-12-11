(() => {
  const root = document.documentElement;
  const menu = document.querySelector('#theme-menu');
  const form = menu?.querySelector('form');
  const account = document.querySelector('#account-menu');
  const themes = ['dark', 'light', 'slate'];
  if (!themes.includes(root.dataset.theme)) root.dataset.theme = 'dark';
  if (form && window.fetch) {
    const status = form.querySelector('.theme-status');
    const buttons = [...form.querySelectorAll('button[name="theme"]')];
    let saved = root.dataset.theme;
    let pending = false;
    const mark = value => buttons.forEach(b => b.setAttribute('aria-pressed', String(b.value === value)));
    mark(saved);
    form.addEventListener('submit', async e => {
      const chosen = e.submitter?.value;
      if (!themes.includes(chosen)) return;
      e.preventDefault();
      if (pending) return;
      if (chosen === saved) { menu.open = false; menu.querySelector('summary').focus(); return; }
      pending = true;
      root.dataset.theme = chosen;
      mark(chosen);
      buttons.forEach(b => b.disabled = true);
      status.textContent = 'Saving theme…';
      try {
        const body = new FormData(form);
        body.set('theme', chosen);
        const result = await fetch(form.action, {method:'POST', body, credentials:'same-origin', headers:{Accept:'application/json'}});
        if (!result.ok || result.redirected) throw new Error('Unable to save');
        const data = await result.json();
        if (data.theme !== chosen) throw new Error('Invalid response');
        saved = chosen;
        status.textContent = 'Theme saved.';
        status.classList.add('sr-only');
        if (menu.open) { menu.open = false; menu.querySelector('summary').focus(); }
      } catch (_) {
        root.dataset.theme = saved;
        mark(saved);
        status.textContent = 'Theme could not be saved. Please try again.';
        status.classList.remove('sr-only');
      } finally { pending = false; buttons.forEach(b => b.disabled = false); }
    });
  }
  const menus = [menu, account].filter(Boolean);
  menus.forEach(current => current.addEventListener('toggle', () => {
    if (current.open) menus.forEach(other => { if (other !== current) other.open = false; });
  }));
  document.addEventListener('click', e => menus.forEach(m => { if (!m.contains(e.target)) m.open = false; }));
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') menus.forEach(m => { if (m.open) { m.open = false; m.querySelector('summary').focus(); } });
  });
  const navigationToggle = document.querySelector('.mobile-nav-toggle');
  if (navigationToggle) {
    navigationToggle.hidden = false;
    navigationToggle.addEventListener('click', () => {
      const open = navigationToggle.getAttribute('aria-expanded') === 'true';
      navigationToggle.setAttribute('aria-expanded', String(!open));
    });
    navigationToggle.parentElement.addEventListener('keydown', event => {
      if (event.key === 'Escape' && navigationToggle.getAttribute('aria-expanded') === 'true'
          && navigationToggle.getClientRects().length) {
        navigationToggle.setAttribute('aria-expanded', 'false');
        navigationToggle.focus();
      }
    });
  }
  const show = document.querySelector('[data-show-password]');
  if (show) show.addEventListener('change', () => document.querySelectorAll('.password-form input[autocomplete="current-password"], .password-form input[autocomplete="new-password"]').forEach(input => { input.type = show.checked ? 'text' : 'password'; }));
})();
