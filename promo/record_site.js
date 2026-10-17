// Записывает «прогулку» по главной в телефонном размере для сцены «сайт» в ролике.
//   node promo/record_site.js [url]   (по умолчанию локальный предпросмотр promo/preview_site.py)
// Кадры приходят из CDP screencast с метками времени → promo/work/site/*.jpg + frames.txt
// (concat-список для ffmpeg с реальными длительностями кадров).
const path = require("path");
const fs = require("fs");
const pw = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const url = process.argv[2] || "http://127.0.0.1:8095/";
const out = path.join(__dirname, "work", "site");
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });

(async () => {
  // двойная плотность на уровне браузера: иначе screencast отдаёт кадры в CSS-пикселях (390 px)
  const browser = await pw.chromium.launch({ ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}), args: ["--force-device-scale-factor=2"] });
  // без touch: так включаются плавный скролл (Lenis) и AV1-видео, которые Chromium умеет играть
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: "load" });
  await page.waitForTimeout(3000); // ролики ленты успевают загрузиться

  const cdp = await ctx.newCDPSession(page);
  const frames = [];
  cdp.on("Page.screencastFrame", async (f) => {
    const file = path.join(out, `${String(frames.length).padStart(5, "0")}.jpg`);
    fs.writeFileSync(file, Buffer.from(f.data, "base64"));
    frames.push({ file, ts: f.metadata.timestamp });
    await cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
  });
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: 780, maxHeight: 1688 });

  const wait = (ms) => page.waitForTimeout(ms);
  const scrollTo = (selector, offset, duration) => page.evaluate(([s, o, d]) => {
    window.nhLenis?.scrollTo(document.querySelector(s), { offset: o, duration: d });
  }, [selector, offset, duration]);

  await wait(2000);                                         // первый экран, лента едет
  await scrollTo(".about-section-v2", -70, 1.8); await wait(3300);   // портрет с параллаксом
  await scrollTo("#formats", -80, 1.6); await wait(2400);           // карточки тарифов
  await page.locator("[data-tariff-open]").first().click(); await wait(2600); // окно тарифа
  await page.keyboard.press("Escape"); await wait(500);
  await scrollTo(".testimonials-section", -70, 1.6); await wait(3800); // отзывы-переписка

  await cdp.send("Page.stopScreencast");
  await browser.close();

  const list = frames.map((f, i) => {
    const next = frames[i + 1]?.ts ?? f.ts + 1 / 30;
    return `file '${f.file}'\nduration ${Math.max(0.001, next - f.ts).toFixed(4)}`;
  });
  fs.writeFileSync(path.join(out, "frames.txt"), list.join("\n") + `\nfile '${frames.at(-1).file}'\n`);
  console.log(`кадров: ${frames.length}, длительность ${(frames.at(-1).ts - frames[0].ts).toFixed(1)} с`);
})();
