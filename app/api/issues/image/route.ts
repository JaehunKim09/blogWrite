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
  const headline = trimText(title || issue, 40);
  const summary = trimText(issue || title, 88);
  const cards = buildCards(points);

  return {
    headline,
    summary,
    dateLabel,
    accent,
    cards,
    footer: points[points.length - 1] || "핵심만 빠르게 읽는 이슈 요약"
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
  const cardsHtml = poster.cards
    .map(
      (card, index) => `
        <article class="card card-${index + 1}">
          <div class="card-kicker">${escapeHtml(card.kicker)}</div>
          <h2>${escapeHtml(card.title)}</h2>
          ${card.lines.map((line) => `<p>${escapeHtml(line)}</p>`).join("")}
        </article>
      `
    )
    .join("");

  return `<!doctype html>
  <html lang="ko">
    <head>
      <meta charset="utf-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1" />
      <style>
        :root {
          --bg: #08111f;
          --panel: rgba(10, 18, 34, 0.84);
          --panel-strong: rgba(14, 25, 48, 0.94);
          --text: #f5f7fb;
          --muted: rgba(245, 247, 251, 0.72);
          --line: rgba(255, 255, 255, 0.1);
          --accent: ${poster.accent};
        }

        * {
          box-sizing: border-box;
        }

        html,
        body {
          width: 1024px;
          height: 1536px;
          margin: 0;
          overflow: hidden;
          background:
            radial-gradient(circle at 15% 15%, rgba(96, 165, 250, 0.28), transparent 28%),
            radial-gradient(circle at 85% 18%, rgba(168, 85, 247, 0.24), transparent 24%),
            radial-gradient(circle at 50% 100%, rgba(34, 197, 94, 0.14), transparent 26%),
            linear-gradient(160deg, #040814 0%, #09111f 40%, #040814 100%);
          font-family: "Malgun Gothic", "Apple SD Gothic Neo", "Segoe UI", sans-serif;
          color: var(--text);
        }

        body {
          position: relative;
        }

        .noise {
          position: absolute;
          inset: 0;
          background-image:
            linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
            linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
          background-size: 42px 42px;
          mask-image: linear-gradient(180deg, rgba(0, 0, 0, 0.7), transparent 95%);
          opacity: 0.3;
          pointer-events: none;
        }

        .glow {
          position: absolute;
          border-radius: 999px;
          filter: blur(24px);
          opacity: 0.6;
          pointer-events: none;
        }

        .glow.one {
          top: 72px;
          left: -24px;
          width: 240px;
          height: 240px;
          background: rgba(59, 130, 246, 0.32);
        }

        .glow.two {
          top: 210px;
          right: -60px;
          width: 320px;
          height: 320px;
          background: rgba(168, 85, 247, 0.22);
        }

        .frame {
          position: relative;
          width: 100%;
          height: 100%;
          padding: 46px;
        }

        .hero {
          position: relative;
          min-height: 390px;
          padding: 34px 34px 30px;
          border: 1px solid var(--line);
          border-radius: 34px;
          background: linear-gradient(180deg, rgba(12, 20, 38, 0.98), rgba(10, 16, 31, 0.88));
          box-shadow:
            0 34px 80px rgba(0, 0, 0, 0.42),
            inset 0 1px 0 rgba(255, 255, 255, 0.06);
          overflow: hidden;
        }

        .hero::after {
          content: "";
          position: absolute;
          inset: auto -10% -40% auto;
          width: 340px;
          height: 340px;
          border-radius: 50%;
          background: radial-gradient(circle, color-mix(in srgb, var(--accent) 60%, transparent), transparent 72%);
          opacity: 0.65;
          pointer-events: none;
        }

        .topline {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 20px;
          margin-bottom: 30px;
        }

        .badge {
          display: inline-flex;
          align-items: center;
          gap: 10px;
          padding: 10px 16px;
          border-radius: 999px;
          background: rgba(255, 255, 255, 0.08);
          border: 1px solid rgba(255, 255, 255, 0.1);
          font-size: 17px;
          font-weight: 700;
          letter-spacing: -0.02em;
        }

        .badge-dot {
          width: 10px;
          height: 10px;
          border-radius: 50%;
          background: var(--accent);
          box-shadow: 0 0 18px color-mix(in srgb, var(--accent) 70%, transparent);
        }

        .date {
          color: var(--muted);
          font-size: 17px;
          font-weight: 600;
        }

        .headline {
          max-width: 790px;
          margin: 0;
          font-size: 62px;
          line-height: 1.05;
          letter-spacing: -0.06em;
          word-break: keep-all;
          text-wrap: balance;
        }

        .summary {
          max-width: 760px;
          margin: 18px 0 0;
          color: var(--muted);
          font-size: 24px;
          line-height: 1.45;
          word-break: keep-all;
        }

        .stats {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 14px;
          margin-top: 28px;
        }

        .stat {
          min-height: 116px;
          padding: 18px 18px 16px;
          border-radius: 22px;
          background: rgba(255, 255, 255, 0.06);
          border: 1px solid rgba(255, 255, 255, 0.09);
        }

        .stat-label {
          color: var(--muted);
          font-size: 15px;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.08em;
        }

        .stat-value {
          margin-top: 12px;
          font-size: 21px;
          line-height: 1.35;
          font-weight: 700;
          word-break: keep-all;
        }

        .cards {
          display: grid;
          grid-template-columns: repeat(2, minmax(0, 1fr));
          gap: 18px;
          margin-top: 24px;
        }

        .card {
          min-height: 238px;
          padding: 24px 24px 22px;
          border-radius: 28px;
          background: var(--panel);
          border: 1px solid rgba(255, 255, 255, 0.09);
          box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
        }

        .card:nth-child(odd) {
          background: linear-gradient(180deg, rgba(15, 23, 42, 0.95), rgba(10, 16, 31, 0.88));
        }

        .card-kicker {
          display: inline-flex;
          align-items: center;
          margin-bottom: 14px;
          padding: 8px 12px;
          border-radius: 999px;
          background: rgba(255, 255, 255, 0.08);
          color: var(--muted);
          font-size: 14px;
          font-weight: 700;
          letter-spacing: 0.02em;
        }

        .card h2 {
          margin: 0;
          font-size: 30px;
          line-height: 1.15;
          letter-spacing: -0.05em;
        }

        .card p {
          margin: 12px 0 0;
          color: rgba(245, 247, 251, 0.82);
          font-size: 21px;
          line-height: 1.42;
          word-break: keep-all;
        }

        .footer {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 16px;
          margin-top: 18px;
          padding: 20px 24px;
          border-radius: 24px;
          background: linear-gradient(135deg, rgba(59, 130, 246, 0.16), rgba(168, 85, 247, 0.16));
          border: 1px solid rgba(255, 255, 255, 0.1);
        }

        .footer strong {
          font-size: 24px;
          line-height: 1.2;
          letter-spacing: -0.04em;
        }

        .footer span {
          color: var(--muted);
          font-size: 18px;
          font-weight: 600;
        }
      </style>
    </head>
    <body>
      <div class="noise"></div>
      <div class="glow one"></div>
      <div class="glow two"></div>
      <main class="frame">
        <section class="hero">
          <div class="topline">
            <div class="badge"><span class="badge-dot"></span>오늘의 이슈 인포그래픽</div>
            <div class="date">${escapeHtml(poster.dateLabel)}</div>
          </div>
          <h1 class="headline">${escapeHtml(poster.headline)}</h1>
          <p class="summary">${escapeHtml(poster.summary)}</p>
          <div class="stats">
            ${poster.cards
              .slice(0, 3)
              .map(
                (card) => `
                  <div class="stat">
                    <div class="stat-label">${escapeHtml(card.kicker)}</div>
                    <div class="stat-value">${escapeHtml(card.title)}</div>
                  </div>
                `
              )
              .join("")}
          </div>
        </section>

        <section class="cards">
          ${cardsHtml}
        </section>

        <section class="footer">
          <strong>${escapeHtml(poster.footer)}</strong>
          <span>기사 본문에서 핵심만 추려 모바일에서 바로 보이도록 설계</span>
        </section>
      </main>
    </body>
  </html>`;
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
