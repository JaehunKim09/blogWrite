import { NextResponse } from "next/server";
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

type ImageRequest = {
  issue?: string;
  title?: string;
  article?: string;
};

export const runtime = "nodejs";

export async function POST(request: Request) {
  const body = (await request.json()) as ImageRequest;
  const issue = body.issue?.trim();
  const title = body.title?.trim();
  const article = body.article?.trim() || "";

  if (!issue && !title) {
    return NextResponse.json({ error: "Issue title is required." }, { status: 400 });
  }

  const composed = buildPoster({
    issue: issue || title || "",
    title: title || issue || "",
    article
  });

  try {
    const buffer = await renderPosterToPng(composed);
    const dir = path.join(process.cwd(), "public", "generated", "issues");
    await mkdir(dir, { recursive: true });

    const filename = `issue-${Date.now()}.png`;
    const absolutePath = path.join(dir, filename);
    const publicPath = `/generated/issues/${filename}`;

    await writeFile(absolutePath, buffer);

    return NextResponse.json({
      imageUrl: publicPath,
      imagePath: absolutePath
    });
  } catch (error) {
    console.error("[issues/image] render failed", error);
    return NextResponse.json(
      { error: "Image rendering failed. Try again with a shorter article." },
      { status: 502 }
    );
  }
}

type PosterInput = {
  issue: string;
  title: string;
  article: string;
};

function buildPoster({ issue, title, article }: PosterInput) {
  const points = extractKeyPoints(article, issue, title);
  const dateLabel = getKstDateLabel();
  const accent = pickAccent(issue + " " + title + " " + article);
  const headline = trimText(title || issue, 28);
  const summary = trimText(buildSearchHook(issue, title, points), 46);
  const chips = buildKeywordChips(issue, title, points);

  return {
    headline,
    summary,
    dateLabel,
    accent,
    chips,
    footer: "핵심만 빠르게 정리"
  };
}

async function renderPosterToPng(poster: ReturnType<typeof buildPoster>) {
  const edgePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
  const chromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  const executablePath = existsSync(chromePath) ? chromePath : edgePath;
  const browser = await chromium.launch({
    executablePath,
    headless: true
  });

  try {
    const page = await browser.newPage({
      viewport: { width: 1024, height: 1536 },
      deviceScaleFactor: 2
    });

    await page.setContent(buildPosterHtml(poster), {
      waitUntil: "load"
    });

    const body = page.locator("body");
    return await body.screenshot({
      type: "png"
    });
  } finally {
    await browser.close();
  }
}

function buildPosterHtml(poster: ReturnType<typeof buildPoster>) {
  const chipsHtml = poster.chips
    .map((chip) => `<span>${escapeHtml(chip)}</span>`)
    .join("");

  return `<!doctype html>
  <html lang="ko">
    <head>
      <meta charset="utf-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1" />
      <style>
        :root {
          --bg: #050816;
          --text: #f8fafc;
          --muted: rgba(248, 250, 252, 0.74);
          --accent: ${poster.accent};
        }

        * { box-sizing: border-box; }
        html, body {
          width: 1024px;
          height: 1536px;
          margin: 0;
          overflow: hidden;
          color: var(--text);
          font-family: "Malgun Gothic", "Apple SD Gothic Neo", "Segoe UI", sans-serif;
          background:
            radial-gradient(circle at 20% 18%, color-mix(in srgb, var(--accent) 42%, transparent), transparent 30%),
            radial-gradient(circle at 82% 10%, rgba(56, 189, 248, 0.30), transparent 26%),
            radial-gradient(circle at 50% 95%, rgba(15, 23, 42, 0.92), transparent 34%),
            linear-gradient(145deg, #020617 0%, #0f172a 48%, #111827 100%);
        }

        body::before {
          content: "";
          position: absolute;
          inset: 0;
          background:
            linear-gradient(rgba(255,255,255,0.05) 1px, transparent 1px),
            linear-gradient(90deg, rgba(255,255,255,0.04) 1px, transparent 1px);
          background-size: 56px 56px;
          opacity: 0.22;
          mask-image: linear-gradient(180deg, #000, transparent 86%);
        }

        .frame {
          position: relative;
          width: 100%;
          height: 100%;
          padding: 72px 64px;
          display: flex;
          flex-direction: column;
          justify-content: space-between;
        }

        .badge {
          display: inline-flex;
          width: fit-content;
          align-items: center;
          gap: 12px;
          padding: 14px 20px;
          border-radius: 999px;
          background: rgba(255, 255, 255, 0.10);
          border: 1px solid rgba(255, 255, 255, 0.14);
          font-size: 22px;
          font-weight: 800;
          letter-spacing: -0.03em;
          backdrop-filter: blur(16px);
        }

        .badge::before {
          content: "";
          width: 13px;
          height: 13px;
          border-radius: 50%;
          background: var(--accent);
          box-shadow: 0 0 28px color-mix(in srgb, var(--accent) 90%, transparent);
        }

        .date {
          margin-top: 22px;
          color: var(--muted);
          font-size: 24px;
          font-weight: 700;
        }

        .visual {
          position: absolute;
          right: -70px;
          top: 230px;
          width: 460px;
          height: 460px;
          border-radius: 44% 56% 54% 46%;
          background:
            radial-gradient(circle at 35% 30%, rgba(255,255,255,0.9), transparent 0 8px, transparent 9px),
            conic-gradient(from 210deg, var(--accent), #38bdf8, #a855f7, var(--accent));
          opacity: 0.42;
          filter: blur(1px);
          transform: rotate(-12deg);
        }

        .main {
          margin-top: 170px;
          max-width: 820px;
        }

        h1 {
          margin: 0;
          font-size: 86px;
          line-height: 1.02;
          letter-spacing: -0.075em;
          word-break: keep-all;
          text-wrap: balance;
          text-shadow: 0 28px 70px rgba(0, 0, 0, 0.48);
        }

        .summary {
          max-width: 720px;
          margin: 34px 0 0;
          color: rgba(248, 250, 252, 0.86);
          font-size: 34px;
          line-height: 1.32;
          font-weight: 700;
          letter-spacing: -0.045em;
          word-break: keep-all;
        }

        .chips {
          display: flex;
          flex-wrap: wrap;
          gap: 14px;
          margin-top: 42px;
          max-width: 820px;
        }

        .chips span {
          padding: 15px 20px;
          border-radius: 999px;
          background: rgba(255, 255, 255, 0.11);
          border: 1px solid rgba(255, 255, 255, 0.14);
          color: rgba(248, 250, 252, 0.90);
          font-size: 24px;
          font-weight: 800;
          letter-spacing: -0.04em;
          backdrop-filter: blur(14px);
        }

        .bottom {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 24px;
          padding-top: 34px;
          border-top: 1px solid rgba(255, 255, 255, 0.16);
        }

        .bottom strong {
          font-size: 28px;
          letter-spacing: -0.04em;
        }

        .bottom span {
          color: var(--muted);
          font-size: 23px;
          font-weight: 700;
        }
      </style>
    </head>
    <body>
      <main class="frame">
        <section>
          <div class="badge">오늘의 핵심 이슈</div>
          <div class="date">${escapeHtml(poster.dateLabel)}</div>
        </section>
        <div class="visual"></div>
        <section class="main">
          <h1>${escapeHtml(poster.headline)}</h1>
          <p class="summary">${escapeHtml(poster.summary)}</p>
          <div class="chips">${chipsHtml}</div>
        </section>
        <section class="bottom">
          <strong>${escapeHtml(poster.footer)}</strong>
          <span>Content Automation Agent</span>
        </section>
      </main>
    </body>
  </html>`;
}

function buildSearchHook(issue: string, title: string, points: string[]) {
  const joined = [issue, title, ...points].join(" ");
  if (/경우의\s*수|순위|조\s*3위|진출/.test(joined)) return "현재 순위와 남은 조건을 한눈에 확인";
  if (/예매|티켓|공연|콘서트|월드투어/.test(joined)) return "일정·예매·관전 포인트를 빠르게 정리";
  if (/가격|출시|업데이트|보안|기능/.test(joined)) return "바뀐 내용과 확인할 점을 쉽게 정리";
  if (/주가|실적|반도체|증시|환율/.test(joined)) return "시장 반응과 다음 변수를 핵심만 정리";
  return points[0] ? trimText(points[0], 46) : "검색이 몰리는 이유와 다음 흐름 정리";
}

function buildKeywordChips(issue: string, title: string, points: string[]) {
  const source = [issue, title, ...points.slice(0, 3)].join(" ");
  const candidates = [
    /월드컵|축구|경기|32강/.test(source) ? "스포츠" : "",
    /예매|공연|콘서트|방송|드라마|아이돌/.test(source) ? "엔터" : "",
    /주가|증시|실적|반도체|경제|환율/.test(source) ? "경제" : "",
    /정책|정부|지원금|규제|발표/.test(source) ? "정책" : "",
    /출시|업데이트|AI|보안|갤럭시|기술/.test(source) ? "테크" : "",
    /경우의\s*수|순위|결과/.test(source) ? "경우의 수" : "",
    /일정|날짜|오늘|내일/.test(source) ? "일정 체크" : "",
    "핵심 요약"
  ].filter(Boolean);

  return [...new Set(candidates)].slice(0, 4);
}

type PosterCard = {
  kicker: string;
  title: string;
  lines: string[];
};

function buildCards(points: string[]) {
  const normalized = points.slice(0, 6);
  const cards: PosterCard[] = [
    {
      kicker: "핵심 정리",
      title: normalized[0] || "이슈를 한 줄로 정리",
      lines: normalized.slice(1, 3)
    },
    {
      kicker: "왜 보나",
      title: normalized[2] || "사람들이 궁금해하는 이유",
      lines: normalized.slice(3, 5)
    },
    {
      kicker: "체크 포인트",
      title: normalized[4] || "지금 확인할 부분",
      lines: normalized.slice(5, 7)
    },
    {
      kicker: "다음 흐름",
      title: "후속 보도와 반응을 확인",
      lines: normalized.slice(1, 4).length ? normalized.slice(1, 4) : ["추가 발표나 반응이 있는지 확인", "핵심 키워드만 간단히 추적"]
    }
  ];

  return cards.map((card) => ({
    ...card,
    lines: card.lines.filter(Boolean).slice(0, 2)
  }));
}

function extractKeyPoints(article: string, issue: string, title: string) {
  const cleaned = article
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => line.replace(/^[-*•]\s*/, "").replace(/^#+\s*/, ""))
    .filter((line) => !/^https?:\/\//i.test(line))
    .filter((line) => line.length >= 10)
    .flatMap((line) => splitSentences(line))
    .map((line) => trimText(line, 96))
    .filter((line) => line.length >= 12);

  const unique: string[] = [];
  for (const line of cleaned) {
    if (!unique.includes(line)) {
      unique.push(line);
    }
    if (unique.length >= 8) {
      break;
    }
  }

  if (!unique.length) {
    unique.push(trimText(title || issue, 48));
  }

  return unique;
}

function splitSentences(text: string) {
  return text
    .split(/(?<=[.!?…。])\s+|(?<=[다요죠습니다])\s+(?=[가-힣A-Za-z0-9])/)
    .map((part) => part.trim())
    .filter(Boolean);
}

function trimText(text: string, maxLength: number) {
  const value = text.replace(/\s+/g, " ").trim();
  if (value.length <= maxLength) {
    return value;
  }
  return `${value.slice(0, maxLength - 1).trimEnd()}…`;
}

function pickAccent(seed: string) {
  const palette = ["#7c3aed", "#2563eb", "#06b6d4", "#22c55e", "#f59e0b", "#ef4444"];
  const index = Math.abs(hashText(seed)) % palette.length;
  return palette[index];
}

function hashText(text: string) {
  let hash = 0;
  for (let index = 0; index < text.length; index += 1) {
    hash = (hash * 31 + text.charCodeAt(index)) | 0;
  }
  return hash;
}

function getKstDateLabel() {
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    weekday: "short"
  }).format(new Date());
}

function escapeHtml(value: string) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
