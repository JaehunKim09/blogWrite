import { chromium, type BrowserContext, type Page } from "playwright";
import { existsSync } from "node:fs";
import path from "node:path";

let context: BrowserContext | null = null;
let page: Page | null = null;

const chromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const edgePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";

function log(message: string) {
  console.log(`[coupang-partners] ${message}`);
}

function getCredentials() {
  const id =
    process.env.COUPANG_PARTNERS_LOGIN_ID?.trim() ||
    process.env.COUPANG_LOGIN_ID?.trim() ||
    process.env.COUPANG_ID?.trim() ||
    "";
  const password =
    process.env.COUPANG_PARTNERS_LOGIN_PASSWORD ||
    process.env.COUPANG_LOGIN_PASSWORD ||
    process.env.COUPANG_PASSWORD ||
    "";

  if (!id || !password) {
    return null;
  }

  return { id, password };
}

async function getContext() {
  if (context) return context;

  context = await chromium.launchPersistentContext(path.join(process.cwd(), ".coupang-partners-browser"), {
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

export async function createCoupangPartnersLinkWithBrowser(coupangUrl: string, keyword?: string) {
  const credentials = getCredentials();

  if (!credentials) {
    log("missing login credentials");
    return "";
  }

  const targetPage = await getPage();
  log(`start browser fallback for ${coupangUrl}`);
  await targetPage.goto("https://partners.coupang.com", { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  log(`partners home url=${targetPage.url()}`);

  await ensureLoggedIn(targetPage, credentials);

  if (isLoginPage(targetPage.url())) {
    log(`still on login page url=${targetPage.url()}`);
    return "";
  }

  const link = await createProductLink(targetPage, keyword?.trim() || extractKeywordFromCoupangUrl(coupangUrl));
  log(link ? `created link=${link}` : `failed to create link url=${targetPage.url()}`);
  return link;
}

async function ensureLoggedIn(targetPage: Page, credentials: { id: string; password: string }) {
  if (isLoginPage(targetPage.url())) {
    await fillLogin(targetPage, credentials);
    return;
  }

  const loginLink = targetPage
    .locator("a:has-text('로그인'), button:has-text('로그인'), a[href*='login'], button:has-text('Login')")
    .first();

  if (await loginLink.isVisible({ timeout: 2500 }).catch(() => false)) {
    await loginLink.click().catch(() => undefined);
    await targetPage.waitForLoadState("domcontentloaded", { timeout: 10000 }).catch(() => undefined);
    await targetPage.waitForTimeout(1000);
  }

  if (isLoginPage(targetPage.url())) {
    await fillLogin(targetPage, credentials);
  }
}

async function fillLogin(targetPage: Page, credentials: { id: string; password: string }) {
  log("try login");
  await pasteIntoSelector(
    targetPage,
    [
      "#login-email-input",
      "input[name='email']",
      "input[name='username']",
      "input[type='email']",
      "input[type='text']"
    ].join(", "),
    credentials.id
  );
  await pasteIntoSelector(
    targetPage,
    ["#login-password-input", "input[name='password']", "input[type='password']"].join(", "),
    credentials.password
  );

  await targetPage
    .locator("#login-submit, button[type='submit'], button:has-text('로그인'), input[type='submit']")
    .first()
    .click({ timeout: 3000 })
    .catch(() => undefined);
  await targetPage.waitForLoadState("domcontentloaded", { timeout: 12000 }).catch(() => undefined);
  await targetPage.waitForTimeout(2500);
  log(`after login url=${targetPage.url()}`);
}

async function createProductLink(targetPage: Page, keyword: string) {
  if (!keyword) {
    log("missing product search keyword");
    return "";
  }

  await openProductLinkPage(targetPage);

  if (isLoginPage(targetPage.url())) {
    return "";
  }

  log(`product link page url=${targetPage.url()}`);
  const filled = await pasteIntoSelector(
    targetPage,
    [
      "input[placeholder*='상품명']",
      "input[placeholder*='검색어']",
      "input[placeholder*='키워드']",
      "input[placeholder*='상품']",
      "input[aria-label*='검색']",
      "input[type='search']",
      "input[type='text']"
    ].join(", "),
    keyword
  );

  if (!filled) {
    log("failed to find product search input");
    return "";
  }

  const clickedSearch =
    (await clickFirstVisible(targetPage, [
      "button:has-text('검색')",
      "a:has-text('검색')",
      "button[type='submit']"
    ])) || (await pressEnter(targetPage));
  log(`clicked search=${clickedSearch}`);
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await targetPage.waitForTimeout(1500);

  const clickedGenerate = await clickProductLinkGenerate(targetPage);
  log(`clicked product link generate=${clickedGenerate}`);
  await targetPage.waitForTimeout(2000);

  const clickedCopy = await clickFirstVisible(targetPage, [
    "button:has-text('URL 복사')",
    "button:has-text('링크 복사')",
    "button:has-text('복사')",
    "a:has-text('URL 복사')",
    "a:has-text('링크 복사')",
    "text=URL 복사",
    "text=링크 복사",
    "text=복사"
  ]);
  const clickedCopyFallback = clickedCopy || (await clickElementByText(targetPage, ["URL 복사", "링크 복사", "복사"]));
  log(`clicked copy=${clickedCopyFallback}`);
  await targetPage.waitForTimeout(700);

  const clipboardLink = await readClipboardFromPage(targetPage);

  if (clipboardLink) {
    return clipboardLink;
  }

  return extractPartnerLink(targetPage);
}

async function openProductLinkPage(targetPage: Page) {
  const candidateUrls = [
    "https://partners.coupang.com/#affiliate/ws/product-link",
    "https://partners.coupang.com/#affiliate/ws/product",
    "https://partners.coupang.com/#affiliate/ws/link-generation"
  ];

  for (const url of candidateUrls) {
    await targetPage.goto(url, { waitUntil: "domcontentloaded" }).catch(() => undefined);
    await targetPage.waitForTimeout(1500);
    log(`candidate url=${targetPage.url()}`);

    if (await hasProductSearchInput(targetPage)) {
      return;
    }
  }

  await targetPage.goto("https://partners.coupang.com", { waitUntil: "domcontentloaded" });
  await targetPage.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => undefined);
  await clickFirstVisible(targetPage, [
    "a:has-text('링크 생성')",
    "button:has-text('링크 생성')",
    "a:has-text('링크생성')",
    "button:has-text('링크생성')"
  ]);
  await targetPage.waitForTimeout(1000);
  await clickFirstVisible(targetPage, [
    "a:has-text('상품 링크')",
    "button:has-text('상품 링크')",
    "a:has-text('상품링크')",
    "button:has-text('상품링크')"
  ]);
  await targetPage.waitForTimeout(1500);
  log(`after menu navigation url=${targetPage.url()}`);
}

async function hasProductSearchInput(targetPage: Page) {
  return targetPage
    .locator(
      [
        "input[placeholder*='상품명']",
        "input[placeholder*='검색어']",
        "input[placeholder*='키워드']",
        "input[placeholder*='상품']",
        "input[type='search']",
        "input[type='text']"
      ].join(", ")
    )
    .first()
    .isVisible({ timeout: 600 })
    .catch(() => false);
}

async function clickProductLinkGenerate(targetPage: Page) {
  const productCards = [
    "[class*='product'] button:has-text('링크 생성')",
    "[class*='product'] button:has-text('링크생성')",
    "[class*='item'] button:has-text('링크 생성')",
    "[class*='item'] button:has-text('링크생성')",
    "tr button:has-text('링크 생성')",
    "tr button:has-text('링크생성')",
    "button:has-text('링크 생성')",
    "button:has-text('링크생성')",
    "a:has-text('링크 생성')",
    "a:has-text('링크생성')"
  ];

  return clickFirstVisible(targetPage, productCards);
}

async function pressEnter(targetPage: Page) {
  await targetPage.keyboard.press("Enter").catch(() => undefined);
  return true;
}

function extractKeywordFromCoupangUrl(coupangUrl: string) {
  try {
    return new URL(coupangUrl).searchParams.get("q")?.trim() || "";
  } catch {
    return "";
  }
}

async function pasteIntoSelector(targetPage: Page, selector: string, text: string) {
  const locator = targetPage.locator(selector).first();

  if (!(await locator.isVisible({ timeout: 2500 }).catch(() => false))) {
    return false;
  }

  await locator.click({ timeout: 2500 });
  await grantClipboard(targetPage);
  await targetPage.evaluate(async (value) => {
    await navigator.clipboard.writeText(value);
  }, text);
  await targetPage.keyboard.press("Control+A");
  await targetPage.keyboard.press("Control+V");
  await targetPage.waitForTimeout(250);
  return true;
}

async function clickFirstVisible(targetPage: Page, selectors: string[]) {
  for (const selector of selectors) {
    const locator = targetPage.locator(selector).first();

    if (await locator.isVisible({ timeout: 800 }).catch(() => false)) {
      await locator.click({ timeout: 3000 }).catch(() => undefined);
      return true;
    }
  }

  return false;
}

async function clickElementByText(targetPage: Page, texts: string[]) {
  return targetPage
    .evaluate((labels) => {
      const candidates = Array.from(document.querySelectorAll<HTMLElement>("button, a, div, span, p"));

      for (const label of labels) {
        const target = candidates.find((element) => element.innerText?.trim().includes(label));

        if (target) {
          target.click();
          return true;
        }
      }

      return false;
    }, texts)
    .catch(() => false);
}

async function extractPartnerLink(targetPage: Page) {
  const values = await targetPage
    .locator("input, textarea, a")
    .evaluateAll((nodes) =>
      nodes
        .map((node) => {
          if (node instanceof HTMLInputElement || node instanceof HTMLTextAreaElement) {
            return node.value;
          }

          if (node instanceof HTMLAnchorElement) {
            return node.href || node.textContent || "";
          }

          return node.textContent || "";
        })
        .filter(Boolean)
    )
    .catch(() => []);

  const bodyText = await targetPage.locator("body").innerText({ timeout: 2000 }).catch(() => "");
  const combined = [...values, bodyText].join("\n");
  const matches = combined.match(/https?:\/\/(?:link\.coupang\.com|coupa\.ng)\/[^\s"'<>]+/gi) ?? [];

  return matches[0] ?? "";
}

async function readClipboardFromPage(targetPage: Page) {
  await grantClipboard(targetPage);

  const text = await targetPage.evaluate(async () => navigator.clipboard.readText()).catch(() => "");
  const match = text.match(/https?:\/\/(?:link\.coupang\.com|coupa\.ng)\/[^\s"'<>]+/i);
  return match?.[0] ?? "";
}

async function grantClipboard(targetPage: Page) {
  const currentUrl = targetPage.url();

  if (currentUrl.startsWith("http")) {
    await targetPage.context().grantPermissions(["clipboard-read", "clipboard-write"], {
      origin: new URL(currentUrl).origin
    });
  }
}

function isLoginPage(url: string) {
  return url.includes("login") || url.includes("member.coupang.com");
}
