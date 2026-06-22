import { readFile, writeFile } from "node:fs/promises";

const articlePath = "generated-posts/restaurant/2026-06-22-udon-caden-hapjeong-english.html";
const metadataPath = "generated-posts/restaurant/2026-06-22-udon-caden-hapjeong-english.json";
const publishedPath = "C:/Users/kknuh/OneDrive/Desktop/블로그사진/260622우동카덴/published.json";

const [content, metadata, envText] = await Promise.all([
  readFile(articlePath, "utf8"),
  readFile(metadataPath, "utf8").then(JSON.parse),
  readFile(".env", "utf8"),
]);

const env = Object.fromEntries(
  envText
    .split(/\r?\n/)
    .filter((line) => line && !line.startsWith("#") && line.includes("="))
    .map((line) => {
      const separator = line.indexOf("=");
      return [line.slice(0, separator).trim(), line.slice(separator + 1).trim().replace(/^"|"$/g, "")];
    }),
);

for (const key of ["BLOGGER_CLIENT_ID", "BLOGGER_CLIENT_SECRET", "BLOGGER_REFRESH_TOKEN"]) {
  if (!env[key]) throw new Error(`Missing ${key} in .env`);
}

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
const tokenPayload = await tokenResponse.json();
if (!tokenResponse.ok || !tokenPayload.access_token) {
  throw new Error(`Blogger token refresh failed (${tokenResponse.status})`);
}

const blogId = env.BLOGGER_BLOG_ID || "1998720908140516209";
const response = await fetch(
  `https://www.googleapis.com/blogger/v3/blogs/${encodeURIComponent(blogId)}/posts/?isDraft=false`,
  {
    method: "POST",
    headers: {
      Authorization: `Bearer ${tokenPayload.access_token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      kind: "blogger#post",
      blog: { id: blogId },
      title: metadata.title,
      content,
      labels: metadata.labels,
    }),
  },
);
const payload = await response.json();
if (!response.ok) {
  throw new Error(`Blogger publish failed (${response.status}): ${JSON.stringify(payload)}`);
}

const result = {
  ok: true,
  blogId,
  postId: payload.id,
  title: payload.title,
  url: payload.url,
  status: payload.status,
  published: payload.published,
  labels: payload.labels,
  sourceUrl: metadata.sourceUrl,
  imageFolder: metadata.imageFolder,
};

await writeFile(publishedPath, `${JSON.stringify(result, null, 2)}\n`, "utf8");
console.log(JSON.stringify(result, null, 2));
