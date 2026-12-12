const PAIRS = new Set(['EURUSD', 'GBPUSD', 'USDJPY', 'BTCUSD', 'XAUUSD', 'AUDUSD']);
const ALLOWED_STATUS = new Set([
  'live', 'connecting', 'subscribing', 'waiting_for_ticks', 'unavailable', 'not_configured'
]);

module.exports = async (_req, res) => {
  res.setHeader('Cache-Control', 'no-store, max-age=0');
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('X-Content-Type-Options', 'nosniff');

  const base = process.env.LIVE_FEED_URL;
  if (!base) {
    return res.status(200).json({
      status: 'not_configured', quotes: {}, serverTime: Date.now(), readOnly: true
    });
  }

  let endpoint;
  try {
    endpoint = new URL('/api/live', base);
    if (endpoint.protocol !== 'https:' && !['localhost', '127.0.0.1'].includes(endpoint.hostname)) {
      throw new Error('The live feed URL must use HTTPS.');
    }
  } catch {
    return res.status(200).json({
      status: 'unavailable', quotes: {}, serverTime: Date.now(), readOnly: true
    });
  }

  try {
    const upstream = await fetch(endpoint, {
      headers: { Accept: 'application/json' },
      signal: AbortSignal.timeout(3500)
    });
    if (!upstream.ok) throw new Error('Feed unavailable');
    const payload = await upstream.json();
    const quotes = {};
    for (const [pair, quote] of Object.entries(payload?.quotes || {})) {
      if (!PAIRS.has(pair) || !quote || !Number.isFinite(Number(quote.price))) continue;
      const price = Number(quote.price);
      if (price <= 0 || price >= 1e12) continue;
      quotes[pair] = {
        price,
        timestamp: Number(quote.timestamp) || Date.now(),
        receivedAt: Number(quote.receivedAt) || Date.now() / 1000
      };
    }
    return res.status(200).json({
      status: ALLOWED_STATUS.has(payload?.status) ? payload.status : 'unavailable',
      quotes,
      serverTime: Number(payload?.serverTime) || Date.now(),
      readOnly: true
    });
  } catch {
    return res.status(200).json({
      status: 'unavailable', quotes: {}, serverTime: Date.now(), readOnly: true
    });
  }
};
