/* RigMind — asistente personal de reportes de pozo.
   Etapa 1: auditar el lapso y completar. Etapa 2: traducir a inglés. */

window.latestAuditData = null;
let isDiffMode = false;
let isBlocksMode = false;
let isAlignedMode = false;
let translatedSpanishSnapshot = {};
let latestEnglishFlaggedTokens = [];
let inMemoryApiKey = '';
let inMemoryProvider = 'auto';
let activeReportId = null;
let box2Dirty = false;
let lastAiFindings = [];
let lastAiTips = [];
let checklistState = {};
let checklistBaselineItems = [];
let checklistFilter = 'all';

const TABS_STORAGE_KEY = 'rigmind_tabs_v1';
let workspaceTabs = [];
let activeTabId = null;
let _restoringTab = false;

const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

function showToast(msg, type) {
  const box = $('toastContainer');
  const txt = String(msg || '');
  if (!box) return;
  let kind = type || 'info';
  if (!type) {
    if (/^(❌|Error)/i.test(txt)) kind = 'error';
    else if (/^(✅|⭐)/.test(txt)) kind = 'success';
    else if (/^(⚠️|No |Primero|Pegue|Necesita|Procese|Debe)/i.test(txt)) kind = 'warning';
  }
  const item = el('div', 'toast-item toast-' + kind, txt);
  box.appendChild(item);
  setTimeout(() => {
    item.style.opacity = '0';
    item.style.transition = 'opacity 0.25s';
    setTimeout(() => item.remove(), 260);
  }, 3800);
}

function svgIco(id) {
  return '<svg class="ui-ico"><use href="#' + id + '"/></svg>';
}

const LAYOUT_MODES = [
  { key: 'horizontal', label: 'Horizontal', ico: 'i-columns', cls: 'layout-horizontal' },
  { key: 'grid', label: '2×2', ico: 'i-grid', cls: '' },
  { key: 'review', label: 'Revisión (2+3)', ico: 'i-zap', cls: 'layout-review' },
  { key: 'translate', label: 'Traducción (2+4)', ico: 'i-globe', cls: 'layout-translate' },
];
let currentLayoutMode = 'horizontal';

function applyLayoutMode(modeKey) {
  const found = LAYOUT_MODES.find((m) => m.key === modeKey) || LAYOUT_MODES[0];
  currentLayoutMode = found.key;
  document.body.classList.remove('layout-horizontal', 'layout-review', 'layout-translate');
  if (found.cls) document.body.classList.add(found.cls);
  if (found.key !== 'horizontal') {
    document.querySelectorAll('.grid-4box .card.is-collapsed').forEach((c) => c.classList.remove('is-collapsed'));
  }
  const btn = $('btnLayoutMode');
  if (btn) btn.innerHTML = svgIco(found.ico) + ' ' + found.label;
  try { localStorage.setItem('rigmind_layout_mode', found.key); } catch (e) {}
  syncHorizontalRailLayout();
}

function syncHorizontalRailLayout() {
  const grid = document.querySelector('.grid-4box');
  if (!grid) return;
  const cards = ['box1Card', 'box2Card', 'box3Card', 'box4Card'].map((id) => $(id)).filter(Boolean);
  const collapsedCount = cards.filter((c) => c.classList.contains('is-collapsed')).length;
  grid.dataset.expanded = String(Math.max(1, cards.length - collapsedCount));
  grid.dataset.collapsed = String(collapsedCount);
}

function toggleBoxCollapse(cardId, e) {
  if (e) e.stopPropagation();
  if (currentLayoutMode !== 'horizontal') return;
  const card = $(cardId);
  if (!card) return;
  card.classList.toggle('is-collapsed');
  const btn = card.querySelector('.btn-collapse-box');
  if (btn) btn.title = card.classList.contains('is-collapsed') ? 'Expandir caja' : 'Colapsar caja';
  syncHorizontalRailLayout();
}

function focusHorizontalPair(pair) {
  if (currentLayoutMode !== 'horizontal') applyLayoutMode('horizontal');
  const grid = document.querySelector('.grid-4box');
  const cards = ['box1Card', 'box2Card', 'box3Card', 'box4Card'].map((id) => $(id));
  cards.forEach((c) => c && c.classList.remove('is-collapsed'));

  if (pair === '2-4') {
    if ($('box1Card')) $('box1Card').classList.add('is-collapsed');
    if ($('box3Card')) $('box3Card').classList.add('is-collapsed');
  }
  syncHorizontalRailLayout();

  document.querySelectorAll('.h-pair-btn').forEach((b) => {
    b.classList.toggle('active', b.getAttribute('data-pair') === pair);
  });

  if (grid) {
    const targetId = (pair === '1-2' || pair === 'all' || pair === '2-4') ? 'box1Card' : 'box2Card';
    const targetEl = $(targetId);
    if (targetEl) {
      grid.scrollTo({ left: Math.max(0, targetEl.offsetLeft - grid.offsetLeft), behavior: 'smooth' });
    }
  }
}

function cycleLayoutMode() {
  const idx = LAYOUT_MODES.findIndex((m) => m.key === currentLayoutMode);
  const next = LAYOUT_MODES[(idx + 1) % LAYOUT_MODES.length];
  applyLayoutMode(next.key);
}

const THEME_STORAGE_KEY = 'rigmind_theme_v1';

function applyTheme(theme) {
  const t = theme === 'light' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', t);
  const btn = $('btnThemeToggle');
  if (btn) {
    btn.innerHTML = svgIco(t === 'light' ? 'i-moon' : 'i-sun');
    btn.title = t === 'light' ? 'Cambiar a Modo Oscuro' : 'Cambiar a Modo Claro';
  }
  try { localStorage.setItem(THEME_STORAGE_KEY, t); } catch (e) {}
}

function toggleTheme() {
  const cur = document.documentElement.getAttribute('data-theme') || 'dark';
  applyTheme(cur === 'light' ? 'dark' : 'light');
}

function switchHelpTab(tabKey) {
  document.querySelectorAll('.help-tab-btn').forEach((b) => {
    b.classList.toggle('active', b.getAttribute('data-tab') === tabKey);
  });
  document.querySelectorAll('.help-pane').forEach((p) => {
    p.classList.toggle('active', p.id === 'helpPane-' + tabKey);
  });
}

function openHelpModal(tabKey) {
  switchHelpTab(tabKey || 'flow');
  const modal = $('helpModal');
  if (modal) modal.style.display = 'flex';
}

function closeDropdowns() {
  document.querySelectorAll('.dropdown-menu.open').forEach((m) => m.classList.remove('open'));
  const pop = $('apiVaultPopover');
  if (pop) pop.classList.remove('open');
}

function toggleDropdown(menuId, e) {
  if (e) e.stopPropagation();
  const elMenu = $(menuId);
  const wasOpen = elMenu && elMenu.classList.contains('open');
  closeDropdowns();
  if (elMenu && !wasOpen) {
    elMenu.style.left = '0';
    elMenu.style.right = 'auto';
    elMenu.classList.add('open');
    const menuRect = elMenu.getBoundingClientRect();
    const card = elMenu.closest('.card');
    const boundRect = card ? card.getBoundingClientRect() : { left: 0, right: window.innerWidth };
    const maxRight = Math.min(boundRect.right, window.innerWidth) - 6;
    if (menuRect.right > maxRight) {
      elMenu.style.left = 'auto';
      elMenu.style.right = '0';
      const flippedRect = elMenu.getBoundingClientRect();
      if (flippedRect.left < boundRect.left + 6) {
        elMenu.style.left = '0';
        elMenu.style.right = 'auto';
      }
    }
  }
}

function toggleTipsDrawer() {
  const list = $('tipsListContainer');
  const btn = $('btnToggleTips');
  if (!list || !btn) return;
  const open = list.style.display !== 'none';
  list.style.display = open ? 'none' : 'flex';
  const count = list.children.length;
  btn.innerText = '💡 Consejos (' + count + ') ' + (open ? '▾' : '▴');
}

function _armConfirmButton(btn, confirmLabel, onConfirmed) {
  if (!btn) {
    onConfirmed();
    return;
  }
  if (btn.dataset.confirming === '1') {
    if (btn._confirmTimer) clearTimeout(btn._confirmTimer);
    btn.dataset.confirming = '';
    btn.classList.remove('chk-act-confirming');
    if (btn.dataset.origText) btn.innerText = btn.dataset.origText;
    onConfirmed();
    return;
  }
  btn.dataset.origText = btn.innerText;
  btn.dataset.confirming = '1';
  btn.classList.add('chk-act-confirming');
  btn.innerText = confirmLabel;
  btn._confirmTimer = setTimeout(() => {
    btn.dataset.confirming = '';
    btn.classList.remove('chk-act-confirming');
    if (btn.dataset.origText) btn.innerText = btn.dataset.origText;
  }, 3500);
}

/* ------------------------------------------------------------------ */
/* Clave de IA                                                         */
/* ------------------------------------------------------------------ */
const API_VAULT_KEY = 'rigmind_api_vault_v1';
let _inMemoryVault = { active: '', keys: {} };

function _readApiVault() {
  try {
    const raw = localStorage.getItem(API_VAULT_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed.keys === 'object') {
        _inMemoryVault = { active: parsed.active || '', keys: { ...parsed.keys } };
        return _inMemoryVault;
      }
    }
    // Migrate legacy single-key storage once
    const legKey = localStorage.getItem('rigmind_api_key');
    if (legKey) {
      let legProv = localStorage.getItem('rigmind_provider') || 'auto';
      if (legProv === 'auto') legProv = detectProviderFromKey(legKey);
      _inMemoryVault = { active: legProv, keys: { [legProv]: legKey } };
      localStorage.setItem(API_VAULT_KEY, JSON.stringify(_inMemoryVault));
      return _inMemoryVault;
    }
  } catch (e) {}
  return _inMemoryVault;
}

function _writeApiVault(vault) {
  _inMemoryVault = { active: vault.active || '', keys: { ...(vault.keys || {}) } };
  const activeKey = (_inMemoryVault.active && _inMemoryVault.keys[_inMemoryVault.active]) || '';
  inMemoryApiKey = activeKey;
  inMemoryProvider = _inMemoryVault.active || 'auto';
  try {
    localStorage.setItem(API_VAULT_KEY, JSON.stringify(_inMemoryVault));
    if (activeKey) {
      localStorage.setItem('rigmind_api_key', activeKey);
      localStorage.setItem('rigmind_provider', _inMemoryVault.active);
    } else {
      localStorage.removeItem('rigmind_api_key');
      localStorage.removeItem('rigmind_provider');
    }
  } catch (e) {}
}

function setClientApiKey(key, provider) {
  const prov = (!provider || provider === 'auto') ? detectProviderFromKey(key) : provider;
  const vault = _readApiVault();
  vault.keys[prov] = key;
  vault.active = prov;
  _writeApiVault(vault);
}

function getClientApiKey() {
  const vault = _readApiVault();
  if (vault.active && vault.keys[vault.active]) return vault.keys[vault.active];
  const firstProv = Object.keys(vault.keys)[0];
  return firstProv ? vault.keys[firstProv] : (inMemoryApiKey || '');
}

function getClientProvider() {
  const vault = _readApiVault();
  if (vault.active && vault.keys[vault.active]) return vault.active;
  const firstProv = Object.keys(vault.keys)[0];
  return firstProv || (inMemoryProvider || 'auto');
}

function clearClientApiKey() {
  _writeApiVault({ active: '', keys: {} });
}

function selectActiveApiProvider(provider) {
  const vault = _readApiVault();
  if (!vault.keys[provider]) return;
  vault.active = provider;
  _writeApiVault(vault);
  renderApiVault();
  fetch('/api/config/api-key', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: vault.keys[provider], provider }),
  }).catch(() => {});
  showToast('🔄 IA activa: ' + (PROVIDER_LABEL[provider] || provider.toUpperCase()), 'success');
}

function removeSavedApiProvider(provider, e) {
  if (e) e.stopPropagation();
  const vault = _readApiVault();
  delete vault.keys[provider];
  const remaining = Object.keys(vault.keys);
  if (vault.active === provider) {
    vault.active = remaining[0] || '';
  }
  _writeApiVault(vault);
  if (vault.active && vault.keys[vault.active]) {
    fetch('/api/config/api-key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: vault.keys[vault.active], provider: vault.active }),
    }).catch(() => {});
  } else {
    fetch('/api/config/api-key', { method: 'DELETE' }).catch(() => {});
  }
  renderApiVault();
  showToast('🗑️ Clave de ' + (PROVIDER_LABEL[provider] || provider) + ' eliminada.');
}

async function _fetchWithVaultFailover(endpoint, buildBody, kind) {
  const vault = _readApiVault();
  const activeProv = getClientProvider();
  const candidates = [];
  if (activeProv && vault.keys && vault.keys[activeProv]) {
    candidates.push({ provider: activeProv, apiKey: vault.keys[activeProv] });
  }
  Object.keys(vault.keys || {}).forEach((p) => {
    if (p !== activeProv && vault.keys[p]) {
      candidates.push({ provider: p, apiKey: vault.keys[p] });
    }
  });
  if (!candidates.length) {
    candidates.push({ provider: activeProv, apiKey: getClientApiKey() });
  }

  let lastResult = null;
  for (let i = 0; i < candidates.length; i++) {
    const cand = candidates[i];
    const res = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildBody(cand.apiKey, cand.provider)),
    });
    const data = await res.json();
    lastResult = { res, data };
    if (!res.ok) {
      if (i < candidates.length - 1) continue;
      return lastResult;
    }
    const aiFailed = kind === 'audit'
      ? (data.agent_findings || []).some((f) => /FALLÓ LA IA|IA NO DISPONIBLE/i.test(f.badge || ''))
      : ((data.engine_source || '').toLowerCase().includes('falló') ||
         (data.translation_qaqc && (data.translation_qaqc.findings || []).some((f) => /FALLÓ LA IA/i.test(f.badge || ''))));

    if (!aiFailed) {
      if (i > 0) {
        const failedLbl = PROVIDER_LABEL[candidates[0].provider] || candidates[0].provider.toUpperCase();
        const okLbl = PROVIDER_LABEL[cand.provider] || cand.provider.toUpperCase();
        showToast('⚠️ ' + failedLbl + ' sin saldo o no disponible; usando ' + okLbl + ' automáticamente.', 'warning');
      }
      return lastResult;
    }
  }
  return lastResult;
}

function detectProviderFromKey(key) {
  if (!key) return 'auto';
  const k = key.trim();
  if (k.startsWith('sk-or-')) return 'openrouter';
  if (k.startsWith('sk-ant-')) return 'anthropic';
  if (k.startsWith('gsk_')) return 'groq';
  if (k.startsWith('sk-') && k.length <= 36) return 'deepseek';
  if (k.startsWith('sk-')) return 'openai';
  if (k.startsWith('AIza')) return 'gemini';
  return 'deepseek';
}

const PROVIDER_LABEL = {
  deepseek: '🐳 DeepSeek',
  openrouter: '🟠 OpenRouter',
  openai: '🟢 OpenAI',
  anthropic: '🟣 Claude',
  groq: '⚡ Groq',
  gemini: '🔵 Gemini',
  auto: '🤖 Auto',
};

function toggleVaultPopover(e) {
  if (e) e.stopPropagation();
  const pop = $('apiVaultPopover');
  if (pop) pop.classList.toggle('open');
}

function renderApiVault() {
  const container = $('apiVaultContainer');
  const rigBadge = $('rigStatusBadge');
  const vault = _readApiVault();
  const savedProvs = Object.keys(vault.keys || {}).filter((p) => vault.keys[p]);
  const key = getClientApiKey();
  if (!container) return;

  const addFormHtml =
    '<div class="vault-add-row">' +
    '<select id="providerSelect" class="meta-input" style="padding:3px 5px;font-size:.74rem;border-radius:4px;">' +
    '<option value="auto">🤖 Auto-Detectar</option>' +
    '<option value="deepseek">🐳 DeepSeek (V3 / R1)</option>' +
    '<option value="openrouter">🟠 OpenRouter (Multi / :free)</option>' +
    '<option value="openai">🟢 OpenAI (GPT-4o)</option>' +
    '<option value="anthropic">🟣 Claude 3.5</option>' +
    '<option value="groq">⚡ Groq (Llama 3.3)</option>' +
    '<option value="gemini">🔵 Google Gemini</option>' +
    '</select>' +
    '<input type="password" id="secureApiKeyInput" class="api-input" placeholder="Pegar API Key..." autocomplete="off" spellcheck="false" onkeydown="if(event.key===\'Enter\') saveApiKeyClient()" style="flex:1;min-width:120px;letter-spacing:1px;">' +
    '<button type="button" class="btn-vault-save" onclick="saveApiKeyClient()" title="Probar y guardar">💾</button>' +
    '</div>';

  if (key) {
    const activeProv = getClientProvider() === 'auto' ? detectProviderFromKey(key) : getClientProvider();
    const label = PROVIDER_LABEL[activeProv] || 'IA';
    const countSuffix = savedProvs.length > 1 ? ' (' + savedProvs.length + ')' : '';
    if (rigBadge) {
      rigBadge.className = 'badge badge-emerald';
      rigBadge.innerText = label + ' conectado';
    }
    const listHtml = savedProvs.map((p) => {
      const isAct = p === activeProv;
      const pLbl = PROVIDER_LABEL[p] || p.toUpperCase();
      return (
        '<div class="vault-item' + (isAct ? ' is-active' : '') + '" onclick="selectActiveApiProvider(\'' + p + '\')">' +
        '<span class="vault-item-name">' + (isAct ? '✓ ' : '○ ') + pLbl + '</span>' +
        '<div class="vault-item-btns" onclick="event.stopPropagation()">' +
        '<button type="button" class="btn-vault-mini" onclick="testApiKeyClient(\'' + p + '\')" title="Probar conexión">🧪</button>' +
        '<button type="button" class="btn-vault-mini btn-vault-del" onclick="removeSavedApiProvider(\'' + p + '\', event)" title="Eliminar esta clave">✕</button>' +
        '</div>' +
        '</div>'
      );
    }).join('');

    container.innerHTML =
      '<button type="button" class="vault-pill vault-ok" onclick="toggleVaultPopover(event)" title="Cambiar entre IAs guardadas o agregar otra">' + svgIco('i-lock') + ' ' + label + countSuffix + ' ▾</button>' +
      '<div id="apiVaultPopover" class="vault-popover vault-popover-multi" onclick="event.stopPropagation()">' +
      '<div class="vault-list-head">IAs guardadas (clic para usar):</div>' +
      '<div class="vault-list">' + listHtml + '</div>' +
      '<div class="vault-list-head" style="margin-top:4px;">+ Agregar o actualizar otra IA:</div>' +
      addFormHtml +
      '</div>';
  } else {
    if (rigBadge) {
      rigBadge.className = 'badge badge-amber';
      rigBadge.innerText = 'Reglas locales (sin IA)';
    }
    container.innerHTML =
      '<button type="button" class="vault-pill vault-warn" onclick="toggleVaultPopover(event)" title="Configure su clave de IA para auditar y traducir">' + svgIco('i-key') + ' Conectar IA ▾</button>' +
      '<div id="apiVaultPopover" class="vault-popover vault-popover-multi" onclick="event.stopPropagation()">' +
      addFormHtml +
      '</div>';
  }
  syncNoApiBanner();
}

function syncNoApiBanner() {
  const banner = $('noApiBanner');
  if (!banner) return;
  let dismissed = false;
  try { dismissed = sessionStorage.getItem('rigmind_hide_noapi_banner') === '1'; } catch (e) {}
  const hasAnyKey = Boolean(getClientApiKey()) || Boolean(window._serverHasApiKey);
  banner.style.display = (!hasAnyKey && !dismissed) ? 'flex' : 'none';
}

function dismissNoApiBanner() {
  const banner = $('noApiBanner');
  if (banner) banner.style.display = 'none';
  try { sessionStorage.setItem('rigmind_hide_noapi_banner', '1'); } catch (e) {}
}

function openApiVaultFromBanner(e) {
  if (e) e.stopPropagation();
  const pop = $('apiVaultPopover');
  if (pop) pop.classList.add('open');
  const pill = document.querySelector('#apiVaultContainer .vault-warn');
  if (pill) {
    pill.classList.add('vault-pulse');
    setTimeout(() => pill.classList.remove('vault-pulse'), 1800);
  }
  const inp = $('secureApiKeyInput');
  if (inp) setTimeout(() => inp.focus(), 20);
}

async function saveApiKeyClient() {
  const input = $('secureApiKeyInput');
  const provSelect = $('providerSelect');
  if (!input) return;
  const key = input.value.trim();
  if (!key) {
    showToast('Pegue la clave de API antes de guardar.');
    return;
  }
  let provider = provSelect ? provSelect.value : 'auto';
  if (provider === 'auto') provider = detectProviderFromKey(key);

  try {
    const res = await fetch('/api/config/test-api-key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: key, provider: provider }),
    });
    const data = await res.json();
    if (!data.success) {
      showToast('❌ No se pudo conectar con ' + provider.toUpperCase() + ':\n\n' + (data.error || 'Error desconocido'));
      return;
    }
  } catch (err) {
    showToast('No se pudo probar la clave: ' + err.message);
    return;
  }

  setClientApiKey(key, provider);
  renderApiVault();
  try {
    await fetch('/api/config/api-key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: key, provider: provider }),
    });
  } catch (e) {}
  showToast('✅ Clave verificada y guardada. Ya puede auditar y traducir con IA.');
}

async function testApiKeyClient(optProvider) {
  const vault = _readApiVault();
  const prov = optProvider || getClientProvider();
  const key = (optProvider && vault.keys[optProvider]) ? vault.keys[optProvider] : getClientApiKey();
  if (!key) {
    showToast('No hay clave configurada.');
    return;
  }
  const badge = $('rigStatusBadge');
  if (badge) badge.innerText = '⏳ Probando...';
  try {
    const t0 = performance.now();
    const res = await fetch('/api/config/test-api-key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: key, provider: prov }),
    });
    const data = await res.json();
    const ms = Math.round(performance.now() - t0);
    if (data.success) {
      if (badge) {
        badge.className = 'badge badge-emerald';
        badge.innerText = '🟢 ' + data.provider.toUpperCase() + ' (' + ms + ' ms)';
      }
      showToast('✅ Conexión activa con ' + data.provider.toUpperCase() + '\nModelo: ' + data.model + '\nLatencia: ' + ms + ' ms');
    } else {
      if (badge) {
        badge.className = 'badge badge-crimson';
        badge.innerText = '🔴 Error de conexión';
      }
      showToast('❌ ' + (data.error || 'No se pudo conectar.'));
    }
  } catch (err) {
    showToast('Error de red: ' + err.message);
  }
}

function changeApiKey(btn) {
  const targetBtn = btn || $('btnChangeApiKey');
  _armConfirmButton(targetBtn, '¿Borrar clave?', () => {
    clearClientApiKey();
    fetch('/api/config/api-key', { method: 'DELETE' }).catch(() => {});
    renderApiVault();
  });
}

async function syncApiStatusFromServer() {
  if (getClientApiKey()) return;
  try {
    const res = await fetch('/api/config/api-key-status');
    const d = await res.json();
    if (d.has_key) {
      window._serverHasApiKey = true;
      window._serverProvider = d.provider || '';
      syncNoApiBanner();
      const prov = d.provider || 'ia';
      const label = PROVIDER_LABEL[prov] || prov.toUpperCase();
      const badge = $('rigStatusBadge');
      if (badge) {
        badge.className = 'badge badge-emerald';
        badge.innerText = label + ' (servidor)';
      }
      const container = $('apiVaultContainer');
      if (container) {
        container.innerHTML =
          '<button type="button" class="vault-pill vault-ok" onclick="toggleVaultPopover(event)" title="Clave guardada en el servidor local.">🔒 ' + label + ' ▾</button>' +
          '<div id="apiVaultPopover" class="vault-popover" onclick="event.stopPropagation()">' +
          '<span style="font-size:.72rem;color:#34D399;font-weight:600;">' + label + ' (servidor)</span>' +
          '<button type="button" class="btn-vault-action" onclick="testServerApiKey()" title="Probar conexión">🧪 Probar</button>' +
          '<button type="button" class="btn-vault-action" id="btnChangeApiKey" onclick="changeApiKey(this)" title="Cambiar clave">⚙️ Cambiar</button>' +
          '</div>';
      }
    }
  } catch (e) {}
}

async function testServerApiKey() {
  const badge = $('rigStatusBadge');
  if (badge) badge.innerText = '⏳ Probando...';
  try {
    const t0 = performance.now();
    const res = await fetch('/api/config/test-server-key', { method: 'POST' });
    const data = await res.json();
    const ms = Math.round(performance.now() - t0);
    if (data.success) {
      if (badge) {
        badge.className = 'badge badge-emerald';
        badge.innerText = '🟢 ' + data.provider.toUpperCase() + ' (' + ms + ' ms)';
      }
      showToast('✅ Conexión activa con ' + data.provider.toUpperCase() + '\nModelo: ' + data.model + '\nLatencia: ' + ms + ' ms');
    } else {
      if (badge) {
        badge.className = 'badge badge-crimson';
        badge.innerText = '🔴 Error de conexión';
      }
      showToast('❌ ' + (data.error || 'No se pudo conectar.'));
    }
  } catch (err) {
    showToast('Error de red: ' + err.message);
  }
}

/* ------------------------------------------------------------------ */
/* Carga del ejemplo                                                   */
/* ------------------------------------------------------------------ */
async function loadSampleData() {
  const execSample = async () => {
    try {
      const res = await fetch('/api/sample');
      const data = await res.json();
      $('wellNameInput').value = 'Yopo-1';
      $('rawTextInput').value = data.sample_text;
      const start = $('periodStartInput');
      const end = $('periodEndInput');
      if (start) start.value = '07:00';
      if (end) end.value = '24:00';
      setActiveReportId(null);
      box2Dirty = false;
      await _executeAudit(data.sample_text, true, $('btnAuditStage1'), '⏳ Auditando...', '⚡ 1. Auditar Reporte', { persistWellState: false });
    } catch (err) {
      showToast('No se pudo cargar el ejemplo: ' + err.message);
    }
  };
  if (box2Dirty) {
    _armConfirmButton($('btnLoadSample'), '¿Reemplazar Caja 2?', execSample);
    return;
  }
  await execSample();
}

/* ------------------------------------------------------------------ */
/* Render de hallazgos y completitud                                   */
/* ------------------------------------------------------------------ */
function _selectCardVisual(cardEl) {
  document.querySelectorAll('#findingsListContainer .finding-card.is-selected-finding').forEach((c) => {
    c.classList.remove('is-selected-finding');
  });
  if (cardEl) cardEl.classList.add('is-selected-finding');
}

function focusLineInBox2(lineNumber, quote, cardEl) {
  _selectCardVisual(cardEl);
  const editor = $('polishedTextInput');
  if (!editor) return;
  if (isDiffMode) toggleDiffMode();
  if (isBlocksMode) toggleBlocksMode();
  editor.focus();
  const lines = editor.value.split('\n');
  const idxLine = Math.max(0, Math.min(lines.length - 1, (lineNumber || 1) - 1));
  let startOffset = 0;
  for (let i = 0; i < idxLine; i++) startOffset += lines[i].length + 1;
  const lineText = lines[idxLine] || '';
  let selStart = startOffset;
  let selEnd = startOffset + lineText.length;
  if (quote) {
    const q = quote.slice(0, 30).trim();
    const qPos = lineText.indexOf(q);
    if (qPos >= 0) {
      selStart = startOffset + qPos;
      selEnd = selStart + Math.min(lineText.length - qPos, quote.length);
    }
  }
  editor.setSelectionRange(selStart, selEnd);
  syncPeerBoxFromCursor('box2');
  if (activeSyncKey) {
    _scrollEditorToBlock(editor, $('box2Backdrop'), activeSyncKey, true);
  }
}

function focusTranslationFinding(f, cardEl) {
  _selectCardVisual(cardEl);
  const outEl = $('englishOutputBox');
  if (!outEl) return;
  if (isAlignedMode) toggleAlignedView();
  outEl.focus();
  const val = outEl.value || '';
  const quote = (f && f.evidence && f.evidence.quote) ? f.evidence.quote.trim() : '';
  let idx = quote ? val.toLowerCase().indexOf(quote.toLowerCase()) : -1;
  if (idx === -1 && f && f.message) {
    const m = f.message.match(/:\s*([^\n.,;]+)/);
    if (m) {
      const tok = m[1].trim().split(/[,\s]+/)[0];
      if (tok) idx = val.toLowerCase().indexOf(tok.toLowerCase());
    }
  }
  if (idx !== -1) {
    outEl.setSelectionRange(idx, idx + (quote ? quote.length : 8));
  }
  syncPeerBoxFromCursor('box4');
  if (activeSyncKey) {
    _scrollEditorToBlock(outEl, $('box4Backdrop'), activeSyncKey, true);
  }
}

function _stableSlug(s) {
  return String(s || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 40);
}

function _parseBox2Blocks(txt) {
  const rx = /^\s*(\d{1,2}:\d{2})\s*(?:-\s*(\d{1,2}:\d{2}))?/;
  const blocks = [];
  (txt || '').split('\n').forEach((line, idx) => {
    const m = line.match(rx);
    if (m) {
      const from = m[1];
      const to = m[2] || from;
      blocks.push({ line: idx + 1, from, to, range: from + '–' + to, text: line });
    }
  });
  return blocks;
}

function _findBlockForLine(lineNum, blocks) {
  if (!lineNum || !blocks.length) return null;
  let best = null;
  for (let i = 0; i < blocks.length; i++) {
    if (blocks[i].line <= lineNum) best = blocks[i];
    else break;
  }
  return best;
}

function _buildChecklistItems(findings, comp, box2Text, tipsList) {
  let blocks = _parseBox2Blocks(box2Text);
  if (!blocks.length && comp && Array.isArray(comp.by_operation)) {
    blocks = comp.by_operation.map((op) => ({
      line: op.line || 1,
      from: op.from || 'Nota',
      to: op.to || 'P1',
      range: (op.from || 'Nota') + '–' + (op.to || 'P1'),
      text: op.text || '',
    }));
  }
  const items = [];
  const seenIds = new Set();
  const pushUnique = (item) => {
    let id = item.id;
    let n = 2;
    while (seenIds.has(id)) { id = item.id + '#' + n++; }
    seenIds.add(id);
    item.id = id;
    items.push(item);
  };

  (findings || []).forEach((f) => {
    if (f.agent === 'completeness' && String(f.badge || '').includes('COMPLETITUD') && String(f.badge || '').includes('FALTAN DATOS')) {
      return;
    }
    const line = f.evidence && f.evidence.line;
    const blk = _findBlockForLine(line, blocks);
    const isGlobal = !blk || f.agent === 'chrono' || f.agent === 'well' || f.agent === 'completeness';
    const groupKey = isGlobal ? 'Encabezado y Cronología' : blk.range;
    const id = 'f|' + groupKey + '|' + (f.agent || '') + '|' + _stableSlug(f.badge) + '|' + _stableSlug((f.message || '').slice(0, 45));
    pushUnique({
      id,
      kind: 'finding',
      groupKey,
      groupLine: blk ? blk.line : 1,
      severity: (f.severity || 'info').toLowerCase(),
      badge: f.badge || 'Hallazgo',
      agent: f.agent || '',
      message: f.message || '',
      evidence: f.evidence || null,
      standard: f.standard || null,
      suggestion: f.suggestion || null,
      autofix: f.autofix || null,
      rawFinding: f,
    });
  });

  ((comp && comp.by_operation) || []).forEach((op) => {
    const range = (op.from || '') + '–' + (op.to || '');
    const blk = blocks.find((b) => b.range === range || b.from === op.from);
    const groupKey = range || 'Operaciones';
    (op.missing || []).forEach((m) => {
      const id = 'm|' + groupKey + '|' + (op.op || op.label || '') + '|' + (m.key || _stableSlug(m.label));
      pushUnique({
        id,
        kind: 'missing',
        groupKey,
        groupLabel: op.label || '',
        groupLine: blk ? blk.line : 1,
        severity: m.priority === 'requerido' ? 'warning' : 'info',
        badge: (m.priority === 'requerido' ? '✍️ FALTA REQUERIDO: ' : '💡 RECOMENDADO: ') + m.label,
        agent: 'completitud',
        message: 'Operación ' + (op.label || '') + ' (' + range + ') · Sugerencia: ' + (m.hint || ''),
        evidence: blk ? { line: blk.line, quote: blk.text.slice(0, 80) } : null,
        standard: m.priority === 'requerido' ? 'Campo obligatorio' : 'Campo recomendado',
        suggestion: 'Complete «' + m.label + '» en el bloque ' + range + '.',
        missingLabel: m.label,
        missingHint: m.hint || '',
        blockFrom: op.from,
      });
    });
  });

  const headerMissing = (comp && comp.header && comp.header.missing) || [];
  headerMissing.forEach((m) => {
    const id = 'h|' + (m.key || _stableSlug(m.label));
    pushUnique({
      id,
      kind: 'missing_header',
      groupKey: 'Encabezado y Cronología',
      groupLine: 1,
      severity: m.priority === 'requerido' ? 'warning' : 'info',
      badge: '📋 ENCABEZADO: ' + m.label,
      agent: 'completitud',
      message: 'Falta en encabezado · Ejemplo: ' + (m.hint || ''),
      evidence: { line: 1 },
      standard: m.priority === 'requerido' ? 'Encabezado obligatorio' : 'Encabezado recomendado',
      suggestion: 'Agregue ' + m.label + ' al inicio del reporte.',
      missingLabel: m.label,
      missingHint: m.hint || '',
    });
  });

  (tipsList || []).forEach((tip) => {
    const tStr = String(tip || '').trim();
    if (!tStr) return;
    const mTime = tStr.match(/\b(\d{1,2}:\d{2})\b/);
    const blk = mTime ? blocks.find((b) => b.from === mTime[1] || b.range.startsWith(mTime[1])) : null;
    pushUnique({
      id: 'tip|' + _stableSlug(tStr),
      kind: 'tip',
      groupKey: blk ? blk.range : 'Encabezado y Cronología',
      groupLine: blk ? blk.line : 1,
      severity: 'info',
      badge: '💡 CONSEJO DE REDACCIÓN',
      agent: 'auditor',
      message: tStr,
      evidence: blk ? { line: blk.line, quote: blk.text.slice(0, 80) } : null,
      standard: 'Buenas prácticas IADC / SPE',
      suggestion: 'Incorpore este detalle en el párrafo correspondiente o descártelo si no aplica.',
    });
  });

  return items;
}

function _syncChecklistItems(findings, comp, box2Text, preserveAndAutoResolve, tipsList) {
  const newItems = _buildChecklistItems(findings, comp, box2Text, tipsList);
  if (!preserveAndAutoResolve) {
    checklistState = {};
    newItems.forEach((it) => {
      if (it.severity === 'success') {
        checklistState[it.id] = { status: 'done', auto: true, reason: 'Verificado' };
      }
    });
    checklistBaselineItems = newItems;
    return;
  }

  const newIds = new Set(newItems.map((it) => it.id));
  const merged = [];

  newItems.forEach((it) => {
    const prev = checklistState[it.id];
    if (it.severity === 'success') {
      checklistState[it.id] = { status: 'done', auto: true, reason: 'Verificado' };
    } else if (prev && prev.status === 'done' && (it.severity === 'critical' || it.severity === 'warning')) {
      // Si reaparece un error tras editar, se reabre para revisión
      checklistState[it.id] = { status: 'pending' };
    }
    merged.push(it);
  });

  (checklistBaselineItems || []).forEach((prevItem) => {
    if (!newIds.has(prevItem.id) && prevItem.severity !== 'success') {
      const st = checklistState[prevItem.id];
      if (!st || st.status !== 'dismissed') {
        checklistState[prevItem.id] = { status: 'done', auto: true, reason: 'Verificado al re-auditar' };
      }
      merged.push(prevItem);
    }
  });

  checklistBaselineItems = merged;
}

function _getItemState(id) {
  return checklistState[id] || { status: 'pending' };
}

function setChecklistFilter(f) {
  checklistFilter = f || 'all';
  document.querySelectorAll('.chk-filter-btn').forEach((b) => {
    b.classList.toggle('active', b.getAttribute('data-filter') === checklistFilter);
  });
  renderChecklistBoard();
}

function _cleanMarkerInBox2(blockFrom, fieldLabel) {
  const ed = $('polishedTextInput');
  if (!ed || !fieldLabel) return;
  const lines = ed.value.split('\n');
  const esc = fieldLabel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  let changed = false;
  for (let i = 0; i < lines.length; i++) {
    if (blockFrom && !lines[i].trim().startsWith(blockFrom)) continue;
    lines[i] = lines[i].replace(/\[completar:\s*([^\]]+)\]/gi, (full, inner) => {
      const parts = inner.split(',').map((s) => s.trim()).filter((s) => s && !new RegExp('^' + esc + '$', 'i').test(s));
      changed = true;
      return parts.length ? '[completar: ' + parts.join(', ') + ']' : '';
    }).replace(/\s{2,}/g, ' ').trimEnd();
  }
  if (changed) {
    ed.value = lines.join('\n');
    box2Dirty = true;
    syncBox2Backdrop();
  }
}

function _replaceMarkerWithValue(blockFrom, fieldLabel, userValue) {
  const ed = $('polishedTextInput');
  if (!ed || !userValue.trim()) return false;
  const lines = ed.value.split('\n');
  const esc = (fieldLabel || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  let replaced = false;
  for (let i = 0; i < lines.length; i++) {
    if (blockFrom && !lines[i].trim().startsWith(blockFrom)) continue;
    if (/\[completar:[^\]]+\]/i.test(lines[i])) {
      lines[i] = lines[i].replace(/\[completar:\s*([^\]]+)\]/i, (full, inner) => {
        const parts = inner.split(',').map((s) => s.trim()).filter((s) => s && !new RegExp('^' + esc + '$', 'i').test(s));
        replaced = true;
        const valText = fieldLabel + ': ' + userValue.trim();
        return parts.length ? valText + ' [completar: ' + parts.join(', ') + ']' : valText;
      });
      break;
    }
  }
  if (replaced) {
    ed.value = lines.join('\n');
    box2Dirty = true;
    syncBox2Backdrop();
  }
  return replaced;
}

function _escapeHtml(s) {
  return String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

let activeSyncKey = null; // e.g. 't:08:00' or 'p:1'

function _computeEditorBlocks(text) {
  const lines = String(text || '').split('\n');
  const timeRx = /^\s*(\d{1,2}:\d{2})(?:\s*-\s*\d{1,2}:\d{2})?\b/;
  const metaRx = /^\s*(?:pozo|well|campo|field|operadora|operator|contratista|contractor|equipo|rig|taladro|fecha|date|d[ií]a|day|turno|shift|fluido|fluid)\s*[:=]/i;
  const hasAnyTime = lines.some((l) => timeRx.test(l));

  const lineMeta = [];
  const blocks = [];
  let curBlock = null;
  let paraCount = 0;

  lines.forEach((line, idx) => {
    const trimmed = line.trim();
    if (metaRx.test(trimmed)) {
      lineMeta.push({ key: 'hdr', band: -1, isHeader: true, blockStart: false });
      curBlock = null;
      return;
    }
    if (hasAnyTime) {
      const m = line.match(timeRx);
      if (m) {
        paraCount++;
        const key = 't:' + m[1];
        curBlock = { key, timeKey: m[1], blockIndex: blocks.length, band: paraCount % 2, startLine: idx, endLine: idx, lines: [line] };
        blocks.push(curBlock);
        const touchesPrev = idx > 0 && lines[idx - 1].trim() !== '';
        lineMeta.push({ key, band: curBlock.band, isHeader: false, blockStart: touchesPrev });
      } else if (!trimmed) {
        if (curBlock && curBlock.timeKey === null) curBlock = null;
        lineMeta.push({ key: null, band: -1, isHeader: false, blockStart: false });
      } else if (curBlock) {
        curBlock.endLine = idx;
        curBlock.lines.push(line);
        lineMeta.push({ key: curBlock.key, band: curBlock.band, isHeader: false, blockStart: false });
      } else {
        paraCount++;
        const key = 'p:' + paraCount;
        curBlock = { key, timeKey: null, blockIndex: blocks.length, band: paraCount % 2, startLine: idx, endLine: idx, lines: [line] };
        blocks.push(curBlock);
        const touchesPrev = idx > 0 && lines[idx - 1].trim() !== '';
        lineMeta.push({ key, band: curBlock.band, isHeader: false, blockStart: touchesPrev });
      }
    } else {
      if (!trimmed) {
        curBlock = null;
        lineMeta.push({ key: null, band: -1, isHeader: false, blockStart: false });
      } else {
        let isStart = false;
        if (!curBlock) {
          paraCount++;
          const key = 'p:' + paraCount;
          curBlock = { key, timeKey: null, blockIndex: blocks.length, band: paraCount % 2, startLine: idx, endLine: idx, lines: [line] };
          blocks.push(curBlock);
          isStart = idx > 0 && lines[idx - 1].trim() !== '';
        } else {
          curBlock.endLine = idx;
          curBlock.lines.push(line);
        }
        lineMeta.push({ key: curBlock.key, band: curBlock.band, isHeader: false, blockStart: isStart });
      }
    }
  });

  blocks.forEach((b) => { b.text = b.lines.join('\n'); });
  return { lines, lineMeta, blocks };
}

function _renderBackdrop(textareaEl, backdropEl, mode) {
  if (!textareaEl || !backdropEl) return;
  const { lines, lineMeta } = _computeEditorBlocks(textareaEl.value || '');
  const staleTimeKeys = new Set();
  if (mode === 'en' && Object.keys(translatedSpanishSnapshot).length) {
    _parseTimedLines(($('polishedTextInput') || {}).value || '').forEach((r) => {
      if (translatedSpanishSnapshot[r.time] !== undefined && translatedSpanishSnapshot[r.time] !== r.body) {
        const startT = (r.time.match(/^(\d{1,2}:\d{2})/) || [])[1];
        if (startT) staleTimeKeys.add('t:' + startT);
      }
    });
  }
  const enFlaggedRx = (mode === 'en' && latestEnglishFlaggedTokens.length)
    ? new RegExp('\\b(' + latestEnglishFlaggedTokens.map((t) => String(t).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')\\b', 'gi')
    : null;
  let blankIdx = 0;
  const htmlLines = lines.map((rawLine, idx) => {
    const meta = lineMeta[idx] || { key: null, band: -1 };
    let lineHtml = _escapeHtml(rawLine);
    if (mode === true || mode === 'es') {
      lineHtml = lineHtml.replace(/\[completar:[^\]]+\]/gi, (m) => '<mark class="hl-blank" data-blank-idx="' + (blankIdx++) + '">' + m + '</mark>');
      lineHtml = lineHtml.replace(/\b(ok|varios|aprox\.?)\b/gi, (m) => '<mark class="hl-vague">' + m + '</mark>');
    } else if (mode === 'en') {
      lineHtml = lineHtml.replace(/\[(?:complete|completar):[^\]]+\]/gi, (m) => '<mark class="hl-blank" data-blank-idx="' + (blankIdx++) + '">' + m + '</mark>');
      if (enFlaggedRx) {
        lineHtml = lineHtml.replace(enFlaggedRx, (m) => '<mark class="hl-vague">' + m + '</mark>');
      }
    }
    const cls = ['hl-line'];
    if (activeSyncKey && meta.key === activeSyncKey) cls.push('hl-band-active');
    else if (meta.key && staleTimeKeys.has(meta.key)) cls.push('hl-band-stale');
    else if (meta.band === 0) cls.push('hl-band-even');
    else if (meta.band === 1) cls.push('hl-band-odd');
    if (meta.blockStart) cls.push('hl-block-start');
    return '<div class="' + cls.join(' ') + '">' + (lineHtml || '&#8203;') + '</div>';
  });
  backdropEl.innerHTML = htmlLines.join('');
  backdropEl.scrollTop = textareaEl.scrollTop;
}

function syncBox1Backdrop() {
  _renderBackdrop($('rawTextInput'), $('box1Backdrop'), false);
}

function syncBox2Backdrop() {
  _renderBackdrop($('polishedTextInput'), $('box2Backdrop'), true);
}

function syncBox4Backdrop() {
  _renderBackdrop($('englishOutputBox'), $('box4Backdrop'), 'en');
}

let _activeBlankCtx = null;

function hideBlankPopover(markDismissed) {
  const pop = $('blankQuickPopover');
  if (pop) pop.style.display = 'none';
  if (markDismissed && _activeBlankCtx) {
    _activeBlankCtx.dismissed = true;
    if (_activeBlankCtx.textarea) _activeBlankCtx.textarea.focus();
  } else if (!markDismissed) {
    _activeBlankCtx = null;
  }
}

function _findBlankAtCursor(textareaEl) {
  if (!textareaEl) return null;
  const txt = textareaEl.value || '';
  const pos = textareaEl.selectionStart || 0;
  const rx = /\[(?:completar|complete):[^\]]+\]/gi;
  let m;
  let idx = 0;
  while ((m = rx.exec(txt)) !== null) {
    const start = m.index;
    const end = start + m[0].length;
    if (pos >= start && pos <= end) {
      return { start, end, tokenText: m[0], idx };
    }
    idx++;
  }
  return null;
}

function _getParagraphAround(text, startPos) {
  const before = text.slice(0, startPos);
  const after = text.slice(startPos);
  const prevBreak = before.lastIndexOf('\n\n');
  const nextBreak = after.indexOf('\n\n');
  return text.slice(prevBreak === -1 ? 0 : prevBreak + 2, nextBreak === -1 ? text.length : startPos + nextBreak);
}

function _buildBlankChips(tokenText, paraText) {
  const chips = [];
  if (/\b(descanso|esper[oó]\s+luz|standby|espera\s+de)\b/i.test(paraText)) {
    chips.push({ label: '🚫 No aplica en este bloque (quitar)', action: 'remove', dismiss: true });
  }
  if (/\bbpm\b/i.test(tokenText) && /\bbbl\/min\b/i.test(paraText)) {
    chips.push({ label: '✓ Ya está en bbl/min (quitar)', action: 'remove', dismiss: true });
  }
  if (/alambre|wire/i.test(tokenText)) {
    ['0.125"', '0.108"', '0.092"'].forEach((v) => chips.push({ label: v, value: v }));
  }
  if (/prueba\s*pce|lubricador|bop|pressure\s*test/i.test(tokenText)) {
    ['3000 psi x 10 min OK', '5000 psi x 15 min OK'].forEach((v) => chips.push({ label: v, value: v }));
  }
  if (/peso|wob|klb|tensi[oó]n|overpull/i.test(tokenText)) {
    ['15 klb', '0 overpull'].forEach((v) => chips.push({ label: v, value: v }));
  }
  if (/fluido|densidad|ppg/i.test(tokenText)) {
    ['8.34 ppg agua', '9.0 ppg KCl'].forEach((v) => chips.push({ label: v, value: v }));
  }
  return chips;
}

function _replaceActiveBlank(replacement) {
  if (!_activeBlankCtx || !_activeBlankCtx.textarea) return;
  const { textarea, start, end } = _activeBlankCtx;
  pushEditorUndo(textarea.id === 'englishOutputBox' ? 'box4' : 'box2');
  const txt = textarea.value || '';
  const before = txt.slice(0, start);
  const after = txt.slice(end);
  let nextVal;
  let caretPos;
  if (!replacement) {
    const cleanBefore = before.replace(/[ \t]+$/, '');
    const cleanAfter = after.replace(/^[ \t]+/, '');
    const needSpace = cleanBefore && cleanAfter && !/[\n\r]$/.test(cleanBefore) && !/^[\n\r.,;:]/.test(cleanAfter);
    nextVal = cleanBefore + (needSpace ? ' ' : '') + cleanAfter;
    caretPos = cleanBefore.length;
  } else {
    nextVal = before + replacement + after;
    caretPos = start + replacement.length;
  }
  textarea.value = nextVal;
  if (textarea.id === 'polishedTextInput') {
    box2Dirty = true;
    syncBox2Backdrop();
    syncBox4Backdrop();
  } else if (textarea.id === 'englishOutputBox') {
    syncBox4Backdrop();
  }
  captureActiveTabState();
  _activeBlankCtx = null;
  const pop = $('blankQuickPopover');
  if (pop) pop.style.display = 'none';
  textarea.focus();
  textarea.setSelectionRange(caretPos, caretPos);
}

function applyBlankPopoverInput() {
  const inp = $('blankPopInput');
  const val = inp ? inp.value.trim() : '';
  if (!val) {
    removeActiveBlankToken();
    return;
  }
  _replaceActiveBlank(val);
}

function removeActiveBlankToken() {
  _replaceActiveBlank('');
}

function nextBlankFromPopover() {
  hideBlankPopover(false);
  focusNextPlaceholder();
}

function maybeShowBlankPopover(textareaEl, backdropEl, fromExplicitFocus) {
  const pop = $('blankQuickPopover');
  if (!pop || !textareaEl || !backdropEl) return;
  const found = _findBlankAtCursor(textareaEl);
  if (!found) {
    _activeBlankCtx = null;
    pop.style.display = 'none';
    return;
  }
  if (!fromExplicitFocus && _activeBlankCtx && _activeBlankCtx.dismissed &&
      _activeBlankCtx.start === found.start && _activeBlankCtx.end === found.end &&
      _activeBlankCtx.textarea === textareaEl) {
    return;
  }

  const sameToken = _activeBlankCtx && _activeBlankCtx.textarea === textareaEl &&
    _activeBlankCtx.start === found.start && _activeBlankCtx.end === found.end;
  _activeBlankCtx = { textarea: textareaEl, backdrop: backdropEl, ...found, dismissed: false };

  const lbl = $('blankPopLabel');
  if (lbl) lbl.innerText = '✍️ ' + found.tokenText;

  const inp = $('blankPopInput');
  if (inp && !sameToken) inp.value = '';

  const chipsBox = $('blankPopChips');
  if (chipsBox) {
    chipsBox.innerHTML = '';
    const para = _getParagraphAround(textareaEl.value || '', found.start);
    const chips = _buildBlankChips(found.tokenText, para);
    const hasMulti = found.tokenText.includes(',');
    chips.forEach((c) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'blank-chip-btn' + (c.dismiss ? ' chip-dismiss' : '');
      b.innerText = c.label;
      b.addEventListener('click', () => {
        if (c.action === 'remove') {
          removeActiveBlankToken();
        } else if (!hasMulti && !(inp && inp.value.trim())) {
          _replaceActiveBlank(c.value);
        } else if (inp) {
          inp.value = inp.value.trim() ? inp.value.trim() + ', ' + c.value : c.value;
          inp.focus();
        }
      });
      chipsBox.appendChild(b);
    });
    chipsBox.style.display = chips.length ? 'flex' : 'none';
  }

  pop.style.display = 'flex';
  const markEl = backdropEl.querySelector('.hl-blank[data-blank-idx="' + found.idx + '"]');
  const taRect = textareaEl.getBoundingClientRect();
  const mRect = markEl ? markEl.getBoundingClientRect() : { left: taRect.left + 16, top: taRect.top + 16, bottom: taRect.top + 36 };
  const popW = pop.offsetWidth || 340;
  const popH = pop.offsetHeight || 130;
  let left = Math.min(Math.max(12, mRect.left), window.innerWidth - popW - 12);
  let top = mRect.bottom + 6;
  if (top + popH > window.innerHeight - 12) {
    top = Math.max(12, mRect.top - popH - 6);
  }
  pop.style.left = left + 'px';
  pop.style.top = top + 'px';

  if (fromExplicitFocus && inp) {
    setTimeout(() => inp.focus(), 0);
  }
}

function _getCursorBlock(textareaEl) {
  if (!textareaEl) return null;
  const pos = textareaEl.selectionStart || 0;
  const lineIdx = (textareaEl.value || '').slice(0, pos).split('\n').length - 1;
  const parsed = _computeEditorBlocks(textareaEl.value || '');
  const meta = parsed.lineMeta[lineIdx];
  if (!meta || !meta.key || meta.isHeader) return null;
  const blk = parsed.blocks.find((b) => b.key === meta.key);
  return blk ? { ...blk, allBlocks: parsed.blocks } : null;
}

function _scrollEditorToBlock(textareaEl, backdropEl, targetKey, forceCenter) {
  if (!textareaEl || !targetKey) return;
  let blockTop = null;
  let blockBottom = null;
  if (backdropEl) {
    const activeLines = backdropEl.querySelectorAll('.hl-band-active');
    if (activeLines.length) {
      const first = activeLines[0];
      const last = activeLines[activeLines.length - 1];
      blockTop = first.offsetTop;
      blockBottom = last.offsetTop + last.offsetHeight;
    }
  }
  if (blockTop === null) {
    const parsed = _computeEditorBlocks(textareaEl.value || '');
    const blk = parsed.blocks.find((b) => b.key === targetKey);
    if (!blk) return;
    blockTop = Math.max(0, blk.startLine * 20);
    blockBottom = blockTop + 40;
  }
  const viewH = textareaEl.clientHeight || 300;
  const curTop = textareaEl.scrollTop || 0;
  const isVisible = blockTop >= curTop + 8 && blockTop <= curTop + viewH - 56;
  if (isVisible && !forceCenter) return;
  const targetTop = Math.max(0, blockTop - Math.round(viewH * 0.18));
  textareaEl.scrollTop = targetTop;
  if (backdropEl) backdropEl.scrollTop = targetTop;
}

function syncPeerBoxFromCursor(source) {
  const editors = {
    box1: { el: $('rawTextInput'), bd: $('box1Backdrop') },
    box2: { el: $('polishedTextInput'), bd: $('box2Backdrop') },
    box4: { el: $('englishOutputBox'), bd: $('box4Backdrop') },
  };
  const src = editors[source];
  if (!src || !src.el) return;
  const blk = _getCursorBlock(src.el);
  const newKey = blk ? blk.key : null;
  if (newKey !== activeSyncKey) {
    activeSyncKey = newKey;
  }
  syncBox1Backdrop();
  syncBox2Backdrop();
  syncBox4Backdrop();
  if (!activeSyncKey) return;

  Object.keys(editors).forEach((k) => {
    if (k === source) return;
    if (k === 'box2' && isBlocksMode && $('blocksEditorBox')) {
      const cards = $('blocksEditorBox').querySelectorAll('.blk-card');
      cards.forEach((c) => {
        const inp = c.querySelector('.blk-time-input');
        const t = inp ? (inp.value.match(/^\s*(\d{1,2}:\d{2})/) || [])[1] : null;
        const match = t && activeSyncKey === 't:' + t;
        c.classList.toggle('blk-sync-active', !!match);
        if (match) c.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      });
      return;
    }
    const peer = editors[k];
    if (peer && peer.el) _scrollEditorToBlock(peer.el, peer.bd, activeSyncKey);
  });
}

async function retranslateActiveParagraph() {
  const polEl = $('polishedTextInput');
  const outEl = $('englishOutputBox');
  const btn = $('btnRetranslateParagraph');
  if (!polEl || !outEl) return;

  let targetKey = null;
  if (document.activeElement === outEl) {
    const enBlk = _getCursorBlock(outEl);
    if (enBlk) targetKey = enBlk.key;
  } else if (document.activeElement === polEl) {
    const esCursorBlk = _getCursorBlock(polEl);
    if (esCursorBlk) targetKey = esCursorBlk.key;
  }
  if (!targetKey) targetKey = activeSyncKey;

  const parsedEs = _computeEditorBlocks(polEl.value || '');
  const esBlk = (targetKey && parsedEs.blocks.find((b) => b.key === targetKey)) || _getCursorBlock(polEl);
  if (!esBlk || !esBlk.text.trim()) {
    showToast('Coloque el cursor dentro del párrafo o bloque horario que desea re-traducir (en Caja 2 o Caja 4).', 'warning');
    return;
  }

  const well = ($('wellNameInput') || {}).value.trim() || 'Yopo-1';
  const style = ($('translationStyleSelect') || {}).value || 'openwells';
  const disc = ($('disciplineSelect') || {}).value ||
    (window.latestAuditData && window.latestAuditData.detected_discipline && window.latestAuditData.detected_discipline.code) || null;

  if (btn) { btn.disabled = true; btn.innerText = '⏳ Traduciendo...'; }
  try {
    const { res, data } = await _fetchWithVaultFailover('/api/translate', (apiKey, provider) => ({
      polished_spanish: esBlk.text,
      well_name: well,
      api_key: apiKey,
      provider: provider,
      discipline: disc,
      style: style,
    }), 'translate');
    if (!res.ok) throw new Error(data.error || 'Error al re-traducir párrafo');

    const newEnPara = (data.english_iadc || '').trim();
    const curEn = (outEl.value || '').trim();
    pushEditorUndo('box4');
    if (!curEn) {
      outEl.value = newEnPara;
    } else {
      const parsedEn = _computeEditorBlocks(outEl.value || '');
      const targetEnBlk = parsedEn.blocks.find((b) => b.key === esBlk.key) || parsedEn.blocks[esBlk.blockIndex];
      if (targetEnBlk) {
        const lines = parsedEn.lines.slice();
        lines.splice(targetEnBlk.startLine, targetEnBlk.endLine - targetEnBlk.startLine + 1, ...newEnPara.split('\n'));
        outEl.value = _spaceEventParagraphsClient(lines.join('\n'));
      } else {
        outEl.value = _spaceEventParagraphsClient(curEn + '\n\n' + newEnPara);
      }
    }

    _parseTimedLines(esBlk.text).forEach((r) => {
      translatedSpanishSnapshot[r.time] = r.body;
    });
    activeSyncKey = esBlk.key;
    syncBox1Backdrop();
    syncBox2Backdrop();
    syncBox4Backdrop();
    if (isAlignedMode) renderAlignedTable();
    verifyEnglishBox();
    captureActiveTabState();
    showToast('✓ Párrafo re-traducido al inglés IADC.', 'success');
  } catch (err) {
    showToast('Error al re-traducir párrafo: ' + err.message);
  } finally {
    if (btn) { btn.disabled = false; btn.innerHTML = svgIco('i-target') + ' Re-traducir párrafo'; }
  }
}

async function auditActiveParagraph() {
  const rawEl = $('rawTextInput');
  const polEl = $('polishedTextInput');
  const btn = $('btnAuditParagraph');
  if (!rawEl || !polEl) return;
  const blk = _getCursorBlock(rawEl);
  if (!blk || !blk.text.trim()) {
    showToast('Coloque el cursor dentro del párrafo o bloque horario que desea auditar en Caja 1.', 'warning');
    rawEl.focus();
    return;
  }

  const headerLines = (rawEl.value || '').split('\n').filter((l) =>
    /^\s*(?:pozo|well|fluido|fluid|equipo|rig)\s*[:=]/i.test(l)
  ).slice(0, 3);
  const prevBlk = blk.blockIndex > 0 ? blk.allBlocks[blk.blockIndex - 1] : null;
  const ctxParts = [];
  if (headerLines.length) ctxParts.push(headerLines.join(' | '));
  if (prevBlk && prevBlk.text) ctxParts.push('Bloque anterior: ' + prevBlk.text.replace(/\s+/g, ' ').slice(0, 180));
  const contextHint = ctxParts.join('\n');

  const well = ($('wellNameInput') || {}).value.trim();
  const start = ($('periodStartInput') || {}).value || '00:00';
  const end = ($('periodEndInput') || {}).value || '24:00';

  if (btn) { btn.disabled = true; btn.innerText = '⏳ Auditando...'; }
  try {
    const { res, data } = await _fetchWithVaultFailover('/api/audit', (apiKey, provider) => ({
      raw_text: blk.text,
      well_name: well,
      period_start: start,
      period_end: end,
      api_key: apiKey,
      provider: provider,
      use_ai: true,
      persist_well_state: false,
      mode: blk.timeKey ? 'timed' : 'fragment',
      context_hint: contextHint || null,
    }), 'audit');
    if (!res.ok) throw new Error(data.error || 'Error al auditar párrafo');

    const newPara = (data.corrected_spanish || blk.text).trim();
    const curPol = (polEl.value || '').trim();
    pushEditorUndo('box2');
    if (!curPol) {
      polEl.value = newPara;
    } else {
      const parsedPol = _computeEditorBlocks(curPol);
      const targetBlk = parsedPol.blocks.find((b) => b.key === blk.key) || parsedPol.blocks[blk.blockIndex];
      if (targetBlk) {
        const lines = parsedPol.lines.slice();
        lines.splice(targetBlk.startLine, targetBlk.endLine - targetBlk.startLine + 1, ...newPara.split('\n'));
        polEl.value = lines.join('\n');
      } else {
        polEl.value = curPol + (blk.timeKey ? '\n' : '\n\n') + newPara;
      }
    }

    const aiFromPara = (data.agent_findings || []).filter((f) => !DETERMINISTIC_AGENTS.has(f.agent));
    if (aiFromPara.length) {
      lastAiFindings = lastAiFindings.concat(aiFromPara);
    }

    activeSyncKey = blk.key;
    box2Dirty = true;
    syncBox1Backdrop();
    syncBox2Backdrop();
    await reauditBox2();
    showToast('✅ Párrafo auditado y actualizado en Caja 2 sin tocar los demás.', 'success');
  } catch (err) {
    showToast('Error al auditar párrafo: ' + err.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.innerText = '🎯 Auditar párrafo'; }
  }
}

function applyChecklistAutofix(itemId) {
  const item = checklistBaselineItems.find((x) => x.id === itemId);
  if (!item) return;
  const patch = item.autofix || (item.rawFinding && item.rawFinding.rewrite);
  if (!patch) return;
  const ed = $('polishedTextInput');
  if (!ed) return;
  if (ed.value.includes(patch.old)) {
    pushEditorUndo('box2');
    ed.value = ed.value.replace(patch.old, patch.new);
    box2Dirty = true;
    syncBox2Backdrop();
  } else if (item.evidence && item.evidence.line) {
    focusLineInBox2(item.evidence.line, item.evidence.quote);
  }
  checklistState[itemId] = { status: 'done', auto: false, reason: item.autofix ? 'Corrección aplicada' : 'Mejora aplicada' };
  renderChecklistBoard();
  if (isBlocksMode) renderBlocksEditor();
  captureActiveTabState();
}

function markChecklistItem(itemId) {
  checklistState[itemId] = { status: 'done', auto: false, reason: 'Confirmado' };
  renderChecklistBoard();
  captureActiveTabState();
}

function dismissChecklistItem(itemId, reasonText) {
  const item = checklistBaselineItems.find((x) => x.id === itemId);
  const reason = (reasonText || '').trim() || 'No aplica en este turno';
  checklistState[itemId] = { status: 'dismissed', reason };
  if (item && item.kind === 'missing' && item.missingLabel) {
    _cleanMarkerInBox2(item.blockFrom, item.missingLabel);
  }
  renderChecklistBoard();
  captureActiveTabState();
}

function restoreChecklistItem(itemId) {
  checklistState[itemId] = { status: 'pending' };
  renderChecklistBoard();
  captureActiveTabState();
}

function _buildChecklistCard(item) {
  const st = _getItemState(item.id);
  const sev = (item.severity || 'info').toLowerCase();
  const hasLine = item.evidence && item.evidence.line;
  const rw = item.rawFinding && item.rawFinding.rewrite;
  const isRewrite = !!rw || item.agent === 'redaccion';
  const isMissing = item.kind === 'missing' || item.kind === 'missing_header';
  const kindCls = isRewrite ? ' kind-rewrite' : (isMissing ? ' kind-missing' : '');
  const card = el('div', 'finding-card sev-' + sev + ' state-' + st.status + kindCls + (hasLine ? ' clickable' : ''));
  if (hasLine) {
    card.title = 'Clic para ubicar en Caja 2 y sincronizar Caja 1 y Caja 4';
    card.addEventListener('click', (e) => {
      if (e.target && e.target.closest('button, input, a, select')) return;
      focusLineInBox2(item.evidence.line, item.evidence.quote, card);
    });
  }

  const head = el('div', 'finding-head');
  if (sev === 'critical') head.appendChild(el('span', 'chk-tag-pill tag-crit', 'ERROR'));
  else if (isRewrite) head.appendChild(el('span', 'chk-tag-pill tag-rewrite', 'MEJORA'));
  else if (isMissing) head.appendChild(el('span', 'chk-tag-pill tag-miss', 'FALTA DATO'));
  else if (sev !== 'success') head.appendChild(el('span', 'chk-tag-pill tag-info', 'INFO'));

  head.appendChild(el('span', '', item.badge || 'Hallazgo'));
  head.appendChild(el('span', 'finding-agent', ' · ' + (item.agent || '')));
  if (st.status === 'done') {
    head.appendChild(el('span', 'chk-status-pill chk-status-done', st.auto ? '✅ Auto-verificado' : '✅ Resuelto'));
  } else if (st.status === 'dismissed') {
    head.appendChild(el('span', 'chk-status-pill chk-status-dismissed', '🚫 ' + (st.reason || 'Descartado')));
  }
  card.appendChild(head);

  if (item.message) card.appendChild(el('div', '', item.message));

  if (rw && rw.new) {
    card.appendChild(el('div', 'chk-rewrite-preview', 'Propuesta: ' + rw.new));
  }

  if (item.evidence && (item.evidence.quote || item.evidence.line)) {
    const evi = el('div', 'finding-evi');
    evi.textContent = (item.evidence.line ? 'L' + item.evidence.line + ' · ' : '') + (item.evidence.quote ? '«' + item.evidence.quote + '»' : '');
    if (hasLine) {
      evi.title = 'Clic para ir a L' + item.evidence.line + ' en Caja 2';
      evi.addEventListener('click', (e) => {
        e.stopPropagation();
        focusLineInBox2(item.evidence.line, item.evidence.quote, card);
      });
    }
    card.appendChild(evi);
  }

  const meta = el('div', 'finding-meta');
  if (item.standard) meta.appendChild(el('span', 'finding-std', '📏 ' + item.standard));
  if (item.suggestion) meta.appendChild(el('div', 'finding-fix', '✏️ ' + item.suggestion));
  if (meta.childNodes.length) card.appendChild(meta);

  const actions = el('div', 'chk-actions');
  if (hasLine) {
    const btnGo = el('button', 'chk-act-btn', '🎯 Ir L' + item.evidence.line);
    btnGo.type = 'button';
    btnGo.onclick = (e) => { e.stopPropagation(); focusLineInBox2(item.evidence.line, item.evidence.quote, card); };
    actions.appendChild(btnGo);
  }

  if (st.status === 'pending') {
    if ((item.autofix && item.autofix.old && item.autofix.new) || (rw && rw.old && rw.new)) {
      const btnFix = el('button', 'chk-act-btn chk-act-apply', rw ? '✨ Aplicar mejora' : '⚡ Aplicar');
      btnFix.type = 'button';
      btnFix.onclick = (e) => { e.stopPropagation(); applyChecklistAutofix(item.id); };
      actions.appendChild(btnFix);
    }
    if (item.kind === 'missing' && item.missingLabel) {
      const btnFill = el('button', 'chk-act-btn chk-act-apply', '✍️ Llenar');
      btnFill.type = 'button';
      btnFill.onclick = (e) => {
        e.stopPropagation();
        let row = card.querySelector('.chk-inline-fill');
        if (row) { row.remove(); return; }
        row = el('div', 'chk-inline-fill');
        const inp = el('input', 'chk-inline-input');
        inp.type = 'text';
        inp.placeholder = item.missingLabel + ' (ej. ' + (item.missingHint || 'valor') + ')';
        const okBtn = el('button', 'chk-act-btn chk-act-done', 'OK');
        okBtn.type = 'button';
        const submitFill = () => {
          if (!inp.value.trim()) return;
          const ok = _replaceMarkerWithValue(item.blockFrom, item.missingLabel, inp.value);
          if (!ok && hasLine) focusLineInBox2(item.evidence.line, item.evidence.quote);
          markChecklistItem(item.id);
        };
        okBtn.onclick = (ev) => { ev.stopPropagation(); submitFill(); };
        inp.addEventListener('keydown', (ev) => {
          if (ev.key === 'Enter') { ev.preventDefault(); submitFill(); }
          if (ev.key === 'Escape') row.remove();
        });
        row.appendChild(inp);
        row.appendChild(okBtn);
        card.appendChild(row);
        inp.focus();
      };
      actions.appendChild(btnFill);
    }
    const btnDone = el('button', 'chk-act-btn chk-act-done', '✓ Listo');
    btnDone.type = 'button';
    btnDone.onclick = (e) => { e.stopPropagation(); markChecklistItem(item.id); };
    actions.appendChild(btnDone);

    const btnDis = el('button', 'chk-act-btn chk-act-dismiss', '✕ Descartar');
    btnDis.type = 'button';
    let disTimer = null;
    btnDis.onclick = (e) => {
      e.stopPropagation();
      if (btnDis.dataset.confirming === '1') {
        if (disTimer) clearTimeout(disTimer);
        dismissChecklistItem(item.id, 'No aplica en este turno');
      } else {
        btnDis.dataset.confirming = '1';
        btnDis.classList.add('chk-act-confirming');
        btnDis.innerText = '¿Confirmar descarte?';
        disTimer = setTimeout(() => {
          btnDis.dataset.confirming = '';
          btnDis.classList.remove('chk-act-confirming');
          btnDis.innerText = '✕ Descartar';
        }, 3500);
      }
    };
    actions.appendChild(btnDis);

    const btnTeach = el('button', 'chk-act-btn chk-act-teach', '🧠 Enseñar');
    btnTeach.type = 'button';
    btnTeach.title = 'Corregir o enseñar una regla permanente a RigMind a partir de esta ficha';
    btnTeach.onclick = (e) => {
      e.stopPropagation();
      toggleTeachFeedbackBox(card, item);
    };
    actions.appendChild(btnTeach);
  } else {
    const btnRes = el('button', 'chk-act-btn', '↩ Restaurar');
    btnRes.type = 'button';
    btnRes.onclick = (e) => { e.stopPropagation(); restoreChecklistItem(item.id); };
    actions.appendChild(btnRes);
  }

  card.appendChild(actions);
  return card;
}

function renderChecklistBoard() {
  const container = $('findingsListContainer');
  const bar = $('chkFilterBar');
  if (!container) return;

  const items = checklistBaselineItems || [];
  let cPending = 0, cDone = 0, cDismissed = 0;
  items.forEach((it) => {
    const s = _getItemState(it.id).status;
    if (s === 'done') cDone++;
    else if (s === 'dismissed') cDismissed++;
    else cPending++;
  });

  if (bar) bar.style.display = items.length ? 'flex' : 'none';
  if ($('cntAll')) $('cntAll').innerText = items.length;
  if ($('cntPending')) $('cntPending').innerText = cPending;
  if ($('cntDone')) $('cntDone').innerText = cDone;
  if ($('cntDismissed')) $('cntDismissed').innerText = cDismissed;

  const badge = $('findingsCountBadge');
  if (badge && items.length) {
    badge.innerText = (cDone + cDismissed) + '/' + items.length + ' revisados';
    badge.className = 'badge ' + (cPending === 0 ? 'badge-emerald' : 'badge-cyan');
  }
  const btnT = $('btnTranslateStage2');
  if (btnT && !btnT.disabled && btnT.dataset.confirming !== '1') {
    btnT.innerText = cPending > 0 ? ('🚀 2. Traducir (' + cPending + ' pend.)') : '🚀 2. Traducir a Inglés IADC';
  }

  container.innerHTML = '';
  if (!items.length) return;

  const groupsMap = new Map();
  items.forEach((it) => {
    const k = it.groupKey || 'Encabezado y Cronología';
    if (!groupsMap.has(k)) {
      groupsMap.set(k, { key: k, line: it.groupLine || 1, label: it.groupLabel || '', items: [] });
    }
    const grp = groupsMap.get(k);
    if (!grp.label && it.groupLabel) grp.label = it.groupLabel;
    grp.items.push(it);
  });

  const sortedGroups = Array.from(groupsMap.values()).sort((a, b) => {
    if (a.key === 'Encabezado y Cronología') return -1;
    if (b.key === 'Encabezado y Cronología') return 1;
    return a.key.localeCompare(b.key);
  });

  let renderedCount = 0;
  sortedGroups.forEach((grp) => {
    const visible = grp.items.filter((it) => {
      if (checklistFilter === 'all') return true;
      return _getItemState(it.id).status === checklistFilter;
    });
    if (!visible.length) return;
    renderedCount += visible.length;

    const gDone = grp.items.filter((it) => _getItemState(it.id).status === 'done').length;
    const gPend = grp.items.filter((it) => _getItemState(it.id).status === 'pending').length;
    const gDis = grp.items.filter((it) => _getItemState(it.id).status === 'dismissed').length;

    const box = el('div', 'chk-group');
    const head = el('div', 'chk-group-head');
    head.title = 'Clic para ir a este bloque en Caja 2';
    head.onclick = () => focusLineInBox2(grp.line, null);
    head.appendChild(el('span', '', grp.key + (grp.label ? ' · ' + grp.label : '')));
    head.appendChild(el('span', 'chk-group-stats', gDone + ' ✅ · ' + gPend + ' ⏳ · ' + gDis + ' 🚫'));
    box.appendChild(head);

    const listEl = el('div', 'chk-group-items');
    visible.sort((a, b) => {
      const rank = { pending: 0, dismissed: 1, done: 2 };
      return (rank[_getItemState(a.id).status] || 0) - (rank[_getItemState(b.id).status] || 0);
    });
    visible.forEach((it) => listEl.appendChild(_buildChecklistCard(it)));
    box.appendChild(listEl);
    container.appendChild(box);
  });

  if (!renderedCount) {
    container.appendChild(el('div', 'chk-hint', 'No hay ítems en este filtro.'));
  }
}

function findingCard(f) {
  const sev = (f.severity || 'info').toLowerCase();
  const isTranslationQaqc = f.agent === 'translation-qaqc';
  const hasLine = f.evidence && f.evidence.line;
  const card = el('div', 'finding-card sev-' + sev + ((hasLine || isTranslationQaqc) ? ' clickable' : ''));
  if (isTranslationQaqc) {
    card.title = 'Clic para ubicar en Caja 4 (Inglés) y sincronizar Caja 2';
    card.addEventListener('click', () => focusTranslationFinding(f, card));
  } else if (hasLine) {
    card.title = 'Clic para ubicar en Caja 2 y sincronizar Caja 1 y Caja 4';
    card.addEventListener('click', () => focusLineInBox2(f.evidence.line, f.evidence.quote, card));
  }
  const head = el('div', 'finding-head', f.badge || 'Hallazgo');
  const agent = el('span', 'finding-agent', ' · ' + (f.agent || ''));
  head.appendChild(agent);
  card.appendChild(head);
  if (f.message) card.appendChild(el('div', '', f.message));

  if (f.evidence && (f.evidence.quote || f.evidence.line)) {
    const evi = el('div', 'finding-evi');
    evi.textContent = (f.evidence.line ? 'L' + f.evidence.line + ' · ' : '') + (f.evidence.quote ? '«' + f.evidence.quote + '»' : '');
    card.appendChild(evi);
  }
  const meta = el('div', 'finding-meta');
  if (f.standard) {
    const std = el('span', 'finding-std', '📏 ' + f.standard);
    meta.appendChild(std);
  }
  if (f.suggestion) {
    const fix = el('div', 'finding-fix', '✏️ ' + f.suggestion);
    meta.appendChild(fix);
  }
  if (meta.childNodes.length) card.appendChild(meta);
  return card;
}

function renderFindings(list, prepend, clearFirst) {
  const container = $('findingsListContainer');
  if (!container) return;
  if (clearFirst) container.innerHTML = '';
  (list || []).forEach((f) => {
    const card = findingCard(f);
    if (prepend) container.prepend(card);
    else container.appendChild(card);
  });
}

function renderCompleteness(comp) {
  const container = $('findingsListContainer');
  if (!container || !comp) return;

  const block = el('div', 'chk-block');
  const title = el('div', 'chk-title',
    'Checklist por operación · ' + comp.score + '% (' + comp.level + ')');
  block.appendChild(title);

  (comp.by_operation || []).forEach((op) => {
    const head = el('div', 'chk-row');
    head.appendChild(el('span', 'chk-ok', '▸'));
    head.appendChild(el('span', '', op.label + '  [' + op.from + '–' + op.to + '] · ' + op.score + '%'));
    block.appendChild(head);
    (op.missing || []).forEach((m) => {
      const row = el('div', 'chk-row');
      row.appendChild(el('span', 'chk-miss', m.priority === 'requerido' ? '✗' : '·'));
      row.appendChild(el('span', 'chk-miss', m.label));
      row.appendChild(el('span', 'chk-hint', '— ' + m.hint));
      block.appendChild(row);
    });
  });

  const header = comp.header || {};
  if ((header.missing || []).length) {
    block.appendChild(el('div', 'chk-title', 'Encabezado del reporte'));
    header.missing.forEach((m) => {
      const row = el('div', 'chk-row');
      row.appendChild(el('span', 'chk-miss', m.priority === 'requerido' ? '✗' : '·'));
      row.appendChild(el('span', 'chk-miss', m.label));
      row.appendChild(el('span', 'chk-hint', '— ' + m.hint));
      block.appendChild(row);
    });
  }
  container.appendChild(block);
}

function setChip(id, cls, text) {
  const chip = $(id);
  if (!chip) return;
  chip.className = 'pf-chip ' + cls;
  chip.innerText = text;
}

/* ------------------------------------------------------------------ */
/* Etapa 1: auditar y re-auditar                                       */
/* ------------------------------------------------------------------ */
const DETERMINISTIC_AGENTS = new Set([
  'chrono', 'oilfield-editor', 'cementing', 'tally', 'rig-move',
  'bop', 'well-control', 'completeness', 'well', 'ai',
]);

function applyAuditResponse(data, start, end, opts) {
  const options = opts || {};
  window.latestAuditData = data;
  const notice = $('gapNoticeText');
  const btnT = $('btnTranslateStage2');
  const period = data.period || {};
  const pf = data.preflight || {};
  const win = period.window || { from: start, to: end };

  const isFrag = data.mode === 'fragment';
  document.body.classList.toggle('is-fragment-mode', isFrag);
  $('calcDurText').innerText = isFrag ? 'Nota libre' : ((period.total_duration || 0) + ' h');
  const bal = $('timeBalanceBadge');
  if (bal) {
    if (isFrag) {
      bal.innerText = '📝 Fragmento sin horas';
      bal.className = 'badge badge-cyan';
    } else {
      bal.innerText = 'Lapso ' + win.from + '–' + win.to + ' · ' + (period.coverage_pct || 0) + '%';
      bal.className = 'badge ' + ((period.coverage_pct || 0) >= 99.5 ? 'badge-emerald' : 'badge-amber');
    }
  }
  if (notice) {
    const bits = [];
    if (isFrag) {
      bits.push('📝 Modo fragmento (sin horas)');
    } else {
      if ((pf.gaps_hours || 0) > 0) bits.push('⚠️ ' + pf.gaps_hours + ' h sin registro');
      if ((pf.overlaps_hours || 0) > 0) bits.push('⚠️ ' + pf.overlaps_hours + ' h solapadas');
      if (!bits.length) bits.push('✅ lapso cubierto sin huecos');
      bits.push('⏱️ ' + (period.events || []).length + ' eventos');
    }
    if (data.detected_discipline && data.detected_discipline.label) {
      bits.push('🧭 ' + data.detected_discipline.label);
    }
    if (data.ai_status && data.ai_status.connected) {
      bits.push('⚡ IA: ' + (data.ai_status.engine || ''));
    } else if (data.ai_status && data.ai_status.error) {
      bits.push('⚠️ IA no disponible: reglas locales');
    } else if (options.preserveAi && lastAiFindings.length) {
      bits.push('⚡ Reglas locales + ' + lastAiFindings.length + ' hallazgos IA previos');
    }
    notice.innerHTML = '<span style="color:var(--text-muted);font-weight:600;">' + bits.join(' · ') + '</span>';
  }

  const dSel = $('disciplineSelect');
  if (dSel && data.detected_discipline) {
    const autoOpt = dSel.querySelector('option[value=""]');
    if (autoOpt) autoOpt.textContent = '🧭 Auto: ' + (data.detected_discipline.label || 'General');
    if (!options.keepDisciplineOverride) dSel.value = '';
  }

  $('polishedTextInput').value = data.corrected_spanish || '';
  syncBox2Backdrop();
  box2Dirty = false;
  $('diffViewBox').innerHTML = data.visual_diff_html || '';
  if (isDiffMode) toggleDiffMode();

  let findings = data.agent_findings || [];
  let tipsList = data.learning_tips || [];
  if (!options.preserveAi) {
    lastAiFindings = (data.ai_status && data.ai_status.connected)
      ? findings.filter((f) => !DETERMINISTIC_AGENTS.has(f.agent))
      : [];
    lastAiTips = (data.ai_status && data.ai_status.connected) ? tipsList.slice() : [];
  } else if (lastAiFindings.length) {
    const existingMsgs = new Set(findings.map((f) => f.message));
    const preserved = lastAiFindings
      .filter((f) => !existingMsgs.has(f.message))
      .map((f) => Object.assign({}, f, { agent: (f.agent || 'ia') + ' (IA inicial)' }));
    findings = findings.concat(preserved);
    data.agent_findings = findings;
    if (lastAiTips.length) tipsList = Array.from(new Set(tipsList.concat(lastAiTips))).slice(0, 6);
  }

  const tips = $('tipsListContainer');
  if (tips) {
    tips.innerHTML = '';
    tips.style.display = 'none';
  }
  const tipsBtn = $('btnToggleTips');
  if (tipsBtn) tipsBtn.style.display = 'none';

  const comp = data.completeness || { score: 0, level: 'Sin datos', missing_required: [] };
  $('tierLabel').innerText = comp.level + ' · ' + comp.score + '%';
  $('tierLabel').style.color = comp.score >= 85 ? 'var(--emerald)' : comp.score >= 65 ? '#38BDF8' : 'var(--amber)';
  const bar = $('maturityProgressBar');
  bar.style.width = comp.score + '%';
  bar.style.background = comp.score >= 85 ? 'var(--emerald)' : comp.score >= 65 ? '#38BDF8' : 'var(--amber)';

  const missing = comp.missing_required || [];
  const missingTxt = missing.length
    ? 'Falta: ' + missing.slice(0, 3).map((m) => m.label + ' (' + m.from + '–' + m.to + ')').join(' · ')
    : 'No falta ningún campo obligatorio en las operaciones detectadas.';
  if ($('missingTipsText')) $('missingTipsText').innerText = missingTxt;
  if ($('completenessPill')) $('completenessPill').title = missingTxt;

  setChip('pfHoursChip', isFrag ? 'pf-ok' : ((period.coverage_pct || 0) >= 99.5 ? 'pf-ok' : 'pf-warn'),
    isFrag ? '📝 Modo: Nota libre' : ('⏱️ Lapso: ' + win.from + '–' + win.to + ' · ' + (period.coverage_pct || 0) + '%'));
  setChip('pfMathChip', (pf.critical || 0) > 0 ? 'pf-err' : 'pf-ok',
    (pf.critical || 0) > 0 ? '📐 Aritmética: ' + pf.critical + ' error(es)' : '📐 Aritmética: sin errores');
  setChip('pfNormsChip', comp.score >= 85 ? 'pf-ok' : 'pf-warn',
    '📏 Completitud: ' + comp.score + '%');
  setChip('pfBlanksChip', missing.length ? 'pf-warn' : 'pf-ok',
    missing.length ? '✍️ Faltan: ' + missing.length + ' campos' : '✍️ Campos obligatorios completos');

  _syncChecklistItems(findings, comp, data.corrected_spanish || '', !!options.preserveAi, tipsList);
  renderChecklistBoard();
  if (isBlocksMode) renderBlocksEditor();
  if (isAlignedMode) renderAlignedTable();
  captureActiveTabState();

  if (btnT) btnT.classList.add('btn-pulse');
}

async function _executeAudit(text, useAi, triggerBtn, busyLabel, idleLabel, opts) {
  const options = opts || {};
  const well = $('wellNameInput').value.trim();
  const start = ($('periodStartInput') || {}).value || '00:00';
  const end = ($('periodEndInput') || {}).value || '24:00';
  const notice = $('gapNoticeText');

  if (triggerBtn) { triggerBtn.disabled = true; triggerBtn.innerText = busyLabel; }
  if (notice) notice.innerHTML = '<span style="color:var(--cyan);font-weight:600;">⏳ Auditando el lapso...</span>';

  const mode = ($('auditModeSelect') || {}).value || 'auto';
  const discOverride = options.disciplineOverride !== undefined
    ? options.disciplineOverride
    : (($('disciplineSelect') || {}).value || '');

  try {
    const { res, data } = await _fetchWithVaultFailover('/api/audit', (apiKey, provider) => ({
      raw_text: text,
      well_name: well,
      period_start: start,
      period_end: end,
      api_key: apiKey,
      provider: provider,
      use_ai: useAi,
      persist_well_state: !!options.persistWellState,
      baseline_text: options.baselineText !== undefined ? options.baselineText : null,
      mode: options.mode || mode,
      discipline_override: discOverride || null,
    }), useAi ? 'audit' : 'offline');
    if (!res.ok) throw new Error(data.error || 'Error del servidor');
    applyAuditResponse(data, start, end, options);
  } catch (err) {
    if (notice) notice.innerHTML = '<span style="color:var(--crimson);font-weight:700;">❌ ' + err.message + '</span>';
    showToast('Error al auditar: ' + err.message);
  } finally {
    if (triggerBtn) { triggerBtn.disabled = false; triggerBtn.innerText = idleLabel; }
  }
}

async function runStage1Audit() {
  const raw = $('rawTextInput').value.trim();
  const notice = $('gapNoticeText');
  if (!raw) {
    $('rawTextInput').focus();
    if (notice) notice.innerHTML = '<span style="color:var(--crimson);font-weight:700;">⚠️ Pegue el reporte en la Caja 1.</span>';
    return;
  }
  const execAudit = () => _executeAudit(raw, true, $('btnAuditStage1'), '⏳ Auditando...', '⚡ 1. Auditar Reporte', { persistWellState: false });
  if (box2Dirty) {
    _armConfirmButton($('btnAuditStage1'), '¿Sobrescribir Caja 2?', execAudit);
    return;
  }
  await execAudit();
}

async function reauditBox2() {
  const polished = $('polishedTextInput').value.trim();
  if (!polished) {
    showToast('No hay texto en la Caja 2 para re-auditar.');
    return;
  }
  const baseline = ($('rawTextInput') || {}).value || '';
  await _executeAudit(polished, false, $('btnReauditBox2'), '⏳ Validando...', '🔄 Re-auditar', {
    persistWellState: false,
    preserveAi: true,
    baselineText: baseline.trim() ? baseline : null,
  });
}

/* ------------------------------------------------------------------ */
/* Editor: diff y navegación de campos                                 */
/* ------------------------------------------------------------------ */
function toggleDiffMode() {
  const wrap = $('box2EditorWrap') || $('polishedTextInput');
  const diffBox = $('diffViewBox');
  const blkBox = $('blocksEditorBox');
  const btn = $('btnToggleDiff');
  const btnBlk = $('btnToggleBlocks');
  if (!isDiffMode) {
    if (isBlocksMode) {
      isBlocksMode = false;
      if (blkBox) blkBox.style.display = 'none';
      if (btnBlk) btnBlk.innerText = '🧱 Por bloques';
    }
    if (wrap) wrap.style.display = 'none';
    diffBox.style.display = 'block';
    if (btn) btn.innerText = '✏️ Modo Editor';
    isDiffMode = true;
  } else {
    if (wrap) wrap.style.display = 'flex';
    diffBox.style.display = 'none';
    if (btn) btn.innerText = '🔍 Ver Diff';
    isDiffMode = false;
    syncBox2Backdrop();
  }
}

function _parseReportBlocks(txt) {
  const lines = (txt || '').split('\n');
  const rx = /^\s*(\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?)\s*[:;\-]?\s*(.*)$/;
  const headerLines = [];
  const events = [];
  lines.forEach((line) => {
    const m = line.match(rx);
    if (m) {
      events.push({
        time: m[1].replace(/\s+/g, ' '),
        body: (m[2] || '').trim(),
      });
    } else if (!events.length) {
      headerLines.push(line);
    } else if (line.trim()) {
      events[events.length - 1].body += (events[events.length - 1].body ? '\n' : '') + line.trim();
    }
  });
  return { header: headerLines.join('\n').trimEnd(), events };
}

function _serializeReportBlocks(parsed) {
  const parts = [];
  if (parsed.header && parsed.header.trim()) parts.push(parsed.header.trimEnd());
  (parsed.events || []).forEach((ev) => {
    const t = (ev.time || '').trim();
    const b = (ev.body || '').trim();
    if (!t && !b) return;
    parts.push((t ? t + ': ' : '') + b);
  });
  return parts.join('\n');
}

function _blockSemaphore(timeStr) {
  const norm = (timeStr || '').replace(/\s*-\s*/g, '–').trim();
  const items = (checklistBaselineItems || []).filter((it) => {
    if (!it.groupKey || it.groupKey === 'Encabezado y Cronología') return false;
    return it.groupKey === norm || (norm && it.groupKey.startsWith(norm.split('–')[0]));
  });
  let pend = 0, crit = 0;
  items.forEach((it) => {
    const st = _getItemState(it.id).status;
    if (st === 'pending') {
      pend++;
      if (it.severity === 'critical') crit++;
    }
  });
  if (crit > 0) return { cls: 'blk-crit', label: '🔴 ' + pend + ' pend.' };
  if (pend > 0) return { cls: 'blk-warn', label: '🟡 ' + pend + ' pend.' };
  return { cls: 'blk-ok', label: '🟢 Completo' };
}

function renderBlocksEditor() {
  const box = $('blocksEditorBox');
  const ed = $('polishedTextInput');
  if (!box || !ed) return;
  const parsed = _parseReportBlocks(ed.value);
  box.innerHTML = '';

  const syncBack = () => {
    ed.value = _serializeReportBlocks(parsed);
    box2Dirty = true;
    if (isAlignedMode) renderAlignedTable();
  };

  if (parsed.header || !parsed.events.length) {
    const hCard = el('div', 'blk-card');
    const hHead = el('div', 'blk-head');
    hHead.appendChild(el('span', 'chk-title', '📋 Encabezado del reporte'));
    hCard.appendChild(hHead);
    const hTa = el('textarea', 'blk-textarea');
    hTa.value = parsed.header || '';
    hTa.placeholder = 'POZO: ...\nFECHA: ...\nFLUIDO: ...';
    hTa.addEventListener('input', () => {
      parsed.header = hTa.value;
      syncBack();
    });
    hCard.appendChild(hTa);
    box.appendChild(hCard);
  }

  parsed.events.forEach((ev, idx) => {
    const sem = _blockSemaphore(ev.time);
    const card = el('div', 'blk-card ' + sem.cls);
    const head = el('div', 'blk-head');
    const left = el('div', '');
    left.style.display = 'flex';
    left.style.alignItems = 'center';
    left.style.gap = '8px';

    const tInp = el('input', 'blk-time-input');
    tInp.type = 'text';
    tInp.value = ev.time;
    tInp.title = 'Rango horario (HH:MM - HH:MM)';
    tInp.addEventListener('input', () => {
      ev.time = tInp.value;
      syncBack();
    });
    left.appendChild(tInp);
    left.appendChild(el('span', 'chk-group-stats', sem.label));
    head.appendChild(left);

    const right = el('div', '');
    right.style.display = 'flex';
    right.style.gap = '4px';
    const btnVal = el('button', 'chk-act-btn', '🔄 Validar');
    btnVal.type = 'button';
    btnVal.onclick = () => reauditBox2();
    right.appendChild(btnVal);

    const btnDel = el('button', 'chk-act-btn chk-act-dismiss', '✕');
    btnDel.type = 'button';
    btnDel.title = 'Eliminar este bloque';
    btnDel.onclick = () => {
      _armConfirmButton(btnDel, '¿Borrar?', () => {
        parsed.events.splice(idx, 1);
        syncBack();
        renderBlocksEditor();
      });
    };
    right.appendChild(btnDel);
    head.appendChild(right);
    card.appendChild(head);

    const ta = el('textarea', 'blk-textarea');
    ta.value = ev.body;
    ta.addEventListener('input', () => {
      ev.body = ta.value;
      syncBack();
    });
    card.appendChild(ta);
    box.appendChild(card);
  });

  const addBtn = el('button', 'blk-add-btn', '➕ Agregar bloque horario');
  addBtn.type = 'button';
  addBtn.onclick = () => {
    let nextFrom = ($('periodStartInput') || {}).value || '00:00';
    if (parsed.events.length) {
      const lastT = parsed.events[parsed.events.length - 1].time;
      const m = lastT.match(/-\s*(\d{1,2}:\d{2})/);
      if (m) nextFrom = m[1];
    }
    const endLimit = ($('periodEndInput') || {}).value || '24:00';
    parsed.events.push({ time: nextFrom + ' - ' + endLimit, body: '' });
    syncBack();
    renderBlocksEditor();
    const areas = box.querySelectorAll('.blk-textarea');
    if (areas.length) areas[areas.length - 1].focus();
  };
  box.appendChild(addBtn);
}

function toggleBlocksMode() {
  const wrap = $('box2EditorWrap') || $('polishedTextInput');
  const diffBox = $('diffViewBox');
  const blkBox = $('blocksEditorBox');
  const btn = $('btnToggleBlocks');
  const btnDiff = $('btnToggleDiff');
  if (!blkBox || !wrap) return;
  if (!isBlocksMode) {
    if (isDiffMode) {
      isDiffMode = false;
      if (diffBox) diffBox.style.display = 'none';
      if (btnDiff) btnDiff.innerText = '🔍 Ver Diff';
    }
    renderBlocksEditor();
    wrap.style.display = 'none';
    blkBox.style.display = 'flex';
    if (btn) btn.innerText = '📄 Texto completo';
    isBlocksMode = true;
  } else {
    wrap.style.display = 'flex';
    blkBox.style.display = 'none';
    if (btn) btn.innerText = '🧱 Por bloques';
    isBlocksMode = false;
    syncBox2Backdrop();
  }
}

function focusNextPlaceholder() {
  const editor = $('polishedTextInput');
  if (isDiffMode) toggleDiffMode();
  if (isBlocksMode) toggleBlocksMode();
  editor.focus();
  const text = editor.value;
  const regex = /\[[^\]\r\n]+\]/g;
  const pos = editor.selectionEnd || 0;
  regex.lastIndex = pos;
  let match = regex.exec(text);
  if (!match) {
    regex.lastIndex = 0;
    match = regex.exec(text);
  }
  if (match) {
    editor.setSelectionRange(match.index, match.index + match[0].length);
    const line = text.substring(0, match.index).split('\n').length;
    editor.scrollTop = Math.max(0, (line - 3) * 20);
    syncBox2Backdrop();
    maybeShowBlankPopover(editor, $('box2Backdrop'), true);
  } else {
    hideBlankPopover(false);
    showToast('✅ No quedan campos pendientes.');
  }
}

/* ------------------------------------------------------------------ */
/* Etapa 2: traducir                                                   */
/* ------------------------------------------------------------------ */
async function runStage2Translate() {
  const text = $('polishedTextInput').value.trim();
  const well = $('wellNameInput').value.trim();
  const btn = $('btnTranslateStage2');
  const out = $('englishOutputBox');

  if (!text) {
    showToast('Primero audite y complete el reporte en la Caja 2.');
    return;
  }
  const pendingMatches = text.match(/\[completar:[^\]]+\]/gi) || [];
  if (pendingMatches.length && !(btn && btn.dataset.confirming === '1')) {
    _armConfirmButton(btn, '¿Traducir con ' + pendingMatches.length + ' pendientes?', runStage2Translate);
    return;
  }
  if (btn && btn.dataset.confirming === '1') {
    if (btn._confirmTimer) clearTimeout(btn._confirmTimer);
    btn.dataset.confirming = '';
    btn.classList.remove('chk-act-confirming');
  }
  if (btn) { btn.disabled = true; btn.classList.remove('btn-pulse'); btn.innerText = '⏳ Traduciendo...'; }
  out.value = '⏳ Traduciendo con el proveedor seleccionado...';

  const style = ($('translationStyleSelect') || {}).value || 'openwells';
  const disc = (($('disciplineSelect') || {}).value) ||
    (window.latestAuditData && window.latestAuditData.detected_discipline && window.latestAuditData.detected_discipline.code) || null;

  try {
    const { res, data } = await _fetchWithVaultFailover('/api/translate', (apiKey, provider) => ({
      polished_spanish: text,
      well_name: well,
      api_key: apiKey,
      provider: provider,
      discipline: disc,
      style: style,
    }), 'translate');
    if (!res.ok) throw new Error(data.error || 'Error del servidor');
    out.value = data.english_iadc || '';
    _captureTranslationSnapshot(text);
    syncBox4Backdrop();
    if (isAlignedMode) renderAlignedTable();

    const engine = $('translationEngineBadge');
    if (engine) {
      engine.innerText = data.engine_source || '';
      engine.style.color = (data.engine_source || '').toLowerCase().includes('offline') ? 'var(--amber)' : 'var(--emerald)';
    }

    _renderTranslationQaqc(data.translation_qaqc || {});
    captureActiveTabState();
  } catch (err) {
    out.value = '❌ ' + err.message;
    showToast('Error al traducir: ' + err.message);
  } finally {
    if (btn) { btn.disabled = false; btn.innerText = '🚀 2. Traducir a Inglés IADC'; }
  }
}

function _renderTranslationQaqc(q) {
  latestEnglishFlaggedTokens = Array.isArray(q && q.flagged_tokens) ? q.flagged_tokens : [];
  syncBox4Backdrop();
  const statusBadge = $('translationAuditBadge');
  const parityBadge = $('dataParityBadge');
  if (statusBadge) {
    const map = {
      VERIFICADO: ['badge-emerald', '✓ Verificado'],
      REVISAR_ESPANOL: ['badge-crimson', '✗ Español residual'],
      REVISAR_DATOS: ['badge-amber', '⚠ Faltan datos'],
      REVISAR_SIGLAS: ['badge-amber', '⚠ Faltan siglas'],
      BORRADOR_OFFLINE: ['badge-crimson', 'Borrador offline'],
    };
    const cfg = map[q.status] || ['badge-cyan', q.status || 'Sin verificar'];
    statusBadge.style.display = 'inline-block';
    statusBadge.className = 'badge ' + cfg[0];
    statusBadge.innerText = cfg[1];
  }
  if (parityBadge) {
    parityBadge.style.display = 'inline-block';
    parityBadge.className = 'badge ' + ((q.data_parity_pct || 0) >= 95 ? 'badge-cyan' : 'badge-amber');
    parityBadge.innerText = 'Números ' + (q.data_parity_pct || 0) + '% · Siglas ' + (q.acronym_pct || 0) + '%';
  }
  if (q.findings && q.findings.length) {
    renderFindings(q.findings, true, false);
    const badge = $('findingsCountBadge');
    if (badge) badge.innerText = 'Traducción: ' + q.findings.length + ' avisos';
  }
}

async function verifyEnglishBox() {
  const es = ($('polishedTextInput') || {}).value || '';
  const en = ($('englishOutputBox') || {}).value || '';
  if (!es.trim() || !en.trim()) {
    showToast('Necesita texto en español (Caja 2) y en inglés (Caja 4) para verificar.');
    return;
  }
  try {
    const res = await fetch('/api/translate/verify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spanish_text: es, english_text: en }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Error al verificar');
    _renderTranslationQaqc(data.translation_qaqc || {});
    const notice = $('copyConfirmNotice');
    if (notice) {
      notice.innerText = '✓ QA/QC actualizado';
      setTimeout(() => { notice.innerText = ''; }, 3000);
    }
  } catch (e) {
    showToast('Error al verificar QA/QC: ' + e.message);
  }
}

function _spaceEventParagraphsClient(text) {
  const lines = (text || '').replace(/\r\n/g, '\n').split('\n');
  const timeRx = /^\s*(?:[-*•]\s*|\*\*)?(?:\d{1,2}:\d{2}|\d{4}\s*(?:-|to|–)\s*\d{4})\b/;
  const out = [];
  lines.forEach((line) => {
    if (timeRx.test(line) && out.length && out[out.length - 1].trim()) {
      out.push('');
    }
    out.push(line);
  });
  return out.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

function _parseTimedLines(txt) {
  const rx = /^\s*(\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?)\s*[:;\-]?\s*(.+)$/;
  const rows = [];
  (txt || '').split('\n').forEach((line) => {
    const m = line.match(rx);
    if (m) rows.push({ time: m[1].replace(/\s+/g, ' '), body: m[2].trim() });
    else if (line.trim() && rows.length) rows[rows.length - 1].body += ' ' + line.trim();
  });
  return rows;
}

function _captureTranslationSnapshot(spanishText) {
  translatedSpanishSnapshot = {};
  _parseTimedLines(spanishText || '').forEach((r) => {
    translatedSpanishSnapshot[r.time] = r.body;
  });
}

async function retranslateAlignedRow(timeKey, esBody, btn) {
  const well = ($('wellNameInput') || {}).value.trim() || 'Yopo-1';
  const esLine = timeKey + ': ' + esBody;
  const outEl = $('englishOutputBox');
  if (!outEl) return;
  if (btn) { btn.disabled = true; btn.innerText = '⏳'; }
  try {
    const { res, data } = await _fetchWithVaultFailover('/api/translate', (apiKey, provider) => ({
      polished_spanish: esLine,
      well_name: well,
      api_key: apiKey,
      provider: provider,
    }), 'translate');
    if (!res.ok) throw new Error(data.error || 'Error al re-traducir');
    const newEnLine = (data.english_iadc || '').trim().split('\n')[0] || '';
    const enRows = _parseTimedLines(outEl.value);
    let updated = false;
    const newLines = enRows.map((r) => {
      if (r.time === timeKey) {
        updated = true;
        return newEnLine.startsWith(timeKey) ? newEnLine : timeKey + ': ' + newEnLine.replace(/^\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?\s*[:;\-]?\s*/, '');
      }
      return r.time + ': ' + r.body;
    });
    if (!updated && newEnLine) newLines.push(newEnLine);
    outEl.value = newLines.join('\n\n');
    translatedSpanishSnapshot[timeKey] = esBody;
    syncBox4Backdrop();
    renderAlignedTable();
    verifyEnglishBox();
    captureActiveTabState();
  } catch (e) {
    showToast('Error al re-traducir fila: ' + e.message);
  } finally {
    if (btn) { btn.disabled = false; btn.innerText = '🔄'; }
  }
}

function renderAlignedTable() {
  const box = $('alignedViewBox');
  if (!box) return;
  const esRows = _parseTimedLines(($('polishedTextInput') || {}).value || '');
  const enRows = _parseTimedLines(($('englishOutputBox') || {}).value || '');
  box.innerHTML = '';

  if (!enRows.length) {
    box.appendChild(el('div', '', 'Ejecute primero el Paso 2 para comparar línea por línea.'));
    return;
  }
  const enByTime = {};
  enRows.forEach((r) => { enByTime[r.time] = r.body; });

  const table = el('table', 'aligned-table');
  const thead = document.createElement('thead');
  const hr = document.createElement('tr');
  ['Hora', 'Español (Caja 2)', 'Inglés IADC (Caja 4)', 'Acciones'].forEach((h) => hr.appendChild(el('th', '', h)));
  thead.appendChild(hr);
  table.appendChild(thead);

  const tbody = document.createElement('tbody');
  const count = Math.max(esRows.length, enRows.length);
  for (let i = 0; i < count; i++) {
    const es = esRows[i];
    const en = (es && enByTime[es.time]) ? { time: es.time, body: enByTime[es.time] } : enRows[i];
    const isStale = !!(es && translatedSpanishSnapshot[es.time] !== undefined && translatedSpanishSnapshot[es.time] !== es.body);
    const tr = document.createElement('tr');
    if (isStale) tr.className = 'aligned-row-stale';
    const tdTime = el('td', 'aligned-time', (es && es.time) || (en && en.time) || '—');
    if (isStale) {
      const tag = el('div', '', '⚠ editado');
      tag.style.fontSize = '0.64rem';
      tag.style.color = 'var(--amber)';
      tdTime.appendChild(tag);
    }
    tr.appendChild(tdTime);
    tr.appendChild(el('td', '', (es && es.body) || '—'));
    tr.appendChild(el('td', '', (en && en.body) || '—'));
    const tdBtn = document.createElement('td');
    tdBtn.style.whiteSpace = 'nowrap';
    if (es) {
      const rBtn = el('button', 'aligned-retranslate-btn', isStale ? '🔄 Actualizar' : '🔄');
      rBtn.title = 'Re-traducir solo este bloque horario';
      rBtn.style.marginRight = '4px';
      rBtn.addEventListener('click', () => retranslateAlignedRow(es.time, es.body, rBtn));
      tdBtn.appendChild(rBtn);
    }
    if (es && en) {
      const b = el('button', 'aligned-save-btn', '⭐');
      b.title = 'Guardar solo esta operación en la Memoria Dorada';
      b.addEventListener('click', () => saveRowToGoldenMemory(es.time + ': ' + es.body, en.time + ': ' + en.body));
      tdBtn.appendChild(b);
    }
    tr.appendChild(tdBtn);
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  box.appendChild(table);
}

function toggleAlignedView() {
  const wrap = $('box4EditorWrap') || $('englishOutputBox');
  const aligned = $('alignedViewBox');
  const btn = $('btnToggleAligned');
  if (!wrap || !aligned) return;
  if (!isAlignedMode) {
    renderAlignedTable();
    wrap.style.display = 'none';
    aligned.style.display = 'block';
    if (btn) btn.innerText = '📄 Solo Inglés';
    isAlignedMode = true;
  } else {
    wrap.style.display = wrap.id === 'box4EditorWrap' ? 'flex' : 'block';
    aligned.style.display = 'none';
    syncBox4Backdrop();
    if (btn) btn.innerText = '🔀 Vista alineada';
    isAlignedMode = false;
  }
}

/* ------------------------------------------------------------------ */
/* Copiar / guardar                                                    */
/* ------------------------------------------------------------------ */
function copyText(txt) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    return navigator.clipboard.writeText(txt);
  }
  const ta = document.createElement('textarea');
  ta.value = txt;
  document.body.appendChild(ta);
  ta.select();
  document.execCommand('copy');
  document.body.removeChild(ta);
  return Promise.resolve();
}

function copyEnglishTranslation() {
  const txt = ($('englishOutputBox') || {}).value ? $('englishOutputBox').value.trim() : '';
  if (!txt || txt.startsWith('⏳')) return;
  copyText(txt).then(() => {
    const notice = $('copyConfirmNotice');
    if (notice) {
      notice.innerText = '✅ Traducción copiada';
      setTimeout(() => { notice.innerText = ''; }, 3000);
    }
  });
}

function copyBilingualDOR() {
  const well = $('wellNameInput').value.trim() || 'Well';
  const spanish = $('polishedTextInput').value.trim();
  const english = ($('englishOutputBox') || {}).value ? $('englishOutputBox').value.trim() : '';
  if (!spanish) {
    showToast('Debe procesar al menos el reporte en español.');
    return;
  }
  const body =
    '================================================================================\n' +
    'DAILY OPERATIONS REPORT (DOR) / REPORTE DIARIO DE OPERACIONES\n' +
    'POZO / WELL: ' + well + '\n' +
    '================================================================================\n\n' +
    '--- REPORTE EN ESPAÑOL (REVISADO) ---\n' + spanish + '\n\n' +
    '--- ENGLISH OPERATIONS REPORT ---\n' + (english || '[Traducción pendiente]') + '\n\n' +
    '================================================================================\n' +
    'Generado con RigMind — revisión humana requerida antes de entregar al operador.\n';
  copyText(body).then(() => {
    const notice = $('copyConfirmNotice');
    if (notice) {
      notice.innerText = '✅ DOR bilingüe copiado';
      setTimeout(() => { notice.innerText = ''; }, 3500);
    }
  });
}

let _pendingMemoryPayload = null;

function openSaveMemoryModal(esText, enText, tipText) {
  _pendingMemoryPayload = {
    category: 'well_intervention',
    spanish_exemplar: esText,
    english_iadc: enText,
    learning_tip: tipText || '',
  };
  const inp = $('saveMemoryOpInput');
  if (inp) inp.value = 'Operación estándar';
  const m = $('saveMemoryModal');
  if (m) m.style.display = 'flex';
  if (inp) { inp.focus(); inp.select(); }
}

async function confirmSaveGoldenMemory() {
  if (!_pendingMemoryPayload) return;
  const inp = $('saveMemoryOpInput');
  const name = (inp && inp.value.trim()) || 'Operación estándar';
  const payload = Object.assign({}, _pendingMemoryPayload, { operation: name });
  closeModal('saveMemoryModal');
  _pendingMemoryPayload = null;
  try {
    const res = await fetch('/api/memory/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await res.json();
    showToast(d.success ? '⭐ Ejemplo guardado en la Memoria Dorada.' : 'No se pudo guardar el ejemplo.', d.success ? 'success' : 'error');
  } catch (e) {
    showToast('Error al guardar: ' + e.message, 'error');
  }
}

function saveRowToGoldenMemory(esLine, enLine) {
  openSaveMemoryModal(esLine, enLine, 'Ejemplo granular guardado desde vista alineada.');
}

function saveToGoldenMemory() {
  const spanish = $('polishedTextInput').value.trim();
  const english = ($('englishOutputBox') || {}).value ? $('englishOutputBox').value.trim() : '';
  if (!spanish) {
    showToast('Primero procese y audite un reporte.', 'warning');
    return;
  }
  const tip = (window.latestAuditData && window.latestAuditData.learning_tips || []).join(' | ');
  openSaveMemoryModal(spanish, english, tip);
}


/* ------------------------------------------------------------------ */
/* Historial, exportación, contexto de pozo y memoria                  */
/* ------------------------------------------------------------------ */
function setActiveReportId(id) {
  activeReportId = id || null;
  const btnUpd = $('btnUpdateReport');
  const btnDel = $('btnDeleteReport');
  if (btnUpd) {
    btnUpd.style.display = activeReportId ? 'inline-flex' : 'none';
    if (activeReportId) btnUpd.innerText = '💾 Actualizar #' + activeReportId;
  }
  if (btnDel) btnDel.style.display = activeReportId ? 'inline-flex' : 'none';
}

function currentPayload() {
  const d = window.latestAuditData || {};
  const comp = d.completeness || {};
  const meta = (d.period && d.period.meta) || {};
  const statusMap = {};
  (checklistBaselineItems || []).forEach((it) => {
    const st = _getItemState(it.id);
    const label = st.status === 'done'
      ? (st.auto ? 'Auto-verificado' : 'Resuelto')
      : st.status === 'dismissed'
        ? 'Descartado: ' + (st.reason || 'N/A')
        : 'Pendiente';
    if (it.rawFinding && it.rawFinding.message) {
      statusMap[it.rawFinding.message] = label;
    }
  });
  const enrichedFindings = (d.agent_findings || []).map((f) =>
    Object.assign({}, f, { review_status: statusMap[f.message] || (f.applied ? 'Auto-aplicado' : 'Pendiente') })
  );
  return {
    well: ($('wellNameInput') || {}).value || 'Well',
    report_date: meta.fecha || null,
    period_start: ($('periodStartInput') || {}).value || '00:00',
    period_end: ($('periodEndInput') || {}).value || '24:00',
    raw_text: ($('rawTextInput') || {}).value || '',
    spanish: ($('polishedTextInput') || {}).value || '',
    english: (($('englishOutputBox') || {}).value || '').trim(),
    findings: enrichedFindings,
    completeness: comp.score || 0,
    completeness_data: comp,
    checklist_state: checklistState,
    operations: comp.by_operation || [],
  };
}

async function saveReport() {
  const payload = currentPayload();
  if (!payload.spanish.trim()) {
    showToast('No hay reporte en español para guardar.');
    return;
  }
  try {
    const res = await fetch('/api/report/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || 'No se pudo guardar');
    setActiveReportId(d.id);
    const notice = $('copyConfirmNotice');
    if (notice) {
      notice.innerText = '💾 Guardado #' + d.id;
      setTimeout(() => { notice.innerText = ''; }, 3000);
    }
    await loadHistory(d.id);
    loadWellSuggestions();
  } catch (e) {
    showToast('Error al guardar: ' + e.message);
  }
}

async function updateCurrentReport() {
  if (!activeReportId) return saveReport();
  const payload = currentPayload();
  if (!payload.spanish.trim()) {
    showToast('No hay reporte en español para actualizar.');
    return;
  }
  try {
    const res = await fetch('/api/report/' + activeReportId, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || 'No se pudo actualizar');
    const notice = $('copyConfirmNotice');
    if (notice) {
      notice.innerText = '💾 Actualizado #' + activeReportId;
      setTimeout(() => { notice.innerText = ''; }, 3000);
    }
    await loadHistory(activeReportId);
  } catch (e) {
    showToast('Error al actualizar: ' + e.message);
  }
}

async function deleteSelectedReport() {
  if (!activeReportId) return;
  _armConfirmButton($('btnDeleteReport'), '¿Eliminar #' + activeReportId + '?', async () => {
    try {
      const res = await fetch('/api/report/' + activeReportId, { method: 'DELETE' });
      const d = await res.json();
      if (!d.ok) throw new Error('No se pudo eliminar');
      setActiveReportId(null);
      await loadHistory('');
      const notice = $('gapNoticeText');
      if (notice) notice.innerHTML = '<span style="color:var(--text-muted)">🗑️ Reporte eliminado del historial.</span>';
    } catch (e) {
      showToast('Error al eliminar: ' + e.message);
    }
  });
}

async function loadHistory(selectId) {
  const sel = $('historySelect');
  if (!sel) return;
  try {
    const res = await fetch('/api/reports');
    const d = await res.json();
    const keep = selectId !== undefined ? selectId : sel.value;
    sel.innerHTML = '<option value="">— reportes guardados —</option>';
    (d.reports || []).forEach((r) => {
      const o = document.createElement('option');
      o.value = r.id;
      o.textContent = '#' + r.id + ' · ' + r.well + ' · ' + (r.report_date || '') +
        ' · ' + r.period_start + '–' + r.period_end + ' · ' + r.completeness + '%';
      sel.appendChild(o);
    });
    if (keep) sel.value = String(keep);
  } catch (e) {}
}

async function loadSelectedReport() {
  const id = ($('historySelect') || {}).value;
  if (!id) {
    setActiveReportId(null);
    return;
  }
  const hasWork = (($('rawTextInput') || {}).value || '').trim() || (($('polishedTextInput') || {}).value || '').trim();
  if (hasWork && activeReportId !== Number(id)) {
    createNewTab({}, true);
  }
  try {
    const res = await fetch('/api/report/' + id);
    const r = await res.json();
    if (!res.ok) throw new Error(r.error || 'Reporte no encontrado');
    setActiveReportId(r.id);
    $('wellNameInput').value = r.well || 'Yopo-1';
    $('periodStartInput').value = r.period_start || '00:00';
    $('periodEndInput').value = r.period_end || '24:00';
    $('rawTextInput').value = r.raw_text || r.spanish || '';
    $('polishedTextInput').value = r.spanish || '';
    syncBox2Backdrop();
    $('englishOutputBox').value = r.english || '';
    if (r.english) _captureTranslationSnapshot(r.spanish || '');
    else translatedSpanishSnapshot = {};
    latestEnglishFlaggedTokens = [];
    syncBox4Backdrop();
    box2Dirty = false;
    if (isBlocksMode) renderBlocksEditor();
    if (isAlignedMode) renderAlignedTable();

    const comp = (r.completeness_data && r.completeness_data.score !== undefined)
      ? r.completeness_data
      : { score: r.completeness || 0, level: (r.completeness || 0) >= 85 ? 'Listo para entregar' : 'En revisión', missing_required: [], by_operation: [] };

    window.latestAuditData = {
      agent_findings: r.findings || [],
      completeness: comp,
    };

    $('tierLabel').innerText = (comp.level || 'Guardado') + ' · ' + (comp.score || 0) + '%';
    $('tierLabel').style.color = (comp.score || 0) >= 85 ? 'var(--emerald)' : (comp.score || 0) >= 65 ? '#38BDF8' : 'var(--amber)';
    const bar = $('maturityProgressBar');
    bar.style.width = (comp.score || 0) + '%';
    bar.style.background = (comp.score || 0) >= 85 ? 'var(--emerald)' : (comp.score || 0) >= 65 ? '#38BDF8' : 'var(--amber)';

    const bal = $('timeBalanceBadge');
    if (bal) {
      bal.innerText = 'Lapso ' + (r.period_start || '00:00') + '–' + (r.period_end || '24:00');
      bal.className = 'badge badge-cyan';
    }
    setChip('pfHoursChip', 'pf-ok', '⏱️ Lapso: ' + (r.period_start || '00:00') + '–' + (r.period_end || '24:00'));
    setChip('pfNormsChip', (comp.score || 0) >= 85 ? 'pf-ok' : 'pf-warn', '📏 Completitud: ' + (comp.score || 0) + '%');
    const missing = comp.missing_required || [];
    setChip('pfBlanksChip', missing.length ? 'pf-warn' : 'pf-ok',
      missing.length ? '✍️ Faltan: ' + missing.length + ' campos' : '✍️ Campos obligatorios completos');

    checklistState = r.checklist_state || {};
    _syncChecklistItems(r.findings || [], comp, r.spanish || '', false);
    // Restaurar estados guardados del historial
    if (r.checklist_state) checklistState = r.checklist_state;
    renderChecklistBoard();

    const notice = $('gapNoticeText');
    if (notice) {
      notice.innerHTML = '<span style="color:var(--cyan);font-weight:600;">📂 Reporte #' + r.id +
        ' cargado (' + (r.report_date || '') + ')</span>';
    }
    const badge = $('findingsCountBadge');
    if (badge) badge.innerText = (r.findings || []).length + ' hallazgos';
    refreshWellContextBadge();
    captureActiveTabState();
  } catch (e) {
    showToast('Error al abrir el reporte: ' + e.message);
  }
}

async function loadWellSuggestions() {
  const dl = $('wellSuggestions');
  if (!dl) return;
  try {
    const res = await fetch('/api/wells');
    const d = await res.json();
    dl.innerHTML = '<option value="Aislado"></option>';
    (d.wells || []).forEach((w) => {
      const opt = document.createElement('option');
      opt.value = w;
      dl.appendChild(opt);
    });
  } catch (e) {}
}

async function loadDisciplinesList() {
  const sel = $('disciplineSelect');
  if (!sel) return;
  try {
    const res = await fetch('/api/disciplines');
    const d = await res.json();
    sel.innerHTML = '<option value="">🧭 Disciplina: Auto</option>';
    (d.disciplines || []).forEach((item) => {
      const opt = document.createElement('option');
      opt.value = item.code;
      opt.textContent = item.label;
      sel.appendChild(opt);
    });
  } catch (e) {}
}

async function onDisciplineChange() {
  const sel = $('disciplineSelect');
  const val = sel ? sel.value : '';
  const text = ($('polishedTextInput') || {}).value.trim() || ($('rawTextInput') || {}).value.trim();
  if (!text) return;
  const baseline = ($('rawTextInput') || {}).value || '';
  await _executeAudit(text, false, $('btnReauditBox2'), '⏳ Validando...', '🔄 Re-auditar', {
    persistWellState: false,
    preserveAi: true,
    keepDisciplineOverride: true,
    disciplineOverride: val || null,
    baselineText: baseline.trim() ? baseline : null,
  });
}

async function refreshWellContextBadge() {
  const well = ($('wellNameInput') || {}).value.trim();
  const btn = $('btnWellContext');
  if (!well || !btn) return;
  try {
    const res = await fetch('/api/well/' + encodeURIComponent(well) + '/state');
    const d = await res.json();
    const hasCtx = !!(d.profile || d.state);
    btn.style.borderColor = hasCtx ? 'rgba(0, 210, 180, 0.5)' : 'var(--border)';
    btn.innerText = hasCtx ? '🧭✓' : '🧭';
  } catch (e) {}
}

function closeModal(id) {
  const m = $(id);
  if (m) m.style.display = 'none';
}

async function openWellContextModal() {
  const well = ($('wellNameInput') || {}).value.trim() || 'Yopo-1';
  $('modalWellTitle').innerText = well;
  $('wellContextBody').innerText = 'Cargando...';
  $('wellContextModal').style.display = 'flex';
  try {
    const res = await fetch('/api/well/' + encodeURIComponent(well) + '/state');
    const d = await res.json();
    const body = $('wellContextBody');
    body.innerHTML = '';

    const addSection = (title, obj) => {
      body.appendChild(el('div', 'chk-title', title));
      if (!obj) {
        body.appendChild(el('div', 'chk-hint', 'Sin datos registrados.'));
        return;
      }
      const grid = el('div', 'kv-grid');
      Object.entries(obj).forEach(([k, v]) => {
        if (v === null || v === undefined || v === '') return;
        grid.appendChild(el('div', 'kv-k', k));
        grid.appendChild(el('div', 'kv-v', String(v)));
      });
      body.appendChild(grid);
    };

    addSection('Perfil de Pozo (data/well_profiles.json)', d.profile);
    addSection('Estado Vivo Heredado (entre turnos)', d.state);

    if (d.state) {
      const btnReset = el('button', 'btn btn-ghost', '🗑️ Reiniciar estado vivo de ' + well);
      btnReset.style.color = '#F87171';
      btnReset.onclick = () => {
        _armConfirmButton(btnReset, '¿Confirmar reinicio?', async () => {
          await fetch('/api/well/' + encodeURIComponent(well) + '/state', { method: 'DELETE' });
          closeModal('wellContextModal');
          refreshWellContextBadge();
        });
      };
      body.appendChild(btnReset);
    }
  } catch (e) {
    $('wellContextBody').innerText = 'Error al cargar: ' + e.message;
  }
}

async function startNextShift() {
  const well = ($('wellNameInput') || {}).value.trim() || 'Yopo-1';
  const execNextShift = async () => {
    let nextStart = '00:00';
    try {
      const res = await fetch('/api/well/' + encodeURIComponent(well) + '/state');
      const d = await res.json();
      if (d.last_report && d.last_report.period_end) {
        nextStart = d.last_report.period_end === '24:00' ? '00:00' : d.last_report.period_end;
      }
    } catch (e) {}

    setActiveReportId(null);
    if ($('historySelect')) $('historySelect').value = '';
    $('periodStartInput').value = nextStart;
    $('periodEndInput').value = '24:00';
    $('rawTextInput').value = 'POZO: ' + well + '\nFECHA: ' + new Date().toISOString().slice(0, 10) + '\n\n' + nextStart + ' - ';
    $('polishedTextInput').value = '';
    syncBox2Backdrop();
    $('englishOutputBox').value = '';
    translatedSpanishSnapshot = {};
    latestEnglishFlaggedTokens = [];
    syncBox4Backdrop();
    $('findingsListContainer').innerHTML = '';
    box2Dirty = false;
    lastAiFindings = [];
    lastAiTips = [];
    checklistState = {};
    checklistBaselineItems = [];
    if ($('chkFilterBar')) $('chkFilterBar').style.display = 'none';
    const notice = $('gapNoticeText');
    if (notice) notice.innerHTML = '<span style="color:var(--emerald);font-weight:600;">⏭️ Nuevo turno listo para ' + well + ' desde ' + nextStart + '.</span>';
    $('rawTextInput').focus();
  };
  if (box2Dirty) {
    _armConfirmButton($('btnNextShift'), '¿Descartar cambios?', execNextShift);
    return;
  }
  await execNextShift();
}

const RULES_STORAGE_KEY = 'rigmind_learned_rules_v1';
let _memoryModalTab = 'rules';

function _getCachedRules() {
  try {
    const raw = localStorage.getItem(RULES_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch (e) { return []; }
}

function _setCachedRules(rules) {
  try { localStorage.setItem(RULES_STORAGE_KEY, JSON.stringify(Array.isArray(rules) ? rules : [])); } catch (e) {}
}

async function _syncRulesWithServerOnBoot() {
  try {
    const res = await fetch('/api/rules');
    const serverRules = await res.json();
    const localRules = _getCachedRules();
    if (localRules.length && Array.isArray(serverRules) && serverRules.length < localRules.length) {
      await fetch('/api/rules/import', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rules: localRules, replace: false }),
      });
      const r2 = await fetch('/api/rules');
      _setCachedRules(await r2.json());
    } else if (Array.isArray(serverRules)) {
      _setCachedRules(serverRules);
    }
  } catch (e) {}
}

function _suggestTriggerFromItem(item) {
  const quote = (item.evidence && item.evidence.quote) ? String(item.evidence.quote) : '';
  const cleaned = (quote || item.missingLabel || item.badge || '')
    .replace(/\[[^\]]+\]/g, ' ')
    .replace(/[^\wáéíóúñÁÉÍÓÚÑ\s/-]/g, ' ')
    .trim();
  return cleaned.split(/\s+/).slice(0, 5).join(' ');
}

function toggleTeachFeedbackBox(card, item) {
  const existing = card.querySelector('.teach-box');
  if (existing) { existing.remove(); return; }

  const box = el('div', 'teach-box');
  box.onclick = (e) => e.stopPropagation();
  box.appendChild(el('div', 'teach-title', '🧠 Enseñar regla a RigMind (se aplica en Auditoría y Traducción)'));

  const row1 = el('div', 'teach-row');
  const selKind = document.createElement('select');
  selKind.className = 'teach-select';
  [
    ['terminology', 'Término incorrecto'],
    ['false_positive', 'Falso positivo (no aplica)'],
    ['missing_field', 'Dato faltante real'],
    ['translation', 'Regla de traducción EN'],
  ].forEach(([val, lbl]) => {
    const o = document.createElement('option');
    o.value = val; o.textContent = lbl;
    selKind.appendChild(o);
  });

  const selScope = document.createElement('select');
  selScope.className = 'teach-select';
  const curWell = (($('wellNameInput') || {}).value || '').trim();
  const oGlobal = document.createElement('option'); oGlobal.value = 'global'; oGlobal.textContent = 'Todos los pozos';
  selScope.appendChild(oGlobal);
  if (curWell && curWell.toLowerCase() !== 'aislado') {
    const oWell = document.createElement('option'); oWell.value = 'well'; oWell.textContent = 'Solo ' + curWell;
    selScope.appendChild(oWell);
  }
  row1.appendChild(selKind);
  row1.appendChild(selScope);
  box.appendChild(row1);

  const inpTrig = document.createElement('input');
  inpTrig.className = 'teach-input';
  inpTrig.placeholder = 'Palabras clave que activan la regla (ej. vientos de torre, guy wire)';
  inpTrig.value = _suggestTriggerFromItem(item);
  box.appendChild(inpTrig);

  const row2 = el('div', 'teach-row');
  const inpAvoid = document.createElement('input');
  inpAvoid.className = 'teach-input';
  inpAvoid.placeholder = 'Evitar (ej. torque aplicado)';
  const inpPrefer = document.createElement('input');
  inpPrefer.className = 'teach-input';
  inpPrefer.placeholder = 'Usar en su lugar (ej. pretensión lb/klb)';
  row2.appendChild(inpAvoid);
  row2.appendChild(inpPrefer);
  box.appendChild(row2);

  const inpNote = document.createElement('textarea');
  inpNote.className = 'teach-textarea';
  inpNote.rows = 2;
  inpNote.placeholder = 'Tu corrección (ej. Al tensionar vientos de torre no es torque sino pretensión en lb/klb).';
  box.appendChild(inpNote);

  const foot = el('div', 'teach-actions');
  const btnSave = el('button', 'btn btn-primary btn-compact', '💾 Guardar regla');
  btnSave.type = 'button';
  btnSave.onclick = async () => {
    const noteVal = inpNote.value.trim();
    const trigVal = inpTrig.value.trim();
    const avoidVal = inpAvoid.value.trim();
    const preferVal = inpPrefer.value.trim();
    if (!noteVal && !preferVal && !avoidVal) {
      showToast('Escribe al menos una corrección o término para guardar la regla.', 'warning');
      return;
    }
    const discVal = (window.latestAuditData && window.latestAuditData.detected_discipline && window.latestAuditData.detected_discipline.code) || '';
    const payload = {
      kind: selKind.value,
      trigger: trigVal.split(',').map((s) => s.trim()).filter(Boolean),
      avoid: avoidVal,
      prefer: preferVal,
      discipline: discVal,
      scope: selScope.value,
      well: selScope.value === 'well' ? curWell : '',
      note: noteVal,
      active: true,
    };
    try {
      const res = await fetch('/api/rules/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || 'No se pudo guardar');
      const rAll = await fetch('/api/rules');
      _setCachedRules(await rAll.json());
      if (selKind.value === 'false_positive') {
        dismissChecklistItem(item.id, 'Falso positivo enseñado');
      }
      box.remove();
      showToast('🧠 Regla guardada (' + data.rule.id + '). Se aplicará en próximas auditorías y traducciones.', 'success');
    } catch (err) {
      showToast('Error al guardar regla: ' + err.message, 'error');
    }
  };
  const btnCancel = el('button', 'btn btn-ghost btn-compact', 'Cancelar');
  btnCancel.type = 'button';
  btnCancel.onclick = () => box.remove();
  foot.appendChild(btnSave);
  foot.appendChild(btnCancel);
  box.appendChild(foot);

  card.appendChild(box);
  inpNote.focus();
}

function switchMemoryTab(tab) {
  _memoryModalTab = tab || 'rules';
  if ($('memTabRules')) $('memTabRules').classList.toggle('active', _memoryModalTab === 'rules');
  if ($('memTabExemplars')) $('memTabExemplars').classList.toggle('active', _memoryModalTab === 'exemplars');
  renderMemoryModalContent();
}

async function openMemoryModal(tab) {
  if (tab) _memoryModalTab = tab;
  $('memoryModal').style.display = 'flex';
  if ($('memTabRules')) $('memTabRules').classList.toggle('active', _memoryModalTab === 'rules');
  if ($('memTabExemplars')) $('memTabExemplars').classList.toggle('active', _memoryModalTab === 'exemplars');
  await renderMemoryModalContent();
}

async function exportLearnedRulesJson() {
  try {
    const res = await fetch('/api/rules');
    const rules = await res.json();
    const blob = new Blob([JSON.stringify(rules, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'rigmind_reglas_aprendidas.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('📥 Respaldo de reglas exportado.', 'success');
  } catch (e) {
    showToast('Error al exportar reglas: ' + e.message, 'error');
  }
}

function importLearnedRulesJson() {
  const fi = document.createElement('input');
  fi.type = 'file';
  fi.accept = '.json,application/json';
  fi.onchange = async () => {
    const file = fi.files && fi.files[0];
    if (!file) return;
    try {
      const txt = await file.text();
      const parsed = JSON.parse(txt);
      const rules = Array.isArray(parsed) ? parsed : (parsed.rules || []);
      const res = await fetch('/api/rules/import', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rules, replace: false }),
      });
      const data = await res.json();
      const rAll = await fetch('/api/rules');
      _setCachedRules(await rAll.json());
      showToast('📤 Importadas ' + (data.added || 0) + ' regla(s) nueva(s) (total: ' + (data.total || 0) + ').', 'success');
      renderMemoryModalContent();
    } catch (e) {
      showToast('Archivo JSON inválido: ' + e.message, 'error');
    }
  };
  fi.click();
}

async function renderMemoryModalContent() {
  const body = $('memoryModalBody');
  if (!body) return;
  body.innerText = 'Cargando...';

  if (_memoryModalTab === 'rules') {
    try {
      const res = await fetch('/api/rules');
      const rules = await res.json();
      _setCachedRules(rules);
      body.innerHTML = '';

      const toolbar = el('div', 'rules-toolbar');
      const btnExp = el('button', 'btn btn-ghost btn-compact', '⬇ Exportar JSON');
      btnExp.onclick = () => exportLearnedRulesJson();
      const btnImp = el('button', 'btn btn-ghost btn-compact', '⬆ Importar JSON');
      btnImp.onclick = () => importLearnedRulesJson();
      const btnNew = el('button', 'btn btn-primary btn-compact', '+ Nueva regla');
      btnNew.onclick = () => {
        if (body.querySelector('.teach-box')) return;
        const wrap = el('div', '');
        toggleTeachFeedbackBox(wrap, { id: 'manual', badge: 'Manual', evidence: { quote: '' } });
        const tb = wrap.querySelector('.teach-box');
        if (tb) body.insertBefore(tb, toolbar.nextSibling);
      };
      toolbar.appendChild(btnNew);
      toolbar.appendChild(btnExp);
      toolbar.appendChild(btnImp);
      body.appendChild(toolbar);

      if (!rules || !rules.length) {
        body.appendChild(el('div', 'chk-hint', 'No hay reglas aprendidas todavía. Usa «🧠 Enseñar» en cualquier ficha de Caja 3.'));
        return;
      }

      const kindLabels = {
        terminology: 'Término',
        false_positive: 'Falso positivo',
        missing_field: 'Dato faltante',
        translation: 'Traducción EN',
      };

      rules.forEach((r) => {
        const card = el('div', 'mem-item rule-card' + (r.active === false ? ' is-inactive' : ''));
        const head = el('div', 'mem-item-head');
        const trig = Array.isArray(r.trigger) ? r.trigger.join(', ') : String(r.trigger || '');
        const left = el('span', '');
        left.appendChild(el('span', 'rule-badge', kindLabels[r.kind] || r.kind));
        left.appendChild(document.createTextNode(' ' + (r.id || '') + ' · ' + (trig || 'General') + (r.scope === 'well' && r.well ? (' · [' + r.well + ']') : '')));
        head.appendChild(left);

        const acts = el('div', 'rule-acts');
        const tog = el('button', 'btn btn-ghost btn-compact', r.active === false ? 'Activar' : 'Pausar');
        tog.onclick = async () => {
          await fetch('/api/rules/' + encodeURIComponent(r.id) + '/toggle', { method: 'POST' });
          renderMemoryModalContent();
        };
        const del = el('button', 'btn btn-ghost btn-compact', '🗑️');
        del.style.color = '#F87171';
        del.onclick = () => {
          _armConfirmButton(del, '¿Eliminar?', async () => {
            await fetch('/api/rules/' + encodeURIComponent(r.id), { method: 'DELETE' });
            renderMemoryModalContent();
          });
        };
        acts.appendChild(tog);
        acts.appendChild(del);
        head.appendChild(acts);
        card.appendChild(head);

        if (r.avoid || r.prefer) {
          const line = [];
          if (r.avoid) line.push('⛔ Evitar: ' + r.avoid);
          if (r.prefer) line.push('✅ Usar: ' + r.prefer);
          card.appendChild(el('div', 'mem-item-pre', line.join('   →   ')));
        }
        if (r.note) card.appendChild(el('div', 'mem-item-pre', r.note));
        body.appendChild(card);
      });
    } catch (e) {
      body.innerText = 'Error al cargar reglas: ' + e.message;
    }
    return;
  }

  try {
    const res = await fetch('/api/memory');
    const items = await res.json();
    body.innerHTML = '';
    if (!items || !items.length) {
      body.appendChild(el('div', 'chk-hint', 'No hay ejemplos guardados en la Memoria Dorada.'));
      return;
    }
    items.forEach((m) => {
      const card = el('div', 'mem-item');
      const head = el('div', 'mem-item-head');
      head.appendChild(el('span', '', (m.id || '') + ' · ' + (m.operation || 'Operación')));
      const del = el('button', 'btn btn-ghost btn-compact', '🗑️');
      del.style.color = '#F87171';
      del.onclick = () => {
        _armConfirmButton(del, '¿Eliminar?', async () => {
          await fetch('/api/memory/' + encodeURIComponent(m.id), { method: 'DELETE' });
          renderMemoryModalContent();
        });
      };
      head.appendChild(del);
      card.appendChild(head);
      if (m.spanish_exemplar) card.appendChild(el('div', 'mem-item-pre', 'ES: ' + m.spanish_exemplar));
      if (m.english_iadc) card.appendChild(el('div', 'mem-item-pre', 'EN: ' + m.english_iadc));
      body.appendChild(card);
    });
  } catch (e) {
    body.innerText = 'Error al cargar memoria: ' + e.message;
  }
}

async function exportReport(fmt) {
  const payload = currentPayload();
  if (!payload.spanish.trim()) {
    showToast('Procese un reporte antes de exportar.');
    return;
  }
  try {
    const res = await fetch('/api/report/export/' + fmt, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'No se pudo generar el archivo');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'DOR_' + (payload.well || 'Well') + '.' + fmt;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (e) {
    showToast('Error al exportar: ' + e.message);
  }
}

/* ------------------------------------------------------------------ */
/* Pestañas de trabajo + Auto-guardado en localStorage                 */
/* ------------------------------------------------------------------ */
function _newEmptyTab(patch) {
  return Object.assign({
    id: 'tab-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6),
    well: 'Aislado',
    customTitle: '',
    periodStart: '00:00',
    periodEnd: '24:00',
    auditMode: 'auto',
    disciplineOverride: '',
    translationStyle: 'openwells',
    rawText: '',
    polishedText: '',
    englishText: '',
    latestAuditData: null,
    checklistState: {},
    translatedSpanishSnapshot: {},
    activeReportId: null,
    box2Dirty: false,
    lastAiFindings: [],
    lastAiTips: [],
    historyVal: '',
  }, patch || {});
}

function _normWellName(name) {
  const s = String(name || '').trim();
  return s || 'Aislado';
}

function _wellGroupKey(name) {
  return _normWellName(name).toLowerCase();
}

function _getWellGroups() {
  const map = new Map();
  workspaceTabs.forEach((t) => {
    const label = _normWellName(t.well);
    const key = _wellGroupKey(label);
    if (!map.has(key)) map.set(key, { key, label, tabs: [] });
    map.get(key).tabs.push(t);
  });
  return Array.from(map.values());
}

function _tabPendingCount(tab) {
  if (!tab || !tab.latestAuditData) return 0;
  const arr = (tab.latestAuditData.agent_findings || []);
  const st = tab.checklistState || {};
  let cnt = 0;
  arr.forEach((f) => {
    const sev = (f.severity || 'info').toLowerCase();
    if (sev === 'critical' || sev === 'warning') {
      const done = Object.values(st).some((v) => v && (v.status === 'done' || v.status === 'dismissed'));
      if (!done || true) cnt++;
    }
  });
  return (tab.latestAuditData.preflight && typeof tab.latestAuditData.preflight.missing_required === 'number')
    ? tab.latestAuditData.preflight.missing_required + cnt
    : cnt;
}

function _tabLabel(tab) {
  const ct = (tab.customTitle || '').trim();
  if (ct) return ct;
  const span = (tab.periodStart && tab.periodEnd && !(tab.periodStart === '00:00' && tab.periodEnd === '24:00'))
    ? (tab.periodStart + '–' + tab.periodEnd)
    : '';
  const src = (tab.rawText || tab.polishedText || '').trim();
  if (src) {
    const lines = src.split('\n').map((s) => s.trim()).filter((s) => s && !/^(pozo|well|fecha|date|equipo|rig|operadora|operator|contratista|fluido|fluid|d[ií]a|day)\s*[:=]/i.test(s));
    const dayM = src.match(/d[ií]a\s*[:=]\s*([^\n]{1,14})/i);
    if (dayM) return 'Día ' + dayM[1].trim();
    const first = (lines[0] || src).replace(/^\d{1,2}:\d{2}\s*(?:-\s*\d{1,2}:\d{2})?\s*[:;\-]?\s*/, '');
    return first.slice(0, 20) + (first.length > 20 ? '…' : '');
  }
  if (span) return span;
  return 'Reporte';
}

function _startInlineRename(targetEl, initialVal, onCommit) {
  const inp = document.createElement('input');
  inp.type = 'text';
  inp.className = 'tab-rename-input';
  inp.value = initialVal;
  let finished = false;
  const finish = (save) => {
    if (finished) return;
    finished = true;
    const nextVal = inp.value.trim();
    if (save && nextVal) onCommit(nextVal);
    else renderTabsBar();
  };
  inp.onkeydown = (ev) => {
    ev.stopPropagation();
    if (ev.key === 'Enter') { ev.preventDefault(); finish(true); }
    if (ev.key === 'Escape') { ev.preventDefault(); finish(false); }
  };
  inp.onblur = () => finish(true);
  inp.onclick = (ev) => ev.stopPropagation();
  targetEl.replaceWith(inp);
  inp.focus();
  inp.select();
}

function renameWellGroup(oldKey, newName) {
  const clean = _normWellName(newName);
  workspaceTabs.forEach((t) => {
    if (_wellGroupKey(t.well) === oldKey) t.well = clean;
  });
  const active = workspaceTabs.find((t) => t.id === activeTabId);
  if (active && $('wellNameInput')) $('wellNameInput').value = active.well;
  refreshWellContextBadge();
  renderTabsBar();
  saveTabsToStorage();
  showToast('🏷️ Pozo renombrado a «' + clean + '».', 'success');
}

function renameReportTab(tabId, newTitle) {
  const tab = workspaceTabs.find((t) => t.id === tabId);
  if (!tab) return;
  tab.customTitle = String(newTitle || '').trim();
  renderTabsBar();
  saveTabsToStorage();
}

function createNewWellGroup() {
  const existing = new Set(_getWellGroups().map((g) => g.key));
  let idx = 1;
  let name = 'Pozo-' + idx;
  while (existing.has(name.toLowerCase())) { idx++; name = 'Pozo-' + idx; }
  createNewTab({ well: name, customTitle: 'Día 1' }, true);
  // Abre inmediatamente el editor inline en la nueva pestaña de pozo
  setTimeout(() => {
    const elTitle = document.querySelector('.well-tab.active .tab-title');
    if (elTitle) _startInlineRename(elTitle, name, (val) => renameWellGroup(name.toLowerCase(), val));
  }, 40);
}

function closeWellGroup(wellKey, btn, e) {
  if (e) e.stopPropagation();
  const groupTabs = workspaceTabs.filter((t) => _wellGroupKey(t.well) === wellKey);
  if (!groupTabs.length) return;
  const hasContent = groupTabs.some((t) => {
    if (t.id === activeTabId) {
      return !!((($('rawTextInput') || {}).value || '').trim() || (($('polishedTextInput') || {}).value || '').trim() || (($('englishOutputBox') || {}).value || '').trim());
    }
    return !!((t.rawText || '').trim() || (t.polishedText || '').trim() || (t.englishText || '').trim());
  });
  const doClose = () => {
    workspaceTabs = workspaceTabs.filter((t) => _wellGroupKey(t.well) !== wellKey);
    if (!workspaceTabs.length) {
      workspaceTabs = [_newEmptyTab()];
      activeTabId = workspaceTabs[0].id;
      applyTabState(workspaceTabs[0]);
    } else if (!workspaceTabs.some((t) => t.id === activeTabId)) {
      activeTabId = workspaceTabs[0].id;
      applyTabState(workspaceTabs[0]);
    }
    renderTabsBar();
    saveTabsToStorage();
  };
  if (hasContent && btn) {
    _armConfirmButton(btn, '¿Borrar pozo?', doClose);
    return;
  }
  doClose();
}

function saveTabsToStorage() {
  try {
    localStorage.setItem(TABS_STORAGE_KEY, JSON.stringify({ version: 2, activeTabId, tabs: workspaceTabs }));
  } catch (e) {}
}

function captureActiveTabState() {
  if (_restoringTab || !activeTabId) return;
  const tab = workspaceTabs.find((t) => t.id === activeTabId);
  if (!tab) return;
  tab.well = _normWellName(($('wellNameInput') || {}).value);
  tab.periodStart = ($('periodStartInput') || {}).value || '00:00';
  tab.periodEnd = ($('periodEndInput') || {}).value || '24:00';
  tab.auditMode = ($('auditModeSelect') || {}).value || 'auto';
  tab.disciplineOverride = ($('disciplineSelect') || {}).value || '';
  tab.translationStyle = ($('translationStyleSelect') || {}).value || 'openwells';
  tab.rawText = ($('rawTextInput') || {}).value || '';
  tab.polishedText = ($('polishedTextInput') || {}).value || '';
  tab.englishText = ($('englishOutputBox') || {}).value || '';
  tab.latestAuditData = window.latestAuditData || null;
  tab.checklistState = checklistState || {};
  tab.translatedSpanishSnapshot = translatedSpanishSnapshot || {};
  tab.activeReportId = activeReportId || null;
  tab.box2Dirty = !!box2Dirty;
  tab.lastAiFindings = lastAiFindings || [];
  tab.lastAiTips = lastAiTips || [];
  tab.historyVal = ($('historySelect') || {}).value || '';
  renderTabsBar();
  saveTabsToStorage();
}

function applyTabState(tab) {
  _restoringTab = true;
  try {
    if ($('wellNameInput')) $('wellNameInput').value = tab.well || 'Aislado';
    if ($('periodStartInput')) $('periodStartInput').value = tab.periodStart || '00:00';
    if ($('periodEndInput')) $('periodEndInput').value = tab.periodEnd || '24:00';
    if ($('auditModeSelect')) $('auditModeSelect').value = tab.auditMode || 'auto';
    if ($('disciplineSelect')) $('disciplineSelect').value = tab.disciplineOverride || '';
    if ($('translationStyleSelect')) $('translationStyleSelect').value = tab.translationStyle || 'iadc';
    if ($('rawTextInput')) $('rawTextInput').value = tab.rawText || '';
    if ($('polishedTextInput')) $('polishedTextInput').value = tab.polishedText || '';
    syncBox1Backdrop();
    if ($('englishOutputBox')) $('englishOutputBox').value = tab.englishText || '';
    if ($('historySelect')) $('historySelect').value = tab.historyVal || '';

    setActiveReportId(tab.activeReportId || null);
    box2Dirty = !!tab.box2Dirty;
    lastAiFindings = tab.lastAiFindings || [];
    lastAiTips = tab.lastAiTips || [];
    translatedSpanishSnapshot = tab.translatedSpanishSnapshot || {};
    latestEnglishFlaggedTokens = [];
    syncBox2Backdrop();
    syncBox4Backdrop();

    if (tab.latestAuditData) {
      applyAuditResponse(tab.latestAuditData, tab.periodStart || '00:00', tab.periodEnd || '24:00', {
        preserveAi: true,
        keepDisciplineOverride: true,
      });
      checklistState = tab.checklistState || {};
      renderChecklistBoard();
    } else {
      window.latestAuditData = null;
      checklistState = {};
      checklistBaselineItems = [];
      if ($('chkFilterBar')) $('chkFilterBar').style.display = 'none';
      if ($('findingsListContainer')) $('findingsListContainer').innerHTML = '';
      if ($('findingsCountBadge')) $('findingsCountBadge').innerText = 'Sin analizar';
      if ($('tierLabel')) { $('tierLabel').innerText = 'Sin analizar'; $('tierLabel').style.color = 'var(--text-muted)'; }
      if ($('maturityProgressBar')) $('maturityProgressBar').style.width = '0%';
      if ($('timeBalanceBadge')) $('timeBalanceBadge').innerText = '—';
      if ($('gapNoticeText')) $('gapNoticeText').innerHTML = '';
      if ($('calcDurText')) $('calcDurText').innerText = '0.0 h';
      if ($('tipsListContainer')) $('tipsListContainer').innerHTML = '';
      const btnT = $('btnTranslateStage2');
      if (btnT) { btnT.classList.remove('btn-pulse'); btnT.innerText = '🚀 2. Traducir a Inglés IADC'; }
    }
    if (isBlocksMode) renderBlocksEditor();
    if (isAlignedMode) renderAlignedTable();
    refreshWellContextBadge();
  } finally {
    _restoringTab = false;
  }
}

function renderTabsBar() {
  const bar = $('tabsBar');
  if (!bar) return;
  bar.innerHTML = '';

  const groups = _getWellGroups();
  const activeTab = workspaceTabs.find((t) => t.id === activeTabId) || workspaceTabs[0];
  const activeWellKey = activeTab ? _wellGroupKey(activeTab.well) : '';

  // Nivel 1: Pestañas de Pozo
  const wellsRow = el('div', 'wells-tabs-row');
  groups.forEach((grp) => {
    const isAct = grp.key === activeWellKey;
    const isIso = grp.key === 'aislado';
    const item = el('div', 'tab-item well-tab' + (isAct ? ' active' : '') + (isIso ? ' is-isolated' : ''));
    item.title = 'Pozo: ' + grp.label + ' (' + grp.tabs.length + ' reporte(s)) · Doble clic para renombrar';
    item.onclick = () => {
      if (!isAct && grp.tabs[0]) switchTab(grp.tabs[0].id);
    };

    const titleEl = el('span', 'tab-title', (isIso ? '📝 ' : '🛢️ ') + grp.label);
    titleEl.ondblclick = (e) => {
      e.stopPropagation();
      _startInlineRename(titleEl, grp.label, (val) => renameWellGroup(grp.key, val));
    };
    item.appendChild(titleEl);

    if (grp.tabs.length > 1) {
      item.appendChild(el('span', 'tab-count-badge', String(grp.tabs.length)));
    }

    const closeBtn = el('button', 'tab-close', '✕');
    closeBtn.type = 'button';
    closeBtn.title = 'Cerrar pozo y sus reportes';
    closeBtn.onclick = (e) => closeWellGroup(grp.key, closeBtn, e);
    item.appendChild(closeBtn);

    wellsRow.appendChild(item);
  });

  const addWellBtn = el('button', 'tab-add-btn', '+ Pozo');
  addWellBtn.type = 'button';
  addWellBtn.title = 'Crear una nueva pestaña de pozo';
  addWellBtn.onclick = () => createNewWellGroup();
  wellsRow.appendChild(addWellBtn);
  bar.appendChild(wellsRow);

  // Nivel 2: Subpestañas de Reportes del pozo activo
  const activeGrp = groups.find((g) => g.key === activeWellKey) || groups[0];
  if (activeGrp) {
    const subRow = el('div', 'subtabs-row');
    activeGrp.tabs.forEach((tab) => {
      const isAct = tab.id === activeTabId;
      const item = el('div', 'tab-item sub-tab' + (isAct ? ' active' : ''));
      const label = _tabLabel(tab);
      item.title = label + ' · Doble clic para renombrar';
      item.onclick = () => { if (!isAct) switchTab(tab.id); };

      const titleEl = el('span', 'tab-title', label);
      titleEl.ondblclick = (e) => {
        e.stopPropagation();
        _startInlineRename(titleEl, label, (val) => renameReportTab(tab.id, val));
      };
      item.appendChild(titleEl);

      const isDirty = !!((tab.rawText || '').trim() || (tab.polishedText || '').trim()) && (!tab.activeReportId || tab.box2Dirty);
      if (isDirty) {
        const dot = el('span', 'tab-dirty-dot', '●');
        dot.title = 'Sin guardar en historial';
        item.appendChild(dot);
      }

      const closeBtn = el('button', 'tab-close', '✕');
      closeBtn.type = 'button';
      closeBtn.title = 'Cerrar este reporte';
      closeBtn.onclick = (e) => closeTab(tab.id, closeBtn, e);
      item.appendChild(closeBtn);

      subRow.appendChild(item);
    });

    const addRepBtn = el('button', 'tab-add-btn sub-add-btn', '+ Reporte');
    addRepBtn.type = 'button';
    addRepBtn.title = 'Agregar un nuevo reporte en ' + activeGrp.label;
    addRepBtn.onclick = () => createNewTab({ well: activeGrp.label, customTitle: 'Día ' + (activeGrp.tabs.length + 1) }, true);
    subRow.appendChild(addRepBtn);
    bar.appendChild(subRow);
  }
}

function switchTab(tabId) {
  captureActiveTabState();
  const next = workspaceTabs.find((t) => t.id === tabId);
  if (!next) return;
  activeTabId = tabId;
  applyTabState(next);
  renderTabsBar();
  saveTabsToStorage();
}

function createNewTab(patch, switchNow) {
  if (activeTabId) captureActiveTabState();
  const tab = _newEmptyTab(patch);
  workspaceTabs.push(tab);
  if (switchNow !== false) {
    activeTabId = tab.id;
    applyTabState(tab);
  }
  renderTabsBar();
  saveTabsToStorage();
  return tab;
}

function closeTab(tabId, btn, e) {
  if (e) e.stopPropagation();
  const tab = workspaceTabs.find((t) => t.id === tabId);
  if (!tab) return;
  const hasContent = (tabId === activeTabId)
    ? !!((($('rawTextInput') || {}).value || '').trim() || (($('polishedTextInput') || {}).value || '').trim() || (($('englishOutputBox') || {}).value || '').trim())
    : !!((tab.rawText || '').trim() || (tab.polishedText || '').trim() || (tab.englishText || '').trim());
  const doClose = () => {
    const idx = workspaceTabs.findIndex((t) => t.id === tabId);
    if (workspaceTabs.length <= 1) {
      workspaceTabs = [_newEmptyTab()];
      activeTabId = workspaceTabs[0].id;
      applyTabState(workspaceTabs[0]);
    } else {
      workspaceTabs.splice(idx, 1);
      if (activeTabId === tabId) {
        const next = workspaceTabs[Math.max(0, idx - 1)];
        activeTabId = next.id;
        applyTabState(next);
      }
    }
    renderTabsBar();
    saveTabsToStorage();
  };
  if (hasContent && btn) {
    _armConfirmButton(btn, '¿Borrar?', doClose);
    return;
  }
  doClose();
}

function initWorkspaceTabs() {
  try {
    const raw = localStorage.getItem(TABS_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && Array.isArray(parsed.tabs) && parsed.tabs.length) {
        workspaceTabs = parsed.tabs;
        activeTabId = parsed.activeTabId && workspaceTabs.some((t) => t.id === parsed.activeTabId)
          ? parsed.activeTabId
          : workspaceTabs[0].id;
        const cur = workspaceTabs.find((t) => t.id === activeTabId);
        applyTabState(cur);
        renderTabsBar();
        return;
      }
    }
  } catch (e) {}
  const first = _newEmptyTab();
  workspaceTabs = [first];
  activeTabId = first.id;
  applyTabState(first);
  renderTabsBar();
  saveTabsToStorage();
}

/* ------------------------------------------------------------------ */
/* Arranque                                                            */
/* ------------------------------------------------------------------ */
renderApiVault();
syncApiStatusFromServer();
loadHistory();

document.addEventListener('DOMContentLoaded', () => {
  renderApiVault();
  syncApiStatusFromServer();
  loadHistory();
  loadWellSuggestions();
  loadDisciplinesList();
  initWorkspaceTabs();
  _syncRulesWithServerOnBoot();
  refreshWellContextBadge();
  try {
    const savedTheme = localStorage.getItem(THEME_STORAGE_KEY);
    applyTheme(savedTheme || 'dark');
  } catch (e) { applyTheme('dark'); }
  try {
    const savedLayout = localStorage.getItem('rigmind_layout_mode');
    applyLayoutMode(savedLayout || 'horizontal');
  } catch (e) { applyLayoutMode('horizontal'); }

  const rawEd = $('rawTextInput');
  if (rawEd) {
    rawEd.addEventListener('input', (e) => {
      // Si el usuario abre una línea nueva debajo de un párrafo y escribe una hora (ej. 08:00),
      // insertar automáticamente la línea en blanco para separar ambos bloques conservando el cursor.
      if (e && e.inputType === 'insertText' && rawEd.selectionStart === rawEd.selectionEnd) {
        const pos = rawEd.selectionStart;
        const val = rawEd.value || '';
        const lineStart = val.lastIndexOf('\n', pos - 1) + 1;
        const beforeCaretOnLine = val.slice(lineStart, pos);
        if (/^\s*\d{1,2}:\d{2}$/.test(beforeCaretOnLine) && lineStart >= 2) {
          const prevEnd = lineStart - 1;
          const prevStart = val.lastIndexOf('\n', prevEnd - 1) + 1;
          const prevLine = val.slice(prevStart, prevEnd).trim();
          if (prevLine) {
            pushEditorUndo('box1');
            rawEd.value = val.slice(0, lineStart) + '\n' + val.slice(lineStart);
            rawEd.setSelectionRange(pos + 1, pos + 1);
          }
        }
      }
      syncBox1Backdrop();
      captureActiveTabState();
    });
    rawEd.addEventListener('paste', (e) => {
      const clip = e.clipboardData && e.clipboardData.getData('text/plain');
      if (!clip) return;
      const separated = _separateParagraphsText(clip);
      if (separated !== clip.replace(/\r\n/g, '\n')) {
        e.preventDefault();
        pushEditorUndo('box1');
        _insertAtCaret(rawEd, separated);
        _syncAfterEditorEdit('box1');
        showToast('¶ Párrafos separados automáticamente al pegar.', 'info');
      }
    });
    rawEd.addEventListener('scroll', () => {
      const bd = $('box1Backdrop');
      if (bd) bd.scrollTop = rawEd.scrollTop;
    });
    rawEd.addEventListener('click', () => {
      syncPeerBoxFromCursor('box1');
      if (_speechState.active && activeSyncKey) jumpSpeechToSyncKey(activeSyncKey);
    });
    rawEd.addEventListener('keyup', () => syncPeerBoxFromCursor('box1'));
    rawEd.addEventListener('keydown', (e) => {
      if (e.ctrlKey && e.key === 'Enter') {
        e.preventDefault();
        runStage1Audit();
      }
    });
  }

  ['wellNameInput', 'periodStartInput', 'periodEndInput'].forEach((id) => {
    const node = $(id);
    if (node) node.addEventListener('input', captureActiveTabState);
  });
  const enEd = $('englishOutputBox');
  if (enEd) {
    enEd.addEventListener('input', () => { syncBox4Backdrop(); captureActiveTabState(); _pauseSpeechOnEdit(); });
    enEd.addEventListener('scroll', () => {
      const bd = $('box4Backdrop');
      if (bd) bd.scrollTop = enEd.scrollTop;
    });
    enEd.addEventListener('click', () => {
      syncPeerBoxFromCursor('box4');
      maybeShowBlankPopover(enEd, $('box4Backdrop'), false);
      if (_speechState.active && activeSyncKey) jumpSpeechToSyncKey(activeSyncKey);
    });
    enEd.addEventListener('keyup', (e) => {
      syncPeerBoxFromCursor('box4');
      if (e.key !== 'Escape') maybeShowBlankPopover(enEd, $('box4Backdrop'), false);
    });
  }
  ['auditModeSelect', 'disciplineSelect', 'translationStyleSelect'].forEach((id) => {
    const node = $(id);
    if (node) node.addEventListener('change', () => {
      if (id === 'auditModeSelect') {
        document.body.classList.toggle('is-fragment-mode', node.value === 'fragment');
      }
      captureActiveTabState();
    });
  });

  const editor = $('polishedTextInput');
  if (editor) {
    editor.addEventListener('input', () => { box2Dirty = true; syncBox2Backdrop(); syncBox4Backdrop(); captureActiveTabState(); _pauseSpeechOnEdit(); });
    editor.addEventListener('scroll', () => {
      const bd = $('box2Backdrop');
      if (bd) bd.scrollTop = editor.scrollTop;
    });
    editor.addEventListener('click', () => {
      syncPeerBoxFromCursor('box2');
      maybeShowBlankPopover(editor, $('box2Backdrop'), false);
      if (_speechState.active && activeSyncKey) jumpSpeechToSyncKey(activeSyncKey);
    });
    editor.addEventListener('keyup', (e) => {
      syncPeerBoxFromCursor('box2');
      if (e.key !== 'Escape') maybeShowBlankPopover(editor, $('box2Backdrop'), false);
    });
    editor.addEventListener('keydown', (e) => {
      if (e.ctrlKey && e.shiftKey && e.key === 'Enter') {
        e.preventDefault();
        runStage2Translate();
        return;
      }
      if (e.key !== 'Tab') return;
      const regex = /\[[^\]\r\n]+\]/g;
      regex.lastIndex = editor.selectionEnd || 0;
      let m = regex.exec(editor.value);
      if (!m) {
        regex.lastIndex = 0;
        m = regex.exec(editor.value);
      }
      if (m) {
        e.preventDefault();
        editor.setSelectionRange(m.index, m.index + m[0].length);
        maybeShowBlankPopover(editor, $('box2Backdrop'), true);
      }
    });
  }

  const diffBox = $('diffViewBox');
  if (diffBox) {
    diffBox.addEventListener('click', (e) => {
      const blank = e.target.closest('.diff-blank');
      if (!blank) return;
      if (isDiffMode) toggleDiffMode();
      const ed = $('polishedTextInput');
      ed.focus();
      const idx = ed.value.indexOf(blank.innerText.trim());
      if (idx !== -1) ed.setSelectionRange(idx, idx + blank.innerText.trim().length);
    });
  }
});

document.addEventListener('click', (e) => {
  closeDropdowns();
  hideEditorContextMenu();
  if (e && e.target && (e.target.closest('#blankQuickPopover') || e.target.id === 'polishedTextInput' || e.target.id === 'englishOutputBox' || e.target.id === 'btnNextPlaceholder')) {
    return;
  }
  hideBlankPopover(false);
});

const _blankPopInput = $('blankPopInput');
if (_blankPopInput) {
  _blankPopInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      applyBlankPopoverInput();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      hideBlankPopover(true);
    }
  });
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    const ctxMenu = $('editorContextMenu');
    if (ctxMenu && ctxMenu.style.display !== 'none') {
      e.preventDefault();
      hideEditorContextMenu();
      return;
    }
    const frBar = $('findReplaceBar');
    if (frBar && frBar.style.display !== 'none') {
      e.preventDefault();
      closeFindReplaceBar();
      return;
    }
    const help = $('helpModal');
    if (help && help.style.display !== 'none') {
      closeModal('helpModal');
      return;
    }
    const pop = $('blankQuickPopover');
    if (pop && pop.style.display !== 'none') {
      e.preventDefault();
      hideBlankPopover(true);
      return;
    }
    const spBar = $('speechPlayerBar');
    if (spBar && spBar.style.display !== 'none') {
      e.preventDefault();
      stopSpeech();
      return;
    }
  }
  if (e.ctrlKey && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 's') {
    e.preventDefault();
    if (activeReportId) updateCurrentReport();
    else saveReport();
  } else if (e.ctrlKey && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'h') {
    e.preventDefault();
    openFindReplaceBar();
  } else if (e.ctrlKey && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'f') {
    const ae = document.activeElement;
    if (ae && (ae.id === 'rawTextInput' || ae.id === 'polishedTextInput' || ae.id === 'englishOutputBox')) {
      e.preventDefault();
      openFindReplaceBar();
    }
  } else if (e.altKey && !e.ctrlKey && e.key.toLowerCase() === 'n') {
    e.preventDefault();
    focusNextPlaceholder();
  }
});

window.runStage1Audit = runStage1Audit;
window.auditActiveParagraph = auditActiveParagraph;
window.toggleVaultPopover = toggleVaultPopover;
window.reauditBox2 = reauditBox2;
window.runStage2Translate = runStage2Translate;
window.retranslateActiveParagraph = retranslateActiveParagraph;
window.verifyEnglishBox = verifyEnglishBox;
window.toggleDiffMode = toggleDiffMode;
window.toggleBlocksMode = toggleBlocksMode;
window.toggleAlignedView = toggleAlignedView;
window.focusNextPlaceholder = focusNextPlaceholder;
window.saveApiKeyClient = saveApiKeyClient;
window.testApiKeyClient = testApiKeyClient;
window.testServerApiKey = testServerApiKey;
window.changeApiKey = changeApiKey;
window.loadSampleData = loadSampleData;
window.copyEnglishTranslation = copyEnglishTranslation;
window.copyBilingualDOR = copyBilingualDOR;
window.saveToGoldenMemory = saveToGoldenMemory;
window.saveReport = saveReport;
window.updateCurrentReport = updateCurrentReport;
window.deleteSelectedReport = deleteSelectedReport;
window.exportReport = exportReport;
window.loadHistory = loadHistory;
window.loadSelectedReport = loadSelectedReport;
window.refreshWellContextBadge = refreshWellContextBadge;
window.openWellContextModal = openWellContextModal;
window.startNextShift = startNextShift;
window.openMemoryModal = openMemoryModal;
window.switchMemoryTab = switchMemoryTab;
window.exportLearnedRulesJson = exportLearnedRulesJson;
window.importLearnedRulesJson = importLearnedRulesJson;
window.closeModal = closeModal;
window.setChecklistFilter = setChecklistFilter;
window.onDisciplineChange = onDisciplineChange;
window.switchTab = switchTab;
window.createNewTab = createNewTab;
window.closeTab = closeTab;
window.cycleLayoutMode = cycleLayoutMode;
window.toggleTheme = toggleTheme;
window.openHelpModal = openHelpModal;
window.switchHelpTab = switchHelpTab;
window.openApiVaultFromBanner = openApiVaultFromBanner;
window.dismissNoApiBanner = dismissNoApiBanner;
window.toggleBoxCollapse = toggleBoxCollapse;
window.focusHorizontalPair = focusHorizontalPair;
window.hideBlankPopover = hideBlankPopover;
window.applyBlankPopoverInput = applyBlankPopoverInput;
window.removeActiveBlankToken = removeActiveBlankToken;
window.nextBlankFromPopover = nextBlankFromPopover;
window.toggleDropdown = toggleDropdown;
window.closeDropdowns = closeDropdowns;
window.toggleTipsDrawer = toggleTipsDrawer;
window.confirmSaveGoldenMemory = confirmSaveGoldenMemory;
window.toggleDictation = toggleDictation;
window.speakFromEditor = speakFromEditor;
window.stopSpeech = stopSpeech;
window.toggleSpeechPause = toggleSpeechPause;
window.cycleSpeechRate = cycleSpeechRate;
window.toggleSpeechAcronymMode = toggleSpeechAcronymMode;
window.onSpeechVoiceChange = onSpeechVoiceChange;
window.stepSpeechBlock = stepSpeechBlock;
window.toggleSpeechScope = toggleSpeechScope;
window.installPwaApp = installPwaApp;
window.checkAppUpdates = checkAppUpdates;
window.openFindReplaceBar = openFindReplaceBar;
window.closeFindReplaceBar = closeFindReplaceBar;
window.setFindTargetBox = setFindTargetBox;
window.toggleFindCase = toggleFindCase;
window.findStep = findStep;
window.replaceCurrentMatch = replaceCurrentMatch;
window.replaceAllMatches = replaceAllMatches;
window.undoLastEditorChange = undoLastEditorChange;
window.cleanActiveEditorText = cleanActiveEditorText;
window.separateActiveEditorParagraphs = separateActiveEditorParagraphs;

/* ------------------------------------------------------------------ */
/* Herramientas de edición: Buscar/Reemplazar, Deshacer, Limpiar       */
/* ------------------------------------------------------------------ */
let _lastActiveEditorBox = 'box2';
const _editorUndoStack = { box1: [], box2: [], box4: [] };

function _getBoxEditorEl(boxKey) {
  if (boxKey === 'box1') return $('rawTextInput');
  if (boxKey === 'box4') return $('englishOutputBox');
  return $('polishedTextInput');
}

function _getBoxLabel(boxKey) {
  if (boxKey === 'box1') return 'Caja 1';
  if (boxKey === 'box4') return 'Caja 4';
  return 'Caja 2';
}

function _syncAfterEditorEdit(boxKey) {
  if (boxKey === 'box1') {
    syncBox1Backdrop();
  } else if (boxKey === 'box2') {
    box2Dirty = true;
    syncBox2Backdrop();
    syncBox4Backdrop();
  } else if (boxKey === 'box4') {
    syncBox4Backdrop();
  }
  captureActiveTabState();
  const frBar = $('findReplaceBar');
  if (frBar && frBar.style.display !== 'none') _refreshFindMatches(false);
}

function pushEditorUndo(boxKey) {
  const el = _getBoxEditorEl(boxKey);
  if (!el) return;
  const stack = _editorUndoStack[boxKey] || (_editorUndoStack[boxKey] = []);
  const snap = {
    value: el.value || '',
    start: el.selectionStart || 0,
    end: el.selectionEnd || 0,
  };
  if (stack.length && stack[stack.length - 1].value === snap.value) return;
  stack.push(snap);
  if (stack.length > 25) stack.shift();
}

function undoLastEditorChange() {
  const boxKey = _lastActiveEditorBox || 'box2';
  const stack = _editorUndoStack[boxKey] || [];
  const el = _getBoxEditorEl(boxKey);
  if (!stack.length || !el) {
    showToast('No hay cambios recientes para deshacer en ' + _getBoxLabel(boxKey) + '.', 'info');
    return;
  }
  const snap = stack.pop();
  el.value = snap.value;
  el.focus();
  el.setSelectionRange(snap.start, snap.end);
  _syncAfterEditorEdit(boxKey);
  showToast('↩️ Cambio deshecho en ' + _getBoxLabel(boxKey) + '.', 'success');
}

function _separateParagraphsText(rawText) {
  const timeRx = /^\s*\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?\b/;
  const metaRx = /^\s*(?:pozo|well|campo|field|operadora|operator|contratista|contractor|equipo|rig|taladro|fecha|date|d[ií]a|day|turno|shift|fluido|fluid)\s*[:=]/i;
  const lines = String(rawText || '').replace(/\r\n/g, '\n').split('\n');
  const out = [];
  for (let i = 0; i < lines.length; i++) {
    const cur = lines[i];
    const curTrim = cur.trim();
    if (i > 0 && curTrim) {
      const prev = out.length ? out[out.length - 1] : '';
      const prevTrim = prev.trim();
      if (prevTrim) {
        const curIsTime = timeRx.test(cur);
        const prevIsMeta = metaRx.test(prevTrim);
        const curIsMeta = metaRx.test(curTrim);
        const prevEndsSentence = /[.!?…]["'»)]*\s*$/.test(prevTrim);
        const curStartsSentence = /^[A-ZÁÉÍÓÚÑÜ0-9•\-*]/.test(curTrim);
        if (curIsTime || (prevIsMeta && !curIsMeta) || (prevEndsSentence && curStartsSentence)) {
          out.push('');
        }
      }
    }
    out.push(cur);
  }
  return out.join('\n').replace(/\n{3,}/g, '\n\n');
}

function separateActiveEditorParagraphs() {
  const boxKey = _lastActiveEditorBox || 'box1';
  const el = _getBoxEditorEl(boxKey);
  if (!el || !(el.value || '').trim()) {
    showToast('No hay texto para separar en ' + _getBoxLabel(boxKey) + '.', 'warning');
    return;
  }
  pushEditorUndo(boxKey);
  const nextVal = _separateParagraphsText(el.value).trim();
  if (nextVal === el.value) {
    showToast('✓ Los párrafos en ' + _getBoxLabel(boxKey) + ' ya están separados.', 'info');
    return;
  }
  el.value = nextVal;
  _syncAfterEditorEdit(boxKey);
  showToast('¶ Párrafos separados en ' + _getBoxLabel(boxKey) + '.', 'success');
}

function cleanActiveEditorText() {
  const boxKey = _lastActiveEditorBox || 'box2';
  const el = _getBoxEditorEl(boxKey);
  if (!el || !(el.value || '').trim()) {
    showToast('No hay texto para limpiar en ' + _getBoxLabel(boxKey) + '.', 'warning');
    return;
  }
  pushEditorUndo(boxKey);
  let t = (el.value || '').replace(/\r\n/g, '\n');
  t = t.replace(/[“”]/g, '"').replace(/[‘’]/g, "'");
  t = t.replace(/\t+/g, ' ');
  t = t.split('\n').map((line) => {
    let l = line.replace(/^\s*[•▪◦‣]\s*/, '');
    l = l.replace(/[ ]{2,}/g, ' ').replace(/[ ]+$/g, '');
    return l;
  }).join('\n');
  t = _separateParagraphsText(t).replace(/\n{3,}/g, '\n\n').trim();
  if (t === el.value) {
    showToast('✓ El texto en ' + _getBoxLabel(boxKey) + ' ya está limpio.', 'info');
    return;
  }
  el.value = t;
  _syncAfterEditorEdit(boxKey);
  showToast('🧹 Texto limpiado en ' + _getBoxLabel(boxKey) + ' (usa Edición → Deshacer si deseas revertir).', 'success');
}

const _findState = {
  boxKey: 'box2',
  caseSensitive: false,
  matches: [],
  idx: -1,
};

function _detectActiveBoxForFind() {
  const ae = document.activeElement;
  if (ae && ae.id === 'rawTextInput') return 'box1';
  if (ae && ae.id === 'englishOutputBox') return 'box4';
  if (ae && ae.id === 'polishedTextInput') return 'box2';
  return _lastActiveEditorBox || 'box2';
}

function setFindTargetBox(boxKey) {
  _findState.boxKey = boxKey;
  _lastActiveEditorBox = boxKey;
  document.querySelectorAll('.find-target-btn').forEach((b) => {
    b.classList.toggle('active', b.getAttribute('data-box') === boxKey);
  });
  _refreshFindMatches(true);
}

function toggleFindCase() {
  _findState.caseSensitive = !_findState.caseSensitive;
  const btn = $('btnFindCase');
  if (btn) btn.classList.toggle('is-on', _findState.caseSensitive);
  _refreshFindMatches(true);
}

function _refreshFindMatches(jumpToFirst) {
  const qEl = $('findQueryInput');
  const cntEl = $('findMatchCount');
  const el = _getBoxEditorEl(_findState.boxKey);
  const query = qEl ? qEl.value : '';
  _findState.matches = [];
  _findState.idx = -1;

  if (!query || !el) {
    if (cntEl) cntEl.innerText = '0/0';
    return;
  }
  const text = el.value || '';
  const esc = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const rx = new RegExp(esc, _findState.caseSensitive ? 'g' : 'gi');
  let m;
  while ((m = rx.exec(text)) !== null) {
    _findState.matches.push({ start: m.index, end: m.index + m[0].length });
    if (m.index === rx.lastIndex) rx.lastIndex++;
  }
  if (_findState.matches.length && jumpToFirst) {
    _findState.idx = 0;
    _selectFindMatch(0);
  } else if (cntEl) {
    cntEl.innerText = _findState.matches.length ? ('0/' + _findState.matches.length) : '0/0';
  }
}

function _selectFindMatch(index) {
  const el = _getBoxEditorEl(_findState.boxKey);
  const cntEl = $('findMatchCount');
  const total = _findState.matches.length;
  if (!el || !total) {
    if (cntEl) cntEl.innerText = '0/0';
    return;
  }
  const wrapped = ((index % total) + total) % total;
  _findState.idx = wrapped;
  const m = _findState.matches[wrapped];
  el.setSelectionRange(m.start, m.end);
  const lineNum = (el.value || '').slice(0, m.start).split('\n').length;
  el.scrollTop = Math.max(0, (lineNum - 4) * 20);
  const bd = _findState.boxKey === 'box1' ? $('box1Backdrop') : (_findState.boxKey === 'box4' ? $('box4Backdrop') : $('box2Backdrop'));
  if (bd) bd.scrollTop = el.scrollTop;
  if (cntEl) cntEl.innerText = (wrapped + 1) + '/' + total;
}

function findStep(delta) {
  if (!_findState.matches.length) {
    _refreshFindMatches(true);
    return;
  }
  const next = _findState.idx === -1 ? 0 : _findState.idx + delta;
  _selectFindMatch(next);
}

function replaceCurrentMatch() {
  const el = _getBoxEditorEl(_findState.boxKey);
  const replEl = $('replaceQueryInput');
  if (!el || !_findState.matches.length || _findState.idx < 0) return;
  const m = _findState.matches[_findState.idx];
  const repl = replEl ? replEl.value : '';
  pushEditorUndo(_findState.boxKey);
  const val = el.value || '';
  el.value = val.slice(0, m.start) + repl + val.slice(m.end);
  _syncAfterEditorEdit(_findState.boxKey);
  const prevIdx = _findState.idx;
  _refreshFindMatches(false);
  if (_findState.matches.length) {
    _selectFindMatch(Math.min(prevIdx, _findState.matches.length - 1));
  }
}

function replaceAllMatches() {
  const el = _getBoxEditorEl(_findState.boxKey);
  const qEl = $('findQueryInput');
  const replEl = $('replaceQueryInput');
  const query = qEl ? qEl.value : '';
  if (!el || !query) return;
  const count = _findState.matches.length;
  if (!count) {
    showToast('No se encontraron coincidencias en ' + _getBoxLabel(_findState.boxKey) + '.', 'info');
    return;
  }
  pushEditorUndo(_findState.boxKey);
  const repl = replEl ? replEl.value : '';
  const esc = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const rx = new RegExp(esc, _findState.caseSensitive ? 'g' : 'gi');
  el.value = (el.value || '').replace(rx, repl);
  _syncAfterEditorEdit(_findState.boxKey);
  _refreshFindMatches(false);
  showToast('✓ Se reemplazaron ' + count + ' coincidencia(s) en ' + _getBoxLabel(_findState.boxKey) + '.', 'success');
}

function openFindReplaceBar() {
  const bar = $('findReplaceBar');
  if (!bar) return;
  const detectedBox = _detectActiveBoxForFind();
  const srcEl = _getBoxEditorEl(detectedBox);
  const selText = (srcEl && srcEl.selectionEnd > srcEl.selectionStart)
    ? (srcEl.value || '').slice(srcEl.selectionStart, srcEl.selectionEnd)
    : '';
  bar.style.display = 'flex';
  setFindTargetBox(detectedBox);
  const qEl = $('findQueryInput');
  if (qEl) {
    if (selText && selText.length <= 60 && !selText.includes('\n')) qEl.value = selText;
    _refreshFindMatches(Boolean(qEl.value));
    setTimeout(() => { qEl.focus(); qEl.select(); }, 10);
  }
}

function closeFindReplaceBar() {
  const bar = $('findReplaceBar');
  if (bar) bar.style.display = 'none';
  const el = _getBoxEditorEl(_findState.boxKey);
  if (el) el.focus();
}

document.addEventListener('DOMContentLoaded', () => {
  [
    ['rawTextInput', 'box1'],
    ['polishedTextInput', 'box2'],
    ['englishOutputBox', 'box4'],
  ].forEach(([id, key]) => {
    const node = $(id);
    if (node) {
      node.addEventListener('focus', () => { _lastActiveEditorBox = key; });
      node.addEventListener('click', () => { _lastActiveEditorBox = key; });
    }
  });
  const qEl = $('findQueryInput');
  if (qEl) {
    qEl.addEventListener('input', () => _refreshFindMatches(true));
    qEl.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        findStep(e.shiftKey ? -1 : 1);
      } else if (e.key === 'Escape') {
        e.preventDefault();
        closeFindReplaceBar();
      }
    });
  }
    const rEl = $('replaceQueryInput');
  if (rEl) {
    rEl.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        replaceCurrentMatch();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        closeFindReplaceBar();
      }
    });
  }
  _initEditorContextMenu();
});

function hideEditorContextMenu() {
  const m = $('editorContextMenu');
  if (m) m.style.display = 'none';
}

function _initEditorContextMenu() {
  const map = [
    ['rawTextInput', 'box1', 'box1Backdrop'],
    ['polishedTextInput', 'box2', 'box2Backdrop'],
    ['englishOutputBox', 'box4', 'box4Backdrop'],
  ];
  map.forEach(([id, boxKey, bdId]) => {
    const el = $(id);
    if (!el) return;
    el.addEventListener('contextmenu', (e) => {
      if (e.shiftKey) return; // Shift + Clic derecho abre el menú nativo del navegador
      e.preventDefault();
      _lastActiveEditorBox = boxKey;
      syncPeerBoxFromCursor(boxKey);
      _showEditorContextMenu(e.clientX, e.clientY, boxKey, el, $(bdId));
    });
  });
}

function _showEditorContextMenu(x, y, boxKey, el, bd) {
  const menu = $('editorContextMenu');
  if (!menu) return;
  menu.innerHTML = '';

  const hasSel = el && el.selectionEnd > el.selectionStart;
  const blankAtCursor = _findBlankAtCursor(el);
  const addItem = (label, kbd, fn) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'ctx-item';
    btn.innerHTML = '<span>' + label + '</span>' + (kbd ? '<span class="ctx-kbd">' + kbd + '</span>' : '');
    btn.addEventListener('click', () => {
      hideEditorContextMenu();
      fn();
    });
    menu.appendChild(btn);
  };
  const addSep = () => {
    const d = document.createElement('div');
    d.className = 'ctx-sep';
    menu.appendChild(d);
  };

  if (blankAtCursor) {
    addItem('✍️ Completar / quitar campo', 'Tab', () => maybeShowBlankPopover(el, bd, true));
    addSep();
  }

  if (boxKey === 'box1') {
    addItem('🎯 Auditar este párrafo', '', () => auditActiveParagraph());
    addItem('🎙️ Dictar aquí', '', () => toggleDictation());
  } else if (boxKey === 'box2') {
    addItem('🚀 Re-traducir este párrafo', '', () => retranslateActiveParagraph());
    addItem('🔊 Leer desde aquí (ES)', '', () => speakFromEditor('box2'));
    addItem('🎯 Siguiente [completar]', 'Alt+N', () => focusNextPlaceholder());
  } else if (boxKey === 'box4') {
    addItem('🎯 Re-traducir este párrafo', '', () => retranslateActiveParagraph());
    addItem('🔊 Read from here (EN)', '', () => speakFromEditor('box4'));
  }

  addSep();
  addItem('🔍 Buscar y reemplazar', 'Ctrl+H', () => {
    el.focus();
    openFindReplaceBar();
  });
  addItem('↩️ Deshacer cambio', '', () => undoLastEditorChange());
  addItem('¶ Separar párrafos', '', () => separateActiveEditorParagraphs());
  addItem('🧹 Limpiar texto pegado', '', () => cleanActiveEditorText());

  addSep();
  addItem(hasSel ? '📋 Copiar selección' : '📋 Copiar todo', '', () => {
    const txt = hasSel ? (el.value || '').slice(el.selectionStart, el.selectionEnd) : (el.value || '');
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(() => showToast('📋 Copiado al portapapeles.', 'success')).catch(() => {});
    }
  });
  addItem('📥 Pegar en cursor', '', async () => {
    try {
      const clip = await navigator.clipboard.readText();
      if (clip) {
        pushEditorUndo(boxKey);
        _insertAtCaret(el, clip);
        _syncAfterEditorEdit(boxKey);
      }
    } catch (err) {
      showToast('Use Ctrl+V para pegar (permiso de portapapeles requerido).', 'info');
    }
  });

  const hint = document.createElement('div');
  hint.className = 'ctx-hint';
  hint.innerText = 'Shift + Clic derecho: menú nativo';
  menu.appendChild(hint);

  menu.style.display = 'flex';
  const mw = menu.offsetWidth || 240;
  const mh = menu.offsetHeight || 260;
  const left = Math.min(x, window.innerWidth - mw - 8);
  const top = Math.min(y, window.innerHeight - mh - 8);
  menu.style.left = Math.max(8, left) + 'px';
  menu.style.top = Math.max(8, top) + 'px';
}

async function checkAppUpdates() {
  const badge = $('appVersionBadge');
  const currentVer = (badge && badge.getAttribute('data-version')) || '';
  if (badge) {
    badge.disabled = true;
    badge.innerHTML = '<span class="version-dot"></span>Buscando...';
  }
  try {
    if ('serviceWorker' in navigator) {
      const reg = await navigator.serviceWorker.getRegistration();
      if (reg) await reg.update().catch(() => {});
    }
    const res = await fetch('/api/version?t=' + Date.now(), { cache: 'no-store' });
    const data = await res.json();
    const serverVer = (data && data.version) ? String(data.version) : currentVer;
    if (serverVer && currentVer && serverVer !== currentVer) {
      showToast('🚀 Nueva versión disponible: v' + serverVer + ' (actualizando...)', 'success');
      if ('caches' in window) {
        const keys = await caches.keys();
        await Promise.all(keys.map((k) => caches.delete(k)));
      }
      setTimeout(() => window.location.reload(), 900);
      return;
    }
    showToast('✅ Estás en la última versión (v' + (serverVer || currentVer) + ').', 'success');
  } catch (e) {
    showToast('No se pudo verificar actualizaciones: ' + e.message, 'warning');
  } finally {
    if (badge) {
      badge.disabled = false;
      badge.innerHTML = '<span class="version-dot"></span>v' + currentVer;
    }
  }
}

/* ------------------------------------------------------------------ */
/* PWA Service Worker + Instalación                                    */
/* ------------------------------------------------------------------ */
let _deferredPwaPrompt = null;

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
  });
}

window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  _deferredPwaPrompt = e;
  const btn = $('btnInstallPwa');
  if (btn) btn.style.display = 'inline-flex';
});

window.addEventListener('appinstalled', () => {
  _deferredPwaPrompt = null;
  const btn = $('btnInstallPwa');
  if (btn) btn.style.display = 'none';
  showToast('✅ RigMind instalada como aplicación.', 'success');
});

async function installPwaApp() {
  if (!_deferredPwaPrompt) return;
  _deferredPwaPrompt.prompt();
  try { await _deferredPwaPrompt.userChoice; } catch (e) {}
  _deferredPwaPrompt = null;
  const btn = $('btnInstallPwa');
  if (btn) btn.style.display = 'none';
}
window.selectActiveApiProvider = selectActiveApiProvider;
window.removeSavedApiProvider = removeSavedApiProvider;

/* ------------------------------------------------------------------ */
/* Dictado por voz (Voz -> Texto) y Lectura inteligente (Texto -> Voz)*/
/* ------------------------------------------------------------------ */
let _speechRec = null;
let _isDictating = false;

function normalizeSpokenOilfieldSpanish(raw) {
  let t = (raw || '').trim();
  if (!t) return '';
  t = t.replace(/\b(nueva l[ií]nea|punto aparte|salto de l[ií]nea)\b/gi, '\n');
  t = t.replace(/\b(coma)\b/gi, ',');
  t = t.replace(/\b(punto y seguido|punto)\b/gi, '.');
  t = t.replace(/\b(pe ese i|p s i|psi)\b/gi, 'psi');
  t = t.replace(/\b(kilo\s*libras?|kilolibras?|ca ele be|klb)\b/gi, 'klb');
  t = t.replace(/\b(barriles por minuto|bbl por minuto)\b/gi, 'bbl/min');
  t = t.replace(/\bbarriles\b/gi, 'bbl');
  t = t.replace(/\blibras por gal[oó]n\b/gi, 'ppg');
  t = t.replace(/(\d+(?:[.,]\d+)?)\s*pies\b/gi, '$1 ft');
  t = t.replace(/(\d+(?:[.,]\d+)?)\s*pulgadas\b/gi, '$1"');
  t = t.replace(/\bde\s+(\d{1,2})[:h](\d{2})\s+a\s+(\d{1,2})[:h](\d{2})\b/gi, (_, h1, m1, h2, m2) =>
    h1.padStart(2, '0') + ':' + m1 + ' - ' + h2.padStart(2, '0') + ':' + m2 + ' hr:'
  );
  return t;
}

function _insertAtCaret(textareaEl, insertText) {
  if (!textareaEl || !insertText) return;
  const val = textareaEl.value || '';
  const start = textareaEl.selectionStart != null ? textareaEl.selectionStart : val.length;
  const end = textareaEl.selectionEnd != null ? textareaEl.selectionEnd : val.length;
  const before = val.slice(0, start);
  const after = val.slice(end);
  const needLeadSpace = before && !/[\s\n(]$/.test(before) && !/^[.,;:\n)]/.test(insertText);
  const chunk = (needLeadSpace ? ' ' : '') + insertText;
  textareaEl.value = before + chunk + after;
  const nextPos = before.length + chunk.length;
  textareaEl.setSelectionRange(nextPos, nextPos);
}

let _mediaRec = null;
let _mediaChunks = [];
let _mediaStream = null;

function _getWhisperCredentials() {
  const vault = _readApiVault();
  const activeProv = getClientProvider();
  if ((activeProv === 'groq' || activeProv === 'openai') && vault.keys[activeProv]) {
    return { key: vault.keys[activeProv], provider: activeProv };
  }
  if (vault.keys.groq) return { key: vault.keys.groq, provider: 'groq' };
  if (vault.keys.openai) return { key: vault.keys.openai, provider: 'openai' };
  if (window._serverHasApiKey && (window._serverProvider === 'groq' || window._serverProvider === 'openai')) {
    return { key: '', provider: window._serverProvider };
  }
  return null;
}

function _canUseWhisper() {
  return Boolean(_getWhisperCredentials());
}

async function _startWhisperDictation(btn, rawEl) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  _mediaStream = stream;
  _mediaChunks = [];
  const mime = MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : '';
  const mr = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
  _mediaRec = mr;
  _isDictating = true;
  if (btn) {
    btn.classList.add('btn-dictate-active');
    btn.innerHTML = svgIco('i-mic') + ' Grabando (Whisper)...';
  }
  showToast('🎙️ Grabando para Whisper. Pulse Dictar de nuevo para transcribir.', 'info');
  mr.ondataavailable = (e) => { if (e.data && e.data.size > 0) _mediaChunks.push(e.data); };
  mr.onstop = async () => {
    _isDictating = false;
    if (_mediaStream) {
      _mediaStream.getTracks().forEach((t) => t.stop());
      _mediaStream = null;
    }
    if (btn) {
      btn.classList.remove('btn-dictate-active');
      btn.innerHTML = svgIco('i-mic') + ' Transcribiendo...';
      btn.disabled = true;
    }
    try {
      const blob = new Blob(_mediaChunks, { type: mr.mimeType || 'audio/webm' });
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onloadend = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(blob);
      });
      const wCreds = _getWhisperCredentials() || { key: getClientApiKey(), provider: getClientProvider() };
      const res = await fetch('/api/stt', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          audio_base64: dataUrl,
          mime_type: mr.mimeType || 'audio/webm',
          lang: 'es',
          api_key: wCreds.key,
          provider: wCreds.provider,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'No se pudo transcribir');
      const clean = normalizeSpokenOilfieldSpanish(data.text || '');
      if (clean && rawEl) {
        _insertAtCaret(rawEl, clean);
        syncBox1Backdrop();
        captureActiveTabState();
        showToast('✓ Transcripción lista (' + (data.engine || 'Whisper') + ').', 'success');
      }
    } catch (err) {
      showToast('Error Whisper: ' + err.message, 'warning');
    } finally {
      _mediaRec = null;
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = svgIco('i-mic') + ' Dictar';
      }
    }
  };
  mr.start();
}

function toggleDictation() {
  const btn = $('btnDictateRaw');
  const rawEl = $('rawTextInput');
  if (_isDictating && _mediaRec) {
    try { _mediaRec.stop(); } catch (e) {}
    return;
  }
  if (_isDictating && _speechRec) {
    try { _speechRec.stop(); } catch (e) {}
    return;
  }
  if (_canUseWhisper() && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && typeof MediaRecorder !== 'undefined') {
    _startWhisperDictation(btn, rawEl).catch((e) => {
      showToast('No se pudo usar micrófono: ' + e.message, 'warning');
    });
    return;
  }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    showToast('El dictado por voz requiere Chrome, Edge o Safari sobre HTTPS.', 'warning');
    return;
  }
  const rec = new SR();
  rec.lang = 'es-CO';
  rec.continuous = true;
  rec.interimResults = false;

  rec.onstart = () => {
    _isDictating = true;
    _speechRec = rec;
    if (btn) {
      btn.classList.add('btn-dictate-active');
      btn.innerHTML = svgIco('i-mic') + ' Escuchando...';
    }
    showToast('🎙️ Micrófono activo. Dicte su reporte (pulse de nuevo para detener).', 'info');
  };
  rec.onresult = (event) => {
    let finalChunk = '';
    for (let i = event.resultIndex; i < event.results.length; i++) {
      if (event.results[i].isFinal) {
        finalChunk += ' ' + event.results[i][0].transcript;
      }
    }
    const clean = normalizeSpokenOilfieldSpanish(finalChunk);
    if (clean && rawEl) {
      _insertAtCaret(rawEl, clean);
      syncBox1Backdrop();
      captureActiveTabState();
    }
  };
  rec.onerror = (ev) => {
    const msg = ev && ev.error === 'not-allowed'
      ? 'Permiso de micrófono denegado en el navegador.'
      : 'Error de dictado: ' + ((ev && ev.error) || 'desconocido');
    showToast(msg, 'warning');
  };
  rec.onend = () => {
    _isDictating = false;
    _speechRec = null;
    if (btn) {
      btn.classList.remove('btn-dictate-active');
      btn.innerHTML = svgIco('i-mic') + ' Dictar';
    }
  };
  try {
    rec.start();
  } catch (e) {
    showToast('No se pudo iniciar el micrófono: ' + e.message, 'warning');
  }
}

const OILFIELD_SPEECH_ES = {
  POOH: 'sacando sarta del pozo',
  RIH: 'bajando herramienta al pozo',
  HMBP: 'tapón puente recuperable',
  CIBP: 'tapón puente de hierro fundido',
  PCE: 'equipo de control de presión',
  BOP: 'preventora de reventones',
  BHA: 'ensamblaje de fondo',
  SL: 'slickline',
  WL: 'wireline',
  ESP: 'bomba electrosumergible',
  CT: 'tubería flexible',
  NPT: 'tiempo no productivo',
  PJSM: 'charla preoperacional de seguridad',
  WOB: 'peso sobre la broca',
  ROP: 'tasa de penetración',
  TOC: 'tope de cemento',
  PBTD: 'profundidad total taponada',
  TD: 'profundidad total',
  MD: 'profundidad medida',
  TVD: 'profundidad vertical verdadera',
  DHSV: 'válvula de seguridad de subsuelo',
  SSSV: 'válvula de seguridad subsuperficial',
  SCSSV: 'válvula de seguridad controlada desde superficie',
  GLV: 'válvula de gas lift',
  LIB: 'bloque de impresión',
  'F/N': 'cuello de pesca',
  ID: 'diámetro interno',
  OD: 'diámetro externo',
  MBL: 'carga mínima de ruptura',
  UBH: 'unidad de bombeo hidráulico',
  SOW: 'peso bajando',
  PUW: 'peso subiendo',
  TCT: 'temperatura de cristalización verdadera',
  MG: 'registrador de memoria',
  PT: 'herramienta de extracción',
  JP: 'unión de seguridad',
  OK: 'conforme',
};

const OILFIELD_SPEECH_EN = {
  POOH: 'pulled out of hole',
  RIH: 'ran in hole',
  HMBP: 'retrievable bridge plug',
  CIBP: 'cast iron bridge plug',
  PCE: 'pressure control equipment',
  BOP: 'blowout preventer',
  BHA: 'bottom hole assembly',
  SL: 'slickline',
  WL: 'wireline',
  ESP: 'electric submersible pump',
  CT: 'coiled tubing',
  NPT: 'non-productive time',
  PJSM: 'pre-job safety meeting',
  WOB: 'weight on bit',
  ROP: 'rate of penetration',
  TOC: 'top of cement',
  PBTD: 'plugged back total depth',
  TD: 'total depth',
  MD: 'measured depth',
  TVD: 'true vertical depth',
  DHSV: 'downhole safety valve',
  SSSV: 'subsurface safety valve',
  SCSSV: 'surface controlled subsurface safety valve',
  GLV: 'gas lift valve',
  LIB: 'lead impression block',
  'F/N': 'fishing neck',
  ID: 'inner diameter',
  OD: 'outer diameter',
  MBL: 'minimum breaking load',
  UBH: 'hydraulic pumping unit',
  SOW: 'slack-off weight',
  PUW: 'pick-up weight',
  TCT: 'true crystallization temperature',
  MG: 'memory gauge',
  PT: 'pulling tool',
  OK: 'confirmed okay',
};

function expandOilfieldForSpeech(text, lang, acronymMode) {
  const isEn = lang === 'en';
  let s = (text || '').trim();
  if (!s) return '';

  // Time ranges: 06:30 - 08:00 hr:
  s = s.replace(/\b(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*(?:hr|hrs)?\s*:?/gi, (_, t1, t2) =>
    isEn ? ('From ' + t1 + ' to ' + t2 + ' hours: ') : ('De ' + t1 + ' a ' + t2 + ' horas: ')
  );
  // Missing placeholders
  s = s.replace(/\[completar:\s*([^\]]+)\]/gi, (_, inner) =>
    isEn ? ('missing data: ' + inner + '. ') : ('falta completar: ' + inner + '. ')
  );
  s = s.replace(/\[complete:\s*([^\]]+)\]/gi, (_, inner) =>
    isEn ? ('missing data: ' + inner + '. ') : ('falta completar: ' + inner + '. ')
  );

  // Units (always read cleanly)
  s = s.replace(/\bbbl\/min\b|\bbpm\b/gi, isEn ? 'barrels per minute' : 'barriles por minuto');
  s = s.replace(/\bbbls?\b/gi, isEn ? 'barrels' : 'barriles');
  s = s.replace(/\bBPD\b/gi, isEn ? 'barrels per day' : 'barriles por día');
  s = s.replace(/\bft\b/gi, isEn ? 'feet' : 'pies');
  s = s.replace(/\bklb\b/gi, isEn ? 'thousand pounds' : 'miles de libras');
  s = s.replace(/\bppg\b/gi, isEn ? 'pounds per gallon' : 'libras por galón');
  s = s.replace(/\bgpm\b/gi, isEn ? 'gallons per minute' : 'galones por minuto');
  s = s.replace(/\brpm\b/gi, isEn ? 'revolutions per minute' : 'revoluciones por minuto');
  s = s.replace(/\bpsi\b/gi, 'P S I');
  s = s.replace(/(\d+(?:\.\d+)?)\s*"/g, (_, n) => n + (isEn ? ' inches' : ' pulgadas'));
  s = s.replace(/\bF\/N\b/g, acronymMode === 'spell' ? 'F N' : (isEn ? 'fishing neck' : 'cuello de pesca'));

  const dict = isEn ? OILFIELD_SPEECH_EN : OILFIELD_SPEECH_ES;
  const keys = Object.keys(dict).filter((k) => k !== 'F/N');
  const rx = new RegExp('\\b(' + keys.join('|') + ')\\b', 'g');
  s = s.replace(rx, (tok) => {
    if (acronymMode === 'spell') return tok.split('').join(' ');
    return dict[tok] || tok;
  });
  return s;
}

const _speechState = {
  active: false,
  paused: false,
  autoPausedByEdit: false,
  lang: 'es',
  boxKey: 'box2',
  blocks: [],
  idx: 0,
  rate: 1.0,
  scope: 'all', // 'all' | 'single'
  acronymMode: 'interpret', // 'interpret' | 'spell'
  runToken: 0,
};

const NEURAL_VOICES = {
  es: [
    { id: 'es-CO-GonzaloNeural', label: 'Gonzalo (CO · Neural)' },
    { id: 'es-CO-SalomeNeural', label: 'Salomé (CO · Neural)' },
    { id: 'es-MX-JorgeNeural', label: 'Jorge (MX · Neural)' },
    { id: 'es-ES-AlvaroNeural', label: 'Álvaro (ES · Neural)' },
    { id: 'browser', label: 'Navegador (Offline)' },
  ],
  en: [
    { id: 'en-US-GuyNeural', label: 'Guy (US · Neural)' },
    { id: 'en-US-AriaNeural', label: 'Aria (US · Neural)' },
    { id: 'en-US-JennyNeural', label: 'Jenny (US · Neural)' },
    { id: 'en-GB-RyanNeural', label: 'Ryan (UK · Neural)' },
    { id: 'browser', label: 'Browser (Offline)' },
  ],
};

function _getSavedVoice(lang) {
  try { return localStorage.getItem('rigmind_voice_' + lang) || NEURAL_VOICES[lang][0].id; } catch (e) { return NEURAL_VOICES[lang][0].id; }
}

function _populateVoiceSelect(lang) {
  const sel = $('speechVoiceSelect');
  if (!sel) return;
  const list = NEURAL_VOICES[lang] || NEURAL_VOICES.es;
  const saved = _getSavedVoice(lang);
  sel.innerHTML = list.map((v) => '<option value="' + v.id + '"' + (v.id === saved ? ' selected' : '') + '>' + v.label + '</option>').join('');
}

function onSpeechVoiceChange() {
  const sel = $('speechVoiceSelect');
  if (!sel) return;
  try { localStorage.setItem('rigmind_voice_' + _speechState.lang, sel.value); } catch (e) {}
  _speechAudioCache.clear();
  if (_speechState.active) {
    _stopCurrentAudio();
    _speechState.paused = false;
    _speechState.runToken++;
    _speakCurrentBlock(_speechState.runToken);
  }
}

let _currentAudioEl = null;
const _speechAudioCache = new Map();

function _stopCurrentAudio() {
  if (_currentAudioEl) {
    try {
      _currentAudioEl.pause();
      if (_currentAudioEl.src && _currentAudioEl.src.startsWith('blob:')) {
        URL.revokeObjectURL(_currentAudioEl.src);
      }
    } catch (e) {}
    _currentAudioEl = null;
  }
  if ('speechSynthesis' in window) {
    try { window.speechSynthesis.cancel(); } catch (e) {}
  }
}

function _pickSpeechVoice(lang) {
  const voices = (window.speechSynthesis && window.speechSynthesis.getVoices()) || [];
  const prefix = lang === 'en' ? 'en' : 'es';
  const scored = voices
    .filter((v) => v.lang && v.lang.toLowerCase().startsWith(prefix))
    .map((v) => {
      let score = 0;
      const n = (v.name || '').toLowerCase();
      const l = (v.lang || '').toLowerCase();
      if (n.includes('natural') || n.includes('neural') || n.includes('online')) score += 100;
      if (n.includes('google')) score += 50;
      if (l === 'es-co' || l === 'es-419' || l === 'en-us') score += 20;
      return { v, score };
    })
    .sort((a, b) => b.score - a.score);
  return scored.length ? scored[0].v : null;
}

function _updateSpeechBarUi() {
  const bar = $('speechPlayerBar');
  if (!bar) return;
  if (!_speechState.active) {
    bar.style.display = 'none';
    return;
  }
  bar.style.display = 'flex';
  const blk = _speechState.blocks[_speechState.idx];
  const progress = (_speechState.idx + 1) + '/' + _speechState.blocks.length;
  const label = (blk && blk.timeKey) ? (progress + ' · ' + blk.timeKey) : ('Bloque ' + progress);
  const st = $('speechStatusText');
  if (st) {
    const pauseNote = _speechState.autoPausedByEdit ? ' (Pausa al editar)' : (_speechState.paused ? ' (Pausa)' : '');
    st.innerHTML = svgIco('i-volume') + ' ' + (_speechState.lang === 'en' ? 'EN' : 'ES') + ' · ' + _escapeHtml(label) + pauseNote;
  }
  const btnScope = $('btnSpeechScope');
  if (btnScope) btnScope.innerText = _speechState.scope === 'single' ? '1 Párrafo' : 'Todo';
  const btnMode = $('btnSpeechAcronymMode');
  if (btnMode) btnMode.innerText = 'Siglas: ' + (_speechState.acronymMode === 'interpret' ? 'Interpretar' : 'Deletrear');
  const btnRate = $('btnSpeechRate');
  if (btnRate) btnRate.innerText = _speechState.rate + '×';
  const btnPause = $('btnSpeechPause');
  if (btnPause) btnPause.innerHTML = svgIco(_speechState.paused ? 'i-play' : 'i-pause');
}

function _syncHighlightForSpeechBlock(blk) {
  if (!blk || !blk.key) return;
  activeSyncKey = blk.key;
  syncBox1Backdrop();
  syncBox2Backdrop();
  syncBox4Backdrop();
  _scrollEditorToBlock($('rawTextInput'), $('box1Backdrop'), activeSyncKey);
  _scrollEditorToBlock($('polishedTextInput'), $('box2Backdrop'), activeSyncKey);
  _scrollEditorToBlock($('englishOutputBox'), $('box4Backdrop'), activeSyncKey);
}

async function _fetchNeuralTtsBlob(spoken, lang, voice, rate) {
  const cacheKey = lang + '|' + voice + '|' + rate + '|' + spoken;
  if (_speechAudioCache.has(cacheKey)) return _speechAudioCache.get(cacheKey);
  const res = await fetch('/api/tts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: spoken, lang, voice, rate }),
  });
  if (!res.ok) throw new Error('TTS fallback');
  const blob = await res.blob();
  if (_speechAudioCache.size > 20) _speechAudioCache.clear();
  _speechAudioCache.set(cacheKey, blob);
  return blob;
}

function _speakBlockBrowser(blk, spoken, token) {
  if (!('speechSynthesis' in window)) {
    stopSpeech();
    return;
  }
  const utt = new SpeechSynthesisUtterance(spoken);
  utt.lang = _speechState.lang === 'en' ? 'en-US' : 'es-CO';
  utt.rate = _speechState.rate;
  const v = _pickSpeechVoice(_speechState.lang);
  if (v) utt.voice = v;

  utt.onstart = () => {
    if (token !== _speechState.runToken) return;
    _syncHighlightForSpeechBlock(blk);
    _updateSpeechBarUi();
  };
  utt.onend = () => {
    if (token !== _speechState.runToken || !_speechState.active) return;
    if (_speechState.scope === 'single') {
      stopSpeech();
      return;
    }
    _speechState.idx++;
    _speakCurrentBlock(token);
  };
  utt.onerror = () => {
    if (token !== _speechState.runToken) return;
    stopSpeech();
  };
  _updateSpeechBarUi();
  window.speechSynthesis.speak(utt);
}

async function _speakCurrentBlock(token) {
  if (!_speechState.active || token !== _speechState.runToken) return;
  if (_speechState.idx >= _speechState.blocks.length) {
    stopSpeech();
    return;
  }
  const blk = _speechState.blocks[_speechState.idx];
  const spoken = expandOilfieldForSpeech(blk.text, _speechState.lang, _speechState.acronymMode);
  if (!spoken) {
    _speechState.idx++;
    _speakCurrentBlock(token);
    return;
  }

  const sel = $('speechVoiceSelect');
  const voiceId = (sel && sel.value) || _getSavedVoice(_speechState.lang);
  if (voiceId === 'browser') {
    _speakBlockBrowser(blk, spoken, token);
    return;
  }

  _updateSpeechBarUi();
  try {
    const blob = await _fetchNeuralTtsBlob(spoken, _speechState.lang, voiceId, _speechState.rate);
    if (token !== _speechState.runToken || !_speechState.active) return;

    // Prefetch next block in background for gapless playback
    const nextBlk = _speechState.blocks[_speechState.idx + 1];
    if (nextBlk) {
      const nextSpoken = expandOilfieldForSpeech(nextBlk.text, _speechState.lang, _speechState.acronymMode);
      if (nextSpoken) _fetchNeuralTtsBlob(nextSpoken, _speechState.lang, voiceId, _speechState.rate).catch(() => {});
    }

    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    _currentAudioEl = audio;
    audio.onplay = () => {
      if (token !== _speechState.runToken) return;
      _syncHighlightForSpeechBlock(blk);
      _updateSpeechBarUi();
    };
    audio.onended = () => {
      URL.revokeObjectURL(url);
      if (_currentAudioEl === audio) _currentAudioEl = null;
      if (token !== _speechState.runToken || !_speechState.active) return;
      if (_speechState.scope === 'single') {
        stopSpeech();
        return;
      }
      _speechState.idx++;
      _speakCurrentBlock(token);
    };
    audio.onerror = () => {
      URL.revokeObjectURL(url);
      if (_currentAudioEl === audio) _currentAudioEl = null;
      if (token !== _speechState.runToken) return;
      _speakBlockBrowser(blk, spoken, token);
    };
    await audio.play();
  } catch (e) {
    if (token !== _speechState.runToken || !_speechState.active) return;
    _speakBlockBrowser(blk, spoken, token);
  }
}

function speakFromEditor(boxKey) {
  const el = boxKey === 'box4' ? $('englishOutputBox') : $('polishedTextInput');
  const txt = (el && el.value || '').trim();
  if (!txt) {
    showToast('No hay texto para leer en esta caja.', 'warning');
    return;
  }
  const parsed = _computeEditorBlocks(el.value || '');
  const blocks = parsed.blocks.filter((b) => b.text && b.text.trim());
  if (!blocks.length) return;

  let startIdx = 0;
  const cursorBlk = _getCursorBlock(el);
  if (cursorBlk) {
    const foundIdx = blocks.findIndex((b) => b.key === cursorBlk.key);
    if (foundIdx !== -1) startIdx = foundIdx;
  }

  _stopCurrentAudio();
  _speechState.runToken++;
  _speechState.active = true;
  _speechState.paused = false;
  _speechState.lang = boxKey === 'box4' ? 'en' : 'es';
  _speechState.boxKey = boxKey;
  _speechState.blocks = blocks;
  _speechState.idx = startIdx;
  _populateVoiceSelect(_speechState.lang);
  _speakCurrentBlock(_speechState.runToken);
}

function _refreshSpeechBlocksKeepingKey(preferredKey) {
  const el = _speechState.boxKey === 'box4' ? $('englishOutputBox') : $('polishedTextInput');
  if (!el) return;
  const parsed = _computeEditorBlocks(el.value || '');
  const blocks = parsed.blocks.filter((b) => b.text && b.text.trim());
  if (!blocks.length) return;
  _speechState.blocks = blocks;
  if (preferredKey) {
    const i = blocks.findIndex((b) => b.key === preferredKey);
    if (i !== -1) _speechState.idx = i;
  }
  if (_speechState.idx >= blocks.length) _speechState.idx = Math.max(0, blocks.length - 1);
}

function jumpSpeechToSyncKey(targetKey) {
  if (!_speechState.active || !targetKey) return;
  const curBlk = _speechState.blocks[_speechState.idx];
  if (curBlk && curBlk.key === targetKey && !_speechState.paused) return;
  _refreshSpeechBlocksKeepingKey(targetKey);
  const foundIdx = _speechState.blocks.findIndex((b) => b.key === targetKey);
  if (foundIdx === -1) return;
  _stopCurrentAudio();
  _speechState.paused = false;
  _speechState.autoPausedByEdit = false;
  _speechState.idx = foundIdx;
  _speechState.runToken++;
  _speakCurrentBlock(_speechState.runToken);
}

function stepSpeechBlock(delta) {
  if (!_speechState.active || !_speechState.blocks.length) return;
  const nextIdx = Math.max(0, Math.min(_speechState.blocks.length - 1, _speechState.idx + delta));
  if (nextIdx === _speechState.idx && !_speechState.paused) return;
  _stopCurrentAudio();
  _speechState.paused = false;
  _speechState.autoPausedByEdit = false;
  _speechState.idx = nextIdx;
  _speechState.runToken++;
  _speakCurrentBlock(_speechState.runToken);
}

function toggleSpeechScope() {
  _speechState.scope = _speechState.scope === 'all' ? 'single' : 'all';
  _updateSpeechBarUi();
}

function _pauseSpeechOnEdit() {
  if (!_speechState.active || _speechState.paused) return;
  _speechState.autoPausedByEdit = true;
  if (_currentAudioEl) {
    try { _currentAudioEl.pause(); } catch (e) {}
    _speechState.paused = true;
    _updateSpeechBarUi();
    return;
  }
  if ('speechSynthesis' in window) {
    try { window.speechSynthesis.pause(); } catch (e) {}
    _speechState.paused = true;
    _updateSpeechBarUi();
  }
}

function stopSpeech() {
  _speechState.runToken++;
  _speechState.active = false;
  _speechState.paused = false;
  _speechState.autoPausedByEdit = false;
  _stopCurrentAudio();
  _updateSpeechBarUi();
}

function toggleSpeechPause() {
  if (!_speechState.active) return;
  if (_speechState.paused && _speechState.autoPausedByEdit) {
    const curBlk = _speechState.blocks[_speechState.idx];
    _refreshSpeechBlocksKeepingKey(curBlk && curBlk.key);
    _stopCurrentAudio();
    _speechState.paused = false;
    _speechState.autoPausedByEdit = false;
    _speechState.runToken++;
    _speakCurrentBlock(_speechState.runToken);
    return;
  }
  if (_currentAudioEl) {
    if (_speechState.paused) {
      _currentAudioEl.play().catch(() => {});
      _speechState.paused = false;
    } else {
      _currentAudioEl.pause();
      _speechState.paused = true;
    }
    _updateSpeechBarUi();
    return;
  }
  if (!('speechSynthesis' in window)) return;
  if (_speechState.paused) {
    window.speechSynthesis.resume();
    _speechState.paused = false;
  } else {
    window.speechSynthesis.pause();
    _speechState.paused = true;
  }
  _updateSpeechBarUi();
}

function cycleSpeechRate() {
  const rates = [0.9, 1.0, 1.15, 1.3];
  const next = rates[(rates.indexOf(_speechState.rate) + 1) % rates.length];
  _speechState.rate = next;
  if (_speechState.active) {
    _stopCurrentAudio();
    _speechState.paused = false;
    _speechState.runToken++;
    _speakCurrentBlock(_speechState.runToken);
  } else {
    _updateSpeechBarUi();
  }
}

function toggleSpeechAcronymMode() {
  _speechState.acronymMode = _speechState.acronymMode === 'interpret' ? 'spell' : 'interpret';
  if (_speechState.active) {
    _stopCurrentAudio();
    _speechState.paused = false;
    _speechState.runToken++;
    _speakCurrentBlock(_speechState.runToken);
  } else {
    _updateSpeechBarUi();
  }
}
