#!/usr/bin/env node
import { chromium } from 'playwright';
import { readFile, stat } from 'node:fs/promises';
import path from 'node:path';

const DEFAULT_TIMEOUT = 45_000;

function usage() {
  console.log(`Instagram feed publisher via Playwright

Usage:
  node scripts/instagram/publish-feed.mjs --input post.json [--publish] [--headless]

Options:
  --input <path>     JSON file with { imagePaths: string[], caption: string }
  --publish          Actually click the final Share button. Without this, stops before sharing.
  --headless         Run browser headless. Not recommended until the flow is stable.
  --storage <path>   Playwright storage state path. Default: .auth/instagram-storage-state.json
  --help             Show this help.

Environment:
  IG_STORAGE_STATE   Alternative storage state path.
`);
}

function parseArgs(argv) {
  const args = { publish: false, headless: false, input: null, storage: null };
  for (let i = 2; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') args.help = true;
    else if (arg === '--publish') args.publish = true;
    else if (arg === '--headless') args.headless = true;
    else if (arg === '--input') args.input = argv[++i];
    else if (arg === '--storage') args.storage = argv[++i];
    else throw new Error(`Unknown argument: ${arg}`);
  }
  return args;
}

async function readPost(inputPath) {
  if (!inputPath) throw new Error('Missing --input post.json');
  const fullPath = path.resolve(inputPath);
  const raw = await readFile(fullPath, 'utf8');
  const post = JSON.parse(raw);
  if (!Array.isArray(post.imagePaths) || post.imagePaths.length === 0) {
    throw new Error('post.imagePaths must be a non-empty array');
  }
  if (typeof post.caption !== 'string' || !post.caption.trim()) {
    throw new Error('post.caption must be a non-empty string');
  }
  const imagePaths = [];
  for (const imagePath of post.imagePaths) {
    const resolved = path.resolve(imagePath);
    const info = await stat(resolved);
    if (!info.isFile()) throw new Error(`Not a file: ${resolved}`);
    imagePaths.push(resolved);
  }
  return { imagePaths, caption: post.caption, source: fullPath };
}

async function clickAny(page, candidates, label, timeout = DEFAULT_TIMEOUT) {
  const deadline = Date.now() + timeout;
  let lastError = null;
  while (Date.now() < deadline) {
    for (const candidate of candidates) {
      try {
        const locator = typeof candidate === 'string' ? page.locator(candidate) : candidate(page);
        const count = await locator.count().catch(() => 0);
        if (count > 0) {
          const target = locator.first();
          if (await target.isVisible().catch(() => false)) {
            await target.click({ timeout: 5_000 });
            return;
          }
        }
      } catch (err) {
        lastError = err;
      }
    }
    await page.waitForTimeout(750);
  }
  throw new Error(`Could not click ${label}${lastError ? `: ${lastError.message}` : ''}`);
}

async function dismissOptionalDialogs(page) {
  const texts = [
    'Not Now', '나중에 하기', '나중에',
    'Allow all cookies', '모든 쿠키 허용',
    'Save Info', '정보 저장', '저장'
  ];
  for (const text of texts) {
    const btn = page.getByRole('button', { name: text });
    if (await btn.count().catch(() => 0)) {
      const first = btn.first();
      if (await first.isVisible().catch(() => false)) {
        await first.click().catch(() => {});
        await page.waitForTimeout(700);
      }
    }
  }
}

async function publishToInstagram({ imagePaths, caption, storagePath, publish, headless }) {
  await stat(storagePath).catch(() => {
    throw new Error(`Storage state not found: ${storagePath}\nRun: node scripts/instagram/setup-session.mjs`);
  });

  const browser = await chromium.launch({ headless, slowMo: headless ? 0 : 80 });
  const context = await browser.newContext({
    storageState: storagePath,
    viewport: { width: 1280, height: 900 },
    locale: 'ko-KR',
  });
  const page = await context.newPage();
  page.setDefaultTimeout(DEFAULT_TIMEOUT);

  try {
    console.log('Opening Instagram...');
    await page.goto('https://www.instagram.com/', { waitUntil: 'domcontentloaded' });
    await dismissOptionalDialogs(page);

    if (page.url().includes('/accounts/login')) {
      throw new Error('Instagram login required. Run setup-session.mjs again.');
    }

    console.log('Opening create post dialog...');
    await clickAny(page, [
      'a[href="/create/select/"]',
      page => page.getByRole('link', { name: /Create|만들기|새 게시물/i }),
      'svg[aria-label="New post"]',
      'svg[aria-label="새 게시물"]',
    ], 'Create/New post button');

    const fileInput = page.locator('input[type="file"]');
    await fileInput.waitFor({ state: 'attached', timeout: DEFAULT_TIMEOUT });
    console.log(`Uploading ${imagePaths.length} image(s)...`);
    await fileInput.setInputFiles(imagePaths);

    console.log('Advancing upload steps...');
    await clickAny(page, [
      page => page.getByRole('button', { name: /^Next$|^다음$/i }),
      page => page.getByText(/^Next$|^다음$/i),
    ], 'first Next button');
    await page.waitForTimeout(1_000);
    await clickAny(page, [
      page => page.getByRole('button', { name: /^Next$|^다음$/i }),
      page => page.getByText(/^Next$|^다음$/i),
    ], 'second Next button');

    console.log('Writing caption...');
    const captionBoxCandidates = [
      page.getByRole('textbox'),
      page.locator('div[contenteditable="true"]'),
      page.locator('textarea'),
    ];
    let captionFilled = false;
    for (const locator of captionBoxCandidates) {
      const count = await locator.count().catch(() => 0);
      for (let i = count - 1; i >= 0; i--) {
        const target = locator.nth(i);
        if (await target.isVisible().catch(() => false)) {
          await target.click();
          await page.keyboard.insertText(caption);
          captionFilled = true;
          break;
        }
      }
      if (captionFilled) break;
    }
    if (!captionFilled) throw new Error('Could not find Instagram caption textbox');

    if (!publish) {
      console.log('\nDRY RUN complete. Image(s) and caption are staged, but Share was NOT clicked.');
      console.log('Check the browser. To publish automatically, rerun with --publish.');
      if (!headless) await page.waitForTimeout(10_000);
      return { published: false, dryRun: true };
    }

    console.log('Clicking Share...');
    await clickAny(page, [
      page => page.getByRole('button', { name: /^Share$|^공유하기$|^공유$/i }),
      page => page.getByText(/^Share$|^공유하기$|^공유$/i),
    ], 'Share button');

    await page.waitForTimeout(3_000);
    console.log('Publish click completed. Verify the post on Instagram profile.');
    return { published: true, dryRun: false };
  } finally {
    await browser.close();
  }
}

const args = parseArgs(process.argv);
if (args.help) {
  usage();
  process.exit(0);
}

const storagePath = path.resolve(args.storage || process.env.IG_STORAGE_STATE || '.auth/instagram-storage-state.json');
const post = await readPost(args.input);
console.log(`Input: ${post.source}`);
console.log(`Storage: ${storagePath}`);
console.log(`Mode: ${args.publish ? 'PUBLISH' : 'DRY RUN'}`);

await publishToInstagram({
  imagePaths: post.imagePaths,
  caption: post.caption,
  storagePath,
  publish: args.publish,
  headless: args.headless,
});
