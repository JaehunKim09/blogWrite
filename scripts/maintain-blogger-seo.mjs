import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";

const BLOG_ID = "1998720908140516209";
const EXPECTED_BLOG_URL = "https://hunystyload.blogspot.com/";
const API_ROOT = "https://www.googleapis.com/blogger/v3";
const BACKUP_ROOT = path.resolve(".blogger-backups");
const command = process.argv[2] ?? "audit";

const PAGE_DEFINITIONS = [
  {
    key: "directory",
    title: "Restaurant Review Directory",
    buildContent: ({ posts }) => buildDirectoryPage(posts),
  },
  {
    key: "about",
    title: "About Honesty Road",
    buildContent: () => `
<p><strong>Honesty Road</strong> is a personal English-language guide to restaurants and cafes in Seoul and other parts of Korea. The goal is to help readers understand what a place is like before visiting, with practical notes about food, location, prices at the time of the visit, parking, and the overall experience.</p>
<h2>What You Can Expect</h2>
<ul>
  <li>Restaurant and cafe reviews based on visits recorded by the author.</li>
  <li>Visit-time menu and price details, clearly separated from current information when necessary.</li>
  <li>Original food and venue photos when they are available.</li>
  <li>Practical dining notes for residents and travelers in Korea.</li>
</ul>
<h2>Important Date Note</h2>
<p>Restaurant prices, menus, opening hours, parking policies, and promotions can change. Each article should be read together with its stated visit date, and readers should confirm time-sensitive details with the restaurant before traveling.</p>
<h2>Explore the Site</h2>
<p>Browse the <a href="{{directoryUrl}}">Restaurant Review Directory</a>, read the <a href="{{editorialUrl}}">Editorial Policy &amp; Corrections</a>, or review the <a href="{{privacyUrl}}">Privacy &amp; Analytics notice</a>.</p>
`.trim(),
  },
  {
    key: "editorial",
    title: "Editorial Policy & Corrections",
    buildContent: () => `
<p>Honesty Road aims to publish useful, experience-based restaurant information in natural English. Reviews preserve the substance of the author's original visit while organizing it for readers looking for practical dining information in Korea.</p>
<h2>How Reviews Are Prepared</h2>
<ul>
  <li>Firsthand observations are distinguished from information that may change after the visit.</li>
  <li>Prices, menus, promotions, parking details, and opening hours are presented as visit-time information unless a current source has been checked.</li>
  <li>Unconfirmed details are not presented as facts.</li>
  <li>Photos and descriptions are kept connected to the restaurant actually reviewed.</li>
</ul>
<h2>Corrections</h2>
<p>If you find an incorrect restaurant name, location, menu detail, or broken link, please leave a comment on the relevant article and identify the item that needs correction. Do not include private personal information in a public comment.</p>
<p>For more about the site, see <a href="{{aboutUrl}}">About Honesty Road</a>.</p>
`.trim(),
  },
  {
    key: "privacy",
    title: "Privacy & Analytics",
    buildContent: () => `
<p><strong>Last updated: September 2, 2026</strong></p>
<p>Honesty Road is hosted on Blogger, a Google service. The site uses Google Analytics 4 with measurement ID <code>G-NJ8C5BQ1MC</code> to understand aggregate activity such as page views, general traffic sources, device categories, and approximate geographic regions.</p>
<h2>Google Services</h2>
<p>Blogger and Google Analytics may use cookies or similar technologies as part of providing the site and measuring visits. Google processes information according to its own policies. You can review <a href="https://policies.google.com/privacy" rel="noopener" target="_blank">Google's Privacy Policy</a> and learn about the <a href="https://tools.google.com/dlpage/gaoptout" rel="noopener" target="_blank">Google Analytics opt-out browser add-on</a>.</p>
<h2>Comments and Personal Information</h2>
<p>This site does not provide a separate user account system or contact form. If you leave a Blogger comment, Google and Blogger handle that interaction under their applicable settings and policies. Avoid posting private personal information in public comments.</p>
<h2>Questions and Corrections</h2>
<p>For a content correction, leave a comment on the relevant article. See the <a href="{{editorialUrl}}">Editorial Policy &amp; Corrections</a> for more information.</p>
`.trim(),
  },
];

function loadEnv(source) {
  return Object.fromEntries(
    source
      .split(/\r?\n/)
      .map((line) => line.match(/^\s*([^#=]+)=(.*)$/))
      .filter(Boolean)
      .map((match) => [match[1].trim(), match[2].trim().replace(/^['"]|['"]$/g, "")]),
  );
}

async function resolveAccessToken() {
  const env = loadEnv(await readFile(path.resolve(".env"), "utf8"));
  if (env.BLOGGER_ACCESS_TOKEN) return env.BLOGGER_ACCESS_TOKEN;

  const required = ["BLOGGER_CLIENT_ID", "BLOGGER_CLIENT_SECRET", "BLOGGER_REFRESH_TOKEN"];
  const missing = required.filter((name) => !env[name]);
  if (missing.length) throw new Error(`Missing Blogger OAuth values: ${missing.join(", ")}`);

  const response = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      client_id: env.BLOGGER_CLIENT_ID,
      client_secret: env.BLOGGER_CLIENT_SECRET,
      refresh_token: env.BLOGGER_REFRESH_TOKEN,
      grant_type: "refresh_token",
    }),
  });
  const payload = await response.json();
  if (!response.ok || !payload.access_token) {
    throw new Error(`Blogger OAuth refresh failed with HTTP ${response.status}`);
  }
  return payload.access_token;
}

async function apiRequest(accessToken, resourcePath, options = {}) {
  const response = await fetch(`${API_ROOT}${resourcePath}`, {
    ...options,
    headers: {
      Authorization: `Bearer ${accessToken}`,
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  const text = await response.text();
  const payload = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const message = payload?.error?.message ?? text.slice(0, 300);
    throw new Error(`Blogger API ${options.method ?? "GET"} ${resourcePath} failed (${response.status}): ${message}`);
  }
  return payload;
}

async function listAll(accessToken, resource, extra = {}) {
  const items = [];
  let pageToken = "";
  do {
    const query = new URLSearchParams({ maxResults: "500", fetchBodies: "true", ...extra });
    if (pageToken) query.set("pageToken", pageToken);
    const payload = await apiRequest(accessToken, `/blogs/${BLOG_ID}/${resource}?${query}`);
    items.push(...(payload.items ?? []));
    pageToken = payload.nextPageToken ?? "";
  } while (pageToken);
  return items;
}

async function loadState(accessToken) {
  const [blog, posts, pages] = await Promise.all([
    apiRequest(accessToken, `/blogs/${BLOG_ID}`),
    listAll(accessToken, "posts", { status: "live" }),
    listAll(accessToken, "pages", { status: "live" }),
  ]);
  if (blog.url !== EXPECTED_BLOG_URL) {
    throw new Error(`Refusing to modify unexpected blog URL: ${blog.url}`);
  }
  return { blog, posts, pages };
}

function timestamp() {
  return new Date().toISOString().replace(/[:.]/g, "-");
}

async function backupState(state) {
  const directory = path.join(BACKUP_ROOT, timestamp());
  await mkdir(directory, { recursive: true });
  await Promise.all([
    writeFile(path.join(directory, "blog.json"), `${JSON.stringify(state.blog, null, 2)}\n`, "utf8"),
    writeFile(path.join(directory, "posts.json"), `${JSON.stringify(state.posts, null, 2)}\n`, "utf8"),
    writeFile(path.join(directory, "pages.json"), `${JSON.stringify(state.pages, null, 2)}\n`, "utf8"),
  ]);
  return directory;
}

function decodeEntities(value) {
  const named = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " " };
  return value.replace(/&(#x?[0-9a-f]+|[a-z]+);/gi, (_, entity) => {
    if (entity[0] === "#") {
      const hex = entity[1]?.toLowerCase() === "x";
      const number = Number.parseInt(entity.slice(hex ? 2 : 1), hex ? 16 : 10);
      return Number.isFinite(number) ? String.fromCodePoint(number) : " ";
    }
    return named[entity.toLowerCase()] ?? " ";
  });
}

function toPlainText(html) {
  return decodeEntities(
    html
      .replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1>/gi, " ")
      .replace(/<br\s*\/?>/gi, " ")
      .replace(/<[^>]+>/g, " "),
  )
    .replace(/\s+/g, " ")
    .trim();
}

function naturalizeMigrationLanguage(value) {
  return value
    .replace(/This (?:short |source-limited )?English migration is based on/gi, "This review is based on")
    .replace(/This is a source-limited English migration of/gi, "This review is based on")
    .replace(/This English migration is based on/gi, "This review is based on")
    .replace(/This English migration comes from/gi, "This review comes from")
    .replace(/This migrated review is based on/gi, "This review is based on")
    .replace(/This migrated review comes from/gi, "This review comes from")
    .replace(/This English migration/gi, "This English review")
    .replace(/This migrated review/gi, "This review");
}

function trimDescription(value, maxLength = 150) {
  const normalized = value.replace(/\s+/g, " ").trim();
  if (normalized.length <= maxLength) return /[.!?]$/.test(normalized) ? normalized : `${normalized}.`;
  const firstSentence = normalized.match(/^.{70,149}?[.!?](?=\s|$)/)?.[0];
  if (firstSentence) return firstSentence;
  const candidate = normalized
    .slice(0, maxLength - 1)
    .replace(/\s+\S*$/, "")
    .replace(/\s+(?:a|an|the|of|to|for|with|on|in|at|and|or|based)$/i, "")
    .replace(/[,:;\s]+$/, "");
  return `${candidate}.`;
}

function buildSearchDescription(post) {
  const paragraphs = [...post.content.matchAll(/<p\b[^>]*>([\s\S]*?)<\/p>/gi)]
    .map((match) => naturalizeMigrationLanguage(toPlainText(match[1])))
    .filter((text) => text.length >= 60 && !text.startsWith("#") && !/^related (reading|posts)/i.test(text));
  const opening = paragraphs[0] ?? `Read an English restaurant review of ${post.title}, with visit-time details and practical dining notes for Korea.`;
  return trimDescription(opening);
}

function removeTrailingHashtagParagraphs(content) {
  const pattern = /\s*<p\b[^>]*>\s*(?:#[\p{L}\p{N}_-]+(?:\s|&nbsp;|<br\s*\/?>)*){2,}<\/p>\s*$/iu;
  let result = content;
  while (pattern.test(result)) result = result.replace(pattern, "");
  return result.trim();
}

function cleanPostContent(content) {
  return removeTrailingHashtagParagraphs(naturalizeMigrationLanguage(content));
}

function classifyPost(post) {
  const haystack = `${post.title} ${(post.labels ?? []).join(" ")}`.toLowerCase();
  const groups = [
    ["Songpa & Jamsil", /songpa|jamsil|songridan|bangi|garden five/],
    ["Gangnam, Seocho & Banpo", /gangnam|seocho|banpo|apgujeong|sinsa/],
    ["Mapo, Hapjeong & Hongdae", /mapo|hapjeong|hongdae|yeonnam/],
    ["Jongno, Euljiro & Central Seoul", /jongno|euljiro|myeongdong|hyehwa|gwanghwamun/],
    ["Seongnam, Bundang & Pangyo", /seongnam|bundang|pangyo|moran/],
    ["Gwacheon", /gwacheon/],
    ["Other Seoul Restaurants", /seoul/],
  ];
  return groups.find(([, pattern]) => pattern.test(haystack))?.[0] ?? "Other Korea Restaurants";
}

function escapeHtml(value) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function buildDirectoryPage(posts) {
  const groups = new Map();
  const uniquePosts = [...new Map(
    posts
      .filter((post) => !/blogger api/i.test(post.title) && !/\/blog-post\.html$/i.test(post.url))
      .sort((a, b) => new Date(b.published) - new Date(a.published))
      .map((post) => [post.url, post]),
  ).values()];
  for (const post of uniquePosts) {
    const group = classifyPost(post);
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(post);
  }
  const preferredOrder = [
    "Songpa & Jamsil",
    "Gangnam, Seocho & Banpo",
    "Mapo, Hapjeong & Hongdae",
    "Jongno, Euljiro & Central Seoul",
    "Seongnam, Bundang & Pangyo",
    "Gwacheon",
    "Other Seoul Restaurants",
    "Other Korea Restaurants",
  ];
  const sections = preferredOrder
    .filter((group) => groups.has(group))
    .map((group) => {
      const links = groups
        .get(group)
        .sort((a, b) => a.title.localeCompare(b.title, "en"))
        .map((post) => `<li><a href="${escapeHtml(post.url)}">${escapeHtml(post.title)}</a></li>`)
        .join("\n");
      return `<h2>${escapeHtml(group)}</h2>\n<ul>\n${links}\n</ul>`;
    })
    .join("\n");
  return `<p>Use this directory to browse Honesty Road restaurant and cafe reviews by area. Prices, menus, parking policies, and opening hours may have changed since the visit date shown in each article.</p>\n${sections}`;
}

function audit(state) {
  const metaCount = state.posts.filter((post) => post.customMetaData?.trim()).length;
  const migrationPosts = state.posts
    .filter((post) => /English migration|migrated review/i.test(post.content))
    .map((post) => ({
      title: post.title,
      phrases: [...new Set(post.content.match(/.{0,35}(?:English migration|migrated review).{0,55}/gi) ?? [])],
    }));
  const hashtagCount = state.posts.filter((post) => /<p\b[^>]*>\s*(?:#[\p{L}\p{N}_-]+\s*){2,}<\/p>\s*$/iu.test(post.content)).length;
  const siteLinkCount = state.posts.filter((post) => post.content.includes('class="honesty-road-site-links"')).length;
  const postsByUrl = new Map();
  for (const post of state.posts) {
    if (!postsByUrl.has(post.url)) postsByUrl.set(post.url, []);
    postsByUrl.get(post.url).push(post);
  }
  const duplicateUrls = [...postsByUrl.entries()]
    .filter(([, posts]) => posts.length > 1)
    .map(([url, posts]) => ({ url, posts: posts.map((post) => ({ id: post.id, title: post.title, published: post.published })) }));
  return {
    blog: { id: state.blog.id, name: state.blog.name, description: state.blog.description ?? "", url: state.blog.url },
    posts: state.posts.length,
    pages: state.pages.map((page) => ({ id: page.id, title: page.title, url: page.url, status: page.status })),
    postsWithSearchDescription: metaCount,
    postsWithMigrationLanguage: migrationPosts.length,
    migrationPosts,
    postsWithTrailingHashtags: hashtagCount,
    postsWithSiteNavigation: siteLinkCount,
    duplicateUrls,
  };
}

async function upsertPages(accessToken, state) {
  const pagesByKey = {};
  for (const definition of PAGE_DEFINITIONS) {
    const existing = state.pages.find((page) => page.title.trim().toLowerCase() === definition.title.toLowerCase());
    if (existing) pagesByKey[definition.key] = existing;
  }

  for (const definition of PAGE_DEFINITIONS) {
    if (pagesByKey[definition.key]) continue;
    const created = await apiRequest(accessToken, `/blogs/${BLOG_ID}/pages`, {
      method: "POST",
      body: JSON.stringify({ kind: "blogger#page", blog: { id: BLOG_ID }, title: definition.title, content: "Preparing this page." }),
    });
    pagesByKey[definition.key] = created;
  }

  const tokens = Object.fromEntries(Object.entries(pagesByKey).map(([key, page]) => [`{{${key}Url}}`, page.url]));
  for (const definition of PAGE_DEFINITIONS) {
    const page = pagesByKey[definition.key];
    let content = definition.buildContent({ posts: state.posts });
    for (const [token, url] of Object.entries(tokens)) content = content.replaceAll(token, url);
    const updated = await apiRequest(accessToken, `/blogs/${BLOG_ID}/pages/${page.id}`, {
      method: "PATCH",
      body: JSON.stringify({ title: definition.title, content }),
    });
    pagesByKey[definition.key] = updated;
  }
  return pagesByKey;
}

function appendSiteLinks(content, pagesByKey) {
  if (content.includes('class="honesty-road-site-links"')) return content;
  const block = `<hr><p class="honesty-road-site-links"><strong>Explore Honesty Road:</strong> <a href="${pagesByKey.directory.url}">Restaurant Review Directory</a> · <a href="${pagesByKey.about.url}">About</a> · <a href="${pagesByKey.editorial.url}">Editorial Policy &amp; Corrections</a> · <a href="${pagesByKey.privacy.url}">Privacy &amp; Analytics</a></p>`;
  return `${content.trim()}\n${block}`;
}

async function publicHtml(url) {
  const response = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0 HonestyRoadMaintenance/1.0" } });
  if (!response.ok) throw new Error(`Public verification failed for ${url}: HTTP ${response.status}`);
  return response.text();
}

async function testSearchDescription(accessToken, post) {
  const description = buildSearchDescription(post);
  await apiRequest(accessToken, `/blogs/${BLOG_ID}/posts/${post.id}`, {
    method: "PATCH",
    body: JSON.stringify({ customMetaData: description }),
  });
  const refreshed = await apiRequest(accessToken, `/blogs/${BLOG_ID}/posts/${post.id}`);
  const html = await publicHtml(post.url);
  const hasPublicMeta = /<meta\b(?=[^>]*\bname=['"]description['"])(?=[^>]*\bcontent=['"][^'"]+['"])[^>]*>/i.test(html);
  return { description, apiStored: refreshed.customMetaData === description, hasPublicMeta };
}

async function applyChanges(accessToken, initialState) {
  const backupDirectory = await backupState(initialState);
  const pagesByKey = await upsertPages(accessToken, initialState);
  const latestPost = [...initialState.posts].sort((a, b) => new Date(b.published) - new Date(a.published))[0];
  const metaTest = await testSearchDescription(accessToken, latestPost);
  const updatedPosts = [];

  for (const post of initialState.posts) {
    const cleaned = appendSiteLinks(cleanPostContent(post.content), pagesByKey);
    const patch = {};
    if (cleaned !== post.content) patch.content = cleaned;
    if (metaTest.apiStored && metaTest.hasPublicMeta) patch.customMetaData = buildSearchDescription(post);
    if (!Object.keys(patch).length) continue;
    const updated = await apiRequest(accessToken, `/blogs/${BLOG_ID}/posts/${post.id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
    updatedPosts.push({ id: updated.id, title: updated.title, url: updated.url, fields: Object.keys(patch) });
  }

  const result = { backupDirectory, pages: pagesByKey, metaTest, updatedPosts };
  await writeFile(path.join(backupDirectory, "apply-result.json"), `${JSON.stringify(result, null, 2)}\n`, "utf8");
  return result;
}

async function verify(accessToken) {
  const state = await loadState(accessToken);
  const pageChecks = await Promise.all(
    state.pages.map(async (page) => {
      const html = await publicHtml(page.url);
      return { title: page.title, url: page.url, status: 200, titleVisible: html.includes(page.title) };
    }),
  );
  const postChecks = await Promise.all(
    state.posts.slice(0, 10).map(async (post) => {
      const html = await publicHtml(post.url);
      return { title: post.title, url: post.url, hasSiteLinks: html.includes("honesty-road-site-links") };
    }),
  );
  const home = await publicHtml(EXPECTED_BLOG_URL);
  return { audit: audit(state), pageChecks, postChecks, pagesLinkedFromHome: state.pages.filter((page) => home.includes(page.url)).map((page) => page.title) };
}

const accessToken = await resolveAccessToken();
const state = await loadState(accessToken);

if (command === "audit") {
  console.log(JSON.stringify(audit(state), null, 2));
} else if (command === "apply") {
  console.log(JSON.stringify(await applyChanges(accessToken, state), null, 2));
} else if (command === "verify") {
  console.log(JSON.stringify(await verify(accessToken), null, 2));
} else {
  throw new Error("Usage: npm run blogger:seo -- audit|apply|verify");
}
