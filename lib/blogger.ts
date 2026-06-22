export type BloggerBlog = {
  id?: string;
  name?: string;
  description?: string;
  url?: string;
  posts?: {
    totalItems?: number;
    selfLink?: string;
  };
};

export type BloggerPost = {
  id?: string;
  blog?: { id?: string };
  title?: string;
  content?: string;
  url?: string;
  selfLink?: string;
  status?: string;
  labels?: string[];
  published?: string;
  updated?: string;
};

export async function resolveBloggerAccessToken() {
  const directAccessToken = process.env.BLOGGER_ACCESS_TOKEN?.trim();

  if (directAccessToken) {
    return directAccessToken;
  }

  const clientId = process.env.BLOGGER_CLIENT_ID?.trim();
  const clientSecret = process.env.BLOGGER_CLIENT_SECRET?.trim();
  const refreshToken = process.env.BLOGGER_REFRESH_TOKEN?.trim();

  if (!clientId || !clientSecret || !refreshToken) {
    return "";
  }

  const response = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({
      client_id: clientId,
      client_secret: clientSecret,
      refresh_token: refreshToken,
      grant_type: "refresh_token",
    }),
  });

  if (!response.ok) {
    return "";
  }

  const payload = (await response.json()) as { access_token?: string };
  return payload.access_token?.trim() ?? "";
}

export type BloggerAuthCheckResult =
  | {
      ok: true;
      status: number;
      blogs: BloggerBlog[];
      totalItems: number;
    }
  | {
      ok: false;
      status: number;
      error: string;
      details?: string;
    };

export async function checkBloggerAuth(accessToken: string): Promise<BloggerAuthCheckResult> {
  const response = await fetch("https://www.googleapis.com/blogger/v3/users/self/blogs?maxResults=20", {
    headers: {
      Authorization: `Bearer ${accessToken}`,
      Accept: "application/json",
    },
  });

  const text = await response.text();

  if (!response.ok) {
    return {
      ok: false,
      status: response.status,
      error: response.status === 401 ? "Unauthorized" : response.status === 403 ? "Forbidden" : "Blogger API request failed",
      details: text.slice(0, 500),
    };
  }

  const payload = safeJsonParse(text) as { items?: BloggerBlog[]; totalItems?: number } | null;

  return {
    ok: true,
    status: response.status,
    blogs: payload?.items ?? [],
    totalItems: payload?.totalItems ?? (payload?.items?.length ?? 0),
  };
}

export async function resolveBloggerBlogId(accessToken: string, requestedBlogId?: string) {
  const blogId = requestedBlogId?.trim();

  if (blogId) {
    return blogId;
  }

  const result = await checkBloggerAuth(accessToken);

  if (!result.ok) {
    throw new BloggerApiError(result.status, result.error, result.details);
  }

  const availableBlogs = result.blogs.filter((blog) => blog.id);

  if (availableBlogs.length === 0) {
    throw new BloggerApiError(404, "No Blogger blog is available for this account.");
  }

  if (availableBlogs.length > 1) {
    throw new BloggerApiError(400, "Multiple Blogger blogs are available. Specify blogId.");
  }

  return availableBlogs[0].id as string;
}

export async function insertBloggerPost(input: {
  accessToken: string;
  blogId: string;
  title: string;
  content: string;
  labels?: string[];
  publish: boolean;
}) {
  const endpoint = new URL(`https://www.googleapis.com/blogger/v3/blogs/${encodeURIComponent(input.blogId)}/posts/`);
  endpoint.searchParams.set("isDraft", input.publish ? "false" : "true");

  const response = await fetch(endpoint, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${input.accessToken}`,
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      kind: "blogger#post",
      blog: { id: input.blogId },
      title: input.title,
      content: input.content,
      labels: normalizeBloggerLabels(input.labels),
    }),
  });

  const responseText = await response.text();
  const payload = safeJsonParse(responseText) as BloggerPost | { error?: { message?: string } } | null;

  if (!response.ok) {
    const apiMessage = payload && "error" in payload ? payload.error?.message : undefined;
    throw new BloggerApiError(
      response.status,
      apiMessage || "Failed to write the Blogger post.",
      responseText.slice(0, 500),
    );
  }

  return payload as BloggerPost;
}

export function formatBloggerContent(content: string) {
  const trimmed = content.trim();

  if (/<(?:p|h[1-6]|ul|ol|figure|img|div|blockquote)\b/i.test(trimmed)) {
    return trimmed;
  }

  const blocks: string[] = [];
  let listItems: string[] = [];

  const flushList = () => {
    if (listItems.length === 0) return;
    blocks.push(`<ul>${listItems.map((item) => `<li>${formatInlineMarkdown(item)}</li>`).join("")}</ul>`);
    listItems = [];
  };

  for (const rawLine of trimmed.split(/\r?\n/)) {
    const line = rawLine.trim();

    if (!line) {
      flushList();
      continue;
    }

    const heading = line.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      flushList();
      const level = Math.min(heading[1].length + 1, 4);
      blocks.push(`<h${level}>${formatInlineMarkdown(heading[2])}</h${level}>`);
      continue;
    }

    const listItem = line.match(/^[-*]\s+(.+)$/);
    if (listItem) {
      listItems.push(listItem[1]);
      continue;
    }

    flushList();
    blocks.push(`<p>${formatInlineMarkdown(line)}</p>`);
  }

  flushList();
  return blocks.join("\n");
}

export function prependGoogleMap(content: string, address?: string, placeName?: string) {
  const exactAddress = address?.trim();
  if (!exactAddress) return content;

  const query = [placeName?.trim(), exactAddress].filter(Boolean).join(" ");
  const encodedQuery = encodeURIComponent(query);
  const mapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodedQuery}`;
  const embedUrl = `https://www.google.com/maps?q=${encodedQuery}&output=embed`;

  const location = `<section class="blogger-location" style="margin-bottom:32px"><h2>Location</h2><p><strong>Address:</strong> ${escapeHtml(exactAddress)}</p><p><a href="${mapsUrl}" target="_blank" rel="noopener">Open in Google Maps</a></p><iframe src="${embedUrl}" title="Google Map for ${escapeHtml(placeName?.trim() || exactAddress)}" width="100%" height="360" style="border:0" loading="lazy" referrerpolicy="no-referrer-when-downgrade" allowfullscreen></iframe></section>`;

  return `${location}\n${content}`;
}

export class BloggerApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly details?: string,
  ) {
    super(message);
    this.name = "BloggerApiError";
  }
}

export function normalizeBloggerLabels(labels?: string[]) {
  return [...new Set((labels ?? []).map((label) => label.replace(/^#/, "").trim()).filter(Boolean))].slice(0, 7);
}

function formatInlineMarkdown(text: string) {
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" rel="noopener">$1</a>');
}

function escapeHtml(text: string) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeJsonParse(text: string) {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}
