const form = document.querySelector('#settings');
const toggle = document.querySelector('#rename');
const message = document.querySelector('#message');
const nameInput = document.querySelector('#name');

toggle.onclick = () => {
  form.hidden = !form.hidden;
  toggle.setAttribute('aria-expanded', String(!form.hidden));
  toggle.textContent = form.hidden ? 'Rename instance' : 'Cancel';
  if (!form.hidden) nameInput.focus();
};

async function submit(path, method, payload) {
  const buttons = document.querySelectorAll('button');
  buttons.forEach(b => b.disabled = true);
  try {
    const response = await fetch('/api/v1/' + path, {
      method, headers: {'Content-Type': 'application/json', 'X-Observatory': '1'},
      body: JSON.stringify(payload)
    });
    if (!response.ok) {
      message.textContent = (await response.json()).detail || 'Check failed.';
      return;
    }
    location.reload();
  } catch {
    message.textContent = 'Connection lost. Refresh to check the result before retrying.';
  } finally {
    buttons.forEach(b => b.disabled = false);
  }
}

form.onsubmit = event => {
  event.preventDefault();
  submit('settings', 'PUT', {instance_name: nameInput.value});
};
document.querySelector('#check').onclick = () => submit('checks', 'POST');

const run = document.querySelector('#examples');
const results = document.querySelector('#results');
async function api(path, options) {
  const res = await fetch('/api/v1/' + path, options);
  if (!res.ok) throw Error('Request failed');
  return res.json();
}
run.onclick = async () => {
  run.disabled = true;
  results.textContent = 'Checking the queue…';
  try {
    const {jobs} = await api('examples', {method: 'POST', headers: {'X-Observatory':'1'}});
    for (let n = 0; n < 20; n++) {
      const {sandbox:q} = await api('status');
      document.querySelector('#totals').textContent =
        `${q.queued + q.running} pending · ${q.records} records · ${q.reviews} for review`;
      if (!q.queued && !q.running) break;
      await new Promise(resolve => setTimeout(resolve, 500));
    }
    const items = await Promise.all(jobs.map(id => api('jobs/' + id)));
    const expected = 'KEEP KEEP KEEP KEEP SEED KEEP KEEP SEED PROTECT PROTECT PASS PASS PASS PASS REVIEW KEEP REVIEW PASS'.split(' ');
    const matches = items.filter((j, i) => j.decision === expected[i]).length;
    const counts = [...new Set(expected)].map(d => items.filter(j => j.decision === d).length + ' ' + d);
    results.textContent = matches + '/18 matched · ' + counts.join(' · ');
  } catch {
    results.textContent = 'Could not verify the cases. Check the service and retry.';
  } finally {
    run.disabled = false;
  }
};
