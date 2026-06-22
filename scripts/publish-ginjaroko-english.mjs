import { readFile } from "node:fs/promises";

const sourceResponse = await fetch("https://m.blog.naver.com/kknuhet/224287503923", {
  headers: { "User-Agent": "Mozilla/5.0" },
  signal: AbortSignal.timeout(30_000),
});

if (!sourceResponse.ok) {
  throw new Error(`Failed to read the Naver source post (${sourceResponse.status}).`);
}

const sourceHtml = await sourceResponse.text();
const articleTemplate = await readFile(
  "generated-posts/restaurant/2026-06-21-ginjaroko-munjeong-english.html",
  "utf8",
);
const imagePattern = /https:\/\/mblogthumb-phinf\.pstatic\.net\/[^"?]+\/KakaoTalk_20260516_183008526(?:_\d+)?\.jpg\?type=(?:w800|w400)/g;
const imageUrls = [...new Set(sourceHtml.match(imagePattern) ?? [])];

if (imageUrls.length !== 6) {
  throw new Error(`Expected 6 Naver post images, found ${imageUrls.length}.`);
}

const figure = (url, alt) =>
  `<figure style="margin:24px 0;text-align:center"><img src="${url}" alt="${alt}" style="max-width:100%;height:auto" loading="lazy"></figure>`;

const article = articleTemplate
  .replace(
    "<!-- INTERIOR_PHOTOS -->",
    [
      figure(imageUrls[0], "Counter seating inside Ginjaroko Munjeong in Seoul"),
      figure(imageUrls[1], "Open kitchen at Ginjaroko Munjeong Branch"),
      figure(imageUrls[2], "Ginjaroko Munjeong restaurant kitchen"),
    ].join("\n"),
  )
  .replace("<!-- TONKATSU_PHOTO -->", figure(imageUrls[3], "Korean tonkatsu with rich demiglace sauce, rice, and salad"))
  .replace("<!-- UDON_PHOTO -->", figure(imageUrls[4], "Beef udon sukiyaki at Ginjaroko Munjeong"))
  .replace("<!-- DETAIL_PHOTO -->", figure(imageUrls[5], "Interior detail at Ginjaroko Munjeong Branch"));

const envText = await readFile(".env", "utf8");
const env = Object.fromEntries(
  envText
    .split(/\r?\n/)
    .filter((line) => line && !line.startsWith("#") && line.includes("="))
    .map((line) => {
      const separator = line.indexOf("=");
      return [line.slice(0, separator).trim(), line.slice(separator + 1).trim().replace(/^"|"$/g, "")];
    }),
);
const tokenResponse = await fetch("https://oauth2.googleapis.com/token", {
  method: "POST",
  headers: { "Content-Type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({
    client_id: env.BLOGGER_CLIENT_ID,
    client_secret: env.BLOGGER_CLIENT_SECRET,
    refresh_token: env.BLOGGER_REFRESH_TOKEN,
    grant_type: "refresh_token",
  }),
});
const tokens = await tokenResponse.json();

if (!tokenResponse.ok || !tokens.access_token) {
  throw new Error(`Blogger token refresh failed (${tokenResponse.status}).`);
}

const blogId = "1998720908140516209";
const response = await fetch(`https://www.googleapis.com/blogger/v3/blogs/${blogId}/posts/?isDraft=false`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${tokens.access_token}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    kind: "blogger#post",
    blog: { id: blogId },
    title: "Ginjaroko Munjeong Review: Korean Tonkatsu with Demiglace Sauce in Seoul",
    content: article,
    labels: [
      "Seoul Food",
      "Seoul Restaurants",
      "Korean Food",
      "Korean Tonkatsu",
      "Tonkatsu",
      "Munjeong",
      "Songpa",
      "Seoul Travel",
      "Solo Dining Seoul",
      "Korea Food Guide",
    ],
  }),
});

const payload = await response.json();

if (!response.ok) {
  throw new Error(`Blogger publish failed (${response.status}): ${JSON.stringify(payload)}`);
}

console.log(JSON.stringify(payload, null, 2));
