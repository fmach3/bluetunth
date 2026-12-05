/* app.js - BlueTunth main page helpers */
function setStatus(id, msg, type) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = msg;
  el.className = `status-bar status-${type}`;
}
