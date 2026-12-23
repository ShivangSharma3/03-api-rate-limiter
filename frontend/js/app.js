const el = id => document.getElementById(id);
const hints = {
  'sliding-log':'Every accepted request gets its own expiration time.',
  'fixed-window':'The entire quota resets at each window boundary.',
  'sliding-counter':'The previous window contributes a decreasing share of its count.',
  'token-bucket':'Tokens refill steadily up to the burst limit.',
  'leaky-bucket':'A meter drains steadily. Overflow is rejected immediately.'
};
const rows = document.querySelector('tbody');
const dial = document.querySelector('.dial');
let config;
function resetView() {
  el('hint').textContent = hints[el('policy').value];
  el('user').hidden = el('scope').value !== 'user';
  el('remaining').textContent = '—';
  dial.style.setProperty('--fill','0%');
  el('status').textContent = 'Send a request to check the quota.';
}
function lock(active) {
  for (const id of ['single','burst','policy','scope','identity']) el(id).disabled = active;
}
async function run(count) {
  const policy = el('policy').value;
  const scope = el('scope').value;
  const client = scope === 'user' ? el('identity').value.trim() : 'IP';
  if (!/^[a-zA-Z0-9_-]{1,64}$/.test(client)) {
    el('status').textContent = 'Use letters, digits, underscores or hyphens for the user ID.';
    return;
  }
  lock(true);
  try {
    const headers = scope === 'user' ? {'X-User-ID':client} : {};
    for (let index=0; index<count; index++) {
      const res = await fetch('/check/' + policy + '?scope=' + scope, {method:'POST',headers});
      const data = await res.json();
      if (res.status !== 200 && res.status !== 429) throw Error('Request failed · HTTP ' + res.status);
      const retry = data.retry_after_ms ? data.retry_after_ms + ' ms' : '—';
      const label = data.allowed ? '200 Allowed' : '429 Limited';
      const row = rows.insertRow(0);
      for (const value of [new Date().toLocaleTimeString(),policy,client,label,data.remaining,retry]) {
        row.insertCell().textContent = value;
      }
      row.cells[3].className = data.allowed ? 'ok' : 'denied';
      if (rows.rows.length > 100) rows.deleteRow(-1);
      el('empty').hidden = true;
      el('remaining').textContent = data.remaining;
      dial.style.setProperty('--fill',100 * data.remaining / config.limit + '%');
      el('status').textContent = label + (data.allowed ? '' : ' · Retry after ' + retry);
    }
  } catch (error) { el('status').textContent = error.message; }
  finally { lock(false); }
}
el('policy').onchange = el('scope').onchange = el('identity').oninput = resetView;
el('single').onclick = () => run(1);
el('burst').onclick = () => run(6);
el('clear').onclick = () => { rows.replaceChildren(); el('empty').hidden = false; };
resetView();
fetch('/config').then(res => {
  if (!res.ok) throw Error();
  return res.json();
}).then(data => {
  config = data;
  el('config').textContent = data.limit + ' requests per ' + data.window_seconds + ' seconds · ' + data.storage + ' storage';
  lock(false);
}).catch(() => { el('config').textContent = 'Unable to load settings. Refresh to reconnect.'; });
