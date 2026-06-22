import { readFile } from "node:fs/promises";

const sourceHtml = await readFile("naver-224208221897.html", "utf8");
const articleTemplate = await readFile(
  "generated-posts/restaurant/2026-06-21-the-buffet-walkerhill-english.html",
  "utf8",
);

const imagePattern = /https:\/\/mblogthumb-phinf\.pstatic\.net\/[^"?]+\.(?:jpe?g|png|webp)(?:\?type=[^"&]+)?/gi;
const imageBases = [
  ...new Set(
    (sourceHtml.match(imagePattern) ?? []).map((url) =>
      url.replace(/&amp;/g, "&").replace(/\?type=.*$/, ""),
    ),
  ),
];

if (imageBases.length !== 57) {
  throw new Error(`Expected 57 source images, found ${imageBases.length}.`);
}

const photoBlock = (start, end, alt) =>
  imageBases
    .slice(start, end + 1)
    .map(
      (base, index) =>
        `<figure style="margin:24px 0;text-align:center"><img src="${base}?type=w966" alt="${alt} ${index + 1}" style="max-width:100%;height:auto" loading="lazy"></figure>`,
    )
    .join("\n");

const article = articleTemplate
  .replace("<!-- PHOTOS_0_5 -->", photoBlock(0, 5, "The Buffet at Vista Walkerhill Seoul"))
  .replace("<!-- PHOTOS_6_10 -->", photoBlock(6, 10, "Walkerhill buffet entrance, parking, and seating"))
  .replace("<!-- PHOTOS_11_16 -->", photoBlock(11, 16, "Sushi and seafood at The Buffet Walkerhill"))
  .replace("<!-- PHOTOS_17_23 -->", photoBlock(17, 23, "Snow crab, lobster, soup, and sashimi at Walkerhill"))
  .replace("<!-- PHOTOS_24_30 -->", photoBlock(24, 30, "Steak, lamb chops, and grilled fish at The Buffet"))
  .replace("<!-- PHOTOS_31_36 -->", photoBlock(31, 36, "Cold noodles and Korean dishes at Walkerhill buffet"))
  .replace("<!-- PHOTOS_37_42 -->", photoBlock(37, 42, "Pizza and pasta at The Buffet Walkerhill"))
  .replace("<!-- PHOTOS_43_48 -->", photoBlock(43, 48, "Desserts at The Buffet Walkerhill Seoul"))
  .replace("<!-- PHOTOS_49_56 -->", photoBlock(49, 56, "Dining room and anniversary lunch at Vista Walkerhill"));

const response = await fetch("http://127.0.0.1:3000/api/blogger/write", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    contentType: "RESTAURANT",
    title: "The Buffet Walkerhill Seoul Review: A Five-Star Hotel Buffet for an Anniversary",
    body: article,
    tags: [
      "The Buffet Walkerhill",
      "Vista Walkerhill Seoul",
      "Seoul Hotel Buffet",
      "Seoul Restaurants",
      "Luxury Buffet Seoul",
      "Gwangjin-gu Restaurants",
      "Seoul Anniversary Dinner",
      "Korean Buffet",
      "Seoul Food Guide",
      "Walkerhill Hotel",
    ],
    placeName: "The Buffet at Vista Walkerhill Seoul",
    address: "1F, Vista Walkerhill Seoul, 177 Walkerhill-ro, Gwangjin-gu, Seoul, South Korea",
    publish: true,
  }),
});

const payload = await response.json();

if (!response.ok) {
  throw new Error(`Blogger publish failed (${response.status}): ${JSON.stringify(payload)}`);
}

console.log(JSON.stringify(payload, null, 2));
