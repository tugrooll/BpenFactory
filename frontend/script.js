const $ = id => document.getElementById(id);
let lastStatus = null;
let activeQualityFilter = 'ALL';
let authMode = 'login';
let currentUser = {username:'Guest', role:'GUEST'};
const machineNames = [
  ['M-BARREL','Barrel Molding'], ['M-CAP','Cap Molding'],
  ['M-INK','Ink Refill Production'], ['M-TIP','Tip Manufacturing'],
  ['M-QC','Component Quality Control'], ['M-ASM','Assembly Robot'],
  ['M-FINAL','AI Final Inspection'], ['M-PACK','Packaging Machine']
];
const stationLabels = [
  ['BARREL','Plastic body molding'], ['CAP','Cap molding'],
  ['INK REFILL','Ink cartridge filling'], ['TIP','Ballpoint tip fitting'],
  ['COMPONENT QC','Part inspection'], ['ASSEMBLY','Robot assembly'],
  ['AI INSPECTION','Camera inspection'], ['PACKAGING','Boxing / dispatch']
];

async function api(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}
function machineOptions() { return machineNames.map(([id, name]) => `<option value="${id}">${name}</option>`).join(''); }
function init() {
  $('fault-machine').innerHTML = machineOptions();
  $('maintenance-machine').innerHTML = machineOptions();
  document.querySelectorAll('.tab').forEach(button => button.addEventListener('click', () => {
    document.querySelectorAll('.tab,.page').forEach(node => node.classList.remove('active'));
    button.classList.add('active'); $(button.dataset.tab).classList.add('active'); refreshActivePage();
  }));
  document.querySelectorAll('.filter').forEach(button => button.addEventListener('click', () => {
    activeQualityFilter = button.dataset.quality;
    document.querySelectorAll('.filter').forEach(x => x.classList.toggle('active', x === button)); loadQuality();
  }));
  $('quality-gallery').addEventListener('click', event => {
    const card = event.target.closest('[data-serial]'); if (!card) return;
    const image = event.target.closest('img');
    if (image) { event.stopPropagation(); openImage(image.src, `${card.dataset.serial} · ${image.alt}`); return; }
    showProduct(card.dataset.serial);
  });
  $('quality-gallery').addEventListener('dblclick', event => {
    const img = event.target.closest('img'); if (img) openImage(img.src, img.alt);
  });
  $('login-open').addEventListener('click', () => { setAuthMode('login'); $('login-overlay').classList.add('visible'); });
  $('show-register').addEventListener('click', () => setAuthMode(authMode === 'register' ? 'login' : 'register'));
  $('guest-enter').addEventListener('click', async () => { try { const result = await api('/api/auth/guest',{method:'POST'}); setUser(result.user); } catch(e) { $('login-error').textContent=e.message; } });
  $('refresh-users').addEventListener('click', loadAdminUsers);
  $('logout').addEventListener('click', async () => { await api('/api/auth/guest', {method:'POST'}); setUser({username:'Guest',role:'GUEST'}); });
  $('login-form').addEventListener('submit', async event => {
    event.preventDefault(); $('login-error').textContent = '';
    try { const endpoint = authMode === 'register' ? '/api/auth/register' : '/api/auth/login'; const result = await api(endpoint, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({username:$('login-user').value, password:$('login-pass').value})}); setUser(result.user); }
    catch (error) { $('login-error').textContent = error.message; }
  });
  $('image-modal-close').addEventListener('click', closeImage);
  $('image-modal').addEventListener('click', e => { if (e.target.id === 'image-modal') closeImage(); });
  $('vision-inspect-selected').addEventListener('click', inspectSelectedProduct);
  $('vision-product').addEventListener('change', previewSelectedProduct);
  $('clock').textContent = new Date().toLocaleString();
}
function setAuthMode(mode) {
  authMode = mode;
  $('auth-title').textContent = mode === 'register' ? 'Create your account' : 'Sign in';
  $('auth-submit').textContent = mode === 'register' ? 'Create Guest account' : 'Sign in';
  $('show-register').textContent = mode === 'register' ? 'Back to sign in' : 'Create account';
  $('login-error').textContent = '';
  $('login-pass').value = '';
}
function setUser(user) {
  currentUser = user || {username:'Guest', role:'GUEST'};
  $('login-overlay').classList.remove('visible');
  $('user-chip').textContent = `${currentUser.username} · ${currentUser.role}`;
  $('login-open').hidden = currentUser.role !== 'GUEST';
  $('logout').hidden = currentUser.role === 'GUEST';
  document.querySelectorAll('.admin-only').forEach(el => { el.hidden = currentUser.role !== 'ADMIN'; });
  const canOperate = ['ADMIN','OPERATOR'].includes(currentUser.role);
  document.body.classList.toggle('read-only', !canOperate);
  ['start','stop','reset','trigger-fault','create-maintenance','vision-inspect-selected','auto-failure'].forEach(id => { const el = $(id); if (el) { el.disabled = !canOperate; el.title = canOperate ? '' : 'Sign in as Operator or Admin to use this control.'; } });
  document.querySelectorAll('#maintenance-form input,#maintenance-form select,#maintenance-form button').forEach(el => { el.disabled = !canOperate; });
  if (currentUser.role === 'ADMIN') loadAdminUsers();
}
async function checkSession() {
  try { const result = await api('/api/auth/me'); setUser(result.user); } catch { setUser({username:'Guest',role:'GUEST'}); }
}
async function loadAdminUsers() {
  if (currentUser.role !== 'ADMIN') return;
  try {
    const users = await api('/api/admin/users');
    $('admin-users-table').innerHTML = users.map(u => `<tr><td>${esc(u.username)}</td><td><select data-role-user="${u.id}"><option ${u.role==='GUEST'?'selected':''}>GUEST</option><option ${u.role==='OPERATOR'?'selected':''}>OPERATOR</option><option ${u.role==='ADMIN'?'selected':''}>ADMIN</option></select></td><td>${u.active?'Active':'Disabled'}</td><td>${esc(u.created_at)}</td><td><button class="mini-btn" onclick="saveUserRole(${u.id})">Save role</button> <button class="mini-btn" onclick="toggleUser(${u.id},${u.active?0:1})">${u.active?'Disable':'Enable'}</button> <button class="mini-btn" onclick="resetUserPassword(${u.id})">Reset password</button></td></tr>`).join('');
  } catch (e) { $('admin-users-table').innerHTML = `<tr><td colspan="5">${esc(e.message)}</td></tr>`; }
}
window.saveUserRole = async id => { const role = document.querySelector(`[data-role-user="${id}"]`).value; await api(`/api/admin/users/${id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({role})}); loadAdminUsers(); };
window.toggleUser = async (id,active) => { await api(`/api/admin/users/${id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({active})}); loadAdminUsers(); };
window.resetUserPassword = async id => { const password = prompt('Enter a new password (at least 10 characters):'); if (!password) return; await api(`/api/admin/users/${id}/reset-password`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password})}); alert('Password reset.'); };

function openImage(src, caption) {
  $('image-modal-img').src = src; $('image-modal-caption').textContent = caption || 'Inspection image';
  $('image-modal').classList.add('visible'); $('image-modal').setAttribute('aria-hidden','false');
}
function closeImage() { $('image-modal').classList.remove('visible'); $('image-modal').setAttribute('aria-hidden','true'); }

function stateClass(state) {
  if (state === 'Unscheduled Downtime') return 'fault';
  if (state === 'Scheduled Downtime') return 'scheduled';
  if (state === 'Productive') return 'productive';
  return 'standby';
}
function svgMachine(x, index, machine) {
  const [label, sub] = stationLabels[index];
  const cls = stateClass(machine.state);
  const light = cls === 'fault' ? '#ff657b' : cls === 'scheduled' ? '#f5c45d' : cls === 'productive' ? '#42d392' : '#71839a';
  const icon = [
    '<path d="M-30 20h60v34h-60z M-18 20V4h36v16 M-24 34h48"/>',
    '<path d="M-28 15h56v40h-56z M-18 15V4h36v11 M-20 27h40"/>',
    '<path d="M-24 4h48v50h-48z M-13 12h26v29h-26z M0 12v29"/>',
    '<path d="M-28 12h56v42h-56z M-20 20h40 M0 20v24 M-9 44h18"/>',
    '<circle cx="0" cy="28" r="23"/><circle cx="0" cy="28" r="10"/><path d="M-30 0h60"/>',
    '<path d="M-25 46l12-20 14 4 14-22 M-4 8l15 0 0 15 M-30 50h60"/>',
    '<path d="M-29 5h58v48h-58z M-20 14h40v25h-40z M-12 45h24"/>',
    '<path d="M-28 12h56v42h-56z M-18 12V3h36v9 M-20 25h40 M-16 36h32"/>'
  ][index];
  return `<g transform="translate(${x} 0)">
    <rect class="machine-box ${cls}" x="-65" y="76" width="130" height="166" rx="12"/>
    <rect x="-55" y="88" width="110" height="9" rx="4" fill="#334c65"/>
    <circle cx="48" cy="110" r="6" fill="${light}"/><circle cx="48" cy="110" r="10" fill="${light}" opacity=".12"/>
    <g class="machine-icon" transform="translate(0 154)" stroke="#a9c4df" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none">${icon}</g>
    <text class="machine-label" x="0" y="216">${label}</text>
    <text class="machine-sub" x="0" y="232">${esc(machine.state)}</text>
    <text class="machine-temp" x="0" y="260">${machine.temperature.toFixed(1)} °C</text>
    <path d="M0 242v48" stroke="#60778e" stroke-width="3"/>
    <rect x="-42" y="275" width="84" height="13" rx="4" fill="#283b50"/>
  </g>`;
}
function svgProduct(item) {
  const x = 35 + Math.max(0, Math.min(1, Number(item.x || 0))) * 1320;
  const y = 321;
  const bad = item.quality === 'DEFECTIVE';
  const color = bad ? '#d94b62' : '#2877df';
  const common = `stroke="${bad ? '#ff9aaa' : '#9bc7ff'}" stroke-width="2"`;
  if (item.kind === 'barrel') return `<g transform="translate(${x} ${y})"><rect x="-34" y="-9" width="68" height="18" rx="7" fill="${color}" ${common}/><path d="M-25 -5h42" stroke="#b8d7ff" stroke-width="2"/><text x="0" y="25" class="token-label">BARREL</text></g>`;
  if (item.kind === 'cap') return `<g transform="translate(${x} ${y})"><rect x="-26" y="-10" width="52" height="20" rx="8" fill="${color}" ${common}/><path d="M-18 -7q18 -17 38 0" stroke="#b8d7ff" stroke-width="3" fill="none"/><text x="0" y="25" class="token-label">CAP</text></g>`;
  if (item.kind === 'ink_refill') return `<g transform="translate(${x} ${y})"><rect x="-37" y="-4" width="74" height="8" rx="4" fill="#d9e6f4"/><rect x="-27" y="-3" width="54" height="6" rx="2" fill="#236bd2"/><text x="0" y="25" class="token-label">INK REFILL</text></g>`;
  if (item.kind === 'tip') return `<g transform="translate(${x} ${y})"><path d="M-29 -7h42l18 7 -18 7h-42z" fill="#c5d3e2" stroke="#f2f7fc" stroke-width="1.5"/><circle cx="30" cy="0" r="3" fill="#fff"/><text x="0" y="25" class="token-label">TIP</text></g>`;
  return `<g transform="translate(${x} ${y})"><rect x="-58" y="-9" width="105" height="18" rx="8" fill="${color}" ${common}/><rect x="-51" y="-12" width="25" height="24" rx="7" fill="#164c9b"/><path d="M47 -7l22 7 -22 7z" fill="#cbd7e3"/><rect x="22" y="-16" width="26" height="6" rx="3" fill="${color}"/><circle cx="-60" cy="0" r="4" fill="${bad ? '#ff657b' : '#42d392'}"/><text x="0" y="27" class="token-label">${bad ? 'REJECT' : 'ASSEMBLED PEN'}</text></g>`;
}

function renderFactory(snapshot) {
  const xs = [90, 260, 430, 600, 770, 940, 1110, 1280];
  $('machines-svg').innerHTML = snapshot.machines.map((machine, i) => svgMachine(xs[i], i, machine)).join('');
  $('items-svg').innerHTML = snapshot.items.map(svgProduct).join('');
}
function renderStatus(snapshot) {
  lastStatus = snapshot;
  $('connection').textContent = 'CONNECTED';
  $('line-state').textContent = snapshot.running ? '● RUNNING' : snapshot.machines.some(m => m.state.includes('Downtime')) ? '● MAINTENANCE / FAULT' : '● STANDBY';
  $('line-state').className = 'state-pill ' + (snapshot.running ? 'running' : snapshot.machines.some(m => m.state.includes('Downtime')) ? 'fault-pill' : '');
  $('inspected').textContent = snapshot.inspected;
  $('produced').textContent = snapshot.good_pens;
  $('defective-pens').textContent = snapshot.defective_pens;
  $('oee').textContent = `${snapshot.oee}%`;
  $('availability').textContent = `${snapshot.availability}%`;
  $('performance').textContent = `${snapshot.performance}%`;
  $('quality-rate').textContent = `${snapshot.quality}%`;
  $('target').value = snapshot.target;
  $('progress-text').textContent = `${snapshot.inspected} / ${snapshot.target}`;
  $('progressbar').style.width = `${Math.min(100, snapshot.inspected / Math.max(1, snapshot.target) * 100)}%`;
  $('machine-list').innerHTML = snapshot.machines.map(m => `<div class="machine-row"><div><i class="dot ${stateClass(m.state)}"></i><b>${esc(m.name)}</b></div><b>${m.temperature.toFixed(1)}°C</b><small>${esc(m.state)}${m.fault ? ' · ' + esc(m.fault) : ''}</small></div>`).join('');
  $('maintenance-machines').innerHTML = snapshot.machines.map(m => `<div class="health-row"><div><i class="dot ${stateClass(m.state)}"></i><b>${esc(m.name)}</b><span>${esc(m.state)}</span></div><strong>${m.temperature.toFixed(1)}°C</strong><small>${m.fault ? esc(m.fault) : `Running time: ${Math.round(m.run_seconds)} s`}</small></div>`).join('');
  $('alarms').textContent = snapshot.alarms.length ? '⚠ ' + snapshot.alarms.join(' · ') : '✓ No active alarms';
  $('alarms').className = snapshot.alarms.length ? 'alarmbox danger' : 'alarmbox';
  document.querySelectorAll('.assembly-steps > div').forEach((step, index) => step.classList.toggle('step-active', index === (snapshot.assembly_step || 0)));
  $('buffers').innerHTML = Object.entries(snapshot.buffers).map(([name, count]) => `<div class="buffer"><span>${name.replace('_',' ')}</span><b>${count}</b><small>parts ready</small></div>`).join('');
  $('auto-failure').checked = snapshot.random_failures;
  renderFactory(snapshot);
}
async function refresh() {
  try { renderStatus(await api('/api/status')); }
  catch (error) { $('connection').textContent = 'DISCONNECTED'; }
}

async function loadMaintenance() {
  const [orders, metrics] = await Promise.all([api('/api/maintenance'), api('/api/maintenance/metrics')]);
  $('maintenance-table').innerHTML = orders.map(order => `<tr>
    <td>#${order.id}</td><td>${esc(order.machine_name || order.machine_id)}</td><td>${esc(order.kind)}</td>
    <td>${esc(order.description)}</td><td>${esc(order.priority)}</td>
    <td class="${order.status === 'OPEN' ? 'status-open' : 'status-closed'}">${esc(order.status)}</td>
    <td>${order.downtime_seconds ? `${Number(order.downtime_seconds).toFixed(1)} s` : '—'}</td>
    <td>${order.status === 'OPEN' ? `<button class="mini-btn" onclick="completeOrder(${order.id})">Complete repair</button>` : '—'}</td>
  </tr>`).join('') || '<tr><td colspan="8">No work orders. The machine is waiting for maintenance tasks.</td></tr>';
  $('open-orders').textContent = orders.filter(x => x.status === 'OPEN').length;
  $('mttr').textContent = metrics.mttr_seconds === null ? '—' : `${metrics.mttr_seconds}s`;
  $('mtbf').textContent = metrics.mtbf_seconds === null ? 'Need 2+ failures' : `${metrics.mtbf_seconds}s`;
}
window.completeOrder = async id => {
  try {
    const result = await api(`/api/maintenance/${id}/complete`, {method:'POST'});
    await Promise.all([loadMaintenance(), refresh()]);
    alert(result.message);
  } catch (error) { alert(error.message); }
};

function defectImagePath(product) {
  if (product.quality === 'OK') return '/assets/defects/good_pen.png';
  const reason = (product.defect_reason || '').toLowerCase();
  if (reason.includes('scratch')) return '/assets/defects/surface_scratch.png';
  if (reason.includes('cap') || reason.includes('assembly')) return '/assets/defects/broken_cap.png';
  if (reason.includes('ink') || reason.includes('tip')) return '/assets/defects/ink_leak_bent_tip.png';
  return product.image_path || '/assets/defective_pen.png';
}
async function loadQuality() {
  const [summary, allProducts] = await Promise.all([api('/api/quality/summary'), api('/api/products')]);
  $('q-total').textContent = summary.total; $('q-good').textContent = summary.good; $('q-defective').textContent = summary.defective;
  const filtered = activeQualityFilter === 'ALL' ? allProducts : allProducts.filter(p => p.quality === activeQualityFilter);
  $('quality-gallery').innerHTML = filtered.slice(0, 60).map(p => {
    const good = p.quality === 'OK', image = defectImagePath(p);
    return `<button class="quality-card ${good ? 'good-card' : 'bad-card'}" data-serial="${esc(p.serial)}" type="button" title="Click to inspect ${esc(p.serial)}"><img src="${image}" alt="${esc(p.defect_reason || (good ? 'Defect-free pen' : 'Defective pen'))}"><div class="quality-card-body"><span class="result-tag ${good ? 'tag-good' : 'tag-bad'}">${good ? '✓ PASS / GOOD' : '✕ FAIL / DEFECTIVE'}</span><b>${esc(p.serial)}</b><small>${esc(p.defect_reason || 'No visible defect')}</small><small>Click for full-size photo and genealogy ↗</small></div></button>`;
  }).join('') || '<div class="empty-state">No products in this filter yet. Start the production line.</div>';
  $('quality-table').innerHTML = filtered.slice(0, 200).map(p => `<tr><td>${esc(p.serial)}</td><td class="${p.quality === 'OK' ? 'status-closed' : 'status-open'}">${p.quality === 'OK' ? 'PASS / GOOD' : 'FAIL / DEFECTIVE'}</td><td>${esc(p.defect_reason || '—')}</td><td>${p.inspection_confidence == null ? '—' : `${(Number(p.inspection_confidence)*100).toFixed(1)}%`}</td><td>${p.created_at ? new Date(p.created_at).toLocaleTimeString() : '—'}</td><td><button class="mini-btn" onclick="showProduct('${esc(p.serial)}')">Inspect</button></td></tr>`).join('') || '<tr><td colspan="6">No inspection results yet.</td></tr>';
  const selector = $('vision-product'), previous = selector.value;
  selector.innerHTML = '<option value="">Choose a produced pen…</option>' + allProducts.slice(0,200).map(p => `<option value="${esc(p.serial)}">${p.quality === 'OK' ? '✓ GOOD' : '✕ DEFECTIVE'} · ${esc(p.serial)} · ${esc(p.defect_reason || 'No defect')}</option>`).join('');
  if (allProducts.some(p => p.serial === previous)) selector.value = previous;
  previewSelectedProduct();
}
window.showProduct = async serial => {
  try {
    const p = await api('/api/products/' + encodeURIComponent(serial)); const good = p.quality === 'OK';
    const image = defectImagePath(p);
    $('quality-detail').innerHTML = `<div class="detail-heading"><b>${good ? '✓ GOOD PEN — PASSED' : '✕ DEFECTIVE PEN — REJECTED'}</b><span>${esc(p.serial)}</span></div><div class="detail-content"><img class="zoomable" src="${image}" alt="${esc(p.defect_reason || 'Pen inspection image')}" onclick="openProductImage('${image}','${esc(p.serial)} · ${esc(p.defect_reason || 'GOOD')}')"><div><p><b>Batch:</b> ${esc(p.batch)}</p><p><b>Inspection:</b> ${good ? 'PASS' : 'FAIL'}</p><p><b>Defect:</b> ${esc(p.defect_reason || 'None detected')}</p><p><b>Confidence:</b> ${p.inspection_confidence == null ? '—' : `${(Number(p.inspection_confidence)*100).toFixed(1)}%`}</p><p><b>Method:</b> ${esc(p.inspection_method || 'Simulation')}</p><p><b>Created:</b> ${p.created_at ? new Date(p.created_at).toLocaleString() : '—'}</p><button class="btn green" onclick="selectForVision('${esc(p.serial)}')">Inspect this product in Vision Lab</button></div></div><h4>Component genealogy</h4><div class="component-genealogy">${(p.components || []).map(c => `<div><b>${esc(c.name.replace('_',' '))}</b><span>${esc(c.serial)}</span><small>${esc(c.machine)}</small></div>`).join('') || 'No component records'}</div>`;
    $('quality-detail').scrollIntoView({behavior:'smooth',block:'nearest'});
  } catch (error) { $('quality-detail').textContent = error.message; }
};
window.openProductImage = (src, caption) => openImage(src, caption);
window.selectForVision = serial => { document.querySelector('[data-tab="vision"]').click(); $('vision-product').value = serial; previewSelectedProduct(); };
async function previewSelectedProduct() {
  const serial = $('vision-product').value; if (!serial) { $('vision-selected-preview').textContent = 'Select a product to preview its inspection image.'; return; }
  try { const p = await api('/api/products/' + encodeURIComponent(serial)); const img = defectImagePath(p); $('vision-selected-preview').innerHTML = `<img src="${img}" alt="Selected product inspection image"><div><b>${esc(p.serial)}</b><span class="${p.quality === 'OK' ? 'status-closed' : 'status-open'}">${p.quality === 'OK' ? 'GOOD / PASS' : 'DEFECTIVE / FAIL'}</span><small>${esc(p.defect_reason || 'No defect recorded')}</small></div>`; }
  catch (error) { $('vision-selected-preview').textContent = error.message; }
}
async function inspectSelectedProduct() {
  const serial = $('vision-product').value; if (!serial) { $('vision-result').textContent = 'Choose a product first.'; return; }
  try { const result = await api(`/api/products/${encodeURIComponent(serial)}/vision-inspect`, {method:'POST'}); $('vision-result').innerHTML = `<b class="${result.result === 'PASS' ? 'status-closed' : 'status-open'}">${result.result} · ${esc(result.serial)}</b><br>Factory QC: ${esc(result.factory_quality)}<br>Defect: ${esc(result.defect_reason || 'None')}<br>OpenCV result: ${esc(result.opencv_result || 'N/A')} · feature score: ${esc(result.score ?? 'N/A')}<br><small>${esc(result.notes)}</small>`; await loadVision(); }
  catch (error) { $('vision-result').textContent = error.message; }
};

async function loadMES() {
  const [orders, products, events] = await Promise.all([api('/api/orders'), api('/api/products'), api('/api/events')]);
  $('orders-table').innerHTML = orders.map(o => `<tr><td>${esc(o.order_no)}</td><td>${o.target}</td><td>${o.produced}</td><td>${esc(o.status)}</td><td>${new Date(o.created_at).toLocaleString()}</td></tr>`).join('') || '<tr><td colspan="5">No production orders yet.</td></tr>';
  $('products-table').innerHTML = products.slice(0, 40).map(p => `<tr><td>${esc(p.serial)}</td><td>${esc(p.batch)}</td><td class="${p.quality === 'OK' ? 'status-closed' : 'status-open'}">${esc(p.quality)}</td><td>${esc(p.defect_reason || '—')}</td><td><button class="mini-btn" onclick="traceProduct('${esc(p.serial)}')">View trace</button></td></tr>`).join('') || '<tr><td colspan="5">No products recorded.</td></tr>';
  $('events').innerHTML = events.map(e => `<div class="event"><b>${esc(e.event)}</b><span>${esc(e.machine_id || '')} ${esc(e.serial || e.details || '')} · ${e.ts ? new Date(e.ts).toLocaleTimeString() : ''}</span></div>`).join('') || 'No events recorded.';
}
window.traceProduct = async serial => {
  try {
    const p = await api('/api/products/' + encodeURIComponent(serial));
    $('trace-result').innerHTML = `<b>Product ${esc(p.serial)}</b><p>Quality: <b class="${p.quality === 'OK' ? 'status-closed' : 'status-open'}">${esc(p.quality)}</b> · Defect: ${esc(p.defect_reason || 'None')}</p><div class="component-genealogy">${(p.components || []).map(c => `<div><b>${esc(c.name.replace('_',' '))}</b><span>${esc(c.serial)}</span><small>${esc(c.machine)}</small></div>`).join('')}</div>`;
  } catch (error) { $('trace-result').textContent = error.message; }
};

function drawChart(id, values, label) {
  const canvas = $(id), ctx = canvas.getContext('2d'), w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h); ctx.strokeStyle = '#263b53'; ctx.lineWidth = 1;
  for (let i = 1; i < 5; i++) { ctx.beginPath(); ctx.moveTo(38, i*h/5); ctx.lineTo(w-12, i*h/5); ctx.stroke(); }
  ctx.fillStyle = '#93a7bd'; ctx.font = '12px Arial'; ctx.fillText(label, 12, 18);
  if (!values.length) { ctx.fillText('Waiting for telemetry…', 20, h/2); return; }
  const max = Math.max(1, ...values.map(x => Number(x.v) || 0)) * 1.15;
  ctx.strokeStyle = '#64a6ff'; ctx.lineWidth = 2; ctx.beginPath();
  values.forEach((point, i) => { const px = 38 + i*(w-52)/Math.max(1, values.length-1); const py = h-25-(Number(point.v)/max)*(h-55); i ? ctx.lineTo(px,py) : ctx.moveTo(px,py); });
  ctx.stroke();
}
async function loadAnalytics() {
  const [telemetry, history] = await Promise.all([api('/api/telemetry'), api('/api/e10')]);
  $('telemetry-table').innerHTML = telemetry.slice(0, 40).map(x => `<tr><td>${new Date(x.ts).toLocaleTimeString()}</td><td>${esc(x.machine_id)}</td><td>${esc(x.state)}</td><td>${Number(x.temperature).toFixed(1)}°C</td><td>${x.parts_total}</td></tr>`).join('') || '<tr><td colspan="5">No telemetry yet. Start the line.</td></tr>';
  const grouped = {};
  history.forEach(row => (grouped[row.machine_id] ||= []).push(row));
  $('e10-timeline').innerHTML = Object.entries(grouped).map(([id, rows]) => `<div class="timeline-row"><b>${esc(id)}</b><div class="timeline-bar">${rows.slice(0, 16).reverse().map(row => {
    const cls = row.state === 'Unscheduled Downtime' ? 'Unscheduled' : row.state === 'Scheduled Downtime' ? 'Scheduled' : row.state;
    return `<div title="${esc(row.state)}" class="timeline-seg ${cls}" style="width:${100/Math.min(16, rows.length)}%"></div>`;
  }).join('')}</div></div>`).join('') || 'State transitions will appear after the line starts.';
  const temp = telemetry.filter(x => x.machine_id === 'M-ASM').slice(0, 60).reverse().map(x => ({v:x.temperature}));
  const units = telemetry.filter(x => x.machine_id === 'M-PACK').slice(0, 60).reverse().map(x => ({v:x.parts_total}));
  drawChart('temperature-chart', temp, 'Assembly temperature (°C)');
  drawChart('production-chart', units, 'Inspected pens');
}
async function loadVision() {
  const rows = await api('/api/inspections');
  $('inspection-history').innerHTML = rows.map(x => `<div class="event"><b>${esc(x.component)} · ${esc(x.result)}</b><span>${esc(x.method)} · ${new Date(x.ts).toLocaleString()}</span></div>`).join('') || 'No manual image analysis yet.';
}
async function refreshActivePage() {
  const active = document.querySelector('.page.active')?.id;
  if (active === 'quality') await loadQuality();
  if (active === 'maintenance') await loadMaintenance();
  if (active === 'mes') await loadMES();
  if (active === 'analytics') await loadAnalytics();
  if (active === 'vision') await loadVision();
}

$('start').addEventListener('click', async () => {
  try { await api('/api/start', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({target:$('target').value})}); await refresh(); }
  catch (error) { alert(error.message); }
});
$('stop').addEventListener('click', async () => { await api('/api/stop', {method:'POST'}); refresh(); });
$('reset').addEventListener('click', async () => {
  if (confirm('Reset the current production order counters? Historical records remain in the database.')) {
    await api('/api/reset', {method:'POST'}); await refresh();
  }
});
$('auto-failure').addEventListener('change', async event => {
  try { await api('/api/failure/settings', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({enabled:event.target.checked})}); }
  catch (error) { alert(error.message); }
});
$('trigger-fault').addEventListener('click', async () => {
  try {
    await api('/api/failure/simulate', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({machine_id:$('fault-machine').value, reason:$('fault-reason').value || 'Simulated breakdown'})});
    await Promise.all([refresh(), loadMaintenance()]);
    alert('Fault registered. The production line stopped and a reactive work order was created.');
  } catch (error) { alert(error.message); }
});
$('maintenance-form').addEventListener('submit', async event => {
  event.preventDefault();
  try {
    await api('/api/maintenance', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({machine_id:$('maintenance-machine').value, kind:$('maintenance-kind').value, description:$('maintenance-description').value})});
    $('maintenance-description').value = '';
    await Promise.all([refresh(), loadMaintenance()]);
  } catch (error) { alert(error.message); }
});


init();
checkSession();
refresh();
setInterval(refresh, 800);
setInterval(() => {
  const active = document.querySelector('.page.active')?.id;
  if (active === 'quality') loadQuality();
  if (active === 'maintenance') loadMaintenance();
  if (active === 'mes') loadMES();
  if (active === 'analytics') loadAnalytics();
  if (active === 'vision') loadVision();
}, 3500);
setInterval(() => { $('clock').textContent = new Date().toLocaleString(); }, 1000);
