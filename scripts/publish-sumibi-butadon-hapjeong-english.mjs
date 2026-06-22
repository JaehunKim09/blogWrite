import { readFile } from "node:fs/promises";

const imageBases = (await readFile("image-urls-224177833867.txt", "utf8"))
  .split(/\r?\n/)
  .map((url) => url.trim())
  .filter(Boolean);

if (imageBases.length !== 13) {
  throw new Error(`Expected 13 source images, found ${imageBases.length}.`);
}

const template = await readFile(
  "generated-posts/restaurant/2026-06-22-sumibi-butadon-hapjeong-english.html",
  "utf8",
);

const photoBlock = (start, end, alt) =>
  imageBases
    .slice(start, end + 1)
    .map(
      (base, index) =>
        `<figure style="margin:24px 0;text-align:center"><img src="${base}?type=w966" alt="${alt} ${index + 1}" style="max-width:100%;height:auto" loading="lazy"></figure>`,
    )
    .join("\n");

const article = template
  .replace("<!-- PHOTO_0 -->", photoBlock(0, 0, "Sumibi Butadon Hapjeong restaurant review"))
  .replace("<!-- PHOTOS_1_5 -->", photoBlock(1, 5, "Sumibi Butadon Hapjeong interior and seating"))
  .replace("<!-- PHOTO_6 -->", photoBlock(6, 6, "Ordering kiosk and menu at Sumibi Butadon Hapjeong"))
  .replace("<!-- PHOTO_7 -->", photoBlock(7, 7, "Mazesoba and sumibi butadon in Hapjeong"))
  .replace("<!-- PHOTOS_8_10 -->", photoBlock(8, 10, "Charcoal-grilled pork rice bowl and mazesoba"))
  .replace("<!-- PHOTOS_11_12 -->", photoBlock(11, 12, "Rayu chili oil and kelp vinegar serving tips"));

const response = await fetch("http://127.0.0.1:3000/api/blogger/write", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    contentType: "RESTAURANT",
    title: "Sumibi Butadon Hapjeong Review: Great-Value Butadon and Mazesoba in Seoul",
    body: article,
    tags: [
      "Sumibi Butadon",
      "Hapjeong Restaurants",
      "Seoul Food",
      "Butadon Seoul",
      "Mazesoba Seoul",
      "Mapo Restaurants",
      "Affordable Seoul Restaurants",
      "Solo Dining Seoul",
      "Seoul Date Restaurants",
      "Korean Food Blog",
    ],
    placeName: "Sumibi Butadon Hapjeong",
    address: "1F, 34 Dongmak-ro, Mapo-gu, Seoul, South Korea",
    publish: true,
  }),
});

const payload = await response.json();

if (!response.ok) {
  throw new Error(`Blogger publish failed (${response.status}): ${JSON.stringify(payload)}`);
}

console.log(JSON.stringify(payload, null, 2));
