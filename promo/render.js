// Снимает слой надписей ad.html покадрово (PNG с прозрачным фоном).
//   node promo/render.js [fps] [длительность_с] [--stills 1.5,4.5,...]
// Нужен Playwright: путь к модулю — в PLAYWRIGHT_MODULE, к Chromium — в CHROMIUM_PATH.
const path = require("path");
const fs = require("fs");
const pw = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const args = process.argv.slice(2);
const fps = Number(args[0] || 30);
const duration = Number(args[1] || 18.5);
const stillsArg = args.indexOf("--stills");
const stills = stillsArg >= 0 ? args[stillsArg + 1].split(",").map(Number) : null;

const root = __dirname;
const out = path.join(root, "work", stills ? "stills" : "frames");
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });

(async () => {
  const browser = await pw.chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await page.goto("file://" + path.join(root, "ad.html"));
  await page.waitForFunction(() => window.ready === true);
  await page.evaluate(() => Promise.all([...document.images].map((i) => i.decode().catch(() => {}))));

  const times = stills || Array.from({ length: Math.round(fps * duration) }, (_, i) => i / fps);
  for (let i = 0; i < times.length; i++) {
    await page.evaluate((t) => window.render(t), times[i]);
    const name = stills ? `t${times[i]}.png` : `${String(i).padStart(5, "0")}.png`;
    await page.screenshot({ path: path.join(out, name), omitBackground: true });
    if (!stills && i % 60 === 0) process.stdout.write(`кадр ${i}/${times.length}\n`);
  }
  await browser.close();
  console.log(`готово: ${times.length} кадров → ${out}`);
})();
