document.addEventListener('DOMContentLoaded', () => {
  initSidebar();
  initCharts();
  initGlobalSearch();
});

function initSidebar() {
  const toggle = document.getElementById('menuToggle');
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebarOverlay');

  if (!toggle || !sidebar) return;

  const close = () => {
    sidebar.classList.remove('open');
    overlay?.classList.remove('open');
    document.body.style.overflow = '';
  };

  toggle.addEventListener('click', () => {
    sidebar.classList.toggle('open');
    overlay?.classList.toggle('open');
    document.body.style.overflow = sidebar.classList.contains('open') ? 'hidden' : '';
  });

  overlay?.addEventListener('click', close);
  sidebar.querySelectorAll('.nav-link').forEach(link => {
    link.addEventListener('click', () => {
      if (window.innerWidth <= 768) close();
    });
  });
}

function initCharts() {
  document.querySelectorAll('.chart-bar').forEach(bar => {
    const w = bar.dataset.width || '0';
    bar.style.width = '0%';
    requestAnimationFrame(() => {
      setTimeout(() => { bar.style.width = w + '%'; }, 100);
    });
  });
}

function initGlobalSearch() {
  const input = document.getElementById('globalSearch');
  if (!input) return;
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter') {
      const q = input.value.trim();
      window.location.href = q ? `/shipments?q=${encodeURIComponent(q)}` : '/shipments';
    }
  });
}

function trackPackage() {
  const num = document.getElementById('trackingInput')?.value.trim();
  const el = document.getElementById('trackResult');
  if (!el) return;

  if (!num) {
    el.innerHTML = '<div class="empty-state"><p>Enter a tracking number.</p></div>';
    return;
  }

  el.innerHTML = '<div class="empty-state"><p>Loading shipment data…</p></div>';

  fetch('/api/track/' + encodeURIComponent(num))
    .then(res => res.json().then(data => ({ ok: res.ok, data })))
    .then(({ ok, data }) => {
      if (!ok) {
        el.innerHTML = `<div class="card"><div class="card-body empty-state"><p>${data.detail || 'Tracking number not found.'}</p></div></div>`;
        return;
      }
      el.innerHTML = renderTrackResult(data);
      initProgressTracker(data.status);
    })
    .catch(() => {
      el.innerHTML = '<div class="card"><div class="card-body empty-state"><p>Could not load tracking info.</p></div></div>';
    });
}

const STATUS_ORDER = ['pending', 'picked_up', 'in_transit', 'out_for_delivery', 'delivered'];

function initProgressTracker(currentStatus) {
  const idx = STATUS_ORDER.indexOf(currentStatus);
  document.querySelectorAll('.progress-step').forEach((step, i) => {
    step.classList.remove('done', 'current');
    if (i < idx) step.classList.add('done');
    if (i === idx) step.classList.add('current');
    if (currentStatus === 'cancelled') step.classList.remove('done', 'current');
  });
}

function renderTrackResult(data) {
  const steps = STATUS_ORDER.map(s =>
    `<div class="progress-step" data-status="${s}"><div class="progress-dot">${s === 'delivered' ? '✓' : ''}</div><span>${s.replace(/_/g, ' ')}</span></div>`
  ).join('');

  let history = '';
  if (data.history?.length) {
    history = '<div class="timeline">' + data.history.map(h =>
      `<div class="timeline-item"><strong>${h.status.replace(/_/g, ' ')}</strong>${h.notes ? ' — ' + h.notes : ''}<div class="time">${new Date(h.created_at).toLocaleString()}${h.sms_sent ? ' · 📱 SMS sent' : ''}</div></div>`
    ).join('') + '</div>';
  }

  return `
    <div class="card" style="margin-top:1.5rem">
      <div class="card-header">
        <h3>${data.tracking_number}</h3>
        <span class="badge ${data.status}">${data.status.replace(/_/g, ' ')}</span>
      </div>
      <div class="card-body">
        <div class="progress-tracker">${steps}</div>
        <div class="info-list">
          <div class="info-item"><span class="key">Route</span><span class="val">${data.origin} → ${data.destination}</span></div>
          <div class="info-item"><span class="key">Sender</span><span class="val">${data.sender_name} (${data.sender_phone})</span></div>
          <div class="info-item"><span class="key">Receiver</span><span class="val">${data.receiver_name} (${data.receiver_phone})</span></div>
          <div class="info-item"><span class="key">Weight</span><span class="val">${data.weight_kg} kg</span></div>
          ${data.driver_name ? `<div class="info-item"><span class="key">Driver</span><span class="val">${data.driver_name}</span></div>` : ''}
        </div>
        ${history ? '<h4 style="margin:1.25rem 0 0.75rem;font-size:0.85rem;color:var(--text-muted)">Shipment History</h4>' + history : ''}
      </div>
    </div>`;
}
