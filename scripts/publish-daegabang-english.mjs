import { readFile } from "node:fs/promises";

const sourceResponse = await fetch("https://m.blog.naver.com/kknuhet/224321369139");

if (!sourceResponse.ok) {
  throw new Error(`Failed to read the Naver source post (${sourceResponse.status}).`);
}

const sourceHtml = await sourceResponse.text();
const articleTemplate = await readFile(
  "generated-posts/restaurant/2026-06-21-daegabang-english.html",
  "utf8",
);

const imagePattern = /https:\/\/mblogthumb-phinf\.pstatic\.net\/[^"?]+\/KakaoTalk_20260620_004745293(?:_\d+)?\.jpg\?type=w800/g;
const imageUrls = [...new Set(sourceHtml.match(imagePattern) ?? [])];

if (imageUrls.length !== 16) {
  throw new Error(`Expected 16 Naver post images, found ${imageUrls.length}.`);
}

const photoBlock = (start, end, alt) =>
  imageUrls
    .slice(start, end + 1)
    .map(
      (url, index) =>
        `<figure style="margin:24px 0;text-align:center"><img src="${url}" alt="${alt} ${index + 1}" style="max-width:100%;height:auto" loading="lazy"></figure>`,
    )
    .join("\n");

const article = articleTemplate
  .replace("<!-- PHOTOS_0_4 -->", photoBlock(0, 4, "Daegabang menu and restaurant"))
  .replace("<!-- PHOTOS_5_7 -->", photoBlock(5, 7, "Daegabang entrance and interior"))
  .replace("<!-- PHOTOS_8_10 -->", photoBlock(8, 10, "Food at Daegabang"))
  .replace("<!-- PHOTOS_11_12 -->", photoBlock(11, 12, "Daega-tangmyeon seafood noodle soup"))
  .replace("<!-- PHOTOS_13_15 -->", photoBlock(13, 15, "Daegabang sweet and sour pork and cold noodles"));

const response = await fetch("http://127.0.0.1:3000/api/blogger/write", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    contentType: "RESTAURANT",
    title: "Daegabang Near Seonjeongneung Station: Sweet and Sour Pork & Seafood Noodle Soup Review",
    body: article,
    tags: [
      "Daegabang",
      "Seonjeongneung Station",
      "Seoul Restaurants",
      "Korean Chinese Food",
      "Tangsuyuk",
      "Gangnam Food",
    ],
    publish: true,
  }),
});

const payload = await response.json();

if (!response.ok) {
  throw new Error(`Blogger publish failed (${response.status}): ${JSON.stringify(payload)}`);
}

console.log(JSON.stringify(payload, null, 2));
