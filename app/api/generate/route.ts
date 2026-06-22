import { NextResponse } from "next/server";
import { removeSourceSections } from "../../../lib/clean-post";
import { createCoupangAffiliateBlock, pickCoupangKeyword } from "../../../lib/coupang-partners";

type GenerateRequest = {
  topic?: string;
  audience?: string;
  tone?: string;
  keywords?: string;
  notes?: string;
  styleGuide?: string;
};

type TokenUsage = {
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
};

const fallbackDrafts = (request: Required<GenerateRequest>) => ({
  naverDraft: `# ${request.topic}

OpenAI API was not used.

Topic: ${request.topic}
Audience: ${request.audience}
Tone: ${request.tone}
Keywords: ${request.keywords || "none"}
Extra instructions: ${request.notes || "none"}`,
  bloggerDraft: `# ${request.topic}

OpenAI API was not used.

Topic: ${request.topic}
Keywords: ${request.keywords || "none"}
Extra instructions: ${request.notes || "none"}`,
  bloggerLabels: [] as string[]
});

function extractBloggerDraftAndLabels(text: string) {
  const labelLine = text.match(/^Blogger labels:\s*(.+)$/im);
  const labels = labelLine
    ? [...new Set(labelLine[1].split(",").map((label) => label.replace(/^#/, "").trim()).filter(Boolean))].slice(0, 7)
    : [];
  const draft = text.replace(/^Blogger labels:\s*.+$/gim, "").trim();
  return { draft, labels };
}

function normalizeRequest(body: GenerateRequest): Required<GenerateRequest> {
  return {
    topic: body.topic?.trim() ?? "",
    audience: body.audience?.trim() || "general readers",
    tone: body.tone?.trim() || "clear and practical",
    keywords: body.keywords?.trim() ?? "",
    notes: body.notes?.trim() ?? "",
    styleGuide: body.styleGuide?.trim() ?? ""
  };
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

function incompleteMessage(response: unknown) {
  if (typeof response !== "object" || response === null || !("incomplete_details" in response)) {
    return "";
  }

  const details = response.incomplete_details;
  return details ? JSON.stringify(details).slice(0, 240) : "";
}

function extractUsage(response: unknown): TokenUsage | null {
  if (typeof response !== "object" || response === null || !("usage" in response)) {
    return null;
  }

  const usage = response.usage;

  if (typeof usage !== "object" || usage === null) {
    return null;
  }

  return {
    input_tokens:
      "input_tokens" in usage && typeof usage.input_tokens === "number"
        ? usage.input_tokens
        : undefined,
    output_tokens:
      "output_tokens" in usage && typeof usage.output_tokens === "number"
        ? usage.output_tokens
        : undefined,
    total_tokens:
      "total_tokens" in usage && typeof usage.total_tokens === "number"
        ? usage.total_tokens
        : undefined
  };
}

function combineUsage(...items: Array<TokenUsage | null>) {
  const valid = items.filter((item): item is TokenUsage => item !== null);
  if (valid.length === 0) return null;

  const sum = (key: keyof TokenUsage) =>
    valid.reduce((total, item) => total + (item[key] ?? 0), 0);

  return {
    input_tokens: sum("input_tokens"),
    output_tokens: sum("output_tokens"),
    total_tokens: sum("total_tokens")
  };
}

function emphasizeDraft(text: string) {
  const lines = text.split(/\r?\n/);
  let markerCount = 0;
  const labelPatterns = [
    /주문\s*메뉴\s*\/\s*가격/,
    /위치/,
    /매장\s*위치/,
    /분위기/,
    /웨이팅/,
    /주차/,
    /맛\s*후기/,
    /장점/,
    /아쉬운\s*점/,
    /추천/,
    /재방문/,
    /해시태그/
  ];

  return lines
    .map((line) => {
      const trimmed = line.replace(/\*\*/g, "").trim();

      if (!trimmed || trimmed.startsWith("#") || trimmed.startsWith("-")) {
        return line.replace(/\*\*/g, "");
      }

      if (trimmed.startsWith("✔")) {
        return trimmed;
      }

      if (markerCount >= 8) {
        return line.replace(/\*\*/g, "");
      }

      for (const pattern of labelPatterns) {
        if (pattern.test(trimmed)) {
          markerCount += 1;
          return `✔ ${trimmed}`;
        }
      }

      if (/:\s*[\d,]+원/.test(trimmed)) {
        return line.replace(/\*\*/g, "");
      }

      return line.replace(/\*\*/g, "");
    })
    .join("\n");
}

function buildPrompt(body: Required<GenerateRequest>) {
  const hasStyleGuide = Boolean(body.styleGuide);
  const styleRules = hasStyleGuide
    ? [
        "Style priority:",
        "- The user's existing Naver Blog style is the top priority.",
        "- Do not use a generic informational article template unless the style guide clearly uses it.",
        "- Avoid formulaic headings like '도입', '본문', '결론', or '참고한 자료' unless the style guide commonly uses them.",
        "- Keep researched facts, but write them in the same rhythm, spacing, tone, and paragraph shape as the reference posts.",
        "- The first line may be '# title' for app parsing; after that, the body must look like the reference author's blog writing."
      ]
    : [
        "Default structure:",
        "- Include an introduction, 2 to 4 body sections, and a conclusion."
      ];

  return [
    `Blog title or topic: ${body.topic}`,
    `Target reader: ${body.audience}`,
    `Writing tone: ${body.tone}`,
    `Keywords to include naturally: ${body.keywords || "none"}`,
    `Extra instructions: ${body.notes || "none"}`,
    `Writing style guide from the user's existing Naver Blog: ${body.styleGuide || "none"}`,
    "",
    "Write the final post in Korean for Naver Blog.",
    "Use the user's visit details as the primary source and do not sound like a report.",
    "Create a click-worthy Naver Blog title on the first line. Include the area, restaurant name or menu, and one clear hook when possible.",
    "Avoid clickbait, exaggerated claims, or fake superlatives in the title.",
    "Do not add facts that are not present in the user's input.",
    "Do not include source links, citations, source names, or a reference section in the final post.",
    "Restaurant post default format:",
    "1. Start with a natural greeting, the restaurant location, and why the writer visited.",
    "2. Briefly describe the atmosphere, waiting situation, parking, and seating when relevant.",
    "3. Add a visually clear '주문 메뉴 / 가격' block.",
    "4. Write natural tasting notes for each menu the user ate.",
    "5. Explain why the restaurant became talked about or popular without sounding like an ad.",
    "6. Include both strengths and minor downsides in a balanced, natural way. Do not make a separate negative-only section.",
    "7. Finish with who would enjoy the place and a soft revisit/recommendation note.",
    "8. At the very end, add 8 to 15 Korean Naver Blog style hashtags based on area, restaurant name, menu, and restaurant category.",
    "Hashtags must be written as one compact block after the body, for example '#강남역맛집 #강남한우 #우미학 #한우맛집'.",
    "Do not include irrelevant or spammy hashtags.",
    "For restaurant posts, include menu prices only when the user supplied or clearly confirmed them.",
    "For restaurant posts, show menu prices in a clearly separated block or short list so they stand out visually.",
    "Use a simple format like '주문 메뉴 / 가격' or bullet lines such as '- 메뉴명: 00,000원'.",
    "When writing menu prices, do not mention where the price was found. Do not include source names, links, citations, or phrases like 'according to'.",
    "Never guess menu prices. If a menu price is not clearly found, write '가격 확인 필요' for that menu.",
    "If multiple prices conflict across sources, mention the safest wording such as '방문 전 가격 확인 필요' instead of choosing randomly.",
    "Length: about 1800 to 2500 Korean characters including spaces.",
    "Format the first line as '# title'.",
    "Write each Korean sentence on its own line.",
    "Use a blank line between major thought groups, but do not combine multiple sentences in one line.",
    "Make key information visually easy to scan in the draft.",
    "Use short section headings for important parts such as location, menu prices, taste, atmosphere, and recommendation.",
    "Use a check marker for important section labels, like '✔ 주문 메뉴 / 가격' or '✔ 재방문 의사'.",
    "Do not use Markdown bold syntax with **.",
    "Use the keywords naturally without stuffing.",
    "If a writing style guide is provided, follow it even when it conflicts with generic blog formatting.",
    "Match the style guide's sentence length, paragraph rhythm, heading style, tone, spacing, opening pattern, and closing pattern.",
    "Do not copy sentences from the reference posts; imitate only the writing style and structure.",
    "Do not invent unverified facts or numbers.",
    ...styleRules
  ].join("\n");
}

function buildBloggerPrompt(body: Required<GenerateRequest>, naverDraft: string) {
  return [
    `Original topic: ${body.topic}`,
    `Keywords: ${body.keywords || "none"}`,
    "",
    "Rewrite the Korean Naver Blog draft below as a complete English Blogger post for international readers.",
    "Do not translate mechanically. Preserve the verified facts, visit details, menu prices, personal impressions, strengths, and minor downsides.",
    "Explain Korean place names, dishes, and cultural references briefly where useful.",
    "Write the title and body entirely in natural English.",
    "Format the first line as '# title'.",
    "Use a specific search-friendly title that includes the restaurant, area, review intent, and a useful hook such as menu, price, or parking when verified.",
    "Open with 2 to 4 direct sentences explaining what the place is, where it is, and why the review is useful.",
    "Use clear H2/H3 Markdown headings, short mobile-friendly paragraphs, and approximately 700 to 1000 English words.",
    "Cover only verified visit details such as menu, visit-time prices, parking, station access, atmosphere, and suitability for solo dining, dates, or groups. Never invent missing facts.",
    "Include a concise closing summary and add an FAQ only when it answers genuine reader questions.",
    "Do not put hashtags or a hashtag block in the post body.",
    "On the final line, outside the post body, return 'Blogger labels:' followed by 4 to 7 reusable English labels separated by commas.",
    "Build labels from a consistent taxonomy: region, restaurant or cuisine category, signature menu, and search intent. Avoid one-off or generic labels.",
    "If the input contains URLs for relevant existing Blogger posts, add 2 to 3 direct contextual internal links. Do not invent URLs and do not rely on label pages.",
    "When image captions or placeholders are present, make their English descriptions specific enough to serve as useful alt text.",
    "Do not include source links, citations, source names, or a reference section.",
    "Return only the finished English post without commentary or Markdown fences.",
    "",
    "Korean Naver draft:",
    naverDraft
  ].join("\n");
}

export async function POST(request: Request) {
  const body = normalizeRequest((await request.json()) as GenerateRequest);

  if (!body.topic) {
    return NextResponse.json({ error: "Please enter a blog topic." }, { status: 400 });
  }

  if (!process.env.OPENAI_API_KEY) {
    return NextResponse.json({
      ...fallbackDrafts(body),
      source: "sample",
      usage: null
    });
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
        "You are a Korean Naver Blog ghostwriter and editor. Treat the user's visit notes as the source of truth. If the user provides a style guide from their own posts, imitate that style strongly while writing new original content. Avoid generic encyclopedia-like structure and exaggerated advertising copy.",
      input: buildPrompt(body),
      max_output_tokens: 6000
    }),
    signal: AbortSignal.timeout(120_000)
  });

  if (!aiResponse.ok) {
    const errorText = await aiResponse.text();
    return NextResponse.json(
      { error: `AI API call failed: ${errorText.slice(0, 240)}` },
      { status: 502 }
    );
  }

  const data = await aiResponse.json();
  const naverDraft = emphasizeDraft(removeSourceSections(extractOutputText(data)));

  if (!naverDraft) {
    return NextResponse.json(
      { error: `AI response did not include a Naver draft. ${incompleteMessage(data)}`.trim() },
      { status: 502 }
    );
  }

  const bloggerResponse = await fetch("https://api.openai.com/v1/responses", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      model: process.env.OPENAI_MODEL || "gpt-5-mini",
      instructions:
        "You are an English-language blog editor. Adapt Korean restaurant reviews for international readers while preserving facts and the writer's personal experience.",
      input: buildBloggerPrompt(body, naverDraft),
      max_output_tokens: 5000
    }),
    signal: AbortSignal.timeout(120_000)
  });

  if (!bloggerResponse.ok) {
    const errorText = await bloggerResponse.text();
    return NextResponse.json(
      { error: `Blogger English draft generation failed: ${errorText.slice(0, 240)}` },
      { status: 502 }
    );
  }

  const bloggerData = await bloggerResponse.json();
  const parsedBlogger = extractBloggerDraftAndLabels(removeSourceSections(extractOutputText(bloggerData)));
  const bloggerDraft = parsedBlogger.draft;

  if (!bloggerDraft) {
    return NextResponse.json(
      { error: `AI response did not include a Blogger English draft. ${incompleteMessage(bloggerData)}`.trim() },
      { status: 502 }
    );
  }

  const coupangKeyword = pickCoupangKeyword([body.keywords, body.topic, body.notes]);
  const affiliateBlock = await createCoupangAffiliateBlock(coupangKeyword).catch(() => "");

  return NextResponse.json({
    naverDraft: affiliateBlock ? `${naverDraft}\n${affiliateBlock}` : naverDraft,
    bloggerDraft,
    bloggerLabels: parsedBlogger.labels,
    source: "openai",
    usage: combineUsage(extractUsage(data), extractUsage(bloggerData))
  });
}
