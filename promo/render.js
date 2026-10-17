// Снимает HTML-слой ролика покадрово (PNG с прозрачным фоном).
//   node promo/render.js --html promo/ad60.html --fps 30 --duration 60.17 [--timeline promo/work/timeline.json]
//   node promo/render.js --html promo/phone_frame.html --stills 0 --out promo/work/phone_frame
// Кадр на момент t рисует window.render(t); тайминги сцен приходят в window.TL из --timeline.
// Нужен Playwright: путь к модулю — в PLAYWRIGHT_MODULE, к Chromium — в CHROMIUM_PATH.
const path = require("path");
const fs = require("fs");
const pw = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const opt = (name, def) => {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 ? process.argv[i + 1] : def;
};
const [htmlPath, htmlQuery = ""] = opt("html", path.join(__dirname, "ad.html")).split("?");
const html = path.resolve(htmlPath) + (htmlQuery ? `?${htmlQuery}` : "");
const fps = Number(opt("fps", 30));
const duration = Number(opt("duration", 18.5));
const stills = opt("stills") ? opt("stills").split(",").map(Number) : null;
const timeline = opt("timeline") ? fs.readFileSync(opt("timeline"), "utf8") : "null";
const out = path.resolve(opt("out", path.join(__dirname, "work", stills ? "stills" : "frames")));

fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });

(async () => {
  const browser = await pw.chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await page.addInitScript(`window.TL = ${timeline};`);
  await page.goto("file://" + html);
  await page.waitForFunction(() => window.ready === true);
  await page.evaluate(() => Promise.all([...document.images].map((i) => i.decode().catch(() => {}))));

  const times = stills || Array.from({ length: Math.round(fps * duration) }, (_, i) => i / fps);
  for (let i = 0; i < times.length; i++) {
    await page.evaluate((t) => window.render(t), times[i]);
    const name = stills ? `t${times[i]}.png` : `${String(i).padStart(5, "0")}.png`;
    await page.screenshot({ path: path.join(out, name), omitBackground: true });
    if (!stills && i % 300 === 0) process.stdout.write(`кадр ${i}/${times.length}\n`);
  }
  await browser.close();
  console.log(`готово: ${times.length} кадров → ${out}`);
})();
