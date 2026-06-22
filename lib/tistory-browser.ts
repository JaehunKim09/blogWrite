import { chromium, type BrowserContext, type Frame, type Page } from "playwright";
import { existsSync } from "node:fs";
import path from "node:path";

type OpenTistoryOptions = {
  blogName?: string;
  title: string;
  body: string;
  tags?: string[];
  imagePaths?: string[];
  categoryName?: string;
  publish?: boolean;
};

let context: BrowserContext | null = null;
let page: Page | null = null;

const edgePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const chromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

async function getContext() {
  if (context) return context;

  context = await chromium.launchPersistentContext(path.join(process.cwd(), ".tistory-browser"), {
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

function loginUrl() {
  return "https://www.tistory.com/auth/login";
}

function candidateWriteUrls(blogName?: string) {
  if (!blogName?.trim()) {
    return ["https://www.tistory.com"];
  }

  const host = `https://${blogName.trim()}.tistory.com`;

  return [`${host}/manage/newpost`, `${host}/manage/post`, `${host}/manage`];
}

function isLoginUrl(url: string) {
  return url.includes("/auth/login") || url.includes("accounts.kakao.com");
}

function getTistoryCredentials() {
  const id =
    process.env.KAKAO_LOGIN_ID?.trim() ||
    process.env.TISTORY_LOGIN_ID?.trim() ||
    process.env.KAKAO_ID?.trim() ||
    "";
  const password =
    process.env.KAKAO_LOGIN_PASSWORD ||
    process.env.TISTORY_LOGIN_PASSWORD ||
    process.env.KAKAO_PASSWORD ||
    "";

  if (!id || !password) {
    return null;
  }

  return { id, password };
}

async function copyToClipboard(targetPage: Page, text: string) {
  const origins = new Set(["https://www.tistory.com"]);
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
  await copyToClipboard(targetPage, text);
  await targetPage.keyboard.press("Control+A");
  await targetPage.keyboard.press("Control+V");
  await targetPage.waitForTimeout(250);
  return true;
}

async function tryAutoLoginTistory(targetPage: Page) {
  const credentials = getTistoryCredentials();

  if (!credentials) {
    return false;
  }

  if (targetPage.url().includes("tistory.com/auth/login")) {
    await clickKakaoLogin(targetPage);
  }

  if (!targetPage.url().includes("accounts.kakao.com")) {
    return !isLoginUrl(targetPage.url());
  }

  const idFilled = await pasteIntoSelector(
    targetPage,
    [
      "input[name='loginId']",
      "input[name='email']",
      "input[id^='loginId']",
      "input[id*='loginId']",
      "input[type='email']",
      "input[type='text']"
    ].join(", "),
    credentials.id
  );
  const passwordFilled = await pasteIntoSelector(
    targetPage,
    ["input[name='password']", "input[id^='password']", "input[id*='password']", "input[type='password']"].join(", "),
    credentials.password
  );

  if (!idFilled || !passwordFilled) {
    return false;
  }

  await targetPage
    .locator("button[type='submit'], button:has-text('로그인'), .btn_g.highlight, .submit")
    .first()
    .click({ timeout: 3000 })
    .catch(() => undefined);
  await targetPage.waitForLoadState("domcontentloaded", { timeout: 12000 }).catch(() => undefined);
  await targetPage.waitForTimeout(3000);

  return !isLoginUrl(targetPage.url());
}

async function clickKakaoLogin(targetPage: Page) {
  const selectors = [
    "a[href*='kakao']",
    "form[action*='kakao'] button",
    "button:has-text('카카오')",
    "a:has-text('카카오')",
    "button:has-text('카카오계정')",
    "a:has-text('카카오계정')",
    "[class*='kakao']",
    "[id*='kakao']",
    ".link_kakao_id",
    ".btn_login"
  ];

  for (const selector of selectors) {
    const locator = targetPage.locator(selector).first();

    if (!(await locator.isVisible({ timeout: 1200 }).catch(() => false))) {
      continue;
    }

    await locator.click({ timeout: 3000 }).catch(() => undefined);
    await targetPage.waitForLoadState("domcontentloaded", { timeout: 10000 }).catch(() => undefined);
    await targetPage.waitForTimeout(1200);

    if (targetPage.url().includes("accounts.kakao.com")) {
      return true;
    }
  }

  const textMatch = targetPage.getByText(/카카오\s*계정|카카오.*로그인|카카오/i).first();

  if (await textMatch.isVisible({ timeout: 1500 }).catch(() => false)) {
    await textMatch.click({ timeout: 3000 }).catch(() => undefined);
    await targetPage.waitForLoadState("domcontentloaded", { timeout: 10000 }).catch(() => undefined);
    await targetPage.waitForTimeout(1200);

    if (targetPage.url().includes("accounts.kakao.com")) {
      return true;
    }
  }

  await targetPage.keyboard.press("Tab").catch(() => undefined);
  await targetPage.keyboard.press("Enter").catch(() => undefined);
  await targetPage.waitForLoadState("domcontentloaded", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(1200);

  return targetPage.url().includes("accounts.kakao.com");
}

async function pasteIntoLocator(
  targetPage: Page,
  locator: ReturnType<Frame["locator"]>,
  text: string
) {
  if (!(await locator.isVisible({ timeout: 700 }).catch(() => false))) {
    return false;
  }

  await locator.click({ timeout: 2000 });
  await copyToClipboard(targetPage, text);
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

async function findFirstVisibleLocator(frames: Frame[], selectors: string[]) {
  for (const frame of frames) {
    for (const selector of selectors) {
      const locator = frame.locator(selector).first();

      if (await locator.isVisible({ timeout: 600 }).catch(() => false)) {
        return locator;
      }
    }
  }

  return null;
}

async function pasteAtCurrentCursor(targetPage: Page, text: string) {
  if (!text.trim()) {
    return true;
  }

  await copyToClipboard(targetPage, text);
  await targetPage.keyboard.press("Control+V");
  await targetPage.waitForTimeout(250);
  return true;
}

async function tryClickWriteButton(targetPage: Page) {
  const selectors = [
    "a[href*='newpost']",
    "a[href*='/manage/post']",
    "button:has-text('글쓰기')",
    "a:has-text('글쓰기')",
    "button:has-text('새 글')",
    "a:has-text('새 글')"
  ];

  for (const selector of selectors) {
    const locator = targetPage.locator(selector).first();

    if (await locator.isVisible({ timeout: 800 }).catch(() => false)) {
      await locator.click().catch(() => undefined);
      await targetPage.waitForLoadState("domcontentloaded", { timeout: 5000 }).catch(() => undefined);
      await targetPage.waitForTimeout(1500);
      return true;
    }
  }

  return false;
}

async function tryFillTistoryWriter(targetPage: Page, title: string, body: string, imagePaths: string[] = []) {
  await targetPage.waitForTimeout(3500);

  const frames = targetPage.frames();
  const titleSelectors = [
    "textarea[placeholder*='제목']",
    "input[placeholder*='제목']",
    "textarea[name='title']",
    "input[name='title']",
    "#post-title-inp",
    ".textarea_tit",
    "[contenteditable='true'][data-placeholder*='제목']"
  ];
  const bodySelectors = [
    ".CodeMirror textarea",
    "textarea[placeholder*='내용']",
    "textarea[name='content']",
    "#tinymce",
    ".mce-content-body",
    "[contenteditable='true']"
  ];

  const titleFilled = await pasteFirstVisible(targetPage, frames, titleSelectors, title);
  let bodyFilled = false;
  let imagesUploaded = false;

  if (imagePaths.length) {
    const bodyLocator = await findFirstVisibleLocator(frames, bodySelectors);

    if (bodyLocator) {
      const [beforeImage, afterImage] = splitBodyForIssueSummaryImage(body);
      bodyFilled = await pasteIntoLocator(targetPage, bodyLocator, beforeImage).catch(() => false);
      imagesUploaded = bodyFilled ? await tryUploadImages(targetPage, imagePaths).catch(() => false) : false;

      if (bodyFilled) {
        await pasteAtCurrentCursor(targetPage, afterImage).catch(() => false);
      }
    }
  }

  if (!bodyFilled) {
    bodyFilled = await pasteFirstVisible(targetPage, frames, bodySelectors, body);
  }

  if (!bodyFilled) {
    await copyToClipboard(targetPage, `${title}\n\n${body}`.trim());
  }

  return {
    filled: titleFilled || bodyFilled,
    imagesUploaded
  };
}

async function trySetTistoryCategory(targetPage: Page, categoryName?: string) {
  const target = categoryName?.trim();

  if (!target) {
    return false;
  }

  const frames = targetPage.frames();
  const selectSelectors = [
    "select[name*='category' i]",
    "select[id*='category' i]",
    "select[class*='category' i]"
  ];

  for (const frame of frames) {
    for (const selector of selectSelectors) {
      const select = frame.locator(selector).first();

      if (await select.count().catch(() => 0)) {
        const matched = await select.selectOption({ label: target }).then(() => true).catch(() => false);
        if (matched) {
          await targetPage.waitForTimeout(1000);
          return true;
        }
      }
    }
  }

  const openSelectors = [
    "button:has-text('카테고리')",
    "a:has-text('카테고리')",
    "[role='button']:has-text('카테고리')",
    "button[aria-label*='카테고리']",
    "label:has-text('카테고리')",
    "input[placeholder*='카테고리']"
  ];

  for (const selector of openSelectors) {
    const locator = targetPage.locator(selector).first();

    if (!(await locator.isVisible({ timeout: 1000 }).catch(() => false))) {
      continue;
    }

    await locator.click({ timeout: 3000 }).catch(() => undefined);
    await targetPage.waitForTimeout(800);

    const optionSelectors = [
      `text=${target}`,
      `button:has-text('${target}')`,
      `a:has-text('${target}')`,
      `[role='option']:has-text('${target}')`,
      `li:has-text('${target}')`,
      `div:has-text('${target}')`
    ];

    for (const optionSelector of optionSelectors) {
      const option = targetPage.locator(optionSelector).first();

      if (await option.isVisible({ timeout: 800 }).catch(() => false)) {
        await option.click({ timeout: 3000 }).catch(() => undefined);
        await targetPage.waitForTimeout(1000);
        return true;
      }
    }
  }

  return false;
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

function normalizeTags(tags: string[]) {
  return tags
    .map((tag) => tag.replace(/^#/, "").trim())
    .filter(Boolean)
    .slice(0, 15);
}

async function tryFillTags(targetPage: Page, tags: string[]) {
  const normalizedTags = normalizeTags(tags);

  if (!normalizedTags.length) {
    return false;
  }

  const selectors = [
    "input[placeholder*='태그']",
    "textarea[placeholder*='태그']",
    "input[name*='tag']",
    ".tag_input input",
    ".box_tag input",
    "[contenteditable='true'][data-placeholder*='태그']"
  ];

  for (const selector of selectors) {
    const locator = targetPage.locator(selector).first();

    if (!(await locator.isVisible({ timeout: 800 }).catch(() => false))) {
      continue;
    }

    await locator.click({ timeout: 2000 });

    for (const tag of normalizedTags) {
      await targetPage.keyboard.type(tag);
      await targetPage.keyboard.press("Enter");
      await targetPage.waitForTimeout(120);
    }

    return true;
  }

  return false;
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
    "button[aria-label*='사진']",
    "button[title*='사진']",
    "button[aria-label*='이미지']",
    "button[title*='이미지']",
    "button:has-text('사진')",
    "button:has-text('이미지')",
    "button:has-text('파일')",
    "a:has-text('사진')",
    "a:has-text('이미지')",
    "button:has-text('사진')",
    "button:has-text('이미지')",
    "button:has-text('파일')",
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

async function tryPublishTistory(targetPage: Page) {
  const openedPublishPanel = await clickFirstVisible(targetPage, [
    "button:has-text('완료')",
    "button:has-text('발행')",
    "a:has-text('완료')",
    "a:has-text('발행')"
  ]);

  if (!openedPublishPanel) {
    return false;
  }

  await targetPage.waitForTimeout(1500);

  await clickFirstVisible(targetPage, [
    "label:has-text('공개')",
    "button:has-text('공개')",
    "input[value='public']"
  ], 800).catch(() => false);

  const completed = await clickFirstVisible(targetPage, [
    "button:has-text('공개 발행')",
    "button:has-text('발행')",
    "button:has-text('확인')",
    "button.btn_publish",
    "button[class*='publish']"
  ]);

  if (completed) {
    await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
    await targetPage.waitForTimeout(2500);
  }

  return completed;
}

export async function openTistoryLogin() {
  const targetPage = await getPage();
  await targetPage.goto(loginUrl(), { waitUntil: "domcontentloaded" });
  const loggedIn = await tryAutoLoginTistory(targetPage).catch(() => false);

  return {
    ok: true,
    currentUrl: targetPage.url(),
    loggedIn: loggedIn || !isLoginUrl(targetPage.url())
  };
}

export async function openTistoryWriter({
  blogName,
  title,
  body,
  tags = [],
  imagePaths = [],
  categoryName,
  publish = false
}: OpenTistoryOptions) {
  const targetPage = await getPage();

  for (const url of candidateWriteUrls(blogName)) {
    await targetPage.goto(url, { waitUntil: "domcontentloaded" });
    await targetPage.waitForLoadState("networkidle", { timeout: 8000 }).catch(() => undefined);

    if (isLoginUrl(targetPage.url())) {
      const loggedIn = await tryAutoLoginTistory(targetPage).catch(() => false);

      if (!loggedIn) {
        return {
          ok: true,
          filled: false,
          copied: false,
          loggedIn: false,
          currentUrl: targetPage.url()
        };
      }

      await targetPage.goto(url, { waitUntil: "domcontentloaded" });
      await targetPage.waitForLoadState("networkidle", { timeout: 8000 }).catch(() => undefined);
    }

    if (targetPage.url().includes("newpost") || targetPage.url().includes("editor")) {
      break;
    }

    if (await tryClickWriteButton(targetPage)) {
      break;
    }
  }

  await copyToClipboard(targetPage, `${title}\n\n${body}`.trim());
  const fillResult = await tryFillTistoryWriter(targetPage, title, body, imagePaths).catch(() => ({
    filled: false,
    imagesUploaded: false
  }));
  const tagsFilled = await tryFillTags(targetPage, tags).catch(() => false);
  const categoryFilled = await trySetTistoryCategory(targetPage, categoryName).catch(() => false);
  const published = publish && fillResult.filled ? await tryPublishTistory(targetPage).catch(() => false) : false;

  return {
    ok: true,
    filled: fillResult.filled,
    tagsFilled,
    categoryFilled,
    imagesUploaded: fillResult.imagesUploaded,
    published,
    copied: true,
    loggedIn: true,
    currentUrl: targetPage.url()
  };
}
