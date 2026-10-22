// Именной сертификат ученицы: PDF A4 для печати и PNG для отправки в Telegram.
//
//   node certificate/make.mjs --name "Мария Иванова" --course base --date 2026-10-22 --number 2026-001
//   node certificate/make.mjs --course pro --topics "Укрепление под корень;Срез кутикулы;Опил «квадрат»"
//   node certificate/make.mjs --course base            # без имени и даты — бланк, заполнить от руки
//
// --course base|pro, --verb «прошла» (по умолчанию) или «прошёл», --out папка (по умолчанию certificate/out).
// Готовые файлы с именами учениц в git не попадают (certificate/out в .gitignore — репозиторий публичный).
import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { homedir } from 'node:os';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_PATH
  || '/home/asker/.npm/_npx/a5b920f00216d246/node_modules/playwright');
const CHROME = process.env.CHROME_PATH
  || join(homedir(), '.cache/ms-playwright/chromium-1200/chrome-linux64/chrome');

const HERE = dirname(fileURLToPath(import.meta.url));

// Тексты — с главной (templates/index.html, тарифы и программа курса)
const COURSES = {
  base: {
    title: '«Базовый курс» по маникюру',
    duration: '3 дня',
    program: [
      'Инструменты, дезинфекция и стерилизация',
      'Материаловедение: базы, гели, акригели, топы',
      'Строение ногтя, виды ногтевых пластин и кутикул',
      'Заболевания ногтевой пластины',
      'Комбинированный маникюр',
      'Опил форм «квадрат» и «миндаль»',
      'Покрытие гелем',
      'Отработка на типсах и моделях',
    ],
  },
  pro: {
    title: 'курс «Повышение квалификации» по маникюру',
    duration: '1 день',
    program: [
      'Персональный разбор техники',
      'Теория и отработка на типсах',
      'Отработка на модели: от снятия материала до покрытия гелем',
    ],
  },
};

const MONTHS = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
  'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    if (!argv[i].startsWith('--')) throw new Error(`Непонятный аргумент: ${argv[i]}`);
    args[argv[i].slice(2)] = argv[i + 1] ?? '';
    i += 1;
  }
  return args;
}

function formatDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) throw new Error(`Дата в формате ГГГГ-ММ-ДД, получено: ${iso}`);
  return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]} г.`;
}

function slug(text) {
  return text.trim().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'blank';
}

const args = parseArgs(process.argv.slice(2));
const course = COURSES[args.course || 'base'];
if (!course) throw new Error('--course: base или pro');

const data = {
  name: (args.name || '').trim(),
  course: `${args.verb || 'прошла'} ${course.title}`,
  duration: course.duration,
  program: args.topics ? args.topics.split(';').map((t) => t.trim()).filter(Boolean) : course.program,
  date: args.date ? formatDate(args.date) : '',
  number: args.number ? `№ ${args.number}` : '',
};

const outDir = args.out || join(HERE, 'out');
mkdirSync(outDir, { recursive: true });
const base = join(outDir, [args.number, slug(data.name)].filter(Boolean).join('_'));

const browser = await chromium.launch({ executablePath: CHROME });
try {
  // A4 при 96 dpi = 794×1123 CSS px; PNG в 2× — 1588×2246
  const page = await browser.newPage({ viewport: { width: 794, height: 1123 }, deviceScaleFactor: 2 });
  await page.goto(pathToFileURL(join(HERE, 'template.html')).href);
  await page.evaluate((d) => {
    const field = (key) => document.querySelector(`[data-field="${key}"]`);
    for (const key of ['name', 'course', 'duration', 'date', 'number']) field(key).textContent = d[key];
    field('program').replaceChildren(...d.program.map((text) => {
      const li = document.createElement('li');
      li.textContent = text;
      return li;
    }));
    field('program-wrap').hidden = d.program.length === 0;
  }, data);
  await page.evaluate(() => document.fonts.ready);
  // Длинное имя уменьшаем, пока не влезет в строку
  await page.evaluate(() => {
    const el = document.querySelector('[data-field="name"]');
    let size = parseFloat(getComputedStyle(el).fontSize);
    while (el.scrollWidth > el.clientWidth && size > 30) {
      size -= 2;
      el.style.fontSize = `${size}px`;
    }
  });
  await page.pdf({ path: `${base}.pdf`, format: 'A4', printBackground: true, preferCSSPageSize: true });
  await page.screenshot({ path: `${base}.png`, fullPage: false });
  console.log(`Готово:\n  ${base}.pdf\n  ${base}.png`);
} finally {
  await browser.close();
}
