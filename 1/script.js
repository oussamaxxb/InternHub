  function selectRole(btn) {
    document.querySelectorAll('.role-tab').forEach(t => t.classList.remove('active'));
    btn.classList.add('active');
  }

  let pwdVisible = false;
  function togglePwd() {
    pwdVisible = !pwdVisible;
    document.getElementById('password').type = pwdVisible ? 'text' : 'password';
    document.getElementById('eyeIcon').innerHTML = pwdVisible
      ? `<path d="M17.94 17.94A10.07 10.07 0 0112 20c-7 0-11-8-11-8a18.45 18.45 0 015.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/>`
      : `<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>`;
  }

  function handleLogin() {
    const email = document.getElementById('email').value.trim();
    const pwd   = document.getElementById('password').value;
    const btn   = document.getElementById('loginBtn');
    const arrow = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>`;
    if (!email || !pwd) {
      btn.style.background = 'linear-gradient(135deg,#c0392b,#a93226)';
      btn.innerHTML = '⚠ Please fill in all fields';
      setTimeout(() => { btn.style.background = ''; btn.innerHTML = 'Sign In ' + arrow; }, 2000);
      return;
    }
    btn.innerHTML = 'Verifying…';
    btn.style.opacity = '.75';
    setTimeout(() => { btn.style.opacity = '1'; btn.innerHTML = 'Sign In ' + arrow; }, 1800);
  }