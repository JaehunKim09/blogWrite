import { NextResponse } from "next/server";
import { XMLParser } from "fast-xml-parser";

export const runtime = "nodejs";

type AnalyzeRequest = {
  blogId?: string;
  urls?: string[];
};

type RssItem = {
  title?: string;
  description?: string;
  link?: string;
};

type PostSample = {
  title: string;
  text: string;
  url: string;
};

const parser = new XMLParser({
  ignoreAttributes: false,
  processEntities: true
});

function asArray<T>(value: T | T[] | undefined): T[] {
  if (!value) return [];
  return Array.isArray(value) ? value : [value];
}

function decodeHtml(value: string) {
  return value
    .replace(/&#(\d+);/g, (_, code) => String.fromCharCode(Number(code)))
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">");
}

function stripHtml(value: string) {
  return decodeHtml(value)
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function extractNaverBodyText(html: string) {
  const bodyStart = html.indexOf("se-main-container");
  const bodyHtml = bodyStart >= 0 ? html.slice(bodyStart) : html;
  const paragraphPattern = /<p[^>]+class=["'][^"']*se-text-paragraph[^"']*["'][^>]*>([\s\S]*?)<\/p>/gi;
  const paragraphs: string[] = [];
  let match: RegExpExecArray | null;

  while ((match = paragraphPattern.exec(bodyHtml)) !== null) {
    const text = stripHtml(match[1]);

    if (text) {
      paragraphs.push(text);
    }
  }

  if (paragraphs.length) {
    return paragraphs.join("\n").replace(/\n{3,}/g, "\n\n").trim();
  }

  return stripHtml(bodyHtml);
}

function extractMeta(html: string, property: string) {
  const pattern = new RegExp(
    `<meta[^>]+(?:property|name)=["']${property}["'][^>]+content=["']([^"']+)["'][^>]*>`,
    "i"
  );
  return decodeHtml(html.match(pattern)?.[1] ?? "").trim();
}

function parseNaverPostUrl(rawUrl: string) {
  const url = new URL(rawUrl);
  const parts = url.pathname.split("/").filter(Boolean);
  const queryBlogId = url.searchParams.get("blogId");
  const queryLogNo = url.searchParams.get("logNo");

  if (queryBlogId && queryLogNo) {
    return { blogId: queryBlogId, logNo: queryLogNo };
  }

  if (parts.length >= 2 && /^\d+$/.test(parts[1])) {
    return { blogId: parts[0], logNo: parts[1] };
  }

  return null;
}

async function fetchText(url: string) {
  const response = await fetch(url, {
    headers: { "User-Agent": "Mozilla/5.0" },
    cache: "no-store"
  });

  if (!response.ok) {
    throw new Error(`Could not read ${url}`);
  }

  return response.text();
}

async function fetchNaverPost(rawUrl: string): Promise<PostSample> {
  const parsed = parseNaverPostUrl(rawUrl);
  const targetUrl = parsed
    ? `https://m.blog.naver.com/${encodeURIComponent(parsed.blogId)}/${encodeURIComponent(
        parsed.logNo
      )}`
    : rawUrl;
  const html = await fetchText(targetUrl);
  const title =
    extractMeta(html, "og:title") ||
    stripHtml(html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] ?? "Untitled");
  const bodyText = extractNaverBodyText(html);

  return {
    title: stripHtml(title).replace(/:\s*네이버 블로그$/, ""),
    text: bodyText.slice(0, 6000),
    url: targetUrl
  };
}

function localStyleGuideFromPosts(samples: PostSample[]) {
  const titles = samples.map((sample) => sample.title).filter(Boolean);
  const averageLength =
    samples.reduce((sum, sample) => sum + sample.text.length, 0) / Math.max(samples.length, 1);

  return [
    `기준 글 제목: ${titles.join(" / ") || "확인 불가"}`,
    `본문 샘플 평균 길이: 약 ${Math.round(averageLength)}자`,
    "작성 지침: 기준 글의 문장 호흡, 문단 나누기, 소제목 방식, 마무리 톤을 우선 따라 작성한다.",
    "주의: 원문 문장을 복사하지 말고 새 주제에 맞게 말투와 형식만 참고한다."
  ].join("\n");
}

function localStyleGuideFromRss(items: RssItem[]) {
  const titles = items.map((item) => item.title).filter(Boolean).slice(0, 6);
  const descriptions = items
    .map((item) => stripHtml(item.description ?? ""))
    .filter(Boolean)
    .slice(0, 6);
  const averageLength =
    descriptions.reduce((sum, text) => sum + text.length, 0) / Math.max(descriptions.length, 1);

  return [
    `최근 글 제목 패턴: ${titles.join(" / ") || "확인 불가"}`,
    `최근 글 요약 평균 길이: 약 ${Math.round(averageLength)}자`,
    "작성 지침: 기존 글의 제목 표현과 문단 호흡을 참고해 블로그형 문장으로 작성한다."
  ].join("\n");
}

function extractOutputText(response: unknown): string {
  if (
    typeof response === "object" &&
    response !== null &&
    "output_text" in response &&
    typeof response.output_text === "string"
  ) {
    return response.output_text.trim();
  }

  if (typeof response !== "object" || response === null || !("output" in response)) {
    return "";
  }

  const output = response.output;

  if (!Array.isArray(output)) {
    return "";
  }

  const chunks: string[] = [];

  for (const item of output) {
    if (typeof item !== "object" || item === null || !("content" in item)) {
      continue;
    }

    const content = item.content;

    if (!Array.isArray(content)) {
      continue;
    }

    for (const part of content) {
      if (
        typeof part === "object" &&
        part !== null &&
        "text" in part &&
        typeof part.text === "string"
      ) {
        chunks.push(part.text);
      }
    }
  }

  return chunks.join("\n").trim();
}

async function analyzeSamples(samples: PostSample[]) {
  const sampleText = samples
    .map(
      (sample, index) =>
        `Post ${index + 1}\nURL: ${sample.url}\nTitle: ${sample.title}\nText excerpt:\n${sample.text.slice(
          0,
          4000
        )}`
    )
    .join("\n\n");

  if (!process.env.OPENAI_API_KEY) {
    return localStyleGuideFromPosts(samples);
  }

  const aiResponse = await fetch("https://api.openai.com/v1/responses", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      model: process.env.OPENAI_MODEL || "gpt-5-mini",
      instructions:
        "You analyze Korean Naver Blog writing style from user-provided posts. Return a strict Korean style guide for generating new posts in the same author's style. Include title patterns, opening style, sentence endings, paragraph rhythm, heading markers, spacing, emotional tone, formatting habits, closing patterns, and explicit do/don't rules. Make the guide concrete enough that the next writer avoids generic informational article structure. Do not copy original sentences.",
      input: sampleText,
      max_output_tokens: 1800
    })
  });

  if (!aiResponse.ok) {
    const errorText = await aiResponse.text();
    throw new Error(`Style analysis failed: ${errorText.slice(0, 240)}`);
  }

  const data = await aiResponse.json();
  return extractOutputText(data) || localStyleGuideFromPosts(samples);
}

export async function POST(request: Request) {
  const body = (await request.json()) as AnalyzeRequest;
  const urls = body.urls?.map((url) => url.trim()).filter(Boolean) ?? [];

  if (urls.length) {
    try {
      const samples = await Promise.all(urls.slice(0, 5).map((url) => fetchNaverPost(url)));
      const styleGuide = await analyzeSamples(samples);

      return NextResponse.json({
        styleGuide,
        postCount: samples.length,
        source: process.env.OPENAI_API_KEY ? "openai" : "url"
      });
    } catch (error) {
      return NextResponse.json(
        {
          error:
            error instanceof Error
              ? error.message
              : "기존 글 URL을 읽어서 스타일을 분석하지 못했습니다."
        },
        { status: 502 }
      );
    }
  }

  const blogId = body.blogId?.trim();

  if (!blogId) {
    return NextResponse.json(
      { error: "네이버 블로그 ID 또는 기존 글 URL을 입력해 주세요." },
      { status: 400 }
    );
  }

  const rssUrl = `https://rss.blog.naver.com/${encodeURIComponent(blogId)}.xml`;
  const rssResponse = await fetch(rssUrl, {
    headers: { "User-Agent": "Mozilla/5.0" },
    cache: "no-store"
  });

  if (!rssResponse.ok) {
    return NextResponse.json(
      { error: "네이버 블로그 RSS를 읽지 못했습니다. 블로그 ID와 공개 설정을 확인해 주세요." },
      { status: 502 }
    );
  }

  const xml = await rssResponse.text();
  const parsed = parser.parse(xml) as {
    rss?: { channel?: { item?: RssItem | RssItem[] } };
  };
  const items = asArray(parsed.rss?.channel?.item).slice(0, 8);

  if (!items.length) {
    return NextResponse.json({ error: "분석할 공개 글을 찾지 못했습니다." }, { status: 404 });
  }

  return NextResponse.json({
    styleGuide: localStyleGuideFromRss(items),
    postCount: items.length,
    source: "rss"
  });
}
