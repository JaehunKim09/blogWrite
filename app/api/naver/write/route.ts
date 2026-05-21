import { NextResponse } from "next/server";
import { openNaverWriter } from "../../../../lib/naver-browser";

export const runtime = "nodejs";

type WriteRequest = {
  blogId?: string;
  title?: string;
  body?: string;
  imagePaths?: string[];
};

export async function POST(request: Request) {
  const body = (await request.json()) as WriteRequest;

  if (!body.body?.trim()) {
    return NextResponse.json({ error: "블로그 초안 내용이 필요합니다." }, { status: 400 });
  }

  const result = await openNaverWriter({
    blogId: body.blogId,
    title: body.title?.trim() || "제목 없음",
    body: body.body.trim(),
    imagePaths: body.imagePaths ?? []
  });

  return NextResponse.json(result);
}
