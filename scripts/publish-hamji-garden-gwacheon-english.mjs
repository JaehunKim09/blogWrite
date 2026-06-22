import { readFile } from "node:fs/promises";

const article = await readFile(
  "generated-posts/restaurant/2026-06-22-hamji-garden-gwacheon-english.html",
  "utf8",
);

const response = await fetch("http://127.0.0.1:3000/api/blogger/write", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    contentType: "RESTAURANT",
    title: "Hamji Garden Gwacheon Review: Osam Bulgogi Near Seoul Racecourse Park",
    body: article,
    tags: [
      "Hamji Garden",
      "Gwacheon Restaurants",
      "Osam Bulgogi",
      "Seoul Racecourse Park",
      "LetsRun Park Seoul",
      "Korean BBQ",
      "Gwacheon Food",
      "Korean Restaurant Review",
      "Group Dining Korea",
      "Restaurants with Parking",
    ],
    placeName: "Hamji Garden",
    address: "39 Maldure-ro, Gwacheon-si, Gyeonggi-do, South Korea",
    publish: true,
  }),
});

const payload = await response.json();

if (!response.ok) {
  throw new Error(`Blogger publish failed (${response.status}): ${JSON.stringify(payload)}`);
}

console.log(JSON.stringify(payload, null, 2));
