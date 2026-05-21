import { NextResponse } from "next/server";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

type ImageRequest = {
  issue?: string;
  title?: string;
  article?: string;
};

type ImageResponse = {
  data?: Array<{
    b64_json?: string;
  }>;
};

export const runtime = "nodejs";

export async function POST(request: Request) {
  const body = (await request.json()) as ImageRequest;
  const issue = body.issue?.trim();
  const title = body.title?.trim();
  const article = body.article?.trim();

  if (!process.env.OPENAI_API_KEY) {
    return NextResponse.json({ error: "OPENAI_API_KEY가 필요합니다." }, { status: 400 });
  }

  if (!issue && !title) {
    return NextResponse.json({ error: "이미지 생성을 위한 이슈 제목이 필요합니다." }, { status: 400 });
  }

  const prompt = buildPrompt({
    issue: issue || title || "",
    title: title || issue || "",
    article: article || ""
  });

  const response = await fetch("https://api.openai.com/v1/images/generations", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      model: process.env.OPENAI_IMAGE_MODEL || "gpt-image-1",
      prompt,
      size: process.env.OPENAI_IMAGE_SIZE || "1536x1024",
      quality: process.env.OPENAI_IMAGE_QUALITY || "high",
      n: 1
    })
  });

  if (!response.ok) {
    const errorText = await response.text();
    return NextResponse.json(
      { error: `이미지 생성 실패: ${errorText.slice(0, 240)}` },
      { status: 502 }
    );
  }

  const data = (await response.json()) as ImageResponse;
  const base64 = data.data?.[0]?.b64_json;

  if (!base64) {
    return NextResponse.json({ error: "이미지 응답이 비어 있습니다." }, { status: 502 });
  }

  const dir = path.join(process.cwd(), "public", "generated", "issues");
  await mkdir(dir, { recursive: true });

  const filename = `issue-${Date.now()}.png`;
  const absolutePath = path.join(dir, filename);
  const publicPath = `/generated/issues/${filename}`;

  await writeFile(absolutePath, Buffer.from(base64, "base64"));

  return NextResponse.json({
    imageUrl: publicPath,
    imagePath: absolutePath
  });
}

function buildPrompt({
  issue,
  title,
  article
}: {
  issue: string;
  title: string;
  article: string;
}) {
  return [
    "Create a premium Korean blog issue-thumbnail image in a polished ChatGPT editorial infographic style.",
    "",
    "Reference style to emulate:",
    "- Wide 3:2 landscape thumbnail, not square.",
    "- High-end Korean YouTube/news blog thumbnail quality.",
    "- Large bold Korean headline text, sharp and highly legible.",
    "- Strong hierarchy: one huge headline, one short subtitle, 3 to 5 supporting info cards.",
    "- Dramatic but clean composition with realistic objects, icons, charts, calendar cards, alert stamps, or dashboard panels.",
    "- Crisp lighting, cinematic depth, glossy UI panels, professional color grading.",
    "- Use navy, white, red, yellow, green, or blue accents depending on the topic; avoid muddy colors.",
    "- Make it look custom-made for this exact article, not generic stock art.",
    "",
    "Content:",
    `Issue: ${issue}`,
    `Article title: ${title}`,
    `Article context: ${article.slice(0, 1800) || "Use the title and issue to infer the key points."}`,
    "",
    "Korean text requirements:",
    "- Include a short Korean headline based on the article title.",
    "- Include 2 to 4 concise Korean labels that summarize the issue.",
    "- Keep text short; avoid tiny paragraphs.",
    "- Do not invent exact numbers, dates, names, logos, or quotes unless they are present in the provided title/context.",
    "",
    "Safety and quality rules:",
    "- Do not use real person likeness unless the article explicitly needs a public figure and it is safe; prefer symbolic silhouettes or objects.",
    "- Do not recreate company logos exactly; use generic visual references unless the article is specifically about a brand.",
    "- Do not include source URLs or news outlet names.",
    "- Avoid sensational gore, fearmongering, or low-quality stock-photo collage.",
    "- Final image must be clean, high-resolution, click-worthy, and suitable as a Naver/Tistory blog thumbnail."
  ].join("\n");
}
