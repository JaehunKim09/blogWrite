import { chromium, type BrowserContext, type Frame, type Locator, type Page } from "playwright";
import { existsSync } from "node:fs";
import path from "node:path";

type OpenWriterOptions = {
  blogId?: string;
  title: string;
  body: string;
  imagePaths?: string[];
  categoryName?: string;
  publish?: boolean;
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

  const executablePath = existsSync(chromePath) ? chromePath : edgePath;
  const profilePath = path.join(process.cwd(), ".naver-browser");

  let lastError: unknown = null;

  try {
    context = await chromium.launchPersistentContext(profilePath, {
      executablePath,
      headless: false,
      viewport: { width: 1280, height: 900 },
      args: ["--disable-blink-features=AutomationControlled"]
    });
  } catch (error) {
    lastError = error;
    context = null;
  }

  if (!context) {
    throw lastError instanceof Error
      ? new Error(
          `${lastError.message} Use the existing Naver browser profile or close any locked Naver automation window first.`
        )
      : new Error("Failed to launch Naver browser context.");
  }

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

async function clickFirstVisibleInScopes(
  targetPage: Page,
  scopes: Array<Page | Frame>,
  selectors: string[],
  timeout = 1200
) {
  for (const scope of scopes) {
    for (const selector of selectors) {
      const locator = scope.locator(selector).first();

      if (!(await locator.isVisible({ timeout }).catch(() => false))) {
        continue;
      }

      await locator.click({ timeout: 3000 }).catch(() => undefined);
      await targetPage.waitForTimeout(1200);
      return true;
    }
  }

  return false;
}

async function collectVisibleControlLabels(targetPage: Page) {
  const labels = new Set<string>();
  const scopes: Array<Page | Frame> = [targetPage, ...targetPage.frames()];

  for (const scope of scopes) {
    const texts = await scope
      .locator("button, a, [role='button']")
      .evaluateAll((els) =>
        els
          .map(
            (el) =>
              ((el as HTMLElement).textContent || el.getAttribute("aria-label") || el.getAttribute("title") || "").trim()
          )
          .filter(Boolean)
      )
      .catch(() => []);

    for (const text of texts) {
      labels.add(text);
      if (labels.size >= 80) {
        return [...labels];
      }
    }
  }

  return [...labels];
}

type ControlMatch = {
  scope: Page | Frame;
  index: number;
  score: number;
};

async function clickBestMatchingControl(
  targetPage: Page,
  scopes: Array<Page | Frame>,
  keywords: string[],
  preferredRegion: "top-right" | "any" = "any"
) {
  const viewport = targetPage.viewportSize() ?? { width: 1280, height: 900 };
  const matches: ControlMatch[] = [];

  for (const scope of scopes) {
    const locator = scope.locator("button, a, [role='button']");
    const count = await locator.count().catch(() => 0);

    for (let index = 0; index < count; index += 1) {
      const item = locator.nth(index);
      if (!(await item.isVisible({ timeout: 400 }).catch(() => false))) {
        continue;
      }

      const text = await item
        .evaluate((el) =>
          ((el as HTMLElement).textContent || el.getAttribute("aria-label") || el.getAttribute("title") || "").trim()
        )
        .catch(() => "");

      if (!text) {
        continue;
      }

      const normalized = text.replace(/\s+/g, "");
      const matched = keywords.some((keyword) => normalized.includes(keyword.replace(/\s+/g, "")));
      if (!matched) {
        continue;
      }

      const box = await item.boundingBox().catch(() => null);
      let score = 10;
      if (box) {
        if (preferredRegion === "top-right") {
          if (box.x > viewport.width * 0.45) score += 20;
          if (box.y < viewport.height * 0.35) score += 10;
        }
        score += Math.max(0, 15 - Math.min(box.y / 50, 15));
        score += Math.max(0, 10 - Math.min((viewport.width - (box.x + box.width)) / 80, 10));
      }

      matches.push({ scope, index, score });
    }
  }

  const best = matches.sort((a, b) => b.score - a.score)[0];
  if (!best) {
    return false;
  }

  const element = best.scope.locator("button, a, [role='button']").nth(best.index);
  await element.click({ timeout: 3000 }).catch(() => undefined);
  await targetPage.waitForTimeout(1200);
  return true;
}

async function trySetNaverCategory(targetPage: Page, categoryName?: string) {
  const target = categoryName?.trim();

  if (!target) {
    return false;
  }

  const frames = targetPage.frames();
  const openSelectors = [
    "button:has-text('카테고리')",
    "a:has-text('카테고리')",
    "[role='button']:has-text('카테고리')",
    "button[aria-label*='카테고리']",
    "span:has-text('카테고리')",
    "label:has-text('카테고리')"
  ];

  const chooseSelectors = [
    `text=${target}`,
    `button:has-text('${target}')`,
    `a:has-text('${target}')`,
    `[role='option']:has-text('${target}')`,
    `li:has-text('${target}')`,
    `div:has-text('${target}')`,
    `span:has-text('${target}')`
  ];

  for (const frame of frames) {
    const selectLikeSelectors = [
      "select[name*='category' i]",
      "select[id*='category' i]",
      "select[class*='category' i]"
    ];

    for (const selector of selectLikeSelectors) {
      const locator = frame.locator(selector).first();

      if (!(await locator.count().catch(() => 0))) {
        continue;
      }

      const selected = await locator
        .selectOption({ label: target })
        .then(() => true)
        .catch(() => false);

      if (selected) {
        await targetPage.waitForTimeout(1000);
        return true;
      }
    }
  }

  const scopes = [targetPage, ...frames];

  const opened =
    (await clickBestMatchingControl(targetPage, scopes, ["카테고리", "분류", "카테고리 선택"], "top-right")) ||
    (await clickFirstVisibleInScopes(targetPage, scopes, openSelectors, 1200));

  if (opened) {
    await targetPage.waitForTimeout(800);

    for (const chooseSelector of chooseSelectors) {
      const chosen = await clickFirstVisibleInScopes(targetPage, scopes, [chooseSelector], 800);

      if (chosen) {
        await targetPage.waitForTimeout(1000);
        return true;
      }
    }
  }

  console.error("[naver] category selector not found", await collectVisibleControlLabels(targetPage));
  return false;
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

async function clickFirstVisible(targetPage: Page, selectors: string[], timeout = 1200) {
  for (const selector of selectors) {
    const locator = targetPage.locator(selector).first();

    if (!(await locator.isVisible({ timeout }).catch(() => false))) {
      continue;
    }

    await locator.click({ timeout: 3000 }).catch(() => undefined);
    await targetPage.waitForTimeout(1200);
    return true;
  }

  return false;
}

function looksLikePublishedNaverPostUrl(url: string) {
  return /blog\.naver\.com\/(?:PostView\.naver\?[^#]*logNo=\d+|[A-Za-z0-9_-]+\/\d+)/.test(url);
}

async function tryPublishNaver(targetPage: Page) {
  const frames = targetPage.frames();
  const scopes = [targetPage, ...frames];

  const openedPublishPanel =
    (await clickBestMatchingControl(targetPage, scopes, ["발행하기", "발행", "공개발행", "등록"], "top-right")) ||
    (await clickFirstVisibleInScopes(targetPage, scopes, [
      "button[aria-label*='발행']",
      "button[title*='발행']"
    ]));

  if (!openedPublishPanel) {
    console.error("[naver] publish opener not found", await collectVisibleControlLabels(targetPage));
    return false;
  }

  await targetPage.waitForTimeout(1500);

  const completed =
    (await clickBestMatchingControl(targetPage, scopes, ["공개 발행", "발행하기", "발행", "확인", "등록"], "top-right")) ||
    (await clickFirstVisibleInScopes(targetPage, scopes, [
      "button.se-popup-button-confirm",
      "button[class*='confirm']"
    ]));

  if (completed) {
    await targetPage
      .waitForURL((url) => !url.toString().includes("PostWriteForm.naver"), { timeout: 15000 })
      .catch(() => undefined);
    await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
    await targetPage.waitForTimeout(2500);

    const pages = targetPage.context().pages();
    const candidatePages = [targetPage, ...pages].filter((item, index, array) => array.indexOf(item) === index);
    const publishedPage = candidatePages.find((candidate) => looksLikePublishedNaverPostUrl(candidate.url()));

    if (publishedPage) {
      page = publishedPage;
      await publishedPage.waitForLoadState("domcontentloaded").catch(() => undefined);
      return publishedPage.url();
    }

    if (targetPage.url().includes("PostWriteForm.naver")) {
      console.error("[naver] publish stayed on write form", await collectVisibleControlLabels(targetPage));
      return false;
    }
  } else {
    console.error("[naver] publish confirm not found", await collectVisibleControlLabels(targetPage));
  }

  return completed;
}

export async function openNaverLogin() {
  const targetPage = await getPage();
  await targetPage.goto("https://nid.naver.com/nidlogin.login", { waitUntil: "domcontentloaded" });
  const loggedIn = await tryAutoLoginNaver(targetPage);

  return {
    ok: true,
    currentUrl: targetPage.url(),
    loggedIn
  } satisfies NaverResult;
}

export async function openNaverWriter({
  blogId,
  title,
  body,
  imagePaths = [],
  categoryName = "AI뉴스로드",
  publish = false
}: OpenWriterOptions) {
  const targetPage = await getPage();
  const combined = `${title}\n\n${body}`.trim();

  await targetPage.goto(writerUrl(blogId), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);

  const currentUrl = targetPage.url();

  if (isLoginUrl(currentUrl)) {
    const loggedIn = await tryAutoLoginNaver(targetPage);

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

    if (isLoginUrl(targetPage.url())) {
      return {
        ok: true,
        filled: false,
        copied: false,
        loggedIn: false,
        currentUrl: targetPage.url()
      };
    }
  }

  await copyToBrowserClipboard(targetPage, combined);
  const fillResult = await tryFillWriter(targetPage, title, body, imagePaths).catch(() => ({
    filled: false,
    imagesUploaded: false
  }));
  const categoryFilled = await trySetNaverCategory(targetPage, categoryName).catch(() => false);
  const publishedUrl = publish && fillResult.filled ? await tryPublishNaver(targetPage).catch(() => false) : false;
  const published = typeof publishedUrl === "string";

  return {
    ok: true,
    filled: fillResult.filled,
    categoryFilled,
    imagesUploaded: fillResult.imagesUploaded,
    published,
    copied: true,
    loggedIn: true,
    currentUrl: published ? publishedUrl : targetPage.url()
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
