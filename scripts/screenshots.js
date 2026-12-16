// README screenshots of a Home Assistant running the integration against
// scripts/fake_feeder.py (made-up values only, never a real feeder).
//   HA_URL=http://… HA_TOKEN=… DEVICE_ID=… node scripts/screenshots.js [out dir]
// HA_TOKEN: a long-lived access token. The dashboard is expected at
// /dashboard-adsb/adsb. Needs Playwright (and its Chromium).
const { chromium } = require('playwright');
const url = process.env.HA_URL, token = process.env.HA_TOKEN, device = process.env.DEVICE_ID;
const out = process.argv[2] || 'docs/screenshots';
const shots = [
  ['integration', '/config/integrations/integration/adsb_feeder', 1280, 520, 'light'],
  ['device', `/config/devices/device/${device}`, 1280, 1180, 'light', { x: 0, y: 0, width: 850, height: 1180 }],
  ['dashboard', '/dashboard-adsb/adsb', 1500, 1320, 'light'],
  ['dashboard-dark', '/dashboard-adsb/adsb', 1500, 1320, 'dark'],
];
(async () => {
  const browser = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {});
  for (const [name, path, width, height, scheme, clip] of shots) {
    const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, colorScheme: scheme });
    await ctx.addInitScript(([u, t]) => {
      localStorage.setItem('hassTokens', JSON.stringify({
        hassUrl: u, clientId: u + '/', access_token: t, token_type: 'Bearer',
        expires_in: 1e9, expires: Date.now() + 1e12, refresh_token: '' }));
      localStorage.setItem('dockedSidebar', '"always_hidden"');
    }, [url, token]);
    const page = await ctx.newPage();
    await page.goto(url + path);
    await page.waitForTimeout(6000);
    await page.screenshot({ path: `${out}/${name}.png`, clip });
    await ctx.close();
  }
  await browser.close();
})();
