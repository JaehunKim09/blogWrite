import crypto from "node:crypto";

const COUPANG_API_ORIGIN = "https://api-gateway.coupang.com";
const DEEPLINK_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/deeplink";
const DISCLOSURE =
  "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받을 수 있습니다.";

type CoupangDeepLink = {
  originalUrl?: string;
  shortenUrl?: string;
  landingUrl?: string;
};

type CoupangDeepLinkResponse = {
  data?: CoupangDeepLink[];
};

export function hasCoupangPartnersConfig() {
  return isCoupangPartnersEnabled() && Boolean(process.env.COUPANG_PARTNERS_ACCESS_KEY && process.env.COUPANG_PARTNERS_SECRET_KEY);
}

export function pickCoupangKeyword(parts: Array<string | undefined | null>) {
  const source = parts
    .map((part) => part?.trim())
    .filter(Boolean)
    .join(" ")
    .replace(/#[^\s#]+/g, "")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();

  if (!source) {
    return "";
  }

  return source.split(/\s+/).slice(0, 4).join(" ");
}

export async function createCoupangAffiliateBlock(keyword: string) {
  const normalizedKeyword = keyword.trim();

  if (!normalizedKeyword || !hasAnyCoupangLinkConfig()) {
    return "";
  }

  const searchUrl = createCoupangSearchUrl(normalizedKeyword);
  const affiliateUrl = hasCoupangPartnersConfig()
    ? (await createDeepLink(searchUrl)) || (await createDeepLinkWithBrowser(searchUrl, normalizedKeyword))
    : await createDeepLinkWithBrowser(searchUrl, normalizedKeyword);

  if (!affiliateUrl) {
    return "";
  }

  return [
    "",
    "쿠팡에서 관련 상품 찾아보기",
    `- ${normalizedKeyword}: ${affiliateUrl}`,
    "",
    DISCLOSURE
  ].join("\n");
}

function hasAnyCoupangLinkConfig() {
  return isCoupangPartnersEnabled() && (hasCoupangPartnersConfig() || hasCoupangLoginConfig());
}

function isCoupangPartnersEnabled() {
  return process.env.COUPANG_PARTNERS_ENABLED === "true";
}

function hasCoupangLoginConfig() {
  return Boolean(
    (process.env.COUPANG_PARTNERS_LOGIN_ID || process.env.COUPANG_LOGIN_ID || process.env.COUPANG_ID) &&
      (process.env.COUPANG_PARTNERS_LOGIN_PASSWORD ||
        process.env.COUPANG_LOGIN_PASSWORD ||
        process.env.COUPANG_PASSWORD)
  );
}

function createCoupangSearchUrl(keyword: string) {
  const url = new URL("https://www.coupang.com/np/search");
  url.searchParams.set("q", keyword);
  url.searchParams.set("channel", "user");
  return url.toString();
}

async function createDeepLink(coupangUrl: string) {
  const body = JSON.stringify({
    coupangUrls: [coupangUrl],
    subId: process.env.COUPANG_PARTNERS_SUB_ID?.trim() || undefined
  });
  const authorization = createAuthorization("POST", DEEPLINK_PATH);
  const response = await fetch(`${COUPANG_API_ORIGIN}${DEEPLINK_PATH}`, {
    method: "POST",
    headers: {
      Authorization: authorization,
      "Content-Type": "application/json"
    },
    body
  });

  if (!response.ok) {
    return "";
  }

  const payload = (await response.json()) as CoupangDeepLinkResponse;
  const first = payload.data?.[0];
  return first?.shortenUrl || first?.landingUrl || "";
}

async function createDeepLinkWithBrowser(coupangUrl: string, keyword: string) {
  const { createCoupangPartnersLinkWithBrowser } = await import("./coupang-partners-browser");
  return createCoupangPartnersLinkWithBrowser(coupangUrl, keyword).catch(() => "");
}

function createAuthorization(method: string, uri: string) {
  const accessKey = process.env.COUPANG_PARTNERS_ACCESS_KEY;
  const secretKey = process.env.COUPANG_PARTNERS_SECRET_KEY;

  if (!accessKey || !secretKey) {
    return "";
  }

  const signedDate = getSignedDate();
  const [path, query = ""] = uri.split("?");
  const message = `${signedDate}${method}${path}${query}`;
  const signature = crypto.createHmac("sha256", secretKey).update(message).digest("hex");

  return `CEA algorithm=HmacSHA256,access-key=${accessKey},signed-date=${signedDate},signature=${signature}`;
}

function getSignedDate() {
  const now = new Date();
  const year = String(now.getUTCFullYear()).slice(-2);
  const month = String(now.getUTCMonth() + 1).padStart(2, "0");
  const day = String(now.getUTCDate()).padStart(2, "0");
  const hour = String(now.getUTCHours()).padStart(2, "0");
  const minute = String(now.getUTCMinutes()).padStart(2, "0");
  const second = String(now.getUTCSeconds()).padStart(2, "0");

  return `${year}${month}${day}T${hour}${minute}${second}Z`;
}
