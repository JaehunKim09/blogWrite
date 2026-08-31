import { chromium, type BrowserContext, type Frame, type Locator, type Page } from "playwright";
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

type OpenWriterOptions = {
  blogId?: string;
  title: string;
  body: string;
  imagePaths?: string[];
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
  publish?: boolean;
};

type NaverResult = {
  ok: true;
  currentUrl: string;
  loggedIn: boolean;
  autoLoginAttempted?: boolean;
  credentialsConfigured?: boolean;
  manualLoginRequired?: boolean;
};

type NaverBrowserState = {
  context: BrowserContext | null;
  page: Page | null;
  opening: Promise<BrowserContext> | null;
};

const naverBrowserState = ((globalThis as typeof globalThis & { __naverBrowserState?: NaverBrowserState })
  .__naverBrowserState ??= {
  context: null,
  page: null,
  opening: null
});

const windowsEdgePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const windowsChromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const wslEdgePath = "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const wslChromePath = "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe";

function resolveBrowserExecutablePath() {
  const candidates = [
    process.env.NAVER_BROWSER_EXECUTABLE_PATH?.trim(),
    windowsChromePath,
    windowsEdgePath,
    wslChromePath,
    wslEdgePath
  ].filter((candidate): candidate is string => Boolean(candidate));

  return candidates.find((candidate) => existsSync(candidate)) ?? windowsEdgePath;
}

async function getContext() {
  if (naverBrowserState.context) return naverBrowserState.context;
  if (naverBrowserState.opening) return naverBrowserState.opening;

  naverBrowserState.opening = openContext();

  try {
    return await naverBrowserState.opening;
  } finally {
    naverBrowserState.opening = null;
  }
}

async function openContext() {
  const executablePath = resolveBrowserExecutablePath();
  const profilePath = process.env.NAVER_BROWSER_PROFILE_DIR?.trim()
    ? path.resolve(process.env.NAVER_BROWSER_PROFILE_DIR.trim())
    : path.join(process.cwd(), ".naver-browser");

  let lastError: unknown = null;

  try {
    naverBrowserState.context = await chromium.launchPersistentContext(profilePath, {
      executablePath,
      headless: false,
      viewport: { width: 1280, height: 900 },
      args: ["--disable-blink-features=AutomationControlled"]
    });
  } catch (error) {
    lastError = error;
    naverBrowserState.context = null;
  }

  if (!naverBrowserState.context) {
    throw lastError instanceof Error
      ? new Error(
          `${lastError.message} Use the existing Naver browser profile or close any locked Naver automation window first.`
        )
      : new Error("Failed to launch Naver browser context.");
  }

  naverBrowserState.context.on("close", () => {
    naverBrowserState.context = null;
    naverBrowserState.page = null;
    naverBrowserState.opening = null;
  });

  return naverBrowserState.context;
}

async function getPage() {
  const browserContext = await getContext();

  if (naverBrowserState.page && !naverBrowserState.page.isClosed()) {
    return naverBrowserState.page;
  }

  naverBrowserState.page = browserContext.pages()[0] ?? (await browserContext.newPage());
  return naverBrowserState.page;
}

async function saveNaverDebugSnapshot(targetPage: Page, step: string) {
  if (process.env.NAVER_DEBUG_ENABLED === "false") {
    return null;
  }

  const safeStep = step.replace(/[^a-z0-9_-]+/gi, "-").replace(/^-|-$/g, "") || "snapshot";
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const dir = path.join(process.cwd(), ".debug", "naver");
  const basePath = path.join(dir, `${stamp}-${safeStep}`);

  try {
    await mkdir(dir, { recursive: true });
    await targetPage.screenshot({ path: `${basePath}.png`, fullPage: true, timeout: 5000 }).catch(() => undefined);
    await writeFile(`${basePath}.html`, await targetPage.content().catch(() => ""), "utf8");
    console.error(`[naver] debug snapshot saved: ${basePath}.png`);
    return basePath;
  } catch (error) {
    console.error("[naver] debug snapshot failed", error);
    return null;
  }
}

function writerUrl(blogId?: string) {
  const url = new URL("https://blog.naver.com/PostWriteForm.naver");

  if (blogId?.trim()) {
    url.searchParams.set("blogId", blogId.trim());
  }

  return url.toString();
}

function postUpdateUrl(blogId: string | undefined, logNo: string) {
  const url = new URL("https://blog.naver.com/PostUpdateForm.naver");
  url.searchParams.set("logNo", logNo);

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

function hasNaverCredentials() {
  return Boolean(getNaverCredentials());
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
  await locator.fill(text, { timeout: 2500 }).catch(() => undefined);
  let currentValue = await locator.inputValue({ timeout: 1000 }).catch(() => "");

  if (currentValue !== text) {
    await copyToBrowserClipboard(targetPage, text);
    await targetPage.keyboard.press("Control+A");
    await targetPage.keyboard.press("Control+V");
    await targetPage.waitForTimeout(250);
    currentValue = await locator.inputValue({ timeout: 1000 }).catch(() => "");
  }

  if (currentValue !== text) {
    await locator.evaluate((element, value) => {
      const input = element as HTMLInputElement | HTMLTextAreaElement;
      input.focus();
      input.value = value;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }, text).catch(() => undefined);
    await targetPage.waitForTimeout(250);
    currentValue = await locator.inputValue({ timeout: 1000 }).catch(() => "");
  }

  return currentValue === text;
}

async function tryAutoLoginNaver(targetPage: Page) {
  const credentials = getNaverCredentials();

  if (!credentials) {
    console.error("[naver] auto login skipped: NAVER_LOGIN_ID/NAVER_LOGIN_PASSWORD are not both configured");
    return false;
  }

  if (!isLoginUrl(targetPage.url())) {
    await targetPage.goto("https://nid.naver.com/nidlogin.login", { waitUntil: "domcontentloaded" });
  }

  const idFilled = await pasteIntoSelector(targetPage, "#id", credentials.id);
  const passwordFilled = await pasteIntoSelector(targetPage, "#pw", credentials.password);

  if (!idFilled || !passwordFilled) {
    console.error("[naver] auto login failed before submit: login fields were not visible");
    await saveNaverDebugSnapshot(targetPage, "auto-login-fields-not-found").catch(() => null);
    return false;
  }

  await targetPage.locator("#log\\.login, button[type='submit'], button:has-text('로그인')").first().click({ timeout: 3000 }).catch(() => undefined);
  await targetPage.keyboard.press("Enter").catch(() => undefined);
  await targetPage.waitForLoadState("domcontentloaded", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(5000);

  const loggedIn = !isLoginUrl(targetPage.url());

  if (!loggedIn) {
    console.error("[naver] auto login did not complete; manual verification/captcha/2FA may be required");
    await saveNaverDebugSnapshot(targetPage, "auto-login-manual-required").catch(() => null);
  }

  return loggedIn;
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
    "label:has-text('개별사진')",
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

async function chooseNaverIndividualPhotoLayout(targetPage: Page) {
  const scopes: Array<Page | Frame> = [targetPage, ...targetPage.frames()];
  const selectors = [
    "label:has-text('개별사진')",
    "div:has-text('개별사진')",
    "text=개별사진"
  ];

  const chosen = await clickFirstVisibleInScopes(targetPage, scopes, selectors, 1200);
  if (chosen) {
    await targetPage.waitForTimeout(2000);
    await saveNaverDebugSnapshot(targetPage, "photo-layout-individual-selected").catch(() => null);
    return true;
  }

  return false;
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

async function dumpVisibleControls(targetPage: Page, step: string) {
  const safeStep = step.replace(/[^a-z0-9_-]+/gi, "-").replace(/^-|-$/g, "") || "controls";
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const dir = path.join(process.cwd(), ".debug", "naver");
  const outputPath = path.join(dir, `${stamp}-${safeStep}-controls.json`);
  const scopes: Array<Page | Frame> = [targetPage, ...targetPage.frames()];
  const controls: unknown[] = [];

  for (const [scopeIndex, scope] of scopes.entries()) {
    const items = await scope
      .locator("button, a, [role='button'], input, label, div, span")
      .evaluateAll((els) =>
        els
          .map((el) => {
            const element = el as HTMLElement;
            const rect = element.getBoundingClientRect();
            const style = window.getComputedStyle(element);
            return {
              tag: element.tagName,
              text: (element.textContent || "").trim().replace(/\s+/g, " ").slice(0, 80),
              aria: element.getAttribute("aria-label"),
              title: element.getAttribute("title"),
              role: element.getAttribute("role"),
              className: String(element.getAttribute("class") || "").slice(0, 160),
              x: Math.round(rect.x),
              y: Math.round(rect.y),
              width: Math.round(rect.width),
              height: Math.round(rect.height),
              visible: rect.width > 0 && rect.height > 0 && style.visibility !== "hidden" && style.display !== "none"
            };
          })
          .filter((item) => item.visible && item.x > 600 && item.y > 350 && item.width >= 10 && item.height >= 10)
          .slice(0, 240)
      )
      .catch(() => []);

    controls.push({ scopeIndex, url: scope.url(), items });
  }

  await mkdir(dir, { recursive: true });
  await writeFile(outputPath, JSON.stringify(controls, null, 2), "utf8");
  console.error(`[naver] controls dumped: ${outputPath}`);
  return outputPath;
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
        await saveNaverDebugSnapshot(targetPage, `category-selected-${target}`).catch(() => null);
        return true;
      }
    }
  }

  console.error("[naver] category selector not found", await collectVisibleControlLabels(targetPage));
  await saveNaverDebugSnapshot(targetPage, `category-not-found-${target}`).catch(() => null);
  return false;
}

async function openNaverPublishPanel(targetPage: Page) {
  const frames = targetPage.frames();
  const scopes = [targetPage, ...frames];

  const openedPublishPanel =
    (await clickFirstVisibleInScopes(targetPage, scopes, [
      "button[class*='publish_btn']",
      "a[class*='publish_btn']",
      "button[class*='btn_publish']",
      "a[class*='btn_publish']"
    ], 800)) ||
    (await clickBestMatchingControl(targetPage, scopes, ["발행하기", "발행", "공개발행", "등록"], "top-right")) ||
    (await clickFirstVisibleInScopes(targetPage, scopes, [
      "button[aria-label*='발행']",
      "button[title*='발행']"
    ]));

  if (!openedPublishPanel) {
    console.error("[naver] publish opener not found", await collectVisibleControlLabels(targetPage));
    await saveNaverDebugSnapshot(targetPage, "publish-opener-not-found").catch(() => null);
    return false;
  }

  await targetPage.waitForTimeout(1500);
  await saveNaverDebugSnapshot(targetPage, "publish-panel-opened").catch(() => null);
  await dumpVisibleControls(targetPage, "publish-panel-opened").catch(() => null);
  return true;
}

async function selectNaverVisibilityInPublishPanel(
  targetPage: Page,
  visibility: "PUBLIC" | "PRIVATE" = "PUBLIC"
) {
  if (visibility !== "PRIVATE") {
    return true;
  }

  const scopes: Array<Page | Frame> = [targetPage, ...targetPage.frames()];
  const selectors = [
    "label:has-text('비공개')",
    "button:has-text('비공개')",
    "span:has-text('비공개')",
    "div:has-text('비공개')",
    "text=비공개"
  ];

  for (const selector of selectors) {
    if (await clickFirstVisibleInScopes(targetPage, scopes, [selector], 700)) {
      await targetPage.waitForTimeout(800);
      await saveNaverDebugSnapshot(targetPage, "visibility-private-selected").catch(() => null);
      return true;
    }
  }

  console.error("[naver] private visibility selector not found", await collectVisibleControlLabels(targetPage));
  await dumpVisibleControls(targetPage, "visibility-private-not-found").catch(() => null);
  await saveNaverDebugSnapshot(targetPage, "visibility-private-not-found").catch(() => null);
  return false;
}

async function selectNaverCategoryInPublishPanel(targetPage: Page, categoryName?: string) {
  const target = categoryName?.trim();

  if (!target) {
    return false;
  }

  const scopes: Array<Page | Frame> = [targetPage, ...targetPage.frames()];
  const categoryOpenSelectors = [
    "input[value][class*='category' i]",
    "input[title*='카테고리']",
    "button:has-text('카테고리')",
    "a:has-text('카테고리')",
    "[role='button']:has-text('카테고리')",
    "div:has-text('카테고리') input",
    "div:has-text('테이스티로드')",
    "input[value='테이스티로드']"
  ];

  const opened =
    (await targetPage.mouse.click(900, 94).then(() => true).catch(() => false)) ||
    (await clickFirstVisibleInScopes(targetPage, scopes, categoryOpenSelectors, 700));

  if (!opened) {
    console.error("[naver] publish panel category opener not found", await collectVisibleControlLabels(targetPage));
    await saveNaverDebugSnapshot(targetPage, `publish-category-opener-not-found-${target}`).catch(() => null);
    return false;
  }

  await targetPage.waitForTimeout(700);

  const chooseSelectors = [
    `button:has-text('${target}')`,
    `a:has-text('${target}')`,
    `[role='option']:has-text('${target}')`,
    `li:has-text('${target}')`,
    `div:has-text('${target}')`,
    `span:has-text('${target}')`,
    `text=${target}`
  ];

  for (const selector of chooseSelectors) {
    const chosen = await clickFirstVisibleInScopes(targetPage, [targetPage, ...targetPage.frames()], [selector], 900);

    if (chosen) {
      await targetPage.waitForTimeout(1000);
      await saveNaverDebugSnapshot(targetPage, `publish-category-selected-${target}`).catch(() => null);
      return true;
    }
  }

  await dumpVisibleControls(targetPage, `publish-category-not-found-${target}`).catch(() => null);
  await saveNaverDebugSnapshot(targetPage, `publish-category-not-found-${target}`).catch(() => null);
  return false;
}

async function tryFillWriter(targetPage: Page, title: string, body: string, imagePaths: string[] = []) {
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  const frames = [targetPage, ...targetPage.frames()] as unknown as Frame[];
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

  await saveNaverDebugSnapshot(targetPage, `fill-result-${titleFilled || bodyFilled ? "filled" : "not-filled"}`).catch(() => null);

  return {
    filled: titleFilled || bodyFilled,
    imagesUploaded
  };
}

function splitBodyForIssueSummaryImage(body: string) {
  const explicitMarker = body.match(/\n\s*(?:<!--\s*(?:IMAGE|IMAGES|PHOTO|PHOTOS|사진)\s*-->|\[\[(?:IMAGE|IMAGES|PHOTO|PHOTOS|사진)\]\])\s*\n/i);

  if (explicitMarker?.index !== undefined) {
    const beforeImage = body.slice(0, explicitMarker.index).trim();
    const afterImage = body.slice(explicitMarker.index + explicitMarker[0].length).trim();
    return [`${beforeImage}\n\n`, afterImage ? `\n\n${afterImage}` : ""];
  }

  const lines = body.split(/\r?\n/);
  const headingIndex = lines.findIndex((line) =>
    /(이슈\s*요약|핵심\s*요약|빠른\s*요약|요약)/.test(line.replace(/[✅✔️▶️\-–—•*#]/g, "").trim())
  );

  if (headingIndex !== -1) {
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

  const firstSectionIndex = lines.findIndex((line, index) => index > 0 && /^##+\s+/.test(line.trim()));

  if (firstSectionIndex > 0) {
    const beforeImage = lines.slice(0, firstSectionIndex).join("\n").trim();
    const afterImage = lines.slice(firstSectionIndex).join("\n").trim();
    return [`${beforeImage}\n\n`, afterImage ? `\n\n${afterImage}` : ""];
  }

  let paragraphCount = 0;
  let paragraphStarted = false;
  let endIndex = 0;

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index].trim();

    if (line && !/^#\s+/.test(line)) {
      paragraphStarted = true;
      endIndex = index + 1;
      continue;
    }

    if (!line && paragraphStarted) {
      paragraphCount += 1;
      paragraphStarted = false;
      endIndex = index + 1;

      if (paragraphCount >= 2) {
        break;
      }
    }
  }

  if (endIndex > 0 && endIndex < lines.length) {
    const beforeImage = lines.slice(0, endIndex).join("\n").trim();
    const afterImage = lines.slice(endIndex).join("\n").trim();
    return [`${beforeImage}\n\n`, afterImage ? `\n\n${afterImage}` : ""];
  }

  return [`${body.trim()}\n\n`, ""];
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
    await chooseNaverIndividualPhotoLayout(targetPage).catch(() => false);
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
        await chooseNaverIndividualPhotoLayout(targetPage).catch(() => false);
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
        await chooseNaverIndividualPhotoLayout(targetPage).catch(() => false);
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

async function clickNaverPublishConfirmButton(targetPage: Page) {
  const scopes: Array<Page | Frame> = [targetPage, ...targetPage.frames()];
  const selectors = [
    "button[data-testid='seOnePublishBtn']",
    "button.confirm_btn__WEaBq:has-text('발행')",
    "button[class^='confirm_btn']:has-text('발행')",
    "button[class*='confirm_btn']:has-text('발행')"
  ];

  for (const scope of scopes) {
    for (const selector of selectors) {
      const locator = scope.locator(selector).first();

      if (!(await locator.isVisible({ timeout: 700 }).catch(() => false))) {
        continue;
      }

      const box = await locator.boundingBox().catch(() => null);
      if (!box) {
        console.error(`[naver] skipping publish confirm without bounding box ${selector}`);
        continue;
      }
      console.error(`[naver] clicking publish confirm ${selector}`, box);
      const centerX = box.x + box.width / 2;
      const centerY = box.y + box.height / 2;
      await locator.click({ timeout: 3000 }).catch(async (error) => {
        console.error("[naver] locator publish click failed", error);
      });
      // Naver SmartEditor can visually accept a locator click while its React
      // handler does not proceed to PostView. Follow with a real mouse click at
      // the measured button center, which matches a manual user click more closely.
      await targetPage.mouse.move(centerX, centerY).catch(() => undefined);
      await targetPage.waitForTimeout(120);
      await targetPage.mouse.down().catch(() => undefined);
      await targetPage.waitForTimeout(120);
      await targetPage.mouse.up().catch(() => undefined);
      await targetPage.waitForTimeout(2500);
      return true;
    }
  }

  return false;
}

async function clickNaverRightPanelConfirm(targetPage: Page) {
  const viewport = targetPage.viewportSize();
  // Naver's 2026 publish panel places the final green 발행 button around
  // x=1003..1113, y=535..575 in the 1280x900 layout. The old 1142/611
  // coordinate lands outside the button and leaves the editor unpublished.
  const x = viewport ? Math.min(viewport.width - 80, 1058) : 1058;
  const y = viewport ? Math.min(viewport.height - 80, 555) : 555;

  await targetPage.mouse.click(x, y).catch(() => undefined);
  await targetPage.waitForTimeout(2500);
  return true;
}

async function confirmNaverPublishPanel(targetPage: Page) {
  const frames = targetPage.frames();
  const scopes = [targetPage, ...frames];
  const completed =
    (await clickNaverPublishConfirmButton(targetPage)) ||
    (await clickNaverRightPanelConfirm(targetPage)) ||
    (await clickFirstVisibleInScopes(targetPage, scopes, [
      "button[class^='confirm_btn']",
      "button[class*='confirm_btn']",
      "button.se-popup-button-confirm",
      "button[class*='confirm']"
    ], 700)) ||
    (await clickBestMatchingControl(targetPage, scopes, ["공개 발행", "발행하기", "발행", "확인", "등록"], "top-right"));

  if (completed) {
    await targetPage
      .waitForURL((url) => !url.toString().includes("PostWriteForm.naver") && !url.toString().includes("PostUpdateForm.naver"), { timeout: 15000 })
      .catch(() => undefined);
    await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
    await targetPage.waitForTimeout(2500);

    const pages = targetPage.context().pages();
    const candidatePages = [targetPage, ...pages].filter((item, index, array) => array.indexOf(item) === index);
    const publishedPage = candidatePages.find((candidate) => looksLikePublishedNaverPostUrl(candidate.url()));

    if (publishedPage) {
      naverBrowserState.page = publishedPage;
      await publishedPage.waitForLoadState("domcontentloaded").catch(() => undefined);
      return publishedPage.url();
    }

    if (targetPage.url().includes("PostWriteForm.naver") || targetPage.url().includes("PostUpdateForm.naver")) {
      await openNaverPublishPanel(targetPage).catch(() => false);
      await clickNaverRightPanelConfirm(targetPage);
      await targetPage
        .waitForURL((url) => !url.toString().includes("PostWriteForm.naver") && !url.toString().includes("PostUpdateForm.naver"), { timeout: 15000 })
        .catch(() => undefined);
      await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
      await targetPage.waitForTimeout(2500);

      const retryPages = targetPage.context().pages();
      const retryCandidatePages = [targetPage, ...retryPages].filter((item, index, array) => array.indexOf(item) === index);
      const retryPublishedPage = retryCandidatePages.find((candidate) => looksLikePublishedNaverPostUrl(candidate.url()));

      if (retryPublishedPage) {
        naverBrowserState.page = retryPublishedPage;
        await retryPublishedPage.waitForLoadState("domcontentloaded").catch(() => undefined);
        return retryPublishedPage.url();
      }

      console.error("[naver] publish stayed on write form", await collectVisibleControlLabels(targetPage));
      await saveNaverDebugSnapshot(targetPage, "publish-stayed-on-write-form").catch(() => null);
      return false;
    }
  } else {
    console.error("[naver] publish confirm not found", await collectVisibleControlLabels(targetPage));
    await saveNaverDebugSnapshot(targetPage, "publish-confirm-not-found").catch(() => null);
  }

  return false;
}

async function tryPublishNaver(targetPage: Page) {
  if (!(await openNaverPublishPanel(targetPage))) {
    return false;
  }

  return confirmNaverPublishPanel(targetPage);
}

export async function openNaverLogin() {
  const targetPage = await getPage();
  await targetPage.goto("https://nid.naver.com/nidlogin.login", { waitUntil: "domcontentloaded" });
  const credentialsConfigured = hasNaverCredentials();
  const loggedIn = await tryAutoLoginNaver(targetPage);

  return {
    ok: true,
    currentUrl: targetPage.url(),
    loggedIn,
    autoLoginAttempted: credentialsConfigured,
    credentialsConfigured,
    manualLoginRequired: !loggedIn
  } satisfies NaverResult;
}

export async function openNaverWriter({
  blogId,
  title,
  body,
  imagePaths = [],
  categoryName = "AI뉴스로드",
  visibility = "PUBLIC",
  publish = false
}: OpenWriterOptions) {
  const targetPage = await getPage();
  const combined = `${title}\n\n${body}`.trim();

  await targetPage.goto(writerUrl(blogId), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await saveNaverDebugSnapshot(targetPage, "writer-opened").catch(() => null);

  const currentUrl = targetPage.url();
  let autoLoginAttempted = false;

  if (isLoginUrl(currentUrl)) {
    autoLoginAttempted = hasNaverCredentials();
    const loggedIn = await tryAutoLoginNaver(targetPage);

    if (!loggedIn) {
      return {
        ok: true,
        filled: false,
        copied: false,
        loggedIn: false,
        autoLoginAttempted,
        credentialsConfigured: hasNaverCredentials(),
        manualLoginRequired: true,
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
        autoLoginAttempted,
        credentialsConfigured: hasNaverCredentials(),
        manualLoginRequired: true,
        currentUrl: targetPage.url()
      };
    }
  }

  await copyToBrowserClipboard(targetPage, combined);
  const fillResult = await tryFillWriter(targetPage, title, body, imagePaths).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, "fill-error").catch(() => null);
    return {
      filled: false,
      imagesUploaded: false
    };
  });
  let categoryFilled = false;
  let publishPanelOpened = false;
  let publishedUrl: string | false = false;

  if (fillResult.filled) {
    publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
      await saveNaverDebugSnapshot(targetPage, "publish-panel-open-error").catch(() => null);
      return false;
    });

    categoryFilled = publishPanelOpened
      ? await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(async () => {
          await saveNaverDebugSnapshot(targetPage, "publish-category-error").catch(() => null);
          return false;
        })
      : await trySetNaverCategory(targetPage, categoryName).catch(async () => {
          await saveNaverDebugSnapshot(targetPage, "category-error").catch(() => null);
          return false;
        });

    const visibilitySelected = publishPanelOpened
      ? await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(async () => {
          await saveNaverDebugSnapshot(targetPage, "visibility-error").catch(() => null);
          return false;
        })
      : visibility !== "PRIVATE";

    publishedUrl = publish && publishPanelOpened && visibilitySelected ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;
  }

  const published = typeof publishedUrl === "string";
  const resultUrl = typeof publishedUrl === "string" ? publishedUrl : targetPage.url();

  return {
    ok: true,
    filled: fillResult.filled,
    categoryFilled,
    imagesUploaded: fillResult.imagesUploaded,
    published,
    copied: true,
    loggedIn: true,
    autoLoginAttempted,
    credentialsConfigured: hasNaverCredentials(),
    manualLoginRequired: false,
    currentUrl: resultUrl
  };
}

export async function inspectNaverPostForRebalance({ blogId, logNo }: { blogId?: string; logNo: string }) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return {
      ok: true,
      loggedIn: false,
      currentUrl: targetPage.url(),
    };
  }

  const summary = await targetPage.evaluate(() => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          getContentText?: () => string;
        }
      | undefined;
    const documentData = editor?.getDocumentData?.();
    const components = documentData?.document?.components ?? [];

    return {
      hasEditor: Boolean(editor),
      contentTextLength: editor?.getContentText?.().length ?? null,
      componentCount: components.length,
      components: components.map((component, index) => {
        const json = JSON.stringify(component);
        return {
          index,
          id: component.id,
          type: component.type,
          layout: component.layout,
          jsonLength: json.length,
          hasImage: /image|img|fileName|src/i.test(json),
          hasText: /paragraph|text|nodes|value|content/i.test(json),
          preview: json.slice(0, 800),
        };
      }),
    };
  });

  await saveNaverDebugSnapshot(targetPage, `inspect-post-${logNo}`).catch(() => null);

  return {
    ok: true,
    loggedIn: true,
    currentUrl: targetPage.url(),
    ...summary,
  };
}

export async function rebalanceNaverPost({ blogId, logNo }: { blogId?: string; logNo: string }) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return {
      ok: true,
      loggedIn: false,
      currentUrl: targetPage.url(),
    };
  }

  const rebalanceResult = await targetPage.evaluate(() => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const titleComponent = components.find((component) => component["@ctype"] === "documentTitle");
    const textComponents = components.filter((component) => component["@ctype"] === "text");
    const imageComponents = components.filter((component) => component["@ctype"] === "image");
    const otherComponents = components.filter(
      (component) => component["@ctype"] !== "documentTitle" && component["@ctype"] !== "text" && component["@ctype"] !== "image"
    );
    const readText = (value: unknown): string => {
      if (typeof value === "string") return value;
      if (Array.isArray(value)) return value.map(readText).join(" ");
      if (value && typeof value === "object") return Object.values(value as Record<string, unknown>).map(readText).join(" ");
      return "";
    };
    const paragraphs = textComponents.flatMap((component) => {
      const value = Array.isArray(component.value) ? component.value : [];
      return value.filter((paragraph) => {
        const text = JSON.stringify(paragraph);
        const markerOnly = /"value"\s*:\s*"\[\[사진\]\]"/.test(text) || /"value"\s*:\s*"\[사진\d*[:：]?[^"\]]*\]"/.test(text);
        const visibleText = readText(paragraph).replace(/\s+/g, "").trim();
        return /"value":"(?!")/.test(text) && !markerOnly && visibleText !== "[[사진]]" && !/^\[사진\d*[:：]?.*\]$/.test(visibleText);
      });
    });

    if (!titleComponent || !paragraphs.length || !imageComponents.length) {
      return {
        ok: false,
        reason: "nothing-to-rebalance",
        titleFound: Boolean(titleComponent),
        paragraphCount: paragraphs.length,
        imageCount: imageComponents.length,
      };
    }

    const cloneWithFreshIds = <T>(input: T): T => {
      const cloned = JSON.parse(JSON.stringify(input));
      const visit = (value: unknown) => {
        if (Array.isArray(value)) {
          value.forEach(visit);
          return;
        }
        if (value && typeof value === "object") {
          const record = value as Record<string, unknown>;
          if (typeof record.id === "string" && record.id.startsWith("SE-")) {
            record.id = `SE-${crypto.randomUUID()}`;
          }
          Object.values(record).forEach(visit);
        }
      };
      visit(cloned);
      return cloned;
    };

    const makeTextComponent = (slice: unknown[]) => {
      const base = cloneWithFreshIds(textComponents[0]);
      base.value = cloneWithFreshIds(slice);
      return base;
    };

    const chunkCount = Math.max(imageComponents.length + 1, 3);
    const chunks: unknown[][] = [];
    let cursor = 0;

    for (let index = 0; index < chunkCount; index += 1) {
      const remaining = paragraphs.length - cursor;
      const remainingChunks = chunkCount - index;
      const size = Math.max(1, Math.ceil(remaining / remainingChunks));
      chunks.push(paragraphs.slice(cursor, cursor + size));
      cursor += size;
    }

    if (cursor < paragraphs.length) {
      chunks[chunks.length - 1].push(...paragraphs.slice(cursor));
    }

    const rebuiltComponents: Array<Record<string, unknown>> = [titleComponent];
    chunks.forEach((chunk, index) => {
      if (chunk.length) {
        rebuiltComponents.push(makeTextComponent(chunk));
      }
      if (imageComponents[index]) {
        rebuiltComponents.push(imageComponents[index]);
      }
    });

    if (imageComponents.length > chunks.length) {
      rebuiltComponents.push(...imageComponents.slice(chunks.length));
    }
    rebuiltComponents.push(...otherComponents);

    documentData.document!.components = rebuiltComponents;
    editor.setDocumentData(documentData);

    const verifyData = editor.getDocumentData();
    const verifyComponents = verifyData.document?.components ?? [];

    return {
      ok: true,
      before: {
        componentCount: components.length,
        textComponentCount: textComponents.length,
        imageCount: imageComponents.length,
        paragraphCount: paragraphs.length,
        order: components.map((component) => String(component["@ctype"] ?? "unknown")),
      },
      after: {
        componentCount: verifyComponents.length,
        textComponentCount: verifyComponents.filter((component) => component["@ctype"] === "text").length,
        imageCount: verifyComponents.filter((component) => component["@ctype"] === "image").length,
        order: verifyComponents.map((component) => String(component["@ctype"] ?? "unknown")),
      },
    };
  });

  if (!rebalanceResult.ok) {
    await saveNaverDebugSnapshot(targetPage, `rebalance-skipped-${logNo}`).catch(() => null);
    return {
      ok: true,
      loggedIn: true,
      currentUrl: targetPage.url(),
      rebalanced: false,
      rebalanceResult,
    };
  }

  await saveNaverDebugSnapshot(targetPage, `rebalance-before-publish-${logNo}`).catch(() => null);

  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `rebalance-publish-panel-open-error-${logNo}`).catch(() => null);
    return false;
  });
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    rebalanced: true,
    published: typeof publishedUrl === "string",
    rebalanceResult,
  };
}

export async function clickCurrentNaverPage({ x, y }: { x: number; y: number }) {
  const targetPage = await getPage();
  const clickedDom = await targetPage.evaluate(() => {
    const buttons = Array.from(document.querySelectorAll('button.se-popup-button-confirm')) as HTMLElement[];
    const button = buttons.find((item) => {
      const rect = item.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0 && rect.x >= 0 && rect.y >= 0;
    }) ?? null;
    if (button) {
      button.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true, view: window }));
      button.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true, view: window }));
      button.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window }));
      return true;
    }
    return false;
  }).catch(() => false);
  if (!clickedDom) {
    await targetPage.mouse.click(x, y).catch(() => undefined);
  }
  await targetPage.waitForTimeout(2000);
  return { ok: true, currentUrl: targetPage.url(), x, y, clickedDom };
}

export async function getCurrentNaverControls() {
  const targetPage = await getPage();
  const controls = await targetPage.evaluate(() => {
    return Array.from(document.querySelectorAll('button,a,[role="button"],input')).map((el) => {
      const rect = (el as HTMLElement).getBoundingClientRect();
      const text = ((el.textContent || '') + ' ' + ((el as HTMLInputElement).value || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('title') || '')).replace(/\s+/g, ' ').trim();
      return { tag: el.tagName, text, cls: (el as HTMLElement).className?.toString?.() || '', x: rect.x, y: rect.y, w: rect.width, h: rect.height, visible: rect.width > 0 && rect.height > 0 };
    }).filter((item) => item.visible && item.text).slice(0, 250);
  });
  return { ok: true, currentUrl: targetPage.url(), controls };
}

export async function addRepresentativeImageToExistingNaverPost({
  blogId,
  logNo,
  imagePath,
  categoryName,
  visibility = "PUBLIC",
}: {
  blogId?: string;
  logNo: string;
  imagePath: string;
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const targetPage = await getPage();
  const resolvedImagePath = path.resolve(imagePath);
  if (!existsSync(resolvedImagePath)) {
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, reason: "image-not-found" };
  }

  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const targetFileName = path.basename(resolvedImagePath);
  const beforeResult = await targetPage.evaluate(({ targetFileName }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | { getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } } } | undefined;
    const components = editor?.getDocumentData?.().document?.components ?? [];
    const imageComponents = components.filter((component) => component["@ctype"] === "image");
    return {
      ok: Boolean(editor),
      imageCount: imageComponents.length,
      fileNames: imageComponents.map((component) => String(component.fileName ?? "")),
      targetAlreadyPresent: imageComponents.some((component) => String(component.fileName ?? "") === targetFileName),
    };
  }, { targetFileName }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error), imageCount: 0, fileNames: [] as string[], targetAlreadyPresent: false }));

  const uploaded = beforeResult.targetAlreadyPresent ? true : await tryUploadImages(targetPage, [resolvedImagePath]).catch(() => false);
  if (!uploaded) {
    await saveNaverDebugSnapshot(targetPage, `representative-upload-failed-${logNo}`).catch(() => null);
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, beforeResult, uploaded };
  }
  if (!beforeResult.targetAlreadyPresent) {
    await targetPage.waitForTimeout(2500);
    await chooseNaverIndividualPhotoLayout(targetPage).catch(() => false);
  }

  const editResult = await targetPage.evaluate(({ beforeFileNames, targetFileName }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
        }
      | undefined;
    if (!editor?.getDocumentData || !editor.setDocumentData) return { ok: false, reason: "smart-editor-not-found" };
    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const imageComponents = components.filter((component) => component["@ctype"] === "image");
    if (!imageComponents.length) return { ok: false, reason: "no-image-components" };

    const beforeSet = new Set(beforeFileNames);
    const newImage = imageComponents.find((component) => String(component.fileName ?? "") === targetFileName)
      ?? [...imageComponents].reverse().find((component) => !beforeSet.has(String(component.fileName ?? "")))
      ?? imageComponents[imageComponents.length - 1];
    for (const image of imageComponents) {
      image.represent = image === newImage;
    }

    const currentIndex = components.indexOf(newImage);
    if (currentIndex >= 0) components.splice(currentIndex, 1);
    const insertAt = Math.min(1, components.length);
    components.splice(insertAt, 0, newImage);

    editor.setDocumentData(documentData);
    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    const verifyImages = verifyComponents.filter((component) => component["@ctype"] === "image");
    const represented = verifyImages.filter((component) => component.represent === true);
    return {
      ok: true,
      imageCount: verifyImages.length,
      representedCount: represented.length,
      representedFileName: String(represented[0]?.fileName ?? ""),
      order: verifyComponents.map((component) => String(component["@ctype"] ?? "unknown")),
    };
  }, { beforeFileNames: beforeResult.fileNames, targetFileName }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!editResult.ok) return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, beforeResult, uploaded, editResult };
  await saveNaverDebugSnapshot(targetPage, `representative-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(() => false);
  if (publishPanelOpened) {
    await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(() => false);
    await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(() => false);
  }
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;
  return { ok: true, loggedIn: true, currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(), updated: true, uploaded, published: typeof publishedUrl === "string", beforeResult, editResult };
}

export async function seoUpdateExistingNaverRestaurantPost({
  blogId,
  logNo,
  title,
  categoryName,
  visibility = "PUBLIC",
}: {
  blogId?: string;
  logNo: string;
  title: string;
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const editResult = await targetPage.evaluate(({ title }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;
    if (!editor?.getDocumentData || !editor.setDocumentData) return { ok: false, reason: "smart-editor-not-found" };

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const newId = () => `SE-${crypto.randomUUID()}`;
    const makeParagraph = (value: string) => ({
      id: newId(),
      nodes: [{ id: newId(), value, "@ctype": "textNode" }],
      "@ctype": "paragraph",
    });
    const setTextComponent = (component: Record<string, unknown>, lines: string[]) => {
      component.value = lines.map((line) => makeParagraph(line));
      component["@ctype"] = "text";
    };
    const textOf = (component: Record<string, unknown>) => JSON.stringify(component);
    const textComponents = components.filter((component) => component["@ctype"] === "text");
    const titleComponent = components.find((component) => component["@ctype"] === "documentTitle") as Record<string, unknown> | undefined;

    if (titleComponent && Array.isArray(titleComponent.title) && titleComponent.title[0]) {
      const firstTitleParagraph = titleComponent.title[0] as Record<string, unknown>;
      firstTitleParagraph.nodes = [{ id: newId(), value: title, "@ctype": "textNode" }];
    }

    const introComponent = textComponents[0] as Record<string, unknown> | undefined;
    if (introComponent) {
      setTextComponent(introComponent, [
        "잠실 롯데백화점 11층 식당가에 있는 을밀대 롯데백화점잠실점에 다녀왔습니다.",
        "",
        "이날 주문한 메뉴는 평양냉면 16,000원, 평양만두 9,000원이었고, 잠실에서 점심 먹기 좋은 평양냉면 맛집을 찾는 분들께 참고가 될 만한 후기입니다.",
        "",
        "평양냉면 특유의 슴슴함은 있지만 육수 맛이 생각보다 진해서, 평냉 입문자도 부담 없이 먹기 좋은 스타일이었어요.",
      ]);
    }

    const infoComponent = textComponents.find((component) => textOf(component).includes("주문 메뉴") || textOf(component).includes("한 줄 후기")) as Record<string, unknown> | undefined;
    if (infoComponent) {
      setTextComponent(infoComponent, [
        "📍 위치: 서울 송파구 올림픽로 240 롯데백화점 잠실점 11층 식당가",
        "",
        "🍜 주문 메뉴",
        "- 평양냉면 16,000원",
        "- 평양만두 9,000원",
        "",
        "⭐ 한 줄 후기",
        "잠실 롯데백화점에서 점심 먹기 좋은 평양냉면 맛집.",
        "육수 맛이 비교적 진해서 평냉 입문자도 먹기 괜찮았어요.",
      ]);
    }

    const hashTags = [
      "#잠실맛집", "#잠실역맛집", "#잠실롯데백화점맛집", "#롯데백화점잠실점맛집",
      "#잠실점심맛집", "#잠실평양냉면", "#잠실냉면맛집", "#을밀대",
      "#을밀대잠실점", "#을밀대롯데백화점잠실점", "#평양냉면맛집", "#평양만두",
    ].join(" ");
    const hashtagComponent = [...textComponents].reverse().find((component) => textOf(component).includes("#")) as Record<string, unknown> | undefined;
    if (hashtagComponent && Array.isArray(hashtagComponent.value)) {
      const paragraphs = hashtagComponent.value as Array<Record<string, unknown>>;
      const hashIndex = paragraphs.findIndex((paragraph) => JSON.stringify(paragraph).includes("#"));
      if (hashIndex >= 0) {
        paragraphs.splice(hashIndex, paragraphs.length - hashIndex, makeParagraph(""), makeParagraph(hashTags));
      } else {
        paragraphs.push(makeParagraph(""), makeParagraph(hashTags));
      }
    } else if (textComponents[textComponents.length - 1]) {
      const lastText = textComponents[textComponents.length - 1] as Record<string, unknown>;
      if (Array.isArray(lastText.value)) (lastText.value as Array<Record<string, unknown>>).push(makeParagraph(""), makeParagraph(hashTags));
    }

    const coupangIndexes = components
      .map((component, index) => ({ component, index, json: JSON.stringify(component) }))
      .filter((item) => item.json.includes("link.coupang.com") || item.json.includes("쿠팡 파트너스"))
      .map((item) => item.index);
    const moving = [] as Array<Record<string, unknown>>;
    for (const index of [...coupangIndexes].sort((a, b) => b - a)) {
      moving.unshift(components.splice(index, 1)[0]);
    }
    if (moving.length) {
      const prefaceTemplate = textComponents[0] as Record<string, unknown> | undefined;
      const preface = {
        ...(prefaceTemplate ? JSON.parse(JSON.stringify(prefaceTemplate)) : { layout: "default", "@ctype": "text" }),
        id: newId(),
        value: [
          makeParagraph(""),
          makeParagraph("## 집에서도 평양냉면을 먹고 싶다면"),
          makeParagraph(""),
          makeParagraph("을밀대에서 먹은 평양냉면이 생각보다 괜찮아서, 집에서 간단히 평양냉면을 먹고 싶을 때 참고할 만한 제품도 함께 남겨둡니다."),
          makeParagraph(""),
        ],
        "@ctype": "text",
      };
      const insertAt = Math.max(components.length - 1, 1);
      components.splice(insertAt, 0, preface, ...moving);
    }

    editor.setDocumentData(documentData);
    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    const verifyText = editor.getContentText?.() ?? "";
    return {
      ok: true,
      componentCount: verifyComponents.length,
      titleSet: JSON.stringify(verifyComponents[0] ?? {}).includes(title),
      hasNewIntro: verifyText.includes("잠실 롯데백화점 11층 식당가"),
      hasNewHashtag: verifyText.includes("#잠실점심맛집") && verifyText.includes("#을밀대롯데백화점잠실점"),
      coupangMoved: JSON.stringify(verifyComponents.slice(-6)).includes("link.coupang.com"),
    };
  }, { title }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!editResult.ok) return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, editResult };
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(() => false);
  if (publishPanelOpened) {
    await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(() => false);
    await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(() => false);
  }
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;
  return { ok: true, loggedIn: true, currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(), updated: true, published: typeof publishedUrl === "string", editResult };
}

export async function confirmCurrentNaverPostUpdate({
  categoryName,
  visibility = "PUBLIC",
}: {
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const targetPage = await getPage();
  await tryClosePopups(targetPage).catch(() => undefined);
  await targetPage.waitForTimeout(1000);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), published: false };
  }

  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, "publish-current-panel-error").catch(() => null);
    return false;
  });
  if (publishPanelOpened) {
    await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(() => false);
    await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(() => false);
  }
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;
  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    publishPanelOpened,
    published: typeof publishedUrl === "string",
  };
}

export async function removeCoupangLinkFromExistingPost({
  blogId,
  logNo,
  link,
  categoryName,
  visibility = "PUBLIC",
}: {
  blogId?: string;
  logNo: string;
  link: string;
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const targetPage = await getPage();
  const cleanLink = link.trim();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const editResult = await targetPage.evaluate(({ cleanLink }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;
    if (!editor?.getDocumentData || !editor.setDocumentData) return { ok: false, reason: "smart-editor-not-found" };
    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const disclosure = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.";
    const markers = [cleanLink, disclosure, "홈페이지 제작 관련 장비 확인 링크", "홈페이지 제작 관련 상품 확인 링크"];
    for (const component of components) {
      if (component["@ctype"] === "text" && Array.isArray(component.value)) {
        component.value = component.value.filter((paragraph: Record<string, unknown>) => !markers.some((marker) => JSON.stringify(paragraph).includes(marker)));
      }
    }
    for (let index = components.length - 1; index >= 0; index -= 1) {
      const json = JSON.stringify(components[index]);
      if (markers.some((marker) => json.includes(marker))) {
        components.splice(index, 1);
      }
    }
    editor.setDocumentData(documentData);
    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    const verifyText = editor.getContentText?.() ?? "";
    return { ok: true, componentCount: verifyComponents.length, linkRemaining: JSON.stringify(verifyComponents).includes(cleanLink) || verifyText.includes(cleanLink) };
  }, { cleanLink }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!editResult.ok) return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, editResult };
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(() => false);
  if (publishPanelOpened) {
    await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(() => false);
    await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(() => false);
  }
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;
  return { ok: true, loggedIn: true, currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(), updated: true, published: typeof publishedUrl === "string", editResult };
}

export async function insertCoupangOglinkIntoExistingPost({
  blogId,
  logNo,
  link,
  categoryName,
  visibility = "PUBLIC",
}: {
  blogId?: string;
  logNo: string;
  link: string;
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const targetPage = await getPage();
  const cleanLink = link.trim();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const editResult = await targetPage.evaluate(({ cleanLink }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const newId = () => `SE-${crypto.randomUUID()}`;
    const disclosure = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.";
    const heading = "홈페이지 제작 관련 상품 확인 링크";

    const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));
    const textTemplate = clone(components.find((component) => component["@ctype"] === "text") ?? { layout: "default", "@ctype": "text" });
    const ogTemplate = clone(components.find((component) => component["@ctype"] === "oglink") ?? { layout: "large_image", "@ctype": "oglink" });
    const makeParagraph = (value: string) => ({
      id: newId(),
      nodes: [{ id: newId(), value, "@ctype": "textNode" }],
      "@ctype": "paragraph",
    });
    const makeTextComponent = (lines: string[]) => ({
      ...clone(textTemplate),
      id: newId(),
      value: lines.map((line) => makeParagraph(line)),
      "@ctype": "text",
    });

    // Remove prior plain-text attempts for the same Coupang link/disclosure.
    for (const component of components) {
      if (component["@ctype"] !== "text" || !Array.isArray(component.value)) {
        continue;
      }
      component.value = component.value.filter((paragraph: Record<string, unknown>) => {
        const json = JSON.stringify(paragraph);
        return !json.includes(cleanLink)
          && !json.includes(disclosure)
          && !json.includes("홈페이지 제작 관련 장비 확인 링크")
          && !json.includes("홈페이지 제작 관련 상품 확인 링크");
      });
    }

    for (let index = components.length - 1; index >= 0; index -= 1) {
      const json = JSON.stringify(components[index]);
      if (json.includes(cleanLink)) {
        components.splice(index, 1);
      }
    }

    const oglink = {
      ...clone(ogTemplate),
      id: newId(),
      layout: ogTemplate.layout || "large_image",
      title: "쿠팡에서 관련 상품 확인하기",
      domain: "link.coupang.com",
      link: cleanLink,
      description: "쿠팡 파트너스 링크를 통해 관련 상품 가격을 확인할 수 있습니다.",
      video: false,
      oglinkSign: ogTemplate.oglinkSign || "",
      "@ctype": "oglink",
    };

    const introText = makeTextComponent(["", `## ${heading}`, ""]);
    const disclosureText = makeTextComponent(["", disclosure, ""]);
    const firstTextIndex = Math.max(components.findIndex((component) => component["@ctype"] === "text"), 0);
    const insertIndex = Math.min(firstTextIndex + 1, components.length);
    components.splice(insertIndex, 0, introText, oglink, disclosureText);
    editor.setDocumentData(documentData);

    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    return {
      ok: true,
      componentCount: verifyComponents.length,
      order: verifyComponents.map((component) => String(component["@ctype"] ?? "unknown")),
      hasOglink: verifyComponents.some((component) => component["@ctype"] === "oglink" && JSON.stringify(component).includes(cleanLink)),
      textLength: editor.getContentText?.().length ?? null,
    };
  }, { cleanLink }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!editResult.ok) {
    await saveNaverDebugSnapshot(targetPage, `coupang-card-failed-${logNo}`).catch(() => null);
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, editResult };
  }

  await saveNaverDebugSnapshot(targetPage, `coupang-card-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `coupang-card-publish-panel-error-${logNo}`).catch(() => null);
    return false;
  });
  if (publishPanelOpened) {
    await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(() => false);
    await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(() => false);
  }
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    updated: true,
    published: typeof publishedUrl === "string",
    editResult,
  };
}

export async function setExistingNaverPostCategory({ blogId, logNo, categoryName }: { blogId?: string; logNo: string; categoryName: string }) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `category-publish-panel-open-error-${logNo}`).catch(() => null);
    return false;
  });
  if (!publishPanelOpened) {
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, categoryFilled: false };
  }

  const categoryFilled = await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `category-select-error-${logNo}`).catch(() => null);
    return false;
  });
  const publishedUrl = categoryFilled ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    updated: categoryFilled,
    published: typeof publishedUrl === "string",
    categoryFilled,
    categoryName,
  };
}

export async function insertTextIntoExistingNaverPost({ blogId, logNo, insertText }: { blogId?: string; logNo: string; insertText: string }) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const editResult = await targetPage.evaluate((textToInsert) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const textComponents = components.filter((component) => component["@ctype"] === "text");
    const existingText = editor.getContentText?.() ?? JSON.stringify(components);

    if (!textToInsert.trim()) {
      return { ok: false, reason: "empty-insert-text" };
    }
    if (existingText.includes("💰 애슐리퀸즈 가격 정보") || existingText.includes("평일 런치: 성인 19,900원")) {
      return { ok: true, skipped: true, reason: "price-already-present", componentCount: components.length };
    }
    if (!textComponents.length) {
      return { ok: false, reason: "text-template-not-found" };
    }

    const cloneWithFreshIds = <T>(input: T): T => {
      const cloned = JSON.parse(JSON.stringify(input));
      const visit = (value: unknown) => {
        if (Array.isArray(value)) {
          value.forEach(visit);
          return;
        }
        if (value && typeof value === "object") {
          const record = value as Record<string, unknown>;
          if (typeof record.id === "string" && record.id.startsWith("SE-")) {
            record.id = `SE-${crypto.randomUUID()}`;
          }
          Object.values(record).forEach(visit);
        }
      };
      visit(cloned);
      return cloned;
    };

    const makeParagraph = (value: string) => ({
      id: `SE-${crypto.randomUUID()}`,
      nodes: [{ id: `SE-${crypto.randomUUID()}`, value, "@ctype": "textNode" }],
      "@ctype": "paragraph",
    });
    const template = cloneWithFreshIds(textComponents[0]);
    template.id = `SE-${crypto.randomUUID()}`;
    template.value = textToInsert.trim().split(/\r?\n/).map((line) => makeParagraph(line));
    template["@ctype"] = "text";

    const firstImageIndex = components.findIndex((component) => component["@ctype"] === "image");
    const insertIndex = firstImageIndex >= 0 ? firstImageIndex : Math.min(2, components.length);
    components.splice(insertIndex, 0, template);
    documentData.document!.components = components;
    editor.setDocumentData(documentData);

    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    const verifyText = editor.getContentText?.() ?? JSON.stringify(verifyComponents);
    return {
      ok: true,
      skipped: false,
      componentCount: verifyComponents.length,
      inserted: verifyText.includes("💰 애슐리퀸즈 가격 정보") && verifyText.includes("평일 런치: 성인 19,900원"),
      order: verifyComponents.map((component) => String(component["@ctype"] ?? "unknown")),
    };
  }, insertText);

  if (!editResult.ok || editResult.skipped) {
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, editResult };
  }

  await saveNaverDebugSnapshot(targetPage, `insert-text-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `insert-text-publish-panel-open-error-${logNo}`).catch(() => null);
    return false;
  });
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    updated: true,
    published: typeof publishedUrl === "string",
    editResult,
  };
}

export async function addOpeningQuoteToCoupangDisclosureInExistingPost({ blogId, logNo }: { blogId?: string; logNo: string }) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const editResult = await targetPage.evaluate(() => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const beforeJson = JSON.stringify(components);
    const beforeMapCount = (beforeJson.match(/map|place|location|지도|장소/gi) ?? []).length;
    const beforeCoupangCount = (beforeJson.match(/coupang|쿠팡|파트너스/gi) ?? []).length;
    const disclosure = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.";
    const quotedDisclosure = `"${disclosure}`;
    let replacements = 0;

    const visit = (value: unknown): void => {
      if (replacements > 0) return;
      if (Array.isArray(value)) {
        for (const item of value) visit(item);
        return;
      }
      if (value && typeof value === "object") {
        const record = value as Record<string, unknown>;
        for (const key of Object.keys(record)) {
          const item = record[key];
          if (typeof item === "string") {
            if (item.includes(quotedDisclosure)) {
              replacements += 0;
              return;
            }
            if (item.includes(disclosure)) {
              record[key] = item.replace(disclosure, quotedDisclosure);
              replacements += 1;
              return;
            }
          } else {
            visit(item);
            if (replacements > 0) return;
          }
        }
      }
    };

    visit(components);

    if (replacements === 0) {
      const existingText = editor.getContentText?.() ?? "";
      return {
        ok: true,
        skipped: true,
        reason: existingText.includes(quotedDisclosure) ? "already-quoted" : "disclosure-not-found",
        beforeMapCount,
        beforeCoupangCount,
      };
    }

    editor.setDocumentData(documentData);
    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    const afterJson = JSON.stringify(verifyComponents);
    return {
      ok: true,
      skipped: false,
      replacements,
      hasQuotedDisclosure: afterJson.includes(quotedDisclosure),
      beforeMapCount,
      afterMapCount: (afterJson.match(/map|place|location|지도|장소/gi) ?? []).length,
      beforeCoupangCount,
      afterCoupangCount: (afterJson.match(/coupang|쿠팡|파트너스/gi) ?? []).length,
      componentCount: verifyComponents.length,
    };
  }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!editResult.ok || ("skipped" in editResult && editResult.skipped)) {
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, editResult };
  }

  await saveNaverDebugSnapshot(targetPage, `coupang-disclosure-quote-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `coupang-disclosure-quote-panel-error-${logNo}`).catch(() => null);
    return false;
  });
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    updated: true,
    published: typeof publishedUrl === "string",
    editResult,
  };
}

export async function makeExistingNaverPostMoreReadable({ blogId, logNo }: { blogId?: string; logNo: string }) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const spacingResult = await targetPage.evaluate(() => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const cloneWithFreshIds = <T>(input: T): T => {
      const cloned = JSON.parse(JSON.stringify(input));
      const visit = (value: unknown) => {
        if (Array.isArray(value)) {
          value.forEach(visit);
          return;
        }
        if (value && typeof value === "object") {
          const record = value as Record<string, unknown>;
          if (typeof record.id === "string" && record.id.startsWith("SE-")) {
            record.id = `SE-${crypto.randomUUID()}`;
          }
          Object.values(record).forEach(visit);
        }
      };
      visit(cloned);
      return cloned;
    };

    const readText = (value: unknown): string => {
      if (typeof value === "string") return value;
      if (Array.isArray(value)) return value.map(readText).join(" ");
      if (value && typeof value === "object") return Object.values(value as Record<string, unknown>).map(readText).join(" ");
      return "";
    };

    const rebuiltComponents: Array<Record<string, unknown>> = [];
    let beforeTextComponents = 0;
    let afterTextComponents = 0;
    let imageCount = 0;
    let paragraphCount = 0;

    for (const [componentIndex, component] of components.entries()) {
      if (component["@ctype"] !== "text") {
        rebuiltComponents.push(component);
        if (component["@ctype"] === "image") imageCount += 1;
        continue;
      }

      beforeTextComponents += 1;
      const paragraphs = Array.isArray(component.value) ? component.value : [];
      const meaningfulParagraphs = paragraphs.filter((paragraph) => readText(paragraph).trim());
      paragraphCount += meaningfulParagraphs.length;

      for (const [paragraphIndex, paragraph] of meaningfulParagraphs.entries()) {
        const textComponent = cloneWithFreshIds(component);
        textComponent.value = [cloneWithFreshIds(paragraph)];
        rebuiltComponents.push(textComponent);
        afterTextComponents += 1;

        const nextComponent = components[componentIndex + 1];
        const isLastParagraphInComponent = paragraphIndex === meaningfulParagraphs.length - 1;
        const shouldAddSpacer = !isLastParagraphInComponent || nextComponent?.["@ctype"] === "text";
        if (shouldAddSpacer) {
          const spacerComponent = cloneWithFreshIds(component);
          const spacerParagraph = cloneWithFreshIds(paragraph) as Record<string, unknown>;
          spacerParagraph.nodes = [{
            id: `SE-${crypto.randomUUID()}`,
            value: "\u200B",
            "@ctype": "textNode"
          }];
          spacerComponent.value = [spacerParagraph];
          rebuiltComponents.push(spacerComponent);
          afterTextComponents += 1;
        }
      }
    }

    documentData.document!.components = rebuiltComponents;
    editor.setDocumentData(documentData);

    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    return {
      ok: true,
      before: {
        componentCount: components.length,
        textComponentCount: beforeTextComponents,
        imageCount,
        paragraphCount,
        order: components.map((component) => String(component["@ctype"] ?? "unknown")),
      },
      after: {
        componentCount: verifyComponents.length,
        textComponentCount: verifyComponents.filter((component) => component["@ctype"] === "text").length,
        imageCount: verifyComponents.filter((component) => component["@ctype"] === "image").length,
        order: verifyComponents.map((component) => String(component["@ctype"] ?? "unknown")),
      },
    };
  });

  if (!spacingResult.ok) {
    await saveNaverDebugSnapshot(targetPage, `readability-spacing-skipped-${logNo}`).catch(() => null);
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, spacingResult };
  }

  await saveNaverDebugSnapshot(targetPage, `readability-spacing-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `readability-spacing-publish-panel-open-error-${logNo}`).catch(() => null);
    return false;
  });
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    updated: true,
    published: typeof publishedUrl === "string",
    spacingResult,
  };
}

export async function makeExistingNaverPostReadableAndInterleaved({
  blogId,
  logNo,
  title,
}: {
  blogId?: string;
  logNo: string;
  title?: string;
}) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const readableRebalanceResult = await targetPage.evaluate(({ title }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const titleComponent = components.find((component) => component["@ctype"] === "documentTitle");
    const textTemplate = components.find((component) => component["@ctype"] === "text") ?? { layout: "default", "@ctype": "text" };
    const imageComponents = components.filter((component) => component["@ctype"] === "image");
    const otherComponents = components.filter(
      (component) => component["@ctype"] !== "documentTitle" && component["@ctype"] !== "text" && component["@ctype"] !== "image"
    );

    const cloneWithFreshIds = <T>(input: T): T => {
      const cloned = JSON.parse(JSON.stringify(input));
      const visit = (value: unknown) => {
        if (Array.isArray(value)) {
          value.forEach(visit);
          return;
        }
        if (value && typeof value === "object") {
          const record = value as Record<string, unknown>;
          if (typeof record.id === "string" && record.id.startsWith("SE-")) {
            record.id = `SE-${crypto.randomUUID()}`;
          }
          Object.values(record).forEach(visit);
        }
      };
      visit(cloned);
      return cloned;
    };
    const readText = (value: unknown): string => {
      if (typeof value === "string") return value;
      if (Array.isArray(value)) return value.map(readText).join(" ");
      if (value && typeof value === "object") {
        const record = value as Record<string, unknown>;
        if (typeof record.value === "string" && record["@ctype"] === "textNode") return record.value;
        if (Array.isArray(record.nodes)) return record.nodes.map(readText).join(" ");
        if (Array.isArray(record.value)) return record.value.map(readText).join(" ");
        return "";
      }
      return "";
    };
    const paragraphs = components.flatMap((component) => {
      if (component["@ctype"] !== "text") return [];
      const value = Array.isArray(component.value) ? component.value : [];
      return value.filter((paragraph) => {
        const visibleText = readText(paragraph).replace(/[\s\u200B]+/g, "").trim();
        return visibleText && visibleText !== "[[사진]]" && !/^\[사진\d*[:：]?.*\]$/.test(visibleText);
      });
    });

    if (!titleComponent || !paragraphs.length || !imageComponents.length) {
      return { ok: false, reason: "nothing-to-readable-rebalance", paragraphCount: paragraphs.length, imageCount: imageComponents.length };
    }

    const makeTextComponent = (paragraph: unknown) => {
      const base = cloneWithFreshIds(textTemplate);
      base.value = [cloneWithFreshIds(paragraph)];
      return base;
    };
    const makeSpacerComponent = (paragraph: unknown) => {
      const base = cloneWithFreshIds(textTemplate);
      const spacerParagraph = cloneWithFreshIds(paragraph) as Record<string, unknown>;
      spacerParagraph.nodes = [{ id: `SE-${crypto.randomUUID()}`, value: "\u200B", "@ctype": "textNode" }];
      base.value = [spacerParagraph];
      return base;
    };

    const rebuiltComponents: Array<Record<string, unknown>> = [];
    const clonedTitle = cloneWithFreshIds(titleComponent);
    if (title?.trim()) {
      const titleParagraph = Array.isArray(clonedTitle.title) ? cloneWithFreshIds(clonedTitle.title[0] ?? paragraphs[0]) as Record<string, unknown> : cloneWithFreshIds(paragraphs[0]) as Record<string, unknown>;
      titleParagraph.nodes = [{ id: `SE-${crypto.randomUUID()}`, value: title.trim(), "@ctype": "textNode" }];
      clonedTitle.title = [titleParagraph];
    }
    rebuiltComponents.push(clonedTitle);

    const chunkCount = imageComponents.length + 1;
    let cursor = 0;
    for (let chunkIndex = 0; chunkIndex < chunkCount; chunkIndex += 1) {
      const remaining = paragraphs.length - cursor;
      const remainingChunks = chunkCount - chunkIndex;
      const size = Math.max(1, Math.ceil(remaining / remainingChunks));
      const chunk = paragraphs.slice(cursor, cursor + size);
      cursor += size;

      for (const paragraph of chunk) {
        rebuiltComponents.push(makeTextComponent(paragraph));
        rebuiltComponents.push(makeSpacerComponent(paragraph));
      }
      if (imageComponents[chunkIndex]) {
        rebuiltComponents.push(imageComponents[chunkIndex]);
        if (chunk.length) rebuiltComponents.push(makeSpacerComponent(chunk[chunk.length - 1]));
      }
    }
    if (cursor < paragraphs.length) {
      for (const paragraph of paragraphs.slice(cursor)) {
        rebuiltComponents.push(makeTextComponent(paragraph));
        rebuiltComponents.push(makeSpacerComponent(paragraph));
      }
    }
    rebuiltComponents.push(...otherComponents);

    documentData.document!.components = rebuiltComponents;
    editor.setDocumentData(documentData);
    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    return {
      ok: true,
      before: { componentCount: components.length, imageCount: imageComponents.length, paragraphCount: paragraphs.length },
      after: {
        componentCount: verifyComponents.length,
        textComponentCount: verifyComponents.filter((component) => component["@ctype"] === "text").length,
        imageCount: verifyComponents.filter((component) => component["@ctype"] === "image").length,
        order: verifyComponents.map((component) => String(component["@ctype"] ?? "unknown")),
      },
    };
  }, { title }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!readableRebalanceResult.ok) {
    await saveNaverDebugSnapshot(targetPage, `readable-rebalance-skipped-${logNo}`).catch(() => null);
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, readableRebalanceResult };
  }

  await saveNaverDebugSnapshot(targetPage, `readable-rebalance-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `readable-rebalance-publish-panel-open-error-${logNo}`).catch(() => null);
    return false;
  });
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    updated: true,
    published: typeof publishedUrl === "string",
    readableRebalanceResult,
  };
}

export async function reorderCoupangSeriesPostImages({ blogId, logNo }: { blogId?: string; logNo: string }) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return {
      ok: true,
      loggedIn: false,
      currentUrl: targetPage.url(),
    };
  }

  const reorderResult = await targetPage.evaluate(() => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const titleComponent = components.find((component) => component["@ctype"] === "documentTitle");
    const textComponents = components.filter((component) => component["@ctype"] === "text");
    const imageComponents = components.filter((component) => component["@ctype"] === "image");
    const otherComponents = components.filter(
      (component) => component["@ctype"] !== "documentTitle" && component["@ctype"] !== "text" && component["@ctype"] !== "image"
    );
    const paragraphs = textComponents.flatMap((component) => (Array.isArray(component.value) ? component.value : []));

    const readText = (value: unknown): string => {
      if (typeof value === "string") return value;
      if (Array.isArray(value)) return value.map(readText).join(" ");
      if (value && typeof value === "object") {
        return Object.values(value as Record<string, unknown>).map(readText).join(" ");
      }
      return "";
    };
    const texts = paragraphs.map((paragraph) => readText(paragraph).replace(/\\s+/g, " ").trim());
    const madridIndex = texts.findIndex((text) =>
      text.includes("맨체스터 시티 vs AT. 마드리드 가격표") ||
      (text.includes("맨체스터 시티") && text.includes("AT. 마드리드") && text.includes("가격표"))
    );
    const teamIndex = texts.findIndex((text) =>
      text.includes("팀 K리그 vs 맨체스터 시티 가격표") ||
      (text.includes("팀 K리그") && text.includes("맨체스터 시티") && text.includes("가격표"))
    );
    const diffIndex = texts.findIndex((text) => text.includes("두 경기 가격 차이 정리"));

    if (!titleComponent || imageComponents.length < 4 || madridIndex < 0 || teamIndex < 0 || diffIndex < 0 || !(madridIndex < teamIndex && teamIndex < diffIndex)) {
      return {
        ok: false,
        reason: "markers-not-found",
        imageCount: imageComponents.length,
        madridIndex,
        teamIndex,
        diffIndex,
        sampleTexts: texts.slice(0, 20),
      };
    }

    const cloneWithFreshIds = <T>(input: T): T => {
      const cloned = JSON.parse(JSON.stringify(input));
      const visit = (value: unknown) => {
        if (Array.isArray(value)) {
          value.forEach(visit);
          return;
        }
        if (value && typeof value === "object") {
          const record = value as Record<string, unknown>;
          if (typeof record.id === "string" && record.id.startsWith("SE-")) {
            record.id = `SE-${crypto.randomUUID()}`;
          }
          Object.values(record).forEach(visit);
        }
      };
      visit(cloned);
      return cloned;
    };

    const makeTextComponent = (slice: unknown[]) => {
      const base = cloneWithFreshIds(textComponents[0]);
      base.value = cloneWithFreshIds(slice);
      return base;
    };
    const pushText = (target: Array<Record<string, unknown>>, slice: unknown[]) => {
      const nonEmpty = slice.filter((paragraph) => readText(paragraph).trim());
      if (nonEmpty.length) {
        target.push(makeTextComponent(nonEmpty));
      }
    };

    const rebuiltComponents: Array<Record<string, unknown>> = [titleComponent];
    pushText(rebuiltComponents, paragraphs.slice(0, madridIndex));
    pushText(rebuiltComponents, paragraphs.slice(madridIndex, madridIndex + 1));
    rebuiltComponents.push(imageComponents[0]);
    pushText(rebuiltComponents, paragraphs.slice(madridIndex + 1, teamIndex));
    rebuiltComponents.push(imageComponents[1]);
    pushText(rebuiltComponents, paragraphs.slice(teamIndex, teamIndex + 1));
    rebuiltComponents.push(imageComponents[2]);
    pushText(rebuiltComponents, paragraphs.slice(teamIndex + 1, diffIndex));
    rebuiltComponents.push(imageComponents[3]);
    pushText(rebuiltComponents, paragraphs.slice(diffIndex));
    rebuiltComponents.push(...imageComponents.slice(4), ...otherComponents);

    documentData.document!.components = rebuiltComponents;
    editor.setDocumentData(documentData);

    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    return {
      ok: true,
      before: {
        componentCount: components.length,
        imageCount: imageComponents.length,
        order: components.map((component) => String(component["@ctype"] ?? "unknown")),
      },
      after: {
        componentCount: verifyComponents.length,
        imageCount: verifyComponents.filter((component) => component["@ctype"] === "image").length,
        order: verifyComponents.map((component) => String(component["@ctype"] ?? "unknown")),
      },
      markerIndexes: { madridIndex, teamIndex, diffIndex },
    };
  });

  if (!reorderResult.ok) {
    await saveNaverDebugSnapshot(targetPage, `coupang-reorder-skipped-${logNo}`).catch(() => null);
    return {
      ok: true,
      loggedIn: true,
      currentUrl: targetPage.url(),
      reordered: false,
      reorderResult,
    };
  }

  await saveNaverDebugSnapshot(targetPage, `coupang-reorder-before-publish-${logNo}`).catch(() => null);

  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `coupang-reorder-publish-panel-open-error-${logNo}`).catch(() => null);
    return false;
  });
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    reordered: true,
    published: typeof publishedUrl === "string",
    reorderResult,
  };
}

export async function confirmCurrentNaverPublish() {
  const targetPage = await getPage();
  await openNaverPublishPanel(targetPage).catch(() => false);
  const clicked =
    (await clickNaverPublishConfirmButton(targetPage).catch(() => false)) ||
    (await clickNaverRightPanelConfirm(targetPage).catch(() => false));
  if (!looksLikePublishedNaverPostUrl(targetPage.url())) {
    await clickNaverRightPanelConfirm(targetPage).catch(() => false);
  }
  await targetPage
    .waitForURL((url) => !url.toString().includes("PostWriteForm.naver"), { timeout: 20000 })
    .catch(() => undefined);
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3000);

  const currentUrl = targetPage.url();
  const published = looksLikePublishedNaverPostUrl(currentUrl);

  if (!published) {
    await saveNaverDebugSnapshot(targetPage, "manual-confirm-publish-not-published").catch(() => null);
  }

  return {
    ok: true,
    clicked,
    published,
    currentUrl,
    loggedIn: !isLoginUrl(currentUrl)
  };
}

export async function forceClickCurrentNaverPublish() {
  const targetPage = await getPage();
  await tryClosePopups(targetPage).catch(() => undefined);
  await targetPage.mouse.click(657, 485).catch(() => undefined);
  await targetPage.waitForTimeout(1000);
  await openNaverPublishPanel(targetPage).catch(() => false);
  const beforeUrl = targetPage.url();
  const domClick = await targetPage.evaluate(() => {
    const candidates = Array.from(document.querySelectorAll("button, [role='button']")) as HTMLElement[];
    const target = candidates.find((element) => {
      const text = (element.innerText || element.textContent || "").replace(/\s+/g, "");
      const cls = element.className ? String(element.className) : "";
      const rect = element.getBoundingClientRect();
      return text === "발행" && rect.width > 20 && rect.height > 20 && /confirm_btn|btn/.test(cls);
    });

    if (!target) return false;
    target.scrollIntoView({ block: "center", inline: "center" });
    const rect = target.getBoundingClientRect();
    for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
      target.dispatchEvent(new MouseEvent(type, {
        bubbles: true,
        cancelable: true,
        clientX: rect.left + rect.width / 2,
        clientY: rect.top + rect.height / 2,
        button: 0,
        buttons: type.endsWith("down") ? 1 : 0,
      }));
    }
    target.click();
    return true;
  }).catch(() => false);

  await targetPage.waitForTimeout(1000);
  await targetPage.mouse.click(1058, 555).catch(() => undefined);
  await targetPage.waitForTimeout(500);
  await targetPage.keyboard.press("Enter").catch(() => undefined);
  await targetPage
    .waitForURL((url) => !url.toString().includes("PostWriteForm.naver"), { timeout: 20000 })
    .catch(() => undefined);
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3000);

  const currentUrl = targetPage.url();
  const published = looksLikePublishedNaverPostUrl(currentUrl);
  if (!published) {
    await saveNaverDebugSnapshot(targetPage, "force-click-publish-not-published").catch(() => null);
  }

  return { ok: true, beforeUrl, domClick, published, currentUrl, loggedIn: !isLoginUrl(currentUrl) };
}

export async function fillCurrentNaverWriterContent({ title, body }: { title: string; body: string }) {
  const targetPage = await getPage();
  await tryClosePopups(targetPage).catch(() => undefined);

  const result = await targetPage.evaluate(({ title, body }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const titleComponent = components.find((component) => component["@ctype"] === "documentTitle") ?? components[0];
    const textTemplate = components.find((component) => component["@ctype"] === "text") ?? { layout: "default", "@ctype": "text" };
    const imageComponents = components.filter((component) => component["@ctype"] === "image");

    const newId = () => `SE-${crypto.randomUUID()}`;
    const makeParagraph = (value: string) => ({
      id: newId(),
      nodes: [{ id: newId(), value, "@ctype": "textNode" }],
      "@ctype": "paragraph",
    });
    const makeTextComponent = (text: string) => ({
      ...JSON.parse(JSON.stringify(textTemplate)),
      id: newId(),
      value: text.split(/\r?\n/).map((line) => makeParagraph(line)),
      "@ctype": "text",
    });

    const clonedTitle = JSON.parse(JSON.stringify(titleComponent));
    clonedTitle["@ctype"] = "documentTitle";
    clonedTitle.title = [makeParagraph(title)];

    const marker = body.match(/\n\s*\[\[사진\]\]\s*\n/);
    const before = marker?.index !== undefined ? body.slice(0, marker.index).trim() : body.split(/\n##\s+/)[0]?.trim() ?? body.trim();
    const after = marker?.index !== undefined ? body.slice(marker.index + marker[0].length).trim() : body.slice(before.length).trim();

    const rebuilt: Array<Record<string, unknown>> = [clonedTitle];
    if (before) rebuilt.push(makeTextComponent(before));
    rebuilt.push(...imageComponents);
    if (after) rebuilt.push(makeTextComponent(after));

    documentData.document!.components = rebuilt;
    editor.setDocumentData(documentData);

    return {
      ok: true,
      componentCount: rebuilt.length,
      imageCount: imageComponents.length,
      contentTextLength: editor.getContentText?.().length ?? null,
    };
  }, { title, body }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  await saveNaverDebugSnapshot(targetPage, "fill-current-writer-content").catch(() => null);
  return { ok: true, currentUrl: targetPage.url(), loggedIn: !isLoginUrl(targetPage.url()), fillResult: result };
}

export async function replaceExistingNaverPostContentWithImages({
  blogId,
  logNo,
  title,
  body,
  imagePaths,
  categoryName,
  visibility = "PUBLIC",
}: {
  blogId?: string;
  logNo: string;
  title: string;
  body: string;
  imagePaths?: string[];
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const [beforeImage, afterImage] = splitBodyForIssueSummaryImage(body);
  const resetResult = await targetPage.evaluate(({ title, beforeImage }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
          getContentText?: () => string;
        }
      | undefined;

    if (!editor?.getDocumentData || !editor.setDocumentData) {
      return { ok: false, reason: "smart-editor-not-found" };
    }

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const titleTemplate = components.find((component) => component["@ctype"] === "documentTitle") ?? { "@ctype": "documentTitle" };
    const textTemplate = components.find((component) => component["@ctype"] === "text") ?? { layout: "default", "@ctype": "text" };
    const newId = () => `SE-${crypto.randomUUID()}`;
    const makeParagraph = (value: string) => ({
      id: newId(),
      nodes: [{ id: newId(), value, "@ctype": "textNode" }],
      "@ctype": "paragraph",
    });
    const makeTextComponent = (text: string) => ({
      ...JSON.parse(JSON.stringify(textTemplate)),
      id: newId(),
      value: text.split(/\r?\n/).map((line) => makeParagraph(line)),
      "@ctype": "text",
    });
    const clonedTitle = JSON.parse(JSON.stringify(titleTemplate));
    clonedTitle["@ctype"] = "documentTitle";
    clonedTitle.title = [makeParagraph(title)];

    documentData.document!.components = [clonedTitle, makeTextComponent(beforeImage.trim())];
    editor.setDocumentData(documentData);
    return {
      ok: true,
      componentCount: editor.getDocumentData().document?.components?.length ?? null,
      contentTextLength: editor.getContentText?.().length ?? null,
    };
  }, { title, beforeImage }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!resetResult.ok) {
    await saveNaverDebugSnapshot(targetPage, `replace-existing-reset-failed-${logNo}`).catch(() => null);
    return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, resetResult };
  }

  await targetPage.locator(".se-text-paragraph").last().click({ timeout: 3000 }).catch(() => undefined);
  await targetPage.keyboard.press("End").catch(() => undefined);

  const imagesUploaded = imagePaths?.length ? await tryUploadImages(targetPage, imagePaths).catch(() => false) : false;
  if (afterImage.trim()) {
    await pasteAtCurrentCursor(targetPage, `\n\n${afterImage.trim()}`).catch(() => false);
    if (/https?:\/\/link\.coupang\.com\//i.test(afterImage)) {
      await targetPage.waitForTimeout(7000);
    }
  }

  await saveNaverDebugSnapshot(targetPage, `replace-existing-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(async () => {
    await saveNaverDebugSnapshot(targetPage, `replace-existing-publish-panel-open-error-${logNo}`).catch(() => null);
    return false;
  });

  if (publishPanelOpened) {
    await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(() => false);
    await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(() => false);
  }

  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;

  return {
    ok: true,
    loggedIn: true,
    currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(),
    updated: true,
    imagesUploaded,
    published: typeof publishedUrl === "string",
    resetResult,
  };
}

export async function moveExistingNaverImageAfterHeading({
  blogId,
  logNo,
  imageFileName,
  headingText,
  categoryName,
  visibility = "PUBLIC",
}: {
  blogId?: string;
  logNo: string;
  imageFileName: string;
  headingText: string;
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const editResult = await targetPage.evaluate(({ imageFileName, headingText }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
        }
      | undefined;
    if (!editor?.getDocumentData || !editor.setDocumentData) return { ok: false, reason: "smart-editor-not-found" };

    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const readText = (value: unknown): string => {
      if (typeof value === "string") return value;
      if (Array.isArray(value)) return value.map(readText).join(" ");
      if (value && typeof value === "object") return Object.values(value as Record<string, unknown>).map(readText).join(" ");
      return "";
    };

    const imageIndexes = components
      .map((component, index) => ({ component, index }))
      .filter(({ component }) => component["@ctype"] === "image");
    const imageMatch = imageIndexes.find(({ component }) => String(component.fileName ?? "").includes(imageFileName)) ?? imageIndexes[1];
    if (!imageMatch) return { ok: false, reason: "image-not-found", imageCount: imageIndexes.length };

    const headingIndex = components.findIndex((component) => component["@ctype"] === "text" && readText(component).includes(headingText));
    if (headingIndex < 0) return { ok: false, reason: "heading-not-found", imageCount: imageIndexes.length };

    const [imageComponent] = components.splice(imageMatch.index, 1);
    const adjustedHeadingIndex = imageMatch.index < headingIndex ? headingIndex - 1 : headingIndex;
    const headingComponent = components[adjustedHeadingIndex];
    const paragraphs = Array.isArray(headingComponent.value) ? headingComponent.value as Array<Record<string, unknown>> : [];
    const headingParagraphIndex = paragraphs.findIndex((paragraph) => readText(paragraph).includes(headingText));

    if (headingParagraphIndex >= 0 && paragraphs.length > headingParagraphIndex + 1) {
      const nextSectionIndex = paragraphs.findIndex((paragraph, index) => index > headingParagraphIndex && /^\s*##/.test(readText(paragraph).trim()));
      const splitIndex = nextSectionIndex > headingParagraphIndex ? nextSectionIndex : headingParagraphIndex + 1;
      const beforeParagraphs = paragraphs.slice(0, splitIndex);
      const afterParagraphs = paragraphs.slice(splitIndex);
      const afterComponent = JSON.parse(JSON.stringify(headingComponent));
      afterComponent.id = `SE-${crypto.randomUUID()}`;
      afterComponent.value = afterParagraphs;
      headingComponent.value = beforeParagraphs;
      components.splice(adjustedHeadingIndex + 1, 0, imageComponent, afterComponent);
    } else {
      components.splice(adjustedHeadingIndex + 1, 0, imageComponent);
    }

    const images = components.filter((component) => component["@ctype"] === "image");
    if (images[0]) {
      for (const image of images) image.represent = false;
      images[0].represent = true;
    }

    documentData.document!.components = components;
    editor.setDocumentData(documentData);
    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    return {
      ok: true,
      imageCount: verifyComponents.filter((component) => component["@ctype"] === "image").length,
      order: verifyComponents.map((component) => String(component["@ctype"] ?? "unknown")),
    };
  }, { imageFileName, headingText }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!editResult.ok) return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, editResult };
  await saveNaverDebugSnapshot(targetPage, `move-image-after-heading-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(() => false);
  if (publishPanelOpened) {
    await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(() => false);
    await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(() => false);
  }
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;
  return { ok: true, loggedIn: true, currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(), updated: true, published: typeof publishedUrl === "string", editResult };
}

export async function removeExistingNaverImageByFileName({
  blogId,
  logNo,
  imageFileName,
  categoryName,
  visibility = "PUBLIC",
}: {
  blogId?: string;
  logNo: string;
  imageFileName: string;
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const targetPage = await getPage();
  await targetPage.goto(postUpdateUrl(blogId, logNo), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3500);
  await tryClosePopups(targetPage);

  if (isLoginUrl(targetPage.url())) {
    return { ok: true, loggedIn: false, currentUrl: targetPage.url(), updated: false, published: false };
  }

  const editResult = await targetPage.evaluate(({ imageFileName }) => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          setDocumentData?: (data: unknown) => void;
        }
      | undefined;
    if (!editor?.getDocumentData || !editor.setDocumentData) return { ok: false, reason: "smart-editor-not-found" };
    const documentData = editor.getDocumentData();
    const components = documentData.document?.components ?? [];
    const beforeImageCount = components.filter((component) => component["@ctype"] === "image").length;
    const keep = components.filter((component) => !(component["@ctype"] === "image" && String(component.fileName ?? "").includes(imageFileName)));
    const removed = components.length - keep.length;
    if (!removed) return { ok: false, reason: "image-not-found", beforeImageCount };
    const images = keep.filter((component) => component["@ctype"] === "image");
    if (images[0] && !images.some((image) => image.represent === true)) {
      images[0].represent = true;
    }
    documentData.document!.components = keep;
    editor.setDocumentData(documentData);
    const verifyComponents = editor.getDocumentData().document?.components ?? [];
    return {
      ok: true,
      removed,
      beforeImageCount,
      afterImageCount: verifyComponents.filter((component) => component["@ctype"] === "image").length,
    };
  }, { imageFileName }).catch((error) => ({ ok: false, reason: error instanceof Error ? error.message : String(error) }));

  if (!editResult.ok) return { ok: true, loggedIn: true, currentUrl: targetPage.url(), updated: false, published: false, editResult };
  await saveNaverDebugSnapshot(targetPage, `remove-image-by-filename-before-publish-${logNo}`).catch(() => null);
  const publishPanelOpened = await openNaverPublishPanel(targetPage).catch(() => false);
  if (publishPanelOpened) {
    await selectNaverCategoryInPublishPanel(targetPage, categoryName).catch(() => false);
    await selectNaverVisibilityInPublishPanel(targetPage, visibility).catch(() => false);
  }
  const publishedUrl = publishPanelOpened ? await confirmNaverPublishPanel(targetPage).catch(() => false) : false;
  return { ok: true, loggedIn: true, currentUrl: typeof publishedUrl === "string" ? publishedUrl : targetPage.url(), updated: true, published: typeof publishedUrl === "string", editResult };
}

export async function inspectCurrentNaverWriter() {
  const targetPage = await getPage();
  await tryClosePopups(targetPage).catch(() => undefined);

  const summary = await targetPage.evaluate(() => {
    const win = window as typeof window & { SmartEditor?: { getEditor?: (id: string) => unknown } };
    const editor = win.SmartEditor?.getEditor?.("blogpc001") as
      | {
          getDocumentData?: () => { document?: { components?: Array<Record<string, unknown>> } };
          getContentText?: () => string;
        }
      | undefined;
    const documentData = editor?.getDocumentData?.();
    const components = documentData?.document?.components ?? [];
    const text = editor?.getContentText?.() ?? "";

    return {
      hasEditor: Boolean(editor),
      contentTextLength: text.length,
      contentTextPreview: text.slice(0, 800),
      componentCount: components.length,
      componentTypes: components.map((component) => String(component["@ctype"] ?? component.type ?? "unknown")),
      titlePreview: JSON.stringify(components.find((component) => component["@ctype"] === "documentTitle") ?? {}).slice(0, 800),
      textPreview: JSON.stringify(components.find((component) => component["@ctype"] === "text") ?? {}).slice(0, 1800),
      imageCount: components.filter((component) => component["@ctype"] === "image" || /image/i.test(JSON.stringify(component).slice(0, 500))).length,
    };
  }).catch((error) => ({ error: error instanceof Error ? error.message : String(error) }));

  await saveNaverDebugSnapshot(targetPage, "inspect-current-writer").catch(() => null);

  return {
    ok: true,
    currentUrl: targetPage.url(),
    loggedIn: !isLoginUrl(targetPage.url()),
    ...summary,
  };
}

export async function checkNaverSession() {
  const targetPage = await getPage();
  const blogId = process.env.AUTO_NAVER_BLOG_ID?.trim() || process.env.NAVER_BLOG_ID?.trim() || "kknuhet";

  await targetPage.goto(writerUrl(blogId), { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);

  let autoLoginAttempted = false;

  if (isLoginUrl(targetPage.url())) {
    autoLoginAttempted = hasNaverCredentials();
    const loggedIn = await tryAutoLoginNaver(targetPage);

    if (loggedIn) {
      await targetPage.goto(writerUrl(blogId), { waitUntil: "domcontentloaded" });
      await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
    }
  }

  const loggedIn = !isLoginUrl(targetPage.url());

  return {
    ok: true,
    currentUrl: targetPage.url(),
    loggedIn,
    autoLoginAttempted,
    credentialsConfigured: hasNaverCredentials(),
    manualLoginRequired: !loggedIn
  } satisfies NaverResult;
}
