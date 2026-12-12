module.exports = (_req, res) => {
  res.setHeader('Cache-Control', 'no-store, max-age=0');
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.status(200).json({
    status: 'not_configured',
    quotes: {},
    serverTime: Date.now(),
    readOnly: true
  });
};
