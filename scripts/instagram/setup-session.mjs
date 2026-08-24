#!/usr/bin/env node
import { chromium } from 'playwright';
import { mkdir } from 'node:fs/promises';
import { createInterface } from 'node:readline/promises';
import { stdin as input, stdout as output } from 'node:process';
import path from 'node:path';

const workspace = process.cwd();
const storagePath = process.env.IG_STORAGE_STATE || path.join(workspace, '.auth', 'instagram-storage-state.json');

function printHelp() {
  console.log(`Instagram login session setup

Usage:
  node scripts/instagram/setup-session.mjs

Environment:
  IG_STORAGE_STATE  Custom storage state path. Default: .auth/instagram-storage-state.json
`);
}

if (process.argv.includes('--help') || process.argv.includes('-h')) {
  printHelp();
  process.exit(0);
}

await mkdir(path.dirname(storagePath), { recursive: true });

const browser = await chromium.launch({ headless: false, slowMo: 80 });
const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const page = await context.newPage();

console.log('Opening Instagram login page...');
await page.goto('https://www.instagram.com/', { waitUntil: 'domcontentloaded' });

const rl = createInterface({ input, output });
await rl.question(`\n브라우저에서 Instagram 로그인을 완료한 뒤 Enter를 누르세요.\n세션 저장 위치: ${storagePath}\n`);
rl.close();

await context.storageState({ path: storagePath });
console.log(`Saved Instagram storage state: ${storagePath}`);

await browser.close();
