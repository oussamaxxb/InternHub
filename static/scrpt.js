/* ── switch pages ── */
function showSignup() {
  document.getElementById("container").classList.add("signup-mode");
}
function showLogin() {
  document.getElementById("container").classList.remove("signup-mode");
}

/* ── role tabs ── */
function selRole(btn) {
  btn
    .closest(".rtabs")
    .querySelectorAll(".rtab")
    .forEach((t) => t.classList.remove("active"));
  btn.classList.add("active");
  var roleValue = btn.getAttribute("name");
  document.getElementById("user_role").value = roleValue;
  console.log(
    "الرتبة في الحقل المخفي أصبحت الآن: " +
      document.getElementById("user_role").value,
  );
}

/* ── password visibility ── */
const EYE_OPEN = `<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>`;
const EYE_CLOSED = `<path d="M17.94 17.94A10.07 10.07 0 0112 20c-7 0-11-8-11-8a18.45 18.45 0 015.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/>`;
const vis = {};
function togglePwd(inp, eye) {
  vis[inp] = !vis[inp];
  document.getElementById(inp).type = vis[inp] ? "text" : "password";
  document.getElementById(eye).innerHTML = vis[inp] ? EYE_CLOSED : EYE_OPEN;
}

/* ── password strength ── */
function strength(v) {
  const segs = [1, 2, 3, 4].map((i) => document.getElementById("s" + i));
  segs.forEach((s) => (s.className = "ss"));
  let sc = 0;
  if (v.length >= 8) sc++;
  if (/[A-Z]/.test(v)) sc++;
  if (/[0-9]/.test(v)) sc++;
  if (/[^A-Za-z0-9]/.test(v)) sc++;
  const cls = sc <= 1 ? "weak" : sc <= 2 ? "fair" : "strong";
  for (let i = 0; i < sc; i++) segs[i].classList.add(cls);
}

/* ── buttons ── */
const ARR = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>`;

function doSignIn() {
  const e = document.getElementById("si-email").value.trim();
  const p = document.getElementById("si-pwd").value;
  const b = document.getElementById("si-btn");
  if (!e || !p) {
    b.style.background = "linear-gradient(135deg,#c0392b,#a93226)";
    b.innerHTML = "⚠ Please fill in all fields";
    setTimeout(() => {
      b.style.background = "";
      b.innerHTML = "Sign In " + ARR;
    }, 2200);
    return;
  }
  b.innerHTML = "Verifying…";
  b.style.opacity = ".75";
  setTimeout(() => {
    b.style.opacity = "1";
    b.innerHTML = "Sign In " + ARR;
  }, 1800);
}

function doSignUp() {
  const ok =
    ["su-fn", "su-ln", "su-em", "su-pw"].every((id) =>
      document.getElementById(id).value.trim(),
    ) && document.getElementById("su-t").checked;
  const b = document.getElementById("su-btn");
  if (!ok) {
    b.style.background = "linear-gradient(135deg,#c0392b,#a93226)";
    b.innerHTML = "⚠ Please complete all fields";
    setTimeout(() => {
      b.style.background = "";
      b.innerHTML = "Create Account " + ARR;
    }, 2200);
    return;
  }
  b.innerHTML = "Creating account…";
  b.style.opacity = ".75";
  setTimeout(() => {
    b.style.opacity = "1";
    b.innerHTML = "Create Account " + ARR;
  }, 1800);
}
