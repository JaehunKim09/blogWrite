import { NextResponse } from "next/server";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { removeSourceSections } from "../../../../lib/clean-post";
import { createCoupangAffiliateBlock, pickCoupangKeyword } from "../../../../lib/coupang-partners";

export const runtime = "nodejs";

type IssueGenerateRequest = {
  focus?: string;
  avoid?: string;
};

type IssueCandidate = {
  issue: string;
  searchIntent: string;
  nextDayHook: string;
  clickReason: string;
  riskNote: string;
  score: number;
};

type TokenUsage = {
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
};

const ISSUE_GENERATION_TIMEOUT_MS = 300_000;
const POST_ARCHIVE_DIR = "generated-posts";

function getKoreaToday() {
  const now = new Date();
  const koreaNow = new Date(now.toLocaleString("en-US", { timeZone: "Asia/Seoul" }));

  const year = koreaNow.getFullYear();
  const month = String(koreaNow.getMonth() + 1).padStart(2, "0");
  const day = String(koreaNow.getDate()).padStart(2, "0");

  return `${year}-${month}-${day}`;
}

function getKoreaTimestamp() {
  const now = new Date();
  const koreaNow = new Date(now.toLocaleString("en-US", { timeZone: "Asia/Seoul" }));
  const year = koreaNow.getFullYear();
  const month = String(koreaNow.getMonth() + 1).padStart(2, "0");
  const day = String(koreaNow.getDate()).padStart(2, "0");
  const hours = String(koreaNow.getHours()).padStart(2, "0");
  const minutes = String(koreaNow.getMinutes()).padStart(2, "0");
  const seconds = String(koreaNow.getSeconds()).padStart(2, "0");

  return {
    date: `${year}-${month}-${day}`,
    stamp: `${year}-${month}-${day}-${hours}${minutes}${seconds}`
  };
}

function slugifyFilename(value: string) {
  const slug = value
    .normalize("NFKC")
    .replace(/[\\/:*?"<>|]/g, "")
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 70);

  return slug || "issue-post";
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

function parseJsonPayload(text: string) {
  const cleaned = extractJsonObject(
    text
    .replace(/^```json\s*/i, "")
    .replace(/^```\s*/i, "")
    .replace(/```$/i, "")
      .trim()
  );

  const payload = JSON.parse(cleaned) as Partial<{
    candidates: IssueCandidate[];
    selectedIssue: string;
    reason: string;
    naverTitle: string;
    naverPost: string;
  }>;

  const requiredStringKeys = ["selectedIssue", "reason", "naverTitle", "naverPost"] as const;

  for (const key of requiredStringKeys) {
    if (typeof payload[key] !== "string" || !payload[key]?.trim()) {
      throw new Error(`Missing JSON field: ${key}`);
    }
  }

  if (!Array.isArray(payload.candidates)) {
    throw new Error("Missing JSON field: candidates");
  }

  const candidates = Array.isArray(payload.candidates)
    ? payload.candidates
        .map((candidate) => ({
          issue: String(candidate?.issue ?? "").trim(),
          searchIntent: String(candidate?.searchIntent ?? "").trim(),
          nextDayHook: String(candidate?.nextDayHook ?? "").trim(),
          clickReason: String(candidate?.clickReason ?? "").trim(),
          riskNote: String(candidate?.riskNote ?? "").trim(),
          score: Number(candidate?.score ?? 0)
        }))
        .filter((candidate) => candidate.issue && Number.isFinite(candidate.score))
        .sort((a, b) => b.score - a.score)
        .slice(0, 8)
    : [];

  if (!candidates.length) {
    throw new Error("Missing JSON field: candidates");
  }

  return {
    candidates,
    selectedIssue: payload.selectedIssue as string,
    reason: payload.reason as string,
    naverTitle: payload.naverTitle as string,
    naverPost: payload.naverPost as string
  };
}

function extractJsonObject(text: string) {
  const direct = text.trim();

  if (direct.startsWith("{") && direct.endsWith("}")) {
    return direct;
  }

  const start = direct.indexOf("{");

  if (start === -1) {
    return direct;
  }

  let depth = 0;
  let inString = false;
  let escaped = false;

  for (let index = start; index < direct.length; index += 1) {
    const char = direct[index];

    if (escaped) {
      escaped = false;
      continue;
    }

    if (char === "\\") {
      escaped = true;
      continue;
    }

    if (char === '"') {
      inString = !inString;
      continue;
    }

    if (inString) {
      continue;
    }

    if (char === "{") {
      depth += 1;
    }

    if (char === "}") {
      depth -= 1;

      if (depth === 0) {
        return direct.slice(start, index + 1);
      }
    }
  }

  return direct.slice(start);
}

function cleanPost(text: string) {
  return removeSourceSections(text)
    .split(/\r?\n/)
    .filter((line) => !/^(#{1,6}\s*)?(해시태그|hashtags?|tags?)\s*:?\s*$/i.test(line.trim()))
    .join("\n")
    .replace(/\n{4,}/g, "\n\n\n")
    .trim();
}

function emphasizePost(text: string) {
  const patterns = [
    /한눈에\s*보기/,
    /핵심\s*요약/,
    /빠른\s*요약/,
    /이슈\s*요약/,
    /오늘의\s*핵심/,
    /왜\s*이슈/,
    /이슈가\s*된\s*이유/,
    /배경/,
    /핵심\s*내용/,
    /핵심\s*쟁점/,
    /사람들이\s*궁금해하는\s*점/,
    /앞으로\s*볼\s*부분/,
    /앞으로의\s*전망/,
    /정리/,
    /마무리/,
    /추천\s*포인트/,
    /주의할\s*점/
  ];
  const lines = text.split(/\r?\n/);
  let markerCount = 0;

  return lines
    .map((line) => {
      const trimmed = line.replace(/\*\*/g, "").trim();

      if (!trimmed || trimmed.startsWith("#") || trimmed.startsWith("-") || trimmed.startsWith("http")) {
        return line.replace(/\*\*/g, "");
      }

      if (trimmed.startsWith("✔")) {
        return trimmed;
      }

      if (markerCount >= 10) {
        return line.replace(/\*\*/g, "");
      }

      for (const pattern of patterns) {
        if (pattern.test(trimmed)) {
          markerCount += 1;
          return `✔ ${trimmed}`;
        }
      }

      if (/^\d+\.\s+/.test(trimmed)) {
        markerCount += 1;
        return `✔ ${trimmed}`;
      }

      return line.replace(/\*\*/g, "");
    })
    .join("\n");
}

export async function POST(request: Request) {
  const body = (await request.json()) as IssueGenerateRequest;
  const targetDate = getKoreaToday();

  if (!process.env.OPENAI_API_KEY) {
    return NextResponse.json({ error: "OPENAI_API_KEY가 필요합니다." }, { status: 400 });
  }

  const prompt = [
    `Target date: ${targetDate} in Korea.`,
    `Optional focus: ${body.focus?.trim() || "none"}`,
    `Topics to avoid: ${body.avoid?.trim() || "none"}`,
    "",
    "Task:",
    "1. Search the web for Korean issues, news, entertainment, sports, policy, economy, tech, lifestyle, and social topics that were actively discussed on the target date.",
    "2. Build 5 to 8 candidate issues before writing. Each candidate must have a clear search intent, named entities, next-day hook, click reason, risk note, and 0-100 score.",
    "3. Score candidates with this rubric: search intent 30, click curiosity 25, next-day/ongoing demand 20, factual safety 15, content depth 10.",
    "4. Prefer topics people actively search with concrete phrases: 경우의 수, 일정, 순위, 결과, 예매, 가격, 출시일, 출연진, 정책 변화, 업데이트, 경기, 공연, 방송, 주가, 실적.",
    "5. Reject weak topics that are generic, already finished with no follow-up, lack a named entity, or cannot support a useful blog post.",
    "6. Do not choose harmful speculation, graphic crime, private-person gossip, or unverified rumors.",
    "7. Choose the highest-scoring safe issue and write one original Korean Naver Blog post about it.",
    "8. Do not claim that tomorrow's events are confirmed unless they are already scheduled or officially announced. Frame uncertain points as outlook, expected follow-up, or things to watch.",
    "",
    "Blog-writer issues style:",
    "- Combine informational SEO structure with a natural Naver Blog tone.",
    "- Answer why the issue is being searched within the first 3 to 5 sentences.",
    "- Structure the post around: what happened, background, key points, public reaction or impact, what to watch next, FAQ, and closing summary.",
    "- Clearly separate confirmed facts, reported claims, and interpretation.",
    "- Use query-like section headings such as '왜 이슈인가', '현재 상황', '핵심 쟁점', and '향후 전망' when they fit naturally.",
    "- Keep the writing useful and neutral, not sensational.",
    "",
    "Naver version rules:",
    "- Friendly blog tone.",
    "- Easy explanation for general readers.",
    "- About 1800 to 2500 Korean characters.",
    "- One sentence per line.",
    "- Use short section headings so the post is easy to scan.",
    "- Start with a 3-line quick summary block.",
    "- Use check markers for 5 to 8 key section labels, like '✔ 핵심 요약'.",
    "- Keep the tone natural enough for Naver Blog readers while preserving SEO clarity.",
    "- Do not use Markdown bold syntax with **.",
    "- No source links, citations, media names, article names, reference section, or phrases like 'according to'.",
    "- Use web research only internally for fact checking.",
    "- Add 8 to 15 relevant hashtags at the end without a heading.",
    "",
    "Formatting rules:",
    "- Do not include any source URL.",
    "- Do not include a section titled 출처, 참고자료, 참고한 자료, Sources, References, or Related links.",
    "- Do not write a heading like 해시태그, Hashtags, or Tags before hashtags.",
    "- Avoid dense paragraphs.",
    "- Separate major sections with blank lines.",
    "- Keep the final post readable on mobile.",
    "",
    "Return strict JSON only with these keys:",
    "candidates, selectedIssue, reason, naverTitle, naverPost",
    "candidates must be an array of objects: { issue, searchIntent, nextDayHook, clickReason, riskNote, score }."
  ].join("\n");

  let aiResponse: Response;

  try {
    aiResponse = await fetch("https://api.openai.com/v1/responses", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
        "Content-Type": "application/json"
      },
      signal: AbortSignal.timeout(ISSUE_GENERATION_TIMEOUT_MS),
      body: JSON.stringify({
        model: process.env.OPENAI_MODEL || "gpt-5-mini",
        tools: [{ type: "web_search" }],
        tool_choice: "auto",
        instructions:
          "You are a Korean trend editor and SEO blog strategist. Use web search to find multiple candidate issues, score them for search demand and click curiosity, then select the strongest safe topic. Write original blog posts without copying news text. Clearly separate confirmed facts from outlook. Avoid unverified claims and do not include source URLs in the final posts.",
        input: prompt,
        max_output_tokens: 6500
      })
    });
  } catch (error) {
    const isTimeout = error instanceof DOMException && error.name === "TimeoutError";

    return NextResponse.json(
      {
        error: isTimeout
          ? "이슈 검색과 글 생성이 5분 안에 끝나지 않아 중단했습니다. 관심 분야를 좁혀 다시 시도해주세요."
          : "AI API 호출 중 네트워크 오류가 발생했습니다."
      },
      { status: 504 }
    );
  }

  if (!aiResponse.ok) {
    const errorText = await aiResponse.text();
    return NextResponse.json(
      { error: `AI API 호출 실패: ${errorText.slice(0, 240)}` },
      { status: 502 }
    );
  }

  const data = await aiResponse.json();
  const outputText = extractOutputText(data);

  if (!outputText) {
    return NextResponse.json({ error: "AI 응답에 글 내용이 없습니다." }, { status: 502 });
  }

  try {
    const payload = parseJsonPayload(outputText);
    const coupangKeyword = pickCoupangKeyword([body.focus, payload.selectedIssue, payload.naverTitle]);
    const affiliateBlock = await createCoupangAffiliateBlock(coupangKeyword).catch(() => "");
    const naverPost = appendAffiliateBlock(emphasizePost(cleanPost(payload.naverPost)), affiliateBlock);
    const issueMode = "today-forward";
    const savedMarkdown = await saveIssueMarkdown({
      candidates: payload.candidates,
      selectedIssue: payload.selectedIssue,
      reason: payload.reason,
      naverTitle: payload.naverTitle,
      naverPost,
      targetDate,
      issueMode
    });

    return NextResponse.json({
      ...payload,
      naverPost,
      targetDate,
      issueMode,
      ...savedMarkdown,
      usage: extractUsage(data)
    });
  } catch (error) {
    return NextResponse.json(
      { error: "AI 응답 JSON 파싱에 실패했습니다.", raw: outputText.slice(0, 1000) },
      { status: 502 }
    );
  }
}

function appendAffiliateBlock(post: string, affiliateBlock: string) {
  return affiliateBlock ? `${post}\n${affiliateBlock}` : post;
}

async function saveIssueMarkdown({
  candidates,
  selectedIssue,
  reason,
  naverTitle,
  naverPost,
  targetDate,
  issueMode
}: {
  candidates: IssueCandidate[];
  selectedIssue: string;
  reason: string;
  naverTitle: string;
  naverPost: string;
  targetDate: string;
  issueMode: string;
}) {
  const timestamp = getKoreaTimestamp();
  const directory = path.join(process.cwd(), POST_ARCHIVE_DIR, "issues", timestamp.date);
  const filename = `${timestamp.stamp}-${slugifyFilename(selectedIssue)}.md`;
  const absolutePath = path.join(directory, filename);
  const relativePath = path.relative(process.cwd(), absolutePath);

  const markdown = [
    "---",
    `type: issue`,
    `mode: ${issueMode}`,
    `targetDate: ${targetDate}`,
    `createdAt: ${timestamp.stamp}`,
    `selectedIssue: ${JSON.stringify(selectedIssue)}`,
    `reason: ${JSON.stringify(reason)}`,
    `candidates: ${JSON.stringify(candidates)}`,
    "---",
    "",
    "# 생성된 이슈 글",
    "",
    "## 후보 이슈 점수표",
    "",
    ...candidates.map((candidate, index) => `${index + 1}. ${candidate.issue} (${candidate.score}) - ${candidate.clickReason}`),
    "",
    "## 선택 이슈",
    "",
    selectedIssue,
    "",
    "## 선정 이유",
    "",
    reason,
    "",
    "## 네이버 제목",
    "",
    naverTitle,
    "",
    "## 네이버 본문",
    "",
    naverPost,
    ""
  ].join("\n");

  await mkdir(directory, { recursive: true });
  await writeFile(absolutePath, markdown, "utf8");

  return {
    savedMarkdownPath: absolutePath,
    savedMarkdownRelativePath: relativePath
  };
}
