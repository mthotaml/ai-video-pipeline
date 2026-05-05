/**
 * app.js — frontend logic for the AI Video Pipeline
 *
 * Flow:
 *   1. User submits the form → POST /api/generate-video
 *   2. Receive job_id + cost estimate
 *   3. Poll GET /api/jobs/{job_id} every 2 s
 *   4. Update progress steps as status changes
 *   5. Show script preview once scripting is done
 *   6. Show video player once status = completed
 */

'use strict';

// ── State ─────────────────────────────────────────────────────────────────────
let pollInterval = null;
let currentJobId = null;

// ── Pipeline step order ───────────────────────────────────────────────────────
const STEPS = ['scripting', 'audio', 'media', 'rendering', 'completed'];

const STEP_MESSAGES = {
  queued:     'Job queued — starting up…',
  scripting:  '📝 Generating script with Gemini AI…',
  audio:      '🎙️ Creating voiceover with ElevenLabs…',
  media:      '📹 Searching Pexels for stock footage…',
  rendering:  '🎬 Rendering your video with MoviePy…',
  completed:  '✅ Video ready!',
  failed:     '❌ Pipeline failed.',
};

// ── DOM helpers ───────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);

function show(id)   { $(id).style.display = 'block'; }
function hide(id)   { $(id).style.display = 'none';  }
function text(id,v) { $(id).textContent = v; }

// ── Startup ───────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  detectMode();
  loadJobs();
});

async function detectMode() {
  // Show LIVE / MOCK indicator based on whether the first job has API results
  // We infer from the server, but for now just show based on URL response
  try {
    const r = await fetch('/api/jobs');
    const ind = $('mode-indicator');
    // If we got a response we're online; mode label comes from server config
    // We ping a lightweight endpoint to read MOCK_MODE
    ind.textContent = '● Connected';
    ind.className = 'mode-badge mode-live';
  } catch {
    $('mode-indicator').textContent = '⚠ Offline';
  }
}

// ── Form submission ───────────────────────────────────────────────────────────
$('generate-form').addEventListener('submit', async e => {
  e.preventDefault();
  await startGeneration();
});

async function startGeneration() {
  const topic    = $('topic').value.trim();
  const tone     = $('tone').value;
  const duration = parseInt($('duration').value, 10);
  const voice    = $('voice').value;

  if (!topic) { alert('Please enter a topic.'); return; }

  // Reset UI
  resetProgress();
  hideResults();

  // Disable button / show spinner
  $('generate-btn').disabled = true;
  $('btn-spinner').style.display = 'inline-block';
  text('btn-label', 'Starting…');

  try {
    const res = await fetch('/api/generate-video', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic, tone, duration, voice }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Server error');
    }

    const data = await res.json();
    currentJobId = data.job_id;

    // Show cost estimate
    if (data.estimated_cost) {
      showCostEstimate(data.estimated_cost);
    }

    // Show progress panel
    show('progress-section');
    startPolling(currentJobId);

  } catch (err) {
    showError(`Could not start pipeline: ${err.message}`);
    resetButton();
  }
}

// ── Cost estimate ─────────────────────────────────────────────────────────────
function showCostEstimate(cost) {
  const fmt = n => `$${n.toFixed(3)}`;
  text('c-gemini',  fmt(cost.gemini));
  text('c-eleven',  fmt(cost.elevenlabs));
  text('c-infra',   fmt(cost.infrastructure));
  text('c-render',  `${fmt(cost.render_low)} – ${fmt(cost.render_high)}`);
  text('c-total',   `${fmt(cost.total_low)} – ${fmt(cost.total_high)}`);
  $('cost-estimate').style.display = 'block';
}

// ── Polling ───────────────────────────────────────────────────────────────────
function startPolling(jobId) {
  if (pollInterval) clearInterval(pollInterval);
  pollInterval = setInterval(() => pollJob(jobId), 2000);
  pollJob(jobId); // immediate first check
}

function stopPolling() {
  if (pollInterval) { clearInterval(pollInterval); pollInterval = null; }
}

async function pollJob(jobId) {
  try {
    const res  = await fetch(`/api/jobs/${jobId}`);
    if (!res.ok) return;
    const job  = await res.json();
    updateProgress(job);

    if (job.status === 'completed') {
      stopPolling();
      onCompleted(job);
    } else if (job.status === 'failed') {
      stopPolling();
      onFailed(job);
    }
  } catch {
    // Network hiccup — keep polling
  }
}

// ── Progress UI ───────────────────────────────────────────────────────────────
function updateProgress(job) {
  const status = job.status;

  // Update status message
  const msgEl = $('status-text');
  msgEl.textContent = STEP_MESSAGES[status] || status;
  msgEl.className = 'status-text';

  // Update step dots
  const statusIndex = STEPS.indexOf(status);

  STEPS.forEach((step, i) => {
    const el = $(`step-${step}`);
    if (!el) return;
    el.classList.remove('active', 'done', 'error');

    if (status === 'failed') {
      if (i <= statusIndex) el.classList.add('error');
    } else if (i < statusIndex) {
      el.classList.add('done');
    } else if (i === statusIndex) {
      el.classList.add('active');
    }
  });

  // Show script once scripting is past
  if (job.script_json && !$('script-preview').style.display.includes('block')) {
    try {
      const script = JSON.parse(job.script_json);
      showScriptPreview(script);
    } catch { /* ignore parse error */ }
  }
}

// ── Script preview ────────────────────────────────────────────────────────────
function showScriptPreview(script) {
  text('script-title', script.title || '');
  text('script-hook',  `"${script.hook || ''}" `);
  text('script-body',  script.script || '');

  const grid = $('scenes-grid');
  grid.innerHTML = '';
  (script.scenes || []).forEach(scene => {
    const card = document.createElement('div');
    card.className = 'scene-card';
    card.innerHTML = `
      <div class="scene-num">Scene ${scene.scene_number}</div>
      <div class="scene-caption">${esc(scene.on_screen_text || '')}</div>
      <div class="scene-keywords">🔍 ${esc((scene.visual_keywords || []).join(', '))}</div>
    `;
    grid.appendChild(card);
  });

  show('script-preview');
}

// ── Completion ────────────────────────────────────────────────────────────────
function onCompleted(job) {
  const msgEl = $('status-text');
  msgEl.textContent = '✅ Video generated successfully!';
  msgEl.className   = 'status-text success';

  // Mark all steps done
  STEPS.forEach(step => {
    const el = $(`step-${step}`);
    if (el) { el.classList.remove('active'); el.classList.add('done'); }
  });

  if (job.video_path) {
    loadVideoPlayer(job.video_path);
  }

  resetButton();
  loadJobs();
}

function loadVideoPlayer(filename) {
  const url = `/outputs/${filename}`;
  const player = $('video-player');
  player.src = url;
  player.load();
  $('download-btn').href = url;
  $('download-btn').download = filename;
  show('video-section');
  // Small delay so the DOM renders before scrolling
  setTimeout(() => $('video-section').scrollIntoView({ behavior: 'smooth', block: 'start' }), 100);
}

function onFailed(job) {
  const msgEl = $('status-text');
  msgEl.textContent = '❌ Pipeline failed';
  msgEl.className   = 'status-text error';
  showError(job.error_message || 'Unknown error');
  resetButton();
  loadJobs();
}

// ── Error display ─────────────────────────────────────────────────────────────
function showError(msg) {
  text('error-message', msg);
  show('error-section');
}

function hideError() {
  hide('error-section');
  text('error-message', '');
}

// ── Jobs history ──────────────────────────────────────────────────────────────
async function loadJobs() {
  try {
    const res  = await fetch('/api/jobs');
    if (!res.ok) return;
    const jobs = await res.json();
    renderJobsTable(jobs);
    show('jobs-section');
  } catch { /* ignore */ }
}

function renderJobsTable(jobs) {
  const tbody = $('jobs-tbody');
  if (!jobs.length) {
    tbody.innerHTML = '<tr><td colspan="6" style="color:var(--muted);text-align:center;padding:1rem">No jobs yet — generate your first video above!</td></tr>';
    return;
  }

  tbody.innerHTML = jobs.map(job => `
    <tr>
      <td style="max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"
          title="${esc(job.topic)}">${esc(job.topic)}</td>
      <td><span class="badge badge-${job.status}">${job.status}</span></td>
      <td>${job.duration}s</td>
      <td>$${fmt2(job.estimated_cost_low)} – $${fmt2(job.estimated_cost_high)}</td>
      <td>${fmtDate(job.created_at)}</td>
      <td style="white-space:nowrap">
        ${job.status === 'completed' && job.video_path
          ? `<button class="btn btn-sm" onclick="loadVideoPlayer('${esc(job.video_path)}')" style="margin-right:.35rem">▶ Watch</button>
             <a class="btn btn-sm" href="/outputs/${esc(job.video_path)}" download>⬇</a>`
          : job.status === 'failed'
            ? `<span title="${esc(job.error_message || '')}" style="color:var(--danger);cursor:help">⚠ error</span>`
            : `<span style="color:var(--muted)">—</span>`
        }
      </td>
    </tr>
  `).join('');
}

// ── Utilities ─────────────────────────────────────────────────────────────────
function esc(str) {
  return String(str)
    .replace(/&/g,'&amp;')
    .replace(/</g,'&lt;')
    .replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;');
}

function fmt2(n) { return n != null ? n.toFixed(2) : '—'; }

function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' });
}

function resetButton() {
  $('generate-btn').disabled = false;
  $('btn-spinner').style.display = 'none';
  text('btn-label', '🚀 Generate Video');
}

function resetProgress() {
  STEPS.forEach(step => {
    const el = $(`step-${step}`);
    if (el) el.classList.remove('active', 'done', 'error');
  });
  text('status-text', 'Initialising…');
  $('status-text').className = 'status-text';
  hide('script-preview');
}

function hideResults() {
  hide('video-section');
  hide('error-section');
  $('cost-estimate').style.display = 'none';
}

function resetForm() {
  stopPolling();
  currentJobId = null;
  resetButton();
  resetProgress();
  hideResults();
  hide('progress-section');
  $('topic').focus();
  loadJobs();
}
