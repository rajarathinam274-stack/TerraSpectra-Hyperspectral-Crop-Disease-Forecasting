/* TerraSpectra research console — client application.
   Vanilla ES modules, no build step, no third-party requests. */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const state = {
  data: null,
  gates: { filter: 'all', query: '' },
  docs: [],
  docSlug: null,
  scenario: 'valid',
  roi: { date: 0, shape: 1 },
  timeline: null,
  docRequest: 0,
};

/* -------------------------------------------------------------------------
   Utilities
   ------------------------------------------------------------------------- */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[char]));

const fmtBytes = (bytes) => {
  if (bytes === null || bytes === undefined || Number.isNaN(Number(bytes))) return '—';
  const value = Number(bytes);
  const units = ['B', 'kB', 'MB', 'GB', 'TB'];
  let index = 0;
  let scaled = value;
  while (scaled >= 1024 && index < units.length - 1) { scaled /= 1024; index += 1; }
  return `${scaled.toFixed(index === 0 ? 0 : scaled >= 100 ? 0 : 1)} ${units[index]}`;
};

const fmtNumber = (value) => Number(value).toLocaleString('en-GB');
const fmtDate = (yyyymmdd) => {
  const text = String(yyyymmdd);
  if (!/^\d{8}$/.test(text)) return text;
  const date = new Date(`${text.slice(0, 4)}-${text.slice(4, 6)}-${text.slice(6, 8)}T00:00:00Z`);
  return date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' });
};
const shortDate = (yyyymmdd) => {
  const text = String(yyyymmdd);
  if (!/^\d{8}$/.test(text)) return text;
  const date = new Date(`${text.slice(0, 4)}-${text.slice(4, 6)}-${text.slice(6, 8)}T00:00:00Z`);
  return date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', timeZone: 'UTC' });
};

const STATUS_LABELS = { verified: 'Verified', open: 'Open', blocked: 'Blocked' };
const STATUS_VARS = { verified: 'var(--verified)', open: 'var(--open)', blocked: 'var(--blocked)' };

const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

function toast(message, kind = 'ok') {
  const node = document.createElement('div');
  node.className = `toast is-${kind}`;
  node.textContent = message;
  $('#toasts').appendChild(node);
  setTimeout(() => {
    node.style.transition = 'opacity .3s ease, transform .3s ease';
    node.style.opacity = '0';
    node.style.transform = 'translateY(6px)';
    setTimeout(() => node.remove(), 320);
  }, 3200);
}

async function copyText(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    toast(`${label} copied`);
  } catch {
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand('copy');
      toast(`${label} copied`);
    } catch {
      toast('Copy failed — select the value manually', 'error');
    }
    area.remove();
  }
}

function animateCount(node, raw) {
  const target = Number(String(raw).replace(/[^\d.-]/g, ''));
  if (!Number.isFinite(target) || reduceMotion || target > 10000) {
    node.textContent = raw;
    return;
  }
  const decimals = String(raw).includes('.') ? 1 : 0;
  let start = null;
  const duration = 900;
  const step = (timestamp) => {
    if (start === null) start = timestamp;
    const progress = Math.min(1, (timestamp - start) / duration);
    const eased = 1 - (1 - progress) ** 3;
    node.textContent = (target * eased).toFixed(decimals);
    if (progress < 1) requestAnimationFrame(step);
    else node.textContent = raw;
  };
  requestAnimationFrame(step);
}

/* -------------------------------------------------------------------------
   Theme, help, navigation chrome
   ------------------------------------------------------------------------- */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem('ts-theme', theme); } catch { /* storage disabled */ }
}

function initTheme() {
  let stored = null;
  try { stored = localStorage.getItem('ts-theme'); } catch { /* storage disabled */ }
  const preferred = window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  applyTheme(stored || preferred);
  $('#theme-toggle').addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
    applyTheme(next);
    toast(`${next === 'light' ? 'Light' : 'Dark'} theme`);
  });
}

function initHelp() {
  const dialog = $('#help');
  const open = () => { if (!dialog.open) dialog.showModal(); };
  const close = () => { if (dialog.open) dialog.close(); };
  $('#help-toggle').addEventListener('click', open);
  $('#help-close').addEventListener('click', close);
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) close();
  });
  document.addEventListener('keydown', (event) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || '');
    if (event.key === 'Escape' && dialog.open) { close(); return; }
    if (typing) return;
    if (event.key === '?') { event.preventDefault(); open(); }
    if (event.key === 't') { $('#theme-toggle').click(); }
    if (event.key === '/') {
      event.preventDefault();
      const target = $('#docs').getBoundingClientRect().top < window.innerHeight * 0.6
        ? $('#docs-search') : $('#gate-search');
      target?.focus();
      target?.select?.();
    }
    const sections = ['overview', 'evidence', 'dataset', 'timeline', 'roi', 'inference', 'roadmap', 'docs'];
    const index = Number(event.key) - 1;
    if (Number.isInteger(index) && index >= 0 && index < sections.length) {
      document.getElementById(sections[index])?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  });
}

function initChrome() {
  const sections = ['overview', 'evidence', 'dataset', 'timeline', 'roi', 'inference', 'roadmap', 'docs'];
  const links = new Map($$('#nav a').map((link) => [link.dataset.nav, link]));
  const progress = $('#progress');

  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      links.forEach((link) => link.classList.remove('is-active'));
      links.get(entry.target.id)?.classList.add('is-active');
    });
  }, { rootMargin: '-45% 0px -50% 0px', threshold: 0 });

  sections.forEach((id) => {
    const node = document.getElementById(id);
    if (node) observer.observe(node);
  });

  const onScroll = () => {
    const doc = document.documentElement;
    const total = doc.scrollHeight - window.innerHeight;
    progress.style.width = `${total > 0 ? Math.min(100, (window.scrollY / total) * 100) : 0}%`;
  };
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
}

function initHeroCanvas() {
  const canvas = $('#hero-spectrum');
  if (!canvas) return;
  const draw = () => {
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    const width = canvas.clientWidth || 1200;
    const height = canvas.clientHeight || 420;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    const ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    ctx.clearRect(0, 0, width, height);

    const styles = getComputedStyle(document.documentElement);
    const accent = styles.getPropertyValue('--accent').trim() || '#7ce6a6';
    const accent2 = styles.getPropertyValue('--accent-2').trim() || '#cde86a';

    const curve = (t, phase) => {
      const x = t * width;
      const baseline = height * 0.62;
      const wave = Math.sin(t * 7.2 + phase) * 26
        + Math.sin(t * 17 + phase * 1.7) * 11
        + Math.sin(t * 3.1 + phase * 0.6) * 34;
      const envelope = 0.36 + 0.64 * Math.sin(Math.PI * Math.min(1, t * 1.06));
      return [x, baseline - wave * envelope - 46 * envelope];
    };

    const paint = (color, phase, alpha, lineWidth) => {
      ctx.beginPath();
      for (let step = 0; step <= 260; step += 1) {
        const [x, y] = curve(step / 260, phase);
        if (step === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = color;
      ctx.globalAlpha = alpha;
      ctx.lineWidth = lineWidth;
      ctx.stroke();
      ctx.globalAlpha = 1;
    };

    // Soft area under the primary curve.
    const gradient = ctx.createLinearGradient(0, 0, width, 0);
    gradient.addColorStop(0, 'rgba(124, 230, 166, 0)');
    gradient.addColorStop(0.5, 'rgba(124, 230, 166, 0.16)');
    gradient.addColorStop(1, 'rgba(205, 232, 106, 0)');
    ctx.beginPath();
    ctx.moveTo(0, height);
    for (let step = 0; step <= 260; step += 1) {
      const [x, y] = curve(step / 260, 0);
      ctx.lineTo(x, y);
    }
    ctx.lineTo(width, height);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    paint(accent2, 1.9, 0.22, 1);
    paint(accent, 0, 0.55, 1.4);
  };

  draw();
  let timer = null;
  window.addEventListener('resize', () => {
    clearTimeout(timer);
    timer = setTimeout(draw, 160);
  });
  new MutationObserver(draw).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
}

/* -------------------------------------------------------------------------
   Overview: hero, dial, KPIs, claims
   ------------------------------------------------------------------------- */
function renderHero(data) {
  const { project, meta } = data;
  $('#hero-eyebrow').textContent = `${project.name} · ${project.status_label}`;
  $('#overview-title').textContent = project.headline;
  $('#hero-lede').textContent = project.subhead;
  $('#hero-commit').textContent = meta.commit;
  $('#hero-tests').textContent = fmtNumber(meta.test_functions);
  $('#hero-doi').textContent = `DOI ${meta.doi}`;
  $('#hero-doi').href = project.citation.dataset_doi_url;

  const chips = project.scope.split('·').map((item) => item.trim()).filter(Boolean);
  chips.push(`${meta.docs_count} research notes`, `${meta.workflows.length} CI workflows`);
  $('#hero-chips').innerHTML = chips.map((chip) => `<li>${escapeHtml(chip)}</li>`).join('');

  $('#status-pill-text').textContent = `${data.gate_summary.verified}/${data.gate_summary.total} gates verified`;
  $('#status-pill').title = `${data.gate_summary.open} open · ${data.gate_summary.blocked} blocked`;
  $('.pulse').style.background = data.gate_summary.blocked ? 'var(--open)' : 'var(--verified)';

  $('#build-meta').innerHTML = `Commit <code>${escapeHtml(meta.commit)}</code> · ${escapeHtml(meta.branch)} · generated ${escapeHtml(new Date(meta.generated_at).toLocaleString('en-GB'))}`;

  const provenance = [
    ['Crop', escapeHtml(project.citation.crop)],
    ['Pathogen', `<em>${escapeHtml(project.citation.pathogen)}</em>`],
    ['Environment', escapeHtml(project.citation.environment)],
    ['Dataset', `<a href="${project.citation.dataset_doi_url}" target="_blank" rel="noreferrer">DOI ${escapeHtml(project.citation.dataset_doi)}</a>`],
    ['Data paper', `<a href="${project.citation.paper_url}" target="_blank" rel="noreferrer">Data in Brief 59 (2025)</a>`],
    ['License', escapeHtml(project.citation.license)],
  ];
  $('#footer-provenance').innerHTML = provenance
    .map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`)
    .join('');
}

function renderDial(data) {
  const summary = data.gate_summary;
  const total = summary.total;
  const circumference = 2 * Math.PI * 56;
  const order = ['verified', 'open', 'blocked'];
  const gap = total > 1 ? 4 : 0;
  let offset = 0;
  const segments = order.map((key) => {
    const count = summary[key];
    if (!count) return '';
    const length = Math.max(0, (count / total) * circumference - gap);
    const dash = `${length} ${circumference - length}`;
    const segment = `<circle class="donut-seg" cx="70" cy="70" r="56" style="stroke:${STATUS_VARS[key]}"
      stroke-dasharray="${dash}" stroke-dashoffset="${-offset}" />`;
    offset += (count / total) * circumference;
    return segment;
  });
  $('#donut-segments').innerHTML = segments.join('');
  $('#donut-total').textContent = total;
  $('#dial-sub').textContent = `${summary.verified} verified · ${summary.blocked} blocked`;

  const labels = {
    verified: 'Reproduced and recorded',
    open: 'Partial evidence only',
    blocked: 'Cannot proceed yet',
  };
  $('#dial-legend').innerHTML = order.map((key) => `
    <li>
      <span class="dot dot-${key}"></span>
      <div>${STATUS_LABELS[key]}<br><small class="muted">${labels[key]}</small></div>
      <span class="legend-value">${summary[key]}</span>
    </li>
  `).join('');
}

function renderKpis(kpis) {
  $('#kpi-strip').innerHTML = kpis.map((kpi) => `
    <div class="kpi">
      <div class="kpi-value" data-count="${escapeHtml(kpi.value)}">${escapeHtml(kpi.value)}</div>
      <div class="kpi-label">${escapeHtml(kpi.label)}</div>
      <div class="kpi-detail">${escapeHtml(kpi.detail)}</div>
    </div>
  `).join('');
  $$('#kpi-strip .kpi-value').forEach((node) => animateCount(node, node.dataset.count));
}

function renderClaims(claims) {
  const verdictLabel = { 'allowed-target': 'allowed target', blocked: 'not available', 'no-go': 'NO-GO' };
  const color = { 'allowed-target': 'var(--accent)', blocked: 'var(--open)', 'no-go': 'var(--blocked)' };
  $('#claim-grid').innerHTML = claims.map((claim) => `
    <article class="claim" style="--claim-color:${color[claim.verdict]}">
      <span class="verdict">${escapeHtml(verdictLabel[claim.verdict] || claim.verdict)}</span>
      <h3>${escapeHtml(claim.label)}</h3>
      <p>${escapeHtml(claim.meaning)}</p>
      <div class="claim-foot">${escapeHtml(claim.guardrail)}</div>
    </article>
  `).join('');
}

/* -------------------------------------------------------------------------
   Evidence board
   ------------------------------------------------------------------------- */
const EVIDENCE_ICONS = {
  note: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h7l4 4v12H7z"/><path d="M14 4v4h4"/></svg>',
  code: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 8-4 4 4 4M15 8l4 4-4 4"/></svg>',
  run: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5v14l11-7z"/></svg>',
};

function renderGates() {
  const { filter, query } = state.gates;
  const needle = query.trim().toLowerCase();
  const gates = state.data.gates.filter((gate) => {
    const matchesFilter = filter === 'all' || gate.status === filter;
    if (!matchesFilter) return false;
    if (!needle) return true;
    const haystack = [gate.title, gate.area, gate.summary, gate.detail, gate.caveat,
      ...gate.evidence.map((item) => item.label)].join(' ').toLowerCase();
    return haystack.includes(needle);
  });

  $('#gate-grid').innerHTML = gates.map((gate, index) => `
    <article class="gate" style="--status-color:${STATUS_VARS[gate.status]}; animation-delay:${Math.min(index * 24, 240)}ms">
      <div class="gate-top">
        <span class="gate-area">${escapeHtml(gate.area)}</span>
        <span class="status"><span class="dot"></span>${STATUS_LABELS[gate.status]}</span>
      </div>
      <h3>${escapeHtml(gate.title)}</h3>
      <p>${escapeHtml(gate.summary)}</p>
      <details class="gate-detail">
        <summary>Detail</summary>
        <p>${escapeHtml(gate.detail)}</p>
      </details>
      <div class="gate-caveat">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.6 21 19H3z"/><path d="M12 9.4v4.1"/><circle cx="12" cy="16.4" r=".9" fill="currentColor" stroke="none"/></svg>
        <span>${escapeHtml(gate.caveat)}</span>
      </div>
      <div class="gate-evidence">
        ${gate.evidence.map((item) => `
          <a class="evidence-link" href="${escapeHtml(item.href)}"
             ${item.kind === 'note' ? '' : 'target="_blank" rel="noreferrer"'}>
            ${EVIDENCE_ICONS[item.kind] || ''}
            ${escapeHtml(item.label)}
          </a>
        `).join('')}
      </div>
    </article>
  `).join('');

  const empty = $('#gate-empty');
  empty.hidden = gates.length > 0;
  empty.textContent = needle
    ? `No gates match “${query}”.`
    : 'No gates match that filter.';
}

function renderEvidenceChrome(data) {
  const counts = { all: data.gates.length, verified: 0, open: 0, blocked: 0 };
  data.gates.forEach((gate) => { counts[gate.status] += 1; });
  $$('[data-count]').forEach((node) => { node.textContent = counts[node.dataset.count]; });

  $$('#gate-filter button').forEach((button) => {
    button.addEventListener('click', () => {
      state.gates.filter = button.dataset.filter;
      $$('#gate-filter button').forEach((item) => item.setAttribute('aria-pressed', String(item === button)));
      renderGates();
    });
  });
  $('#gate-search').addEventListener('input', (event) => {
    state.gates.query = event.target.value;
    renderGates();
  });

  $('#runs-list').innerHTML = data.evidence_runs.map((run) => `
    <li>
      <a class="run-link" href="${escapeHtml(run.href)}" target="_blank" rel="noreferrer">
        <strong>${escapeHtml(run.label)}</strong>
        <span>${escapeHtml(run.detail)}</span>
      </a>
    </li>
  `).join('');
}

/* -------------------------------------------------------------------------
   Dataset and sensors
   ------------------------------------------------------------------------- */
function renderDesign(design, data) {
  $('#pot-count').textContent = `${design.pot_count} pots`;
  $('#grouping-unit').textContent = design.grouping_unit;
  $('#pot-legend').innerHTML = `
    <span><i class="swatch swatch-accent"></i>${escapeHtml(design.genotypes.join(' & '))}</span>
    <span><i class="swatch swatch-ghost"></i>per-pot label not inferred</span>
  `;

  const cells = design.pot_ids.map((id) => `
    <div class="pot" role="listitem" title="Pot ${id} · sides D and G · genotype and treatment per pot are not inferred here">${id}</div>
  `).join('');

  const allocRows = design.genotypes.map((genotype) => {
    const infected = Array.from({ length: design.infected_per_genotype }, () => '<i class="seg seg-infected"></i>').join('');
    const control = Array.from({ length: design.control_per_genotype }, () => '<i class="seg seg-control"></i>').join('');
    return `
      <div class="alloc-row">
        <span class="alloc-geno">${escapeHtml(genotype)}</span>
        <span class="alloc-bar" aria-label="${design.infected_per_genotype} inoculated and ${design.control_per_genotype} control pots">${infected}${control}</span>
        <span class="alloc-count">${design.infected_per_genotype} + ${design.control_per_genotype}</span>
      </div>
    `;
  }).join('');

  $('#pot-grid').innerHTML = cells;
  $('#alloc').innerHTML = `
    ${allocRows}
    <p class="alloc-legend"><i class="seg seg-infected"></i> inoculated <i class="seg seg-control"></i> control · treatment assigned at pot level</p>
  `;

  $('#side-codes').innerHTML = `
    <span>sides ${design.sides.map((side) => `<code>${escapeHtml(side.code)}</code> ${escapeHtml(side.meaning)}`).join(' · ')}</span>
    <span><code>${escapeHtml(design.folder_pattern || 'NUM_SIDE')}</code> folder convention</span>
    <span>${escapeHtml(String(design.plants_per_pot))} plants per pot · ${escapeHtml(String(design.plants_per_side))} per side</span>
  `;

  const provenance = [
    ['Design', '48 pots · 2 genotypes · 12/12 treatment per genotype'],
    ['Annotation keys', '279 unique pot-side-leaf keys'],
    ['Images per modality', '1,175 (paper-reported)'],
    ['Leaves per modality', '3,326 (paper-reported)'],
    ['Grouping', `${design.grouping_unit} · treatment unit ${design.treatment_unit}`],
    ['Inoculation', `${escapeHtml(design.inoculation_date)} · ${escapeHtml((design.inoculation_status || '').replaceAll('_', ' '))}`],
  ];
  $('#provenance').innerHTML = provenance.map(([label, value]) => `
    <div class="prov-item"><dt>${label}</dt><dd>${value}</dd></div>
  `).join('');
}

function renderSensors(sensors, timeline) {
  const width = 640;
  const left = 54;
  const right = 22;
  const scale = (nm) => left + ((nm - 350) / (2600 - 350)) * (width - left - right);
  const bars = sensors.map((sensor, index) => {
    const y = 46 + index * 48;
    const [low, high] = sensor.wavelength_nm;
    const colour = index === 0 ? 'url(#grad-vnir)' : 'url(#grad-swir)';
    return `
      <g>
        <rect x="${scale(low)}" y="${y}" width="${scale(high) - scale(low)}" height="26" rx="6"
              fill="${colour}" />
        <text x="${scale(low) + 8}" y="${y + 17}" class="coverage-inline">${sensor.modality} · ${sensor.bands} bands</text>
        <text x="${scale(low)}" y="${y - 6}" class="coverage-tick">${low} nm</text>
        <text x="${scale(high)}" y="${y - 6}" class="coverage-tick" text-anchor="end">${high} nm</text>
      </g>
    `;
  }).join('');

  const ticks = [400, 800, 1200, 1600, 2000, 2400].map((nm) => `
    <g>
      <line x1="${scale(nm)}" x2="${scale(nm)}" y1="34" y2="150" class="coverage-grid" />
      <text x="${scale(nm)}" y="164" class="coverage-tick" text-anchor="middle">${nm}</text>
    </g>
  `).join('');

  const overlapLow = Math.max(sensors[0].wavelength_nm[0], sensors[1].wavelength_nm[0]);
  const overlapHigh = Math.min(sensors[0].wavelength_nm[1], sensors[1].wavelength_nm[1]);
  const overlap = `
    <rect x="${scale(overlapLow)}" y="26" width="${Math.max(2, scale(overlapHigh) - scale(overlapLow))}" height="120"
          fill="rgba(245, 187, 92, 0.14)" stroke="rgba(245, 187, 92, 0.55)" stroke-dasharray="3 3" rx="3" />
    <text x="${scale(overlapHigh) + 6}" y="36" class="coverage-tick" style="fill:var(--open)">overlap ${overlapLow}–${overlapHigh} nm</text>
  `;

  $('#coverage-chart').innerHTML = `
    <title>Band coverage of the HySpex VNIR-1800 and SWIR-384 sensors</title>
    <defs>
      <linearGradient id="grad-vnir" x1="0" x2="1">
        <stop offset="0%" style="stop-color:var(--accent);stop-opacity:.88" />
        <stop offset="100%" style="stop-color:var(--accent-2);stop-opacity:.72" />
      </linearGradient>
      <linearGradient id="grad-swir" x1="0" x2="1">
        <stop offset="0%" style="stop-color:var(--open);stop-opacity:.84" />
        <stop offset="100%" style="stop-color:var(--blocked);stop-opacity:.66" />
      </linearGradient>
    </defs>
    <text x="${left}" y="20" class="coverage-tick">wavelength (nm)</text>
    ${ticks}
    ${overlap}
    ${bars}
  `;

  $('#sensor-list').innerHTML = sensors.map((sensor, index) => `
    <div class="sensor" style="--sensor-color:${index === 0 ? 'var(--accent)' : 'var(--open)'}">
      <span class="sensor-id">${escapeHtml(sensor.modality)}</span>
      <div class="sensor-main">
        <strong>${escapeHtml(sensor.sensor)}</strong>
        <span>${sensor.bands} bands · ${sensor.wavelength_nm[0]}–${sensor.wavelength_nm[1]} nm · reframed ${sensor.reframed_shape.join(' × ')}</span>
      </div>
      <span class="sensor-state ${sensor.verified_in_repo ? 'is-verified' : ''}">
        ${sensor.verified_in_repo ? 'sample verified' : 'not inspected'}
      </span>
    </div>
  `).join('');

  // remove duplicate local styles that would be injected twice on re-render
  if (timeline) { /* keep signature explicit for future use */ }
}

/* -------------------------------------------------------------------------
   Timeline and archives
   ------------------------------------------------------------------------- */
function renderTimeline(timeline, archives) {
  const archived = new Map();
  archives.forEach((archive) => {
    if (archive.sample) archived.set(archive.date, archive);
  });

  const chips = timeline.dates.map((entry) => `
    <button class="tl-chip" type="button" data-date="${entry.date}" data-dpi="${entry.dpi}"
            aria-pressed="false" title="${escapeHtml(fmtDate(entry.date))} · DPI ${entry.dpi}">
      <span class="tl-date">${escapeHtml(shortDate(entry.date))}</span>
      <span class="tl-dpi">${entry.dpi}<small>DPI</small></span>
    </button>
  `).join('');

  const missing = timeline.no_acquisition_dpi.map((dpi, index) => {
    const date = timeline.no_acquisition_dates[index];
    return `
      <div class="tl-chip is-missing" title="Scheduled but never acquired · DPI ${dpi}">
        <span class="tl-date">${date ? escapeHtml(shortDate(date)) : '—'}</span>
        <span class="tl-dpi">${dpi}<small>DPI</small></span>
      </div>
    `;
  }).join('');

  $('#timeline-strip').innerHTML = chips;
  $('#timeline-strip').insertAdjacentHTML('afterend', `
    <div class="tl-missing-row" aria-label="Scheduled but not acquired">
      <span class="tl-missing-label">Scheduled, never acquired</span>
      ${missing}
    </div>
  `);

  const detail = $('#timeline-detail');
  const showDefault = () => {
    detail.innerHTML = `
      <strong>${timeline.count} acquisition dates</strong>
      <span>${escapeHtml(fmtDate(timeline.dates[0].date))} → ${escapeHtml(fmtDate(timeline.dates.at(-1).date))}</span>
      <span>DPI ${timeline.dpi_window[0]} → ${timeline.dpi_window[1]}</span>
      <span>Inoculation ${escapeHtml(timeline.inoculation_date)}</span>
      <span class="muted">Source: ${escapeHtml(timeline.source)}</span>
    `;
  };
  showDefault();

  $$('#timeline-strip .tl-chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      $$('#timeline-strip .tl-chip').forEach((item) => item.setAttribute('aria-pressed', String(item === chip)));
      const date = chip.dataset.date;
      const dpi = chip.dataset.dpi;
      const archive = archived.get(date);
      detail.innerHTML = `
        <strong>${escapeHtml(fmtDate(date))}</strong>
        <span>DPI <code>${escapeHtml(dpi)}</code></span>
        <span>verified timetable entry</span>
        ${archive ? `<span>sample audited: <code>${escapeHtml(archive.sample)}</code> (${escapeHtml(archive.filename)})</span>` : '<span class="muted">no archive sampled in this repository</span>'}
        <span class="muted">Acquisition dates and DPI are verified; that is not a symptom label.</span>
      `;
    });
  });
}

function renderArchives(archives) {
  $('#archive-grid').innerHTML = archives.map((archive) => {
    const checksum = (label, value) => value ? `
      <div class="checksum">
        <span>${label}</span>
        <code title="${escapeHtml(value)}">${escapeHtml(value)}</code>
        <button class="copy-btn" type="button" data-copy="${escapeHtml(value)}" data-label="${label}"
                aria-label="Copy ${label}">
          <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 6V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h1"/></svg>
        </button>
      </div>
    ` : '';

    return `
      <article class="archive">
        <div class="archive-head">
          <h4>${escapeHtml(archive.filename)}</h4>
          <span class="status" style="--status-color:${archive.verified ? 'var(--verified)' : 'var(--open)'}">
            <span class="dot"></span>${archive.verified ? 'byte-verified' : 'pinned'}
          </span>
        </div>
        <p class="archive-sub">${escapeHtml(fmtDate(archive.date))} · DPI ${archive.dpi ?? '—'} · file ID ${archive.file_id ?? '—'} · ${escapeHtml(archive.directory || '')}</p>
        <dl class="archive-facts">
          <div><dt>Size</dt><dd>${fmtNumber(archive.bytes)} bytes · ${fmtBytes(archive.bytes)}</dd></div>
          <div><dt>Sample</dt><dd>${escapeHtml(archive.sample || '—')}</dd></div>
          <div><dt>Extracted sample</dt><dd>${archive.sample_bytes ? fmtBytes(archive.sample_bytes) : 'see artifacts'}</dd></div>
          <div><dt>Audit artifact</dt><dd>${archive.artifact_bytes ? fmtBytes(archive.artifact_bytes) : '30-day CI artifact'}</dd></div>
        </dl>
        ${checksum('MD5', archive.md5)}
        ${checksum('SHA-256', archive.sha256)}
        <p class="archive-note">${escapeHtml(archive.note)}</p>
        ${archive.run_url ? `<a class="archive-link" href="${archive.run_url}" target="_blank" rel="noreferrer">Open the verification run →</a>` : ''}
      </article>
    `;
  }).join('');

  $$('#archive-grid .copy-btn').forEach((button) => {
    button.addEventListener('click', () => copyText(button.dataset.copy, button.dataset.label));
  });
}

/* -------------------------------------------------------------------------
   ROI registration lab
   ------------------------------------------------------------------------- */
function renderRoiControls(roi) {
  $('#roi-date').innerHTML = roi.dates.map((entry, index) => `
    <button type="button" aria-pressed="${index === state.roi.date}" data-index="${index}">
      ${escapeHtml(entry.label)}
    </button>
  `).join('');
  const shapes = roi.dates[state.roi.date].shapes;
  $('#roi-shape').innerHTML = shapes.map((entry, index) => `
    <button type="button" aria-pressed="${index === state.roi.shape}" data-index="${index}">
      ${escapeHtml(entry.shape)} <span class="muted">${escapeHtml(entry.label)}</span>
    </button>
  `).join('');

  $$('#roi-date button').forEach((button) => {
    button.addEventListener('click', () => {
      state.roi.date = Number(button.dataset.index);
      state.roi.shape = 1;
      renderRoiControls(roi);
      renderRoi(roi);
    });
  });
  $$('#roi-shape button').forEach((button) => {
    button.addEventListener('click', () => {
      state.roi.shape = Number(button.dataset.index);
      renderRoiControls(roi);
      renderRoi(roi);
    });
  });
}

function contrastChart(entry) {
  const domain = [-45, 25];
  const width = 520;
  const height = 108;
  const left = 26;
  const right = 14;
  const scale = (value) => left + ((value - domain[0]) / (domain[1] - domain[0])) * (width - left - right);
  const zero = scale(0);
  const ticks = [-40, -30, -20, -10, 0, 10, 20].map((value) => `
    <line x1="${scale(value)}" x2="${scale(value)}" y1="18" y2="76" class="coverage-grid" />
    <text x="${scale(value)}" y="92" class="contrast-label" text-anchor="middle">${value}</text>
  `).join('');

  if (!entry.contrast) {
    return `
      <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="No frame-valid candidates under this shape">
        ${ticks}
        <line x1="${zero}" x2="${zero}" y1="14" y2="80" class="contrast-zero" />
        <text x="${width / 2}" y="52" class="contrast-label" text-anchor="middle" style="fill:var(--blocked)">
          no frame-valid candidate → no contrast diagnostic
        </text>
      </svg>
    `;
  }

  const { min, max } = entry.contrast;
  const rank = entry.rank1;
  const bandX = scale(min);
  const bandWidth = Math.max(3, scale(max) - scale(min));
  const positive = entry.contrast.positive_all_leaves > 0;
  const colour = positive ? 'var(--verified)' : 'var(--blocked)';
  const markerX = rank ? scale(rank.worst_leaf_contrast) : null;

  return `
    <svg viewBox="0 0 ${width} ${height}" role="img"
         aria-label="Worst-leaf contrast ranges from ${min} to ${max} intensity units">
      ${ticks}
      <line x1="${zero}" x2="${zero}" y1="14" y2="80" class="contrast-zero" />
      <rect x="${bandX}" y="34" width="${bandWidth}" height="28" rx="6"
            style="fill:${colour};fill-opacity:.24;stroke:${colour};stroke-width:1.2" />
      <text x="${bandX + bandWidth / 2}" y="30" class="contrast-label" text-anchor="middle">
        ${entry.frame_valid} frame-valid candidates
      </text>
      ${markerX !== null ? `
        <circle cx="${markerX}" cy="48" r="5" style="fill:${colour};stroke:var(--panel-solid);stroke-width:2" />
        <text x="${markerX}" y="72" class="contrast-label" text-anchor="middle">
          rank 1 · offset ${rank.column_offset}
        </text>
      ` : ''}
      <text x="${left}" y="104" class="contrast-label">${min}</text>
      <text x="${width - right}" y="104" class="contrast-label" text-anchor="end">${max}</text>
    </svg>
  `;
}

function renderRoi(roi) {
  const date = roi.dates[state.roi.date];
  const entry = date.shapes[state.roi.shape];
  const rank = entry.rank1;

  $('#roi-stats').innerHTML = `
    <div class="roi-stat">
      <span>Candidate combinations</span>
      <strong>${entry.total}</strong>
      <small>2 bases × 15 column origins</small>
    </div>
    <div class="roi-stat">
      <span>Contrast diagnostic</span>
      <strong>${entry.diagnostic}</strong>
      <small>finite data + source bounds</small>
    </div>
    <div class="roi-stat ${entry.frame_valid ? '' : 'is-bad'}">
      <span>Fully frame-valid</span>
      <strong>${entry.frame_valid}</strong>
      <small>${entry.frame_valid ? 'geometric validity only' : 'reframed bounds violated'}</small>
    </div>
  `;

  const offsets = entry.valid_offsets.length
    ? `<div class="offsets" aria-label="Frame-valid column offsets">
         ${entry.valid_offsets.map((offset) => `<span class="offset-chip ${rank && rank.column_offset === offset ? 'is-rank1' : ''}">col ${offset}</span>`).join('')}
       </div>`
    : '';

  const violations = entry.violations && (entry.violations.base1 || entry.violations.base0)
    ? `<p class="metric-note">Retained reframed-bound violations: base 1 → ${entry.violations.base1 ?? '—'}, base 0 → ${entry.violations.base0 ?? '—'}.</p>`
    : '';

  $('#roi-contrast-chart').innerHTML = contrastChart(entry) + offsets + violations;

  const contrastLine = entry.contrast
    ? `Worst-leaf contrast spans ${entry.contrast.min} to ${entry.contrast.max} intensity units; ${entry.contrast.positive_all_leaves} of ${entry.frame_valid} candidates are positive for every leaf.`
    : 'No candidate passes the frame bounds, so no contrast diagnostic is meaningful.';

  const rankLine = rank
    ? `Rank-1 heuristic: base ${rank.base}, row ${rank.row_offset}, column ${rank.column_offset}${rank.mean_leaf_contrast !== null ? ` — mean leaf contrast ${rank.mean_leaf_contrast}` : ''}.`
    : '';

  $('#roi-verdict').innerHTML = `
    <strong>${escapeHtml(date.label)} · ${escapeHtml(entry.shape)}</strong>
    <p style="margin:6px 0 0">${escapeHtml(entry.note)} ${escapeHtml(contrastLine)} ${escapeHtml(rankLine)}</p>
    <p style="margin:8px 0 0"><strong>Verdict:</strong> ${escapeHtml(roi.verdict)}</p>
    <ul>${roi.next_panel.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>
  `;

  const cube = state.data.cube;
  $('#cube-grid').innerHTML = `
    <div class="cube-fact">
      <h4>Cube geometry</h4>
      <dl>
        <div><dt>rows × cols × bands</dt><dd>${cube.shape.join(' × ')}</dd></div>
        <div><dt>dtype</dt><dd>${escapeHtml(cube.dtype)}</dd></div>
        <div><dt>interleave</dt><dd>${escapeHtml(cube.interleave)} · ${escapeHtml(cube.byte_order)}</dd></div>
        <div><dt>header offset</dt><dd>${fmtNumber(cube.header_offset_bytes)} B</dd></div>
        <div><dt>binary</dt><dd>${fmtNumber(cube.binary_bytes)} B</dd></div>
      </dl>
    </div>
    <div class="cube-fact">
      <h4>Wavelengths</h4>
      <dl>
        <div><dt>range</dt><dd>${cube.wavelength_range_nm[0]}–${cube.wavelength_range_nm[1]} nm</dd></div>
        <div><dt>bands</dt><dd>${cube.band_count} strictly increasing</dd></div>
        <div><dt>diagnostic band</dt><dd>${cube.selected_band_nm} nm</dd></div>
        <div><dt>samples</dt><dd>${cube.samples.length} dates</dd></div>
      </dl>
      <p>${escapeHtml(cube.samples.join(' · '))}</p>
    </div>
    <div class="cube-fact">
      <h4>JPG display transform</h4>
      <dl>
        <div><dt>best transform</dt><dd>${escapeHtml(cube.jpg_transform.best)}</dd></div>
        <div><dt>Pearson r</dt><dd>${cube.jpg_transform.pearson_r.toFixed(6)}</dd></div>
        <div><dt>runner-up</dt><dd>${escapeHtml(cube.jpg_transform.runner_up)} · ${cube.jpg_transform.runner_up_r.toFixed(6)}</dd></div>
        <div><dt>pixels compared</dt><dd>${fmtNumber(cube.jpg_transform.pixels)}</dd></div>
      </dl>
      <p>${escapeHtml(cube.jpg_transform.caveat)}</p>
    </div>
    <div class="cube-fact">
      <h4>Leaf coordinate files</h4>
      <dl>
        ${cube.leaf_pixels.counts.map((leaf) => `<div><dt>leaf ${leaf.leaf}</dt><dd>${fmtNumber(leaf.pixels)} px</dd></div>`).join('')}
      </dl>
      <p>${escapeHtml(cube.leaf_pixels.note)}</p>
    </div>
    <div class="cube-fact">
      <h4>White reference candidate</h4>
      <dl>
        <div><dt>patch</dt><dd>${escapeHtml(cube.white_reference.patch)}</dd></div>
        <div><dt>pixels</dt><dd>${fmtNumber(cube.white_reference.pixels)}</dd></div>
        <div><dt>median spatial CV</dt><dd>${cube.white_reference.median_spatial_cv_percent}%</dd></div>
        <div><dt>status</dt><dd>${escapeHtml(cube.white_reference.status)}</dd></div>
      </dl>
      <p>No reflectance claim until the standard mask and per-line axis are validated.</p>
    </div>
  `;
}

/* -------------------------------------------------------------------------
   Inference lab
   ------------------------------------------------------------------------- */
function renderScenarios(scenarios) {
  $('#scenario-list').innerHTML = scenarios.map((scenario) => `
    <button class="scenario" type="button" aria-pressed="${scenario.id === state.scenario}"
            data-scenario="${scenario.id}">
      <span class="sc-title">${escapeHtml(scenario.title)}</span>
      <span class="sc-badge ${scenario.id === 'valid' ? 'is-pass' : 'is-block'}">${escapeHtml(scenario.badge)}</span>
      <span class="sc-desc">${escapeHtml(scenario.description)}</span>
    </button>
  `).join('');

  $$('#scenario-list .scenario').forEach((button) => {
    button.addEventListener('click', () => {
      state.scenario = button.dataset.scenario;
      $$('#scenario-list .scenario').forEach((item) => item.setAttribute('aria-pressed', String(item === button)));
    });
  });
}

function renderClassCounts(rows) {
  const counts = new Map();
  rows.forEach((row) => {
    const label = String(row.predicted_label ?? '—');
    counts.set(label, (counts.get(label) || 0) + 1);
  });
  return [...counts.entries()].map(([label, count]) => `
    <span class="class-count">${escapeHtml(label)} <b>${count}</b></span>
  `).join('');
}

function renderResult(payload) {
  const body = $('#result-body');
  const tag = $('#result-source');
  tag.textContent = payload.source === 'synthetic-demo' ? 'synthetic demo' : 'uploaded bundle';
  tag.className = `tag ${payload.source === 'synthetic-demo' ? 'tag-warn' : 'tag-accent'}`;

  if (payload.status !== 'ok') {
    const scenario = payload.scenario || {};
    body.innerHTML = `
      <div class="blocked-panel">
        <div class="blocked-head">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5v.4"/></svg>
          <strong>Input rejected by the guard</strong>
        </div>
        <p class="blocked-message">${escapeHtml(payload.error || 'Unknown validation error')}</p>
        <dl class="blocked-meta">
          ${scenario.title ? `<div><dt>Scenario</dt><dd>${escapeHtml(scenario.title)}</dd></div>` : ''}
          ${scenario.rule ? `<div><dt>Rule</dt><dd>${escapeHtml(scenario.rule)}</dd></div>` : ''}
          ${scenario.expectation ? `<div><dt>Why</dt><dd>${escapeHtml(scenario.expectation)}</dd></div>` : ''}
        </dl>
      </div>
      <p class="hint">This rejection is the intended behaviour: a silently accepted table would put an unverified
      biological unit or an unverified date into a model input.</p>
    `;
    return;
  }

  const summary = payload.summary;
  const rows = payload.rows || [];
  const probabilityColumns = payload.probability_columns || [];
  const showColumns = ['pot_id_candidate', 'date_folder_yyyymmdd_candidate', 'predicted_label',
    ...probabilityColumns.map((item) => item.column)];

  const header = showColumns.map((column) => {
    const label = probabilityColumns.find((item) => item.column === column)?.label || column;
    return `<th scope="col">${escapeHtml(label)}</th>`;
  }).join('');

  const tableRows = rows.slice(0, 14).map((row) => {
    const cells = showColumns.map((column) => {
      if (probabilityColumns.some((item) => item.column === column)) {
        const value = Number(row[column]);
        const percent = Number.isFinite(value) ? Math.max(0, Math.min(1, value)) * 100 : 0;
        return `<td><div class="prob-cell"><span class="prob-track"><span class="prob-fill" style="width:${percent.toFixed(1)}%"></span></span><span class="prob-value">${Number.isFinite(value) ? value.toFixed(3) : '–'}</span></div></td>`;
      }
      if (column === 'predicted_label') return `<td><strong>${escapeHtml(row[column] ?? '—')}</strong></td>`;
      return `<td class="num">${escapeHtml(row[column] ?? '—')}</td>`;
    }).join('');
    return `<tr>${cells}</tr>`;
  }).join('');

  body.innerHTML = `
    <div class="result-summary">
      <div class="summary-chip"><span>rows predicted</span><strong>${summary.rows_predicted}</strong></div>
      <div class="summary-chip"><span>independent pots</span><strong>${summary.independent_groups}</strong></div>
      <div class="summary-chip"><span>features</span><strong>${summary.feature_count}</strong></div>
      <div class="summary-chip"><span>selected date</span><strong>${escapeHtml(summary.selected_date)}</strong></div>
      <div class="summary-chip"><span>target semantics</span><strong>${escapeHtml(summary.target_semantics)}</strong></div>
    </div>
    <div class="result-pass">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7"/></svg>
      <div><strong>All guards passed.</strong> ${escapeHtml(summary.interpretation)}</div>
    </div>
    <div class="class-counts" aria-label="Predicted label counts">
      ${payload.truncated ? '<span class="class-count">preview counts</span>' : ''}
      ${renderClassCounts(rows)}
      ${payload.truncated ? `<span class="class-count">showing ${rows.length} of ${payload.row_count} rows</span>` : ''}
    </div>
    <div class="table-wrap">
      <table class="data">
        <thead><tr>${header}</tr></thead>
        <tbody>${tableRows || '<tr><td colspan="4">No preview rows.</td></tr>'}</tbody>
      </table>
    </div>
    <div class="result-actions">
      <a class="btn btn-ghost" href="/api/inference/download/${payload.download_token}" download>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11M7.5 10.5 12 15l4.5-4.5"/><path d="M4 17.5V20h16v-2.5"/></svg>
        Download predictions CSV
      </a>
      <p class="hint">${escapeHtml(payload.synthetic_notice || '')}</p>
    </div>
  `;
}

async function runScenario(button) {
  const scenario = state.data.inference.scenarios.find((item) => item.id === state.scenario);
  button.classList.add('is-loading');
  button.disabled = true;
  $('#result-body').innerHTML = '<div class="result-placeholder"><p>Running the guard…</p></div>';
  try {
    const response = await fetch(`/api/inference/demo?scenario=${encodeURIComponent(state.scenario)}`);
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    const payload = await response.json();
    renderResult(payload);
    toast(payload.status === 'ok'
      ? `${scenario.title}: accepted`
      : `${scenario.title}: rejected as expected`, payload.status === 'ok' ? 'ok' : 'error');
  } catch (error) {
    $('#result-body').innerHTML = `
      <div class="blocked-panel"><strong>Request failed</strong><p class="blocked-message">${escapeHtml(error.message)}</p></div>
    `;
    toast('The console could not reach the inference API', 'error');
  } finally {
    button.classList.remove('is-loading');
    button.disabled = false;
  }
}

function initUpload() {
  const form = $('#upload-form');
  const status = $('#upload-status');
  const wireDrop = (inputId) => {
    const input = $(`#${inputId}`);
    const zone = input.closest('.dropzone');
    const label = $(`[data-file-for="${inputId}"]`);
    const update = () => {
      const file = input.files?.[0];
      zone.classList.toggle('has-file', Boolean(file));
      label.textContent = file ? `${file.name} · ${fmtBytes(file.size)}` : 'no file selected';
    };
    input.addEventListener('change', update);
    ['dragenter', 'dragover'].forEach((type) => zone.addEventListener(type, (event) => {
      event.preventDefault();
      zone.classList.add('is-drag');
    }));
    ['dragleave', 'drop'].forEach((type) => zone.addEventListener(type, (event) => {
      event.preventDefault();
      zone.classList.remove('is-drag');
    }));
    zone.addEventListener('drop', (event) => {
      const file = event.dataTransfer?.files?.[0];
      if (!file) return;
      const transfer = new DataTransfer();
      transfer.items.add(file);
      input.files = transfer.files;
      update();
    });
  };
  wireDrop('file-csv');
  wireDrop('file-model');

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = $('#run-upload');
    const csv = $('#file-csv').files?.[0];
    const model = $('#file-model').files?.[0];
    if (!csv || !model) {
      status.textContent = 'Select both a CSV and a trusted model bundle first.';
      toast('Both files are required', 'error');
      return;
    }
    button.classList.add('is-loading');
    button.disabled = true;
    status.textContent = 'Validating and predicting…';
    const formData = new FormData();
    formData.append('csv', csv);
    formData.append('model', model);
    formData.append('date_column', $('#date-column').value.trim() || 'date_folder_yyyymmdd_candidate');
    try {
      const response = await fetch('/api/inference/run', { method: 'POST', body: formData });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `Request failed (${response.status})`);
      renderResult(payload);
      status.textContent = payload.status === 'ok'
        ? `Predicted ${payload.summary.rows_predicted} rows for ${payload.summary.selected_date}.`
        : 'The guard rejected this table — see the result panel.';
      $('#result-card').scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center' });
    } catch (error) {
      status.textContent = error.message;
      toast(error.message, 'error');
    } finally {
      button.classList.remove('is-loading');
      button.disabled = false;
    }
  });
}

function renderContract(items) {
  $('#contract-list').innerHTML = items.map((item) => `<li>${escapeHtml(item)}</li>`).join('');
}

/* -------------------------------------------------------------------------
   Roadmap
   ------------------------------------------------------------------------- */
function renderRoadmap(roadmap) {
  const phaseOrder = ['foundation', 'modelling', 'rigour', 'real-data'];
  const phases = new Map();
  roadmap.forEach((item) => {
    const id = item.phase.id;
    if (!phases.has(id)) phases.set(id, { ...item.phase, days: [] });
    phases.get(id).days.push(item);
  });

  const html = [...phases.entries()]
    .sort((a, b) => phaseOrder.indexOf(a[0]) - phaseOrder.indexOf(b[0]))
    .map(([, phase]) => `
      <section class="phase">
        <div class="phase-head">
          <h3>${escapeHtml(phase.label)}</h3>
          <p>${escapeHtml(phase.blurb)}</p>
          <span class="phase-line"></span>
          <span class="muted" style="font-family:var(--font-mono);font-size:.68rem">${phase.days.length} milestones</span>
        </div>
        <div class="day-list">
          ${phase.days.map((day) => `
            <a class="day-card" href="#docs/${encodeURIComponent(day.slug)}" data-doc="${escapeHtml(day.slug)}">
              <div class="day-top">
                <span class="day-num">Day ${day.day}</span>
                <span class="day-state is-${escapeHtml(day.status)}">${escapeHtml(day.status)}</span>
              </div>
              <span class="day-title">${escapeHtml(day.title.replace(/^Day\s*\d+\s*[—-]\s*/i, ''))}</span>
              <span class="day-note">${escapeHtml(day.summary)}</span>
            </a>
          `).join('')}
        </div>
      </section>
    `).join('');
  $('#roadmap').innerHTML = html;
}

/* -------------------------------------------------------------------------
   Markdown rendering for research notes
   ------------------------------------------------------------------------- */
const slugify = (text) => String(text)
  .toLowerCase()
  .replace(/<[^>]+>/g, '')
  .replace(/[^a-z0-9\s-]/g, '')
  .trim()
  .replace(/\s+/g, '-')
  .slice(0, 60);

function inlineMarkdown(text) {
  let out = escapeHtml(text);
  out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|#[^\s)]+)\)/g, (match, label, href) =>
    `<a href="${href}"${href.startsWith('#') ? '' : ' target="_blank" rel="noreferrer"'}>${label}</a>`);
  out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  out = out.replace(/(^|[\s(])\*([^*\n]+)\*/g, '$1<em>$2</em>');
  out = out.replace(/(^|[\s(])_([^_\n]+)_/g, '$1<em>$2</em>');
  out = out.replace(/`([^`]+)`/g, '<code>$1</code>');
  return out;
}

function renderTable(lines) {
  const cells = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim());
  const header = cells(lines[0]);
  const alignments = cells(lines[1] || '').map((cell) => {
    if (/^:-+:$/.test(cell)) return 'center';
    if (/^-+:$/.test(cell)) return 'right';
    return 'left';
  });
  const body = lines.slice(2).map(cells);
  const style = (index) => alignments[index] && alignments[index] !== 'left' ? ` style="text-align:${alignments[index]}"` : '';
  return `
    <table>
      <thead><tr>${header.map((cell, index) => `<th${style(index)}>${inlineMarkdown(cell)}</th>`).join('')}</tr></thead>
      <tbody>${body.map((row) => `<tr>${row.map((cell, index) => `<td${style(index)}>${inlineMarkdown(cell)}</td>`).join('')}</tr>`).join('')}</tbody>
    </table>
  `;
}

function renderMarkdown(markdown) {
  const lines = String(markdown).replace(/\r\n/g, '\n').replace(/\\`/g, '`').split('\n');
  let html = '';
  let index = 0;
  let paragraph = [];
  let listType = null;

  const flushParagraph = () => {
    if (paragraph.length) {
      html += `<p>${inlineMarkdown(paragraph.join(' '))}</p>`;
      paragraph = [];
    }
  };
  const closeList = () => {
    if (listType) { html += `</${listType}>`; listType = null; }
  };

  while (index < lines.length) {
    const line = lines[index];
    const trimmed = line.trim();

    if (trimmed.startsWith('```')) {
      flushParagraph(); closeList();
      const code = [];
      index += 1;
      while (index < lines.length && !lines[index].trim().startsWith('```')) {
        code.push(lines[index]);
        index += 1;
      }
      index += 1;
      html += `<pre><code>${escapeHtml(code.join('\n'))}</code></pre>`;
      continue;
    }

    if (!trimmed) { flushParagraph(); closeList(); index += 1; continue; }

    const heading = trimmed.match(/^(#{1,6})\s+(.*)$/);
    if (heading) {
      flushParagraph(); closeList();
      const level = heading[1].length;
      html += `<h${level} id="${slugify(heading[2])}">${inlineMarkdown(heading[2])}</h${level}>`;
      index += 1;
      continue;
    }

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) { flushParagraph(); closeList(); html += '<hr>'; index += 1; continue; }

    if (/^&gt;\s?/.test(escapeHtml(trimmed)) || trimmed.startsWith('>')) {
      flushParagraph(); closeList();
      const quote = [];
      while (index < lines.length && lines[index].trim().startsWith('>')) {
        quote.push(lines[index].trim().replace(/^>\s?/, ''));
        index += 1;
      }
      html += `<blockquote>${renderMarkdown(quote.join('\n'))}</blockquote>`;
      continue;
    }

    if (trimmed.startsWith('|')) {
      flushParagraph(); closeList();
      const rows = [];
      while (index < lines.length && lines[index].trim().startsWith('|')) {
        rows.push(lines[index]);
        index += 1;
      }
      if (rows.length >= 2) html += renderTable(rows);
      continue;
    }

    const ordered = trimmed.match(/^(\d+)[.)]\s+(.*)$/);
    const unordered = trimmed.match(/^[-*+]\s+(.*)$/);
    if (ordered || unordered) {
      flushParagraph();
      const type = ordered ? 'ol' : 'ul';
      if (listType && listType !== type) closeList();
      if (!listType) { html += `<${type}>`; listType = type; }
      html += `<li>${inlineMarkdown(ordered ? ordered[2] : unordered[1])}</li>`;
      index += 1;
      continue;
    }

    paragraph.push(trimmed);
    index += 1;
  }

  flushParagraph();
  closeList();
  return html;
}

/* -------------------------------------------------------------------------
   Docs reader
   ------------------------------------------------------------------------- */
function renderDocsList() {
  const query = ($('#docs-search').value || '').trim().toLowerCase();
  const docs = state.docs.filter((doc) => !query
    || `${doc.title} ${doc.summary} ${doc.slug}`.toLowerCase().includes(query));

  const phaseOrder = ['foundation', 'modelling', 'rigour', 'real-data', 'reference'];
  const groups = new Map();
  docs.forEach((doc) => {
    const key = doc.phase.id;
    if (!groups.has(key)) groups.set(key, { label: doc.phase.label, docs: [] });
    groups.get(key).docs.push(doc);
  });

  if (!docs.length) {
    $('#docs-list').innerHTML = '<li class="empty-state">No notes match that search.</li>';
    return;
  }

  $('#docs-list').innerHTML = [...groups.entries()]
    .sort((a, b) => phaseOrder.indexOf(a[0]) - phaseOrder.indexOf(b[0]))
    .map(([, group]) => `
      <li class="docs-group">${escapeHtml(group.label)}</li>
      ${group.docs.map((doc) => `
        <li>
          <button class="docs-item" type="button" data-doc="${escapeHtml(doc.slug)}"
                  aria-current="${doc.slug === state.docSlug}">
            ${escapeHtml(doc.title.replace(/^Day\s*\d+\s*[—-]\s*/i, ''))}
            <small>${doc.day !== null ? `day ${doc.day} · ` : ''}${doc.kind === 'work-log' ? 'work log' : `${fmtNumber(doc.words)} words`}</small>
          </button>
        </li>
      `).join('')}
    `).join('');

  $$('#docs-list .docs-item').forEach((button) => {
    button.addEventListener('click', () => openDoc(button.dataset.doc, { updateHash: true, scroll: true }));
  });
}

async function openDoc(slug, { updateHash = true, scroll = false } = {}) {
  if (!slug) return;
  state.docSlug = slug;
  const request = ++state.docRequest;
  renderDocsList();

  const reader = $('#doc-reader');
  reader.innerHTML = `
    <div class="doc-head"><h2>Loading note…</h2></div>
    <div class="result-body">
      ${Array.from({ length: 5 }, () => '<div class="skeleton" style="height:14px"></div>').join('')}
    </div>
  `;

  try {
    const response = await fetch(`/api/docs/${encodeURIComponent(slug)}`);
    if (!response.ok) throw new Error(`Note unavailable (${response.status})`);
    const doc = await response.json();
    if (request !== state.docRequest) return;

    reader.innerHTML = `
      <header class="doc-head">
        <div class="doc-meta">
          <span class="tag tag-accent">${escapeHtml(doc.phase.label)}</span>
          ${doc.day !== null ? `<span class="tag tag-neutral">day ${doc.day}</span>` : ''}
          <span class="tag tag-neutral">${doc.kind === 'work-log' ? 'work log' : 'research note'}</span>
          <span class="tag tag-neutral">${fmtNumber(doc.words)} words</span>
        </div>
        <h2>${escapeHtml(doc.title)}</h2>
        <div class="doc-actions">
          <button class="btn btn-ghost" type="button" id="doc-copy-link">Copy link</button>
          <a class="btn btn-ghost" href="${escapeHtml(doc.url)}" target="_blank" rel="noreferrer">Open on GitHub</a>
        </div>
      </header>
      <div class="markdown">${renderMarkdown(doc.markdown)}</div>
    `;

    $('#doc-copy-link')?.addEventListener('click', () => {
      const url = `${location.origin}${location.pathname}#docs/${slug}`;
      copyText(url, 'Note link');
    });

    if (updateHash) history.replaceState(null, '', `#docs/${slug}`);
    if (scroll) {
      $('#docs').scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
    }
  } catch (error) {
    reader.innerHTML = `
      <div class="error-state">
        <span>${escapeHtml(error.message)}</span>
        <button class="btn btn-ghost" type="button" id="doc-retry">Retry</button>
      </div>
    `;
    $('#doc-retry')?.addEventListener('click', () => openDoc(slug, { updateHash: false }));
  }
}

function initDocs() {
  $('#docs-search').addEventListener('input', renderDocsList);
  $('#to-top').addEventListener('click', () => window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' }));
  window.addEventListener('scroll', () => {
    $('#to-top').classList.toggle('is-visible', window.scrollY > 700);
  }, { passive: true });
  document.addEventListener('click', (event) => {
    const link = event.target.closest('a[href^="#docs/"]');
    if (!link) return;
    event.preventDefault();
    const slug = decodeURIComponent(link.getAttribute('href').replace('#docs/', ''));
    openDoc(slug, { updateHash: true, scroll: true });
  });
}

async function loadDocs(preferredSlug) {
  try {
    const response = await fetch('/api/docs');
    if (!response.ok) throw new Error(`Notes unavailable (${response.status})`);
    const payload = await response.json();
    state.docs = payload.docs;
    const hash = location.hash.startsWith('#docs/') ? decodeURIComponent(location.hash.slice(6)) : null;
    const target = state.docs.find((doc) => doc.slug === (hash || preferredSlug))
      || state.docs.find((doc) => doc.slug === 'day15_handover')
      || state.docs[0];
    renderDocsList();
    if (target) await openDoc(target.slug, { updateHash: false });
  } catch (error) {
    $('#docs-list').innerHTML = `<li class="empty-state">${escapeHtml(error.message)}</li>`;
  }
}

/* -------------------------------------------------------------------------
   Boot
   ------------------------------------------------------------------------- */
function showOverviewError(message) {
  $('#dial-legend').innerHTML = `<li class="muted">${escapeHtml(message)}</li>`;
  $('#kpi-strip').innerHTML = `
    <div class="error-state" style="grid-column:1/-1">
      <span>Could not load project status: ${escapeHtml(message)}</span>
      <button class="btn btn-ghost" type="button" onclick="location.reload()">Retry</button>
    </div>
  `;
  toast('Status API unavailable', 'error');
}

async function boot() {
  initTheme();
  initHelp();
  initChrome();
  initHeroCanvas();
  initDocs();
  initUpload();

  try {
    const response = await fetch('/api/overview');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    state.data = data;

    renderHero(data);
    renderDial(data);
    renderKpis(data.kpis);
    renderClaims(data.claims);
    renderEvidenceChrome(data);
    renderGates();
    renderDesign(data.design, data);
    renderSensors(data.sensors, data.timeline);
    renderTimeline(data.timeline, data.archives);
    renderArchives(data.archives);
    renderRoiControls(data.roi);
    renderRoi(data.roi);
    renderScenarios(data.inference.scenarios);
    renderContract(data.inference.contract);
    renderRoadmap(data.roadmap);
    $('#synthetic-banner').textContent = data.inference.synthetic_banner;
    $('#boundary-list').innerHTML = data.boundaries.map((item) => `<li>${escapeHtml(item)}</li>`).join('');
    $('#docs-search').placeholder = `Search ${data.meta.docs_count} notes…`;

    $('#run-demo').addEventListener('click', (event) => runScenario(event.currentTarget));
    await loadDocs('day22_status_and_web_console');
  } catch (error) {
    showOverviewError(error.message);
    await loadDocs('day22_status_and_web_console');
  }
}

boot();
