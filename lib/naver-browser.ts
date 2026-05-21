import { chromium, type BrowserContext, type Frame, type Locator, type Page } from "playwright";
import { existsSync } from "node:fs";
import path from "node:path";

type OpenWriterOptions = {
  blogId?: string;
  title: string;
  body: string;
  imagePaths?: string[];
};

type NaverResult = {
  ok: true;
  currentUrl: string;
  loggedIn: boolean;
};

let context: BrowserContext | null = null;
let page: Page | null = null;

const edgePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const chromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

async function getContext() {
  if (context) return context;

  context = await chromium.launchPersistentContext(path.join(process.cwd(), ".naver-browser"), {
    executablePath: existsSync(chromePath) ? chromePath : edgePath,
    headless: false,
    viewport: { width: 1280, height: 900 },
    args: ["--disable-blink-features=AutomationControlled"]
  });

  context.on("close", () => {
    context = null;
    page = null;
  });

  return context;
}

async function getPage() {
  const browserContext = await getContext();

  if (page && !page.isClosed()) {
    return page;
  }

  page = browserContext.pages()[0] ?? (await browserContext.newPage());
  return page;
}

function writerUrl(blogId?: string) {
  const url = new URL("https://blog.naver.com/PostWriteForm.naver");

  if (blogId?.trim()) {
    url.searchParams.set("blogId", blogId.trim());
  }

  return url.toString();
}

function isLoginUrl(url: string) {
  return url.includes("nid.naver.com") || url.includes("nidlogin.login");
}

function getNaverCredentials() {
  const id = process.env.NAVER_LOGIN_ID?.trim() || process.env.NAVER_ID?.trim() || "";
  const password = process.env.NAVER_LOGIN_PASSWORD || process.env.NAVER_PASSWORD || "";

  if (!id || !password) {
    return null;
  }

  return { id, password };
}

async function copyToBrowserClipboard(targetPage: Page, text: string) {
  const origins = new Set(["https://blog.naver.com", "https://m.blog.naver.com"]);
  const currentUrl = targetPage.url();

  if (currentUrl.startsWith("http")) {
    origins.add(new URL(currentUrl).origin);
  }

  for (const origin of origins) {
    await targetPage.context().grantPermissions(["clipboard-read", "clipboard-write"], { origin });
  }

  await targetPage.evaluate(async (value) => {
    await navigator.clipboard.writeText(value);
  }, text);
}

async function pasteIntoSelector(targetPage: Page, selector: string, text: string) {
  const locator = targetPage.locator(selector).first();

  if (!(await locator.isVisible({ timeout: 2500 }).catch(() => false))) {
    return false;
  }

  await locator.click({ timeout: 2500 });
  await copyToBrowserClipboard(targetPage, text);
  await targetPage.keyboard.press("Control+A");
  await targetPage.keyboard.press("Control+V");
  await targetPage.waitForTimeout(250);
  return true;
}

async function tryAutoLoginNaver(targetPage: Page) {
  const credentials = getNaverCredentials();

  if (!credentials) {
    return false;
  }

  if (!isLoginUrl(targetPage.url())) {
    await targetPage.goto("https://nid.naver.com/nidlogin.login", { waitUntil: "domcontentloaded" });
  }

  const idFilled = await pasteIntoSelector(targetPage, "#id", credentials.id);
  const passwordFilled = await pasteIntoSelector(targetPage, "#pw", credentials.password);

  if (!idFilled || !passwordFilled) {
    return false;
  }

  await targetPage.locator("#log\\.login, button[type='submit']").first().click({ timeout: 3000 }).catch(() => undefined);
  await targetPage.waitForLoadState("domcontentloaded", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(2500);

  return !isLoginUrl(targetPage.url());
}

async function pasteIntoLocator(
  targetPage: Page,
  locator: ReturnType<Frame["locator"]>,
  text: string
) {
  if (!(await locator.isVisible({ timeout: 600 }).catch(() => false))) {
    return false;
  }

  await locator.click({ timeout: 2000 });
  await copyToBrowserClipboard(targetPage, text);
  await targetPage.keyboard.press("Control+A");
  await targetPage.keyboard.press("Control+V");
  await targetPage.waitForTimeout(250);
  return true;
}

async function pasteFirstVisible(
  targetPage: Page,
  frames: Frame[],
  selectors: string[],
  text: string
) {
  for (const frame of frames) {
    for (const selector of selectors) {
      const locator = frame.locator(selector).first();

      if (await pasteIntoLocator(targetPage, locator, text).catch(() => false)) {
        return true;
      }
    }
  }

  return false;
}

async function pasteLastVisible(
  targetPage: Page,
  frames: Frame[],
  selectors: string[],
  text: string
) {
  for (const frame of frames) {
    for (const selector of selectors) {
      const locators = await frame.locator(selector).all().catch(() => []);

      for (let index = locators.length - 1; index >= 0; index -= 1) {
        if (await pasteIntoLocator(targetPage, locators[index], text).catch(() => false)) {
          return true;
        }
      }
    }
  }

  return false;
}

async function findLastVisibleLocator(frames: Frame[], selectors: string[]) {
  for (const frame of frames) {
    for (const selector of selectors) {
      const locators = await frame.locator(selector).all().catch(() => []);

      for (let index = locators.length - 1; index >= 0; index -= 1) {
        if (await locators[index].isVisible({ timeout: 500 }).catch(() => false)) {
          return locators[index];
        }
      }
    }
  }

  return null;
}

async function pasteAtCurrentCursor(targetPage: Page, text: string) {
  if (!text.trim()) {
    return true;
  }

  await copyToBrowserClipboard(targetPage, text);
  await targetPage.keyboard.press("Control+V");
  await targetPage.waitForTimeout(250);
  return true;
}

async function tryClosePopups(targetPage: Page) {
  const popupSelectors = [
    "button.se-help-panel-close-button",
    "button[aria-label='닫기']",
    ".se-popup-button-cancel",
    ".se-popup-button-confirm",
    ".se-spotlight-close-button"
  ];

  for (const selector of popupSelectors) {
    const locator = targetPage.locator(selector).first();

    if (await locator.isVisible({ timeout: 500 }).catch(() => false)) {
      await locator.click().catch(() => undefined);
    }
  }
}

async function tryFillWriter(targetPage: Page, title: string, body: string, imagePaths: string[] = []) {
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  const frames = targetPage.frames();
  const titleSelectors = [
    "textarea[placeholder*=title i]",
    "textarea[placeholder*='제목']",
    "input[placeholder*='제목']",
    "[contenteditable='true'][data-placeholder*='제목']",
    ".se-title-text",
    ".se-title-text [contenteditable='true']",
    ".se-title [contenteditable='true']"
  ];
  const bodySelectors = [
    "[contenteditable='true'][data-placeholder*='본문']",
    "[contenteditable='true'][data-placeholder*='내용']",
    ".se-section-text [contenteditable='true']",
    ".se-component-content [contenteditable='true']",
    ".se-text-paragraph",
    "[contenteditable='true']"
  ];

  const titleFilled = await pasteFirstVisible(targetPage, frames, titleSelectors, title);
  let bodyFilled = false;
  let imagesUploaded = false;

  if (imagePaths.length) {
    const bodyLocator = await findLastVisibleLocator(frames, bodySelectors);

    if (bodyLocator) {
      const [beforeImage, afterImage] = splitBodyForIssueSummaryImage(body);
      bodyFilled = await pasteIntoLocator(targetPage, bodyLocator, beforeImage).catch(() => false);
      imagesUploaded = bodyFilled ? await tryUploadImages(targetPage, imagePaths).catch(() => false) : false;

      if (bodyFilled && imagesUploaded) {
        await pasteAtCurrentCursor(targetPage, afterImage).catch(() => false);
      } else if (bodyFilled && !imagesUploaded) {
        await pasteAtCurrentCursor(targetPage, afterImage).catch(() => false);
      }
    }
  }

  if (!bodyFilled) {
    bodyFilled = await pasteLastVisible(targetPage, frames, bodySelectors, body);
  }

  if (!bodyFilled) {
    await copyToBrowserClipboard(targetPage, `${title}\n\n${body}`.trim());
  }

  return {
    filled: titleFilled || bodyFilled,
    imagesUploaded
  };
}

function splitBodyForIssueSummaryImage(body: string) {
  const lines = body.split(/\r?\n/);
  const headingIndex = lines.findIndex((line) =>
    /(이슈\s*요약|핵심\s*요약|빠른\s*요약|요약)/.test(line.replace(/[✅✔️▶️\-–—•*#]/g, "").trim())
  );

  if (headingIndex === -1) {
    return [`${body.trim()}\n\n`, ""];
  }

  let endIndex = headingIndex + 1;
  let sawContent = false;

  for (let index = headingIndex + 1; index < lines.length; index += 1) {
    if (lines[index].trim()) {
      sawContent = true;
      endIndex = index + 1;
      continue;
    }

    if (sawContent) {
      endIndex = index + 1;
      break;
    }
  }

  const beforeImage = lines.slice(0, endIndex).join("\n").trim();
  const afterImage = lines.slice(endIndex).join("\n").trim();
  return [`${beforeImage}\n\n`, afterImage ? `\n\n${afterImage}` : ""];
}

async function tryUploadImages(targetPage: Page, imagePaths: string[]) {
  const files = imagePaths.map((imagePath) => path.resolve(imagePath)).filter((imagePath) => existsSync(imagePath));

  if (!files.length) {
    return false;
  }

  const directInputs = await targetPage.locator("input[type='file']").all().catch(() => []);

  for (const input of directInputs) {
    const uploaded = await input
      .setInputFiles(files)
      .then(() => true)
      .catch(() => false);

    if (!uploaded) {
      continue;
    }

    await targetPage.waitForTimeout(1500);
    return true;
  }

  const buttons = [
    "button.se-image-toolbar-button",
    "button[aria-label*='사진']",
    "button[title*='사진']",
    "button[aria-label*='이미지']",
    "button[title*='이미지']",
    "button:has-text('사진')",
    "button:has-text('이미지')",
    "a:has-text('사진')",
    "a:has-text('이미지')",
    "button[aria-label*='사진']",
    "button:has-text('사진')",
    "button:has-text('이미지')",
    "a:has-text('사진')",
    "a:has-text('이미지')"
  ];

  for (const selector of buttons) {
    const button = targetPage.locator(selector).first();

    if (!(await button.isVisible({ timeout: 800 }).catch(() => false))) {
      continue;
    }

    const fileChooserPromise = targetPage.waitForEvent("filechooser", { timeout: 4000 }).catch(() => null);
    await button.click().catch(() => undefined);
    const fileChooser = await fileChooserPromise;

    if (fileChooser) {
      const uploaded = await fileChooser
        .setFiles(files)
        .then(() => true)
        .catch(() => false);

      if (uploaded) {
        await targetPage.waitForTimeout(1500);
        return true;
      }
    }

    const input = targetPage.locator("input[type='file']").first();

    if (await input.count().catch(() => 0)) {
      const uploaded = await input
        .setInputFiles(files)
        .then(() => true)
        .catch(() => false);

      if (uploaded) {
        await targetPage.waitForTimeout(1500);
        return true;
      }
    }
  }

  return false;
}

export async function openNaverLogin() {
  const targetPage = await getPage();
  await targetPage.goto("https://nid.naver.com/nidlogin.login", { waitUntil: "domcontentloaded" });
  const loggedIn = await tryAutoLoginNaver(targetPage).catch(() => false);

  return {
    ok: true,
    currentUrl: targetPage.url(),
    loggedIn: loggedIn || !isLoginUrl(targetPage.url())
  } satisfies NaverResult;
}

export async function openNaverWriter({ blogId, title, body, imagePaths = [] }: OpenWriterOptions) {
  const targetPage = await getPage();
  const combined = `${title}\n\n${body}`.trim();

  await targetPage.goto(writerUrl(blogId), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);

  const currentUrl = targetPage.url();

  if (isLoginUrl(currentUrl)) {
    const loggedIn = await tryAutoLoginNaver(targetPage).catch(() => false);

    if (!loggedIn) {
      return {
        ok: true,
        filled: false,
        copied: false,
        loggedIn: false,
        currentUrl: targetPage.url()
      };
    }

    await targetPage.goto(writerUrl(blogId), { waitUntil: "domcontentloaded" });
    await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  }

  await copyToBrowserClipboard(targetPage, combined);
  const fillResult = await tryFillWriter(targetPage, title, body, imagePaths).catch(() => ({
    filled: false,
    imagesUploaded: false
  }));

  return {
    ok: true,
    filled: fillResult.filled,
    imagesUploaded: fillResult.imagesUploaded,
    copied: true,
    loggedIn: true,
    currentUrl: targetPage.url()
  };
}

export async function checkNaverSession() {
  const targetPage = await getPage();
  await targetPage.goto("https://blog.naver.com", { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);

  return {
    ok: true,
    currentUrl: targetPage.url(),
    loggedIn: !isLoginUrl(targetPage.url())
  } satisfies NaverResult;
}
