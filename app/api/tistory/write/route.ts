import { NextResponse } from "next/server";
import { openTistoryWriter } from "../../../../lib/tistory-browser";

export const runtime = "nodejs";

type WriteRequest = {
  blogName?: string;
  title?: string;
  body?: string;
  tags?: string[];
  imagePaths?: string[];
};

export async function POST(request: Request) {
  const body = (await request.json()) as WriteRequest;

  if (!body.body?.trim()) {
    return NextResponse.json({ error: "블로그 초안 내용이 필요합니다." }, { status: 400 });
  }

  const result = await openTistoryWriter({
    blogName: body.blogName,
    title: body.title?.trim() || "제목 없음",
    body: body.body.trim(),
    tags: body.tags ?? [],
    imagePaths: body.imagePaths ?? []
  });

  return NextResponse.json(result);
}
