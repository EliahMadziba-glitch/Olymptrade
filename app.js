(() => {
  'use strict';

  const assets = [
    { id: 'EURUSD', name: 'EUR / USD', subtitle: 'Euro / US Dollar', symbol: '€', base: 1.08426, decimals: 5, drift: 0.00001, color: '#73ddb0' },
    { id: 'GBPUSD', name: 'GBP / USD', subtitle: 'British Pound / US Dollar', symbol: '£', base: 1.27138, decimals: 5, drift: -0.000005, color: '#8b9df0' },
    { id: 'USDJPY', name: 'USD / JPY', subtitle: 'US Dollar / Japanese Yen', symbol: '¥', base: 149.625, decimals: 3, drift: 0.00003, color: '#ed9d85' },
    { id: 'BTCUSD', name: 'BTC / USD', subtitle: 'Bitcoin / US Dollar', symbol: '₿', base: 67842.5, decimals: 2, drift: 0.000012, color: '#e4ae69' },
    { id: 'XAUUSD', name: 'GOLD', subtitle: 'Gold / US Dollar', symbol: 'Au', base: 2032.84, decimals: 2, drift: 0.000009, color: '#dec36e' },
    { id: 'AUDUSD', name: 'AUD / USD', subtitle: 'Australian Dollar / US Dollar', symbol: 'A$', base: 0.65724, decimals: 5, drift: -0.000004, color: '#76b8df' }
  ];
  function loadStored(key, fallback) { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch (_) { return fallback; } }
  function saveStored(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) {} }
  const state = { selected: 0, range: '5m', barsByAsset: new Map(), initialByAsset: new Map(), setups: 0, ticks: 0, lastSignal: null, toastTimer: null, resizeTimer: null, livePairs: new Set(), liveModeAssets: new Set(), liveHistory: new Map(), lastLiveTimestamp: new Map(), liveStatus: 'not_configured', watchlist: new Set(loadStored('olymtrade-madz-watchlist', ['EURUSD','GBPUSD','USDJPY','BTCUSD','XAUUSD','AUDUSD'])), supabase: null, authSession: loadStored('olymtrade-madz-session', null), authUser: null, history: [] };
  const $ = (selector) => document.querySelector(selector);
  const $$ = (selector) => Array.from(document.querySelectorAll(selector));
  const canvas = $('#priceChart');
  const ctx = canvas.getContext('2d');

  function randn() {
    let u = 0, v = 0;
    while (!u) u = Math.random();
    while (!v) v = Math.random();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  function precision(asset, value) { return Number(value).toLocaleString('en-US', { minimumFractionDigits: asset.decimals, maximumFractionDigits: asset.decimals }); }
  function createBars(asset, index) {
    const bars = [];
    const base = asset.base;
    let close = base * (1 - .003 + index * .0007);
    for (let i = 0; i < 68; i++) {
      const drift = asset.drift * base * .8;
      const open = close;
      close = Math.max(base * .85, close + randn() * base * .00032 + drift);
      const spread = base * (.00007 + Math.random() * .00009);
      bars.push({ open, close, high: Math.max(open, close) + spread, low: Math.min(open, close) - spread });
    }
    state.barsByAsset.set(asset.id, bars);
    state.initialByAsset.set(asset.id, bars[0].close);
  }
  assets.forEach(createBars);

  function formatDate() {
    const date = new Date();
    $('#topDate').textContent = new Intl.DateTimeFormat('en', { weekday: 'short', month: 'short', day: 'numeric' }).format(date);
    const kicker = $('.eyebrow');
    if (kicker) kicker.innerHTML = `${new Intl.DateTimeFormat('en', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).format(date).toUpperCase()} <span class="eyebrow-line"></span> YOUR MARKET DESK`;
  }
  function selectedAsset() { return assets[state.selected]; }
  function barsFor(asset = selectedAsset()) { return state.barsByAsset.get(asset.id); }
  function ema(values, period) {
    const k = 2 / (period + 1);
    return values.reduce((prev, value, i) => i === 0 ? value : value * k + prev * (1 - k), values[0]);
  }
  function metrics(asset) {
    const live = state.liveModeAssets.has(asset.id);
    const history = live ? (state.liveHistory.get(asset.id) || []).map((point) => point.price) : barsFor(asset).map((bar) => bar.close);
    if ((live && !isLiveAsset(asset)) || history.length < (live ? 20 : 8)) return { side: 0, aligned: 0, momentum: 0, shortMove: 0, rsi: 50, strength: 0, ready: false, live };
    const closes = history;
    const fastValues = closes.slice(-Math.min(24, closes.length));
    const slowValues = closes.slice(-Math.min(live ? 60 : 48, closes.length));
    const fast = ema(fastValues, Math.min(live ? 8 : 7, fastValues.length));
    const slow = ema(slowValues, Math.min(live ? 20 : 21, slowValues.length));
    const momentumSpan = Math.min(live ? 15 : 7, closes.length - 1);
    const shortSpan = Math.min(live ? 5 : 3, closes.length - 1);
    const momentum = (closes.at(-1) - closes.at(-1 - momentumSpan)) / closes.at(-1 - momentumSpan);
    const shortMove = (closes.at(-1) - closes.at(-1 - shortSpan)) / closes.at(-1 - shortSpan);
    const aligned = fast > slow ? 1 : fast < slow ? -1 : 0;
    let gains = 0, losses = 0;
    const rsiSpan = Math.min(14, closes.length - 1);
    for (let i = closes.length - rsiSpan; i < closes.length; i++) {
      const diff = closes[i] - closes[i - 1];
      if (diff > 0) gains += diff; else losses -= diff;
    }
    const rsi = losses === 0 ? 100 : 100 - (100 / (1 + gains / losses));
    const threshold = live ? 0.000025 : 0.00006;
    const momentumSide = momentum > threshold ? 1 : momentum < -threshold ? -1 : 0;
    const freshSide = shortMove > threshold * .35 ? 1 : shortMove < -threshold * .35 ? -1 : 0;
    const conflict = (aligned > 0 && rsi > 78) || (aligned < 0 && rsi < 22);
    const side = !conflict && aligned !== 0 && momentumSide === aligned && (freshSide === aligned || Math.abs(momentum) > threshold * 5) ? aligned : 0;
    const strength = Math.round(Math.min(88, 54 + Math.abs(momentum) * 43000 + (freshSide === aligned ? 8 : 0) - (conflict ? 12 : 0)));
    return { side, aligned, momentum, shortMove, rsi, strength, ready: true, live };
  }
  function biasLabel(asset) {
    const m = metrics(asset);
    if (!m.ready) return { label: m.live ? 'Collecting' : 'Mixed', className: 'bias-neutral' };
    if (!m.side) return { label: 'Mixed', className: 'bias-neutral' };
    return m.side > 0 ? { label: 'Upward', className: 'bias-up' } : { label: 'Downward', className: 'bias-down' };
  }

  function isLiveAsset(asset) { return state.livePairs.has(asset.id); }
  function hasLiveHistory(asset) { return state.liveModeAssets.has(asset.id); }

  function applyLiveSnapshot(snapshot) {
    state.liveStatus = snapshot.status || 'unavailable';
    const now = Date.now();
    const freshPairs = new Set();
    for (const [pair, quote] of Object.entries(snapshot.quotes || {})) {
      const asset = assets.find((item) => item.id === pair);
      if (!asset || !quote || !Number.isFinite(Number(quote.price))) continue;
      const receivedAt = Number(quote.receivedAt) * 1000;
      if (!receivedAt || now - receivedAt > 45000) continue;
      freshPairs.add(pair);
      if (!state.liveModeAssets.has(pair)) {
        state.liveModeAssets.add(pair);
        state.barsByAsset.set(pair, []);
        state.liveHistory.set(pair, []);
        state.initialByAsset.set(pair, Number(quote.price));
      }
      const stamp = Number(quote.timestamp) || receivedAt;
      if (stamp <= (state.lastLiveTimestamp.get(pair) || 0)) continue;
      state.lastLiveTimestamp.set(pair, stamp);
      const price = Number(quote.price);
      const history = state.liveHistory.get(pair) || [];
      history.push({ price, timestamp: stamp });
      if (history.length > 180) history.shift();
      state.liveHistory.set(pair, history);
      const bars = state.barsByAsset.get(pair) || [];
      const previous = bars.at(-1)?.close ?? price;
      bars.push({ open: previous, close: price, high: Math.max(previous, price), low: Math.min(previous, price) });
      if (bars.length > 90) bars.shift();
      state.barsByAsset.set(pair, bars);
    }
    state.livePairs = freshPairs;
    const liveNow = freshPairs.size > 0;
    $('#feedPillLabel').textContent = liveNow ? 'LIVE FEED' : (state.liveStatus === 'not_configured' ? 'DEMO FEED' : 'CONNECTING');
    $('#feedPill').classList.toggle('live-feed', liveNow);
    $('#feedPill').classList.toggle('connecting-feed', !liveNow && state.liveStatus !== 'not_configured');
    $('#modeTitle').textContent = liveNow ? 'Read-only live feed' : 'Practice mode';
    $('#modeSubtitle').textContent = liveNow ? 'Olymptrade ticks · no orders' : (state.liveStatus === 'not_configured' ? 'Simulated market feed' : 'Waiting for live ticks');
    $('#tableSource').textContent = liveNow ? 'Read-only Olymptrade ticks' : (state.liveStatus === 'not_configured' ? 'Demo prices by default' : 'Waiting for live feed');
    $('#connectionFooter').textContent = liveNow ? 'Read-only Olymptrade feed connected · no orders' : (state.liveStatus === 'not_configured' ? 'Simulation running locally · no live feed configured' : 'Live feed disconnected or waiting · no orders');
    renderAsset();
  }
  async function pollLiveFeed() {
    try {
      const response = await fetch('/api/live', { cache: 'no-store', headers: { Accept: 'application/json' } });
      if (!response.ok) return;
      applyLiveSnapshot(await response.json());
    } catch (_) {
      // The static-only fallback has no backend; keep the explicit demo feed running.
    }
  }

  function setAuthStatus(message, kind = '') {
    const status = $('#authStatus');
    status.textContent = message;
    status.className = `auth-status ${kind}`.trim();
  }
  async function authRequest(path, body) {
    if (!state.supabase) throw new Error('Supabase is not configured for this deployment.');
    const response = await fetch(`${state.supabase.url}/auth/v1/${path}`, {
      method: 'POST', headers: { apikey: state.supabase.key, 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.msg || data.message || data.error_description || 'Authentication failed.');
    return data;
  }
  function storeSession(session) {
    if (!session?.access_token || !session?.user) throw new Error('Supabase did not return a valid session.');
    state.authSession = { access_token: session.access_token, refresh_token: session.refresh_token, expires_at: Date.now() + Number(session.expires_in || 3600) * 1000 };
    state.authUser = session.user;
    saveStored('olymtrade-madz-session', state.authSession);
  }
  async function validAccessToken() {
    if (!state.authSession?.access_token) throw new Error('Sign in to sync your data.');
    if (state.authSession.expires_at < Date.now() + 60000) {
      if (!state.authSession.refresh_token) throw new Error('Session expired. Please sign in again.');
      const refreshed = await authRequest('token?grant_type=refresh_token', { refresh_token: state.authSession.refresh_token });
      storeSession(refreshed);
    }
    return state.authSession.access_token;
  }
  async function restRequest(table, query = '', options = {}) {
    const token = await validAccessToken();
    const headers = { apikey: state.supabase.key, Authorization: `Bearer ${token}`, Accept: 'application/json' };
    if (options.body) headers['Content-Type'] = 'application/json';
    if (options.prefer) headers.Prefer = options.prefer;
    const response = await fetch(`${state.supabase.url}/rest/v1/${table}${query}`, {
      method: options.method || 'GET', headers, body: options.body ? JSON.stringify(options.body) : undefined
    });
    if (response.status === 204) return [];
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.message || data.hint || 'Could not sync with Supabase.');
    return data;
  }
  async function syncWatchlist() {
    if (!state.authUser) return;
    const rows = Array.from(state.watchlist, (symbol) => ({ user_id: state.authUser.id, symbol }));
    if (!rows.length) return;
    await restRequest('user_watchlist?on_conflict=user_id%2Csymbol', '', { method: 'POST', body: rows, prefer: 'resolution=merge-duplicates,return=minimal' });
  }
  async function persistWatchlistSymbol(symbol, watched) {
    if (!state.authUser) { saveStored('olymtrade-madz-watchlist', [...state.watchlist]); return; }
    const uid = encodeURIComponent(state.authUser.id);
    const asset = encodeURIComponent(symbol);
    if (watched) {
      await restRequest('user_watchlist', '', { method: 'POST', body: [{ user_id: state.authUser.id, symbol }], prefer: 'resolution=merge-duplicates,return=minimal' });
    } else {
      await restRequest('user_watchlist', `?user_id=eq.${uid}&symbol=eq.${asset}`, { method: 'DELETE', prefer: 'return=minimal' });
    }
  }
  async function toggleWatchlist(symbol) {
    const watched = state.watchlist.has(symbol);
    if (watched && state.watchlist.size === 1) { toast('Keep at least one instrument in your watchlist'); return; }
    if (watched) state.watchlist.delete(symbol); else state.watchlist.add(symbol);
    saveStored('olymtrade-madz-watchlist', [...state.watchlist]);
    renderWatchlist();
    try {
      await persistWatchlistSymbol(symbol, !watched);
      toast(state.authUser ? 'Watchlist synced to Supabase' : 'Saved on this device · sign in to sync');
    } catch (_) { toast('Saved on this device · Supabase sync failed'); }
  }
  function renderHistory() {
    const list = $('#historyRows');
    if (!state.authUser) {
      $('#historySyncState').textContent = state.supabase ? 'Sign in to sync' : 'Cloud setup pending';
      list.innerHTML = '<div class="history-empty">Sign in to sync signal history across sessions.</div>';
      return;
    }
    $('#historySyncState').textContent = 'Synced to Supabase';
    if (!state.history.length) { list.innerHTML = '<div class="history-empty">No saved signals yet. Generate a check to record it.</div>'; return; }
    list.innerHTML = state.history.slice(0, 5).map((item) => {
      const asset = assets.find((entry) => entry.id === item.symbol);
      const direction = item.direction === 'up' ? 'UP' : item.direction === 'down' ? 'DOWN' : 'HOLD';
      const time = new Date(item.created_at).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
      return `<div class="history-item"><span><strong>${asset?.name || item.symbol}</strong><br><span class="history-time">${time} · ${item.source.toUpperCase()}</span></span><span class="history-direction ${item.direction === 'up' ? 'up' : item.direction === 'down' ? 'down' : 'hold'}">${direction}</span><span class="history-score">${Number(item.score)}/100</span></div>`;
    }).join('');
  }
  async function loadUserData() {
    if (!state.authUser) return;
    try {
      const [rows, history] = await Promise.all([
        restRequest('user_watchlist', `?select=symbol&user_id=eq.${encodeURIComponent(state.authUser.id)}`),
        restRequest('signal_history', `?select=id,symbol,direction,score,timeframe,source,created_at&user_id=eq.${encodeURIComponent(state.authUser.id)}&order=created_at.desc&limit=5`)
      ]);
      if (rows.length) state.watchlist = new Set(rows.map((row) => row.symbol));
      else await syncWatchlist();
      state.history = history;
      saveStored('olymtrade-madz-watchlist', [...state.watchlist]);
      renderWatchlist(); renderHistory();
    } catch (_) {
      setAuthStatus('Signed in, but cloud sync failed. Check the project configuration and RLS policies.', 'error');
      renderHistory();
    }
  }
  async function saveSignalHistory(asset, m) {
    if (!state.authUser || !m.ready) return;
    const row = { user_id: state.authUser.id, symbol: asset.id, direction: m.side > 0 ? 'up' : m.side < 0 ? 'down' : 'hold', score: m.strength, timeframe: state.range, source: m.live ? 'live' : 'demo' };
    try {
      await restRequest('signal_history', '', { method: 'POST', body: [row], prefer: 'return=minimal' });
      state.history.unshift({ ...row, created_at: new Date().toISOString() });
      state.history = state.history.slice(0, 5);
      renderHistory();
    } catch (_) { toast('Signal shown, but Supabase did not save it'); }
  }
  function updateAuthButton() {
    $('#authButton').textContent = state.authUser ? 'Sign out' : (state.supabase ? 'Sign in to sync' : 'Cloud setup pending');
    $('#authButton').title = state.authUser ? `Signed in as ${state.authUser.email || 'user'} · click to sign out` : 'Sign in to sync your watchlist and signal history';
    renderHistory();
  }
  function openAuthModal() { $('#authBackdrop').classList.add('open'); $('#authBackdrop').setAttribute('aria-hidden', 'false'); }
  function closeAuthModal() { $('#authBackdrop').classList.remove('open'); $('#authBackdrop').setAttribute('aria-hidden', 'true'); }
  async function handleSignIn(event) {
    event.preventDefault();
    if (!state.supabase) { setAuthStatus('Supabase is not configured for this deployment.', 'error'); return; }
    const email = $('#authEmail').value.trim(); const password = $('#authPassword').value;
    setAuthStatus('Signing in…'); $('#authSubmit').disabled = true;
    try {
      const session = await authRequest('token?grant_type=password', { email, password });
      storeSession(session); await loadUserData(); updateAuthButton(); closeAuthModal(); toast('Signed in · data sync enabled');
    } catch (error) { setAuthStatus(error.message, 'error'); }
    finally { $('#authSubmit').disabled = false; }
  }
  async function handleSignUp() {
    if (!state.supabase) { setAuthStatus('Supabase is not configured for this deployment.', 'error'); return; }
    const email = $('#authEmail').value.trim(); const password = $('#authPassword').value;
    if (!email || password.length < 6) { setAuthStatus('Enter an email and a password with at least 6 characters.', 'error'); return; }
    setAuthStatus('Creating account…'); $('#signupButton').disabled = true;
    try {
      const redirect = encodeURIComponent(window.location.origin);
      const result = await authRequest(`signup?redirect_to=${redirect}`, { email, password });
      if (result.access_token && result.user) {
        storeSession(result); await loadUserData(); updateAuthButton(); closeAuthModal(); toast('Account created · sync enabled');
      } else setAuthStatus('Account created. Check your email to confirm, then sign in.', 'success');
    } catch (error) { setAuthStatus(error.message, 'error'); }
    finally { $('#signupButton').disabled = false; }
  }
  async function signOut() {
    try { if (state.authSession?.access_token && state.supabase) await fetch(`${state.supabase.url}/auth/v1/logout`, { method: 'POST', headers: { apikey: state.supabase.key, Authorization: `Bearer ${state.authSession.access_token}` } }); } catch (_) {}
    state.authSession = null; state.authUser = null; state.history = [];
    try { localStorage.removeItem('olymtrade-madz-session'); } catch (_) {}
    updateAuthButton(); toast('Signed out');
  }
  async function initializeSupabase() {
    try {
      const response = await fetch('/api/config', { cache: 'no-store' });
      const config = await response.json();
      if (!config.supabaseUrl || !config.publishableKey) { updateAuthButton(); return; }
      state.supabase = { url: config.supabaseUrl.endsWith('/') ? config.supabaseUrl.slice(0, -1) : config.supabaseUrl, key: config.publishableKey };
      updateAuthButton();
      if (!state.authSession?.access_token) return;
      try {
        await validAccessToken();
        const response = await fetch(`${state.supabase.url}/auth/v1/user`, { headers: { apikey: state.supabase.key, Authorization: `Bearer ${state.authSession.access_token}` } });
        if (!response.ok) throw new Error('Session expired');
        state.authUser = await response.json(); await loadUserData(); updateAuthButton();
      } catch (_) { await signOut(); }
    } catch (_) { updateAuthButton(); }
  }

  function renderWatchlist() {
    $('#watchRows').innerHTML = assets.map((asset, index) => {
      const bar = barsFor(asset).at(-1);
      const start = state.initialByAsset.get(asset.id);
      const change = ((bar.close - start) / start) * 100;
      const bias = biasLabel(asset);
      const watched = state.watchlist.has(asset.id);
      return `<div class="watch-row" data-asset="${index}" role="button" tabindex="0" aria-label="Analyze ${asset.name}"><span class="watch-asset"><span class="asset-emblem" style="color:${asset.color};background:${asset.color}19">${asset.symbol}</span><span><strong>${asset.name}</strong><small>${asset.subtitle} · ${isLiveAsset(asset) ? 'LIVE' : (hasLiveHistory(asset) ? 'STALE' : 'DEMO')}</small></span></span><span class="watch-price">${precision(asset, bar.close)}</span><span class="watch-change ${change >= 0 ? 'up-color' : 'down-color'}">${change >= 0 ? '+' : ''}${change.toFixed(2)}%</span><span class="bias-tag ${bias.className}">${bias.label}</span><button class="watch-star ${watched ? 'active' : ''}" data-symbol="${asset.id}" aria-label="${watched ? 'Remove' : 'Add'} ${asset.name} ${watched ? 'from' : 'to'} watchlist" aria-pressed="${watched}">${watched ? '★' : '☆'}</button></div>`;
    }).join('');
    $$('.watch-row').forEach((row) => {
      row.addEventListener('click', (event) => {
        if (event.target.closest('.watch-star')) return;
        selectAsset(Number(row.dataset.asset), true);
      });
      row.addEventListener('keydown', (event) => {
        if ((event.key === 'Enter' || event.key === ' ') && event.target === row) { event.preventDefault(); selectAsset(Number(row.dataset.asset), true); }
      });
    });
    $$('.watch-star').forEach((button) => button.addEventListener('click', (event) => { event.stopPropagation(); toggleWatchlist(button.dataset.symbol); }));
  }
  function renderAsset() {
    const asset = selectedAsset();
    const bar = barsFor(asset).at(-1);
    const start = state.initialByAsset.get(asset.id);
    const change = ((bar.close - start) / start) * 100;
    $('#assetName').textContent = asset.name;
    $('#assetSubtitle').textContent = asset.subtitle;
    $('#assetEmblem').textContent = asset.symbol;
    $('#assetEmblem').style.cssText = `color:${asset.color};background:${asset.color}19`;
    $('#signalEmblem').textContent = asset.symbol;
    $('#signalEmblem').style.cssText = `color:${asset.color};background:${asset.color}19`;
    $('#signalAssetName').textContent = asset.name;
    $('#currentPrice').textContent = precision(asset, bar.close);
    const isLive = isLiveAsset(asset);
    const wasLive = hasLiveHistory(asset);
    const label = $('#assetFeedLabel');
    label.lastElementChild.textContent = isLive ? 'LIVE' : (wasLive ? 'STALE' : 'DEMO');
    label.classList.toggle('live-mode', isLive);
    $('#chartSource').innerHTML = isLive ? 'Olymptrade tick stream <span class="footer-separator">·</span> Live prices' : (wasLive ? 'Last live tick <span class="footer-separator">·</span> Stream paused' : 'Demo price <span class="footer-separator">·</span> Simulated feed');
    $('#chartDisclaimer').textContent = isLive ? 'Read-only · verify on platform' : (wasLive ? 'Stale · no new ticks' : 'Indicative only');
    $('#chartWatermarkLabel').textContent = isLive ? 'LIVE TICKS' : (wasLive ? 'STALE TICKS' : 'DEMO DATA');
    const changeEl = $('#priceChange');
    changeEl.textContent = `${change >= 0 ? '+' : ''}${change.toFixed(2)}%`;
    changeEl.className = `price-change ${change >= 0 ? 'positive' : 'negative'}`;
    $('#signalTimeframe').textContent = `${state.range.replace('m', ' minute').replace('h', ' hour')} chart`;
    drawChart();
    renderWatchlist();
    updateSentiment();
  }
  function selectAsset(index, scroll = false) {
    state.selected = (index + assets.length) % assets.length;
    renderAsset();
    if (scroll && window.innerWidth < 900) $('#signals').scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
  function updateSentiment() {
    const sides = assets.map((asset) => metrics(asset).side);
    const up = sides.filter((side) => side > 0).length;
    const down = sides.filter((side) => side < 0).length;
    const balance = Math.round(50 + ((up - down) / assets.length) * 50);
    let label = 'Balanced', chip = 'Waiting for setup';
    if (up >= 4) { label = 'Leaning upward'; chip = `${up} upward biases`; }
    else if (down >= 4) { label = 'Leaning downward'; chip = `${down} downward biases`; }
    else if (up + down > 0) { chip = `${up + down} directional checks`; }
    $('#sentimentValue').textContent = label;
    $('#sentimentChip').textContent = chip;
    $('#sentimentMeter').style.width = `${balance}%`;
  }
  function drawChart() {
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.floor(rect.width * dpr);
    canvas.height = Math.floor(rect.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = rect.width, h = rect.height;
    ctx.clearRect(0, 0, w, h);
    const bars = barsFor();
    const visible = bars.slice(-52);
    const max = Math.max(...visible.map((bar) => bar.high));
    const min = Math.min(...visible.map((bar) => bar.low));
    const pad = { top: 12, right: 48, bottom: 22, left: 4 };
    const plotW = w - pad.left - pad.right;
    const plotH = h - pad.top - pad.bottom;
    const y = (value) => pad.top + ((max - value) / (max - min || 1)) * plotH;
    const xStep = plotW / visible.length;
    const asset = selectedAsset();
    ctx.font = '9px DM Mono, monospace';
    ctx.textBaseline = 'middle';
    for (let i = 0; i <= 4; i++) {
      const yy = pad.top + plotH * (i / 4);
      ctx.strokeStyle = '#25303b'; ctx.lineWidth = 1; ctx.setLineDash([3, 4]);
      ctx.beginPath(); ctx.moveTo(pad.left, yy); ctx.lineTo(w - pad.right + 3, yy); ctx.stroke(); ctx.setLineDash([]);
      const val = max - (max - min) * (i / 4);
      ctx.fillStyle = '#687687'; ctx.textAlign = 'right';
      ctx.fillText(val.toFixed(asset.decimals), w - 3, yy);
    }
    const last = visible.at(-1).close;
    const lastY = y(last);
    ctx.strokeStyle = '#5fcf9a75'; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(pad.left, lastY); ctx.lineTo(w - pad.right, lastY); ctx.stroke(); ctx.setLineDash([]);
    visible.forEach((bar, i) => {
      const cx = pad.left + i * xStep + xStep / 2;
      const rising = bar.close >= bar.open;
      const color = rising ? '#70dba7' : '#f07982';
      ctx.strokeStyle = color; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(cx, y(bar.high)); ctx.lineTo(cx, y(bar.low)); ctx.stroke();
      const bodyY = y(Math.max(bar.open, bar.close));
      const bodyH = Math.max(1.4, Math.abs(y(bar.open) - y(bar.close)));
      const bodyW = Math.max(2, Math.min(7, xStep * .58));
      ctx.fillStyle = color; ctx.fillRect(cx - bodyW / 2, bodyY, bodyW, bodyH);
    });
    const times = state.liveModeAssets.has(asset.id) ? ['−2m', '−90s', '−1m', '−30s', 'now'] : ['−4h', '−3h', '−2h', '−1h', 'now'];
    ctx.fillStyle = '#647182'; ctx.textAlign = 'center'; ctx.textBaseline = 'bottom';
    times.forEach((label, i) => ctx.fillText(label, pad.left + plotW * (i / 4), h - 3));
    ctx.fillStyle = '#65dda4'; ctx.fillRect(w - pad.right + 2, Math.max(3, lastY - 8), 44, 16);
    ctx.fillStyle = '#08140e'; ctx.font = '8px DM Mono, monospace'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(precision(asset, last), w - pad.right + 24, Math.max(11, lastY));
  }
  function tick() {
    state.ticks++;
    assets.forEach((asset, i) => {
      if (state.liveModeAssets.has(asset.id)) return;
      const bars = barsFor(asset);
      const latest = bars.at(-1);
      const scale = asset.base * (asset.id === 'BTCUSD' ? .00022 : .00009);
      const drift = asset.drift * asset.base;
      const next = Math.max(asset.base * .75, latest.close + randn() * scale + drift);
      latest.high = Math.max(latest.high, next);
      latest.low = Math.min(latest.low, next);
      latest.close = next;
      if (state.ticks % 6 === 0) {
        const open = latest.close;
        const close = Math.max(asset.base * .75, open + randn() * scale * 2 + drift * 4);
        bars.push({ open, close, high: Math.max(open, close) + scale * .35, low: Math.min(open, close) - scale * .35 });
        if (bars.length > 90) bars.shift();
      }
      if (i === state.selected) $('#currentPrice').textContent = precision(asset, next);
    });
    if (state.ticks % 2 === 0) renderAsset();
  }
  function makeSignal() {
    const asset = selectedAsset();
    const m = metrics(asset);
    state.setups++;
    $('#setupsToday').textContent = Math.min(state.setups, 12);
    const result = $('#signalResult');
    result.className = 'signal-result';
    let title, description, overline, icon, cls;
    if (!m.ready) {
      title = hasLiveHistory(asset) && !isLiveAsset(asset) ? 'Live feed is stale' : 'Collecting live ticks';
      description = hasLiveHistory(asset) && !isLiveAsset(asset) ? 'No fresh ticks. Waiting for the read-only stream to reconnect.' : 'Waiting for enough distinct prices to calculate a live-only check.';
      overline = hasLiveHistory(asset) && !isLiveAsset(asset) ? 'NO FRESH LIVE DATA' : 'LIVE HISTORY BUILDING'; icon = '◷'; cls = 'neutral';
      $('#signalStrength').textContent = 'Collecting'; $('#signalWindow').textContent = 'Wait';
    } else if (!m.side) {
      title = 'No clear setup'; description = m.live ? 'Live trend and momentum do not align right now.' : 'Demo trend and momentum are not aligned right now.';
      overline = m.live ? 'LIVE DATA · WAIT' : 'DEMO DATA · WAIT'; icon = '↔'; cls = 'neutral';
      $('#signalStrength').textContent = `${m.strength}/100 · score`;
      $('#signalWindow').textContent = 'Wait';
    } else if (m.side > 0) {
      title = 'Upward bias'; description = m.live ? 'Recent Olymptrade ticks align upward; verify on the platform.' : 'Simulated trend and momentum are aligned upward.';
      overline = m.live ? 'LIVE DATA · UP' : 'DEMO IDEA · UP'; icon = '↗'; cls = 'up';
      $('#signalStrength').textContent = `${m.strength}/100 · score`; $('#signalWindow').textContent = state.range === '1m' ? '1–2 min' : '3–5 min';
    } else {
      title = 'Downward bias'; description = m.live ? 'Recent Olymptrade ticks align downward; verify on the platform.' : 'Simulated trend and momentum are aligned downward.';
      overline = m.live ? 'LIVE DATA · DOWN' : 'DEMO IDEA · DOWN'; icon = '↘'; cls = 'down';
      $('#signalStrength').textContent = `${m.strength}/100 · score`; $('#signalWindow').textContent = state.range === '1m' ? '1–2 min' : '3–5 min';
    }
    result.classList.add(cls);
    $('#resultTitle').textContent = title;
    $('#resultDescription').textContent = description;
    $('#resultOverline').textContent = overline;
    $('#resultIcon').textContent = icon;
    $('#lastChecked').textContent = new Intl.DateTimeFormat('en', { hour: '2-digit', minute: '2-digit' }).format(new Date());
    state.lastSignal = { asset: asset.name, side: m.side, strength: m.strength, time: Date.now() };
    saveSignalHistory(asset, m);
    updateSentiment();
  }
  function generateSignal() {
    const button = $('#generateButton');
    button.disabled = true;
    $('#generateLabel').textContent = isLiveAsset(selectedAsset()) ? 'Checking live ticks…' : 'Checking demo market…';
    setTimeout(() => {
      makeSignal();
      button.disabled = false;
      $('#generateLabel').textContent = 'Generate instant signal';
    }, 650);
  }
  function toast(message) {
    const el = $('#toast'); el.textContent = message; el.classList.add('show');
    clearTimeout(state.toastTimer); state.toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
  }
  function openModal() { $('#modalBackdrop').classList.add('open'); $('#modalBackdrop').setAttribute('aria-hidden', 'false'); }
  function closeModal() { $('#modalBackdrop').classList.remove('open'); $('#modalBackdrop').setAttribute('aria-hidden', 'true'); }

  $('#authButton').addEventListener('click', () => state.authUser ? signOut() : openAuthModal());
  $('#authClose').addEventListener('click', closeAuthModal);
  $('#authBackdrop').addEventListener('click', (event) => { if (event.target === $('#authBackdrop')) closeAuthModal(); });
  $('#authForm').addEventListener('submit', handleSignIn);
  $('#signupButton').addEventListener('click', handleSignUp);
  $('#generateButton').addEventListener('click', generateSignal);
  $('#assetPicker').addEventListener('click', () => {
    const next = (state.selected + 1) % assets.length;
    selectAsset(next);
    toast(`Showing ${selectedAsset().name} ${isLiveAsset(selectedAsset()) ? 'live' : 'demo'} feed`);
  });
  $('#scanButton').addEventListener('click', () => {
    const ranked = assets.map((asset, index) => ({ asset, index, metrics: metrics(asset) })).sort((a, b) => Math.abs(b.metrics.momentum) - Math.abs(a.metrics.momentum));
    selectAsset(ranked[0].index, true);
    toast(`Quick scan selected ${ranked[0].asset.name} · demo data only`);
  });
  $$('.chart-range button').forEach((button) => button.addEventListener('click', () => {
    $$('.chart-range button').forEach((b) => b.classList.remove('selected'));
    button.classList.add('selected'); state.range = button.dataset.range;
    $('#signalTimeframe').textContent = `${state.range.replace('m', ' minute').replace('h', ' hour')} chart`;
  }));
  $('#signalInfo').addEventListener('click', openModal);
  $('#helpButton').addEventListener('click', openModal);
  $('#howButton').addEventListener('click', () => $('#how-it-works').scrollIntoView({ behavior: 'smooth', block: 'center' }));
  $('#modalClose').addEventListener('click', closeModal);
  $('#modalDone').addEventListener('click', closeModal);
  $('#modalBackdrop').addEventListener('click', (event) => { if (event.target === $('#modalBackdrop')) closeModal(); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') { closeModal(); closeAuthModal(); } });
  $('#menuToggle').addEventListener('click', () => $('#sidebar').classList.toggle('open'));
  $$('.nav-link').forEach((link) => link.addEventListener('click', () => {
    $$('.nav-link').forEach((item) => item.classList.remove('active'));
    link.classList.add('active'); $('#sidebar').classList.remove('open');
  }));
  canvas.addEventListener('mousemove', (event) => {
    const rect = canvas.getBoundingClientRect();
    const bars = barsFor();
    const ix = Math.max(0, Math.min(bars.length - 1, bars.length - 52 + Math.floor((event.clientX - rect.left) / rect.width * 52)));
    const tip = $('#chartTooltip'); const bar = bars[ix];
    tip.style.display = 'block'; tip.style.left = `${Math.max(55, Math.min(rect.width - 55, event.clientX - rect.left))}px`;
    tip.style.top = `${Math.max(15, event.clientY - rect.top)}px`;
    tip.textContent = `O ${precision(selectedAsset(), bar.open)} · H ${precision(selectedAsset(), bar.high)} · L ${precision(selectedAsset(), bar.low)} · C ${precision(selectedAsset(), bar.close)}`;
  });
  canvas.addEventListener('mouseleave', () => { $('#chartTooltip').style.display = 'none'; });
  window.addEventListener('resize', () => { clearTimeout(state.resizeTimer); state.resizeTimer = setTimeout(drawChart, 100); });
  formatDate();
  renderAsset();
  initializeSupabase();
  pollLiveFeed();
  setInterval(tick, 1500);
  setInterval(pollLiveFeed, 2500);
})();