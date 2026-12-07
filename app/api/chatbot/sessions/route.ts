import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";

export const runtime = "nodejs";

export async function GET() {
  const sessions = await db.chatSession.findMany({
    orderBy: { updatedAt: "desc" },
    take: 30,
    select: { id: true, title: true, updatedAt: true, _count: { select: { messages: true } } }
  });
  return NextResponse.json({ sessions });
}

export async function POST(request: Request) {
  const body = (await request.json().catch(() => ({}))) as { title?: string; postId?: string; blogPostId?: string };
  const session = await db.chatSession.create({
    data: { title: body.title?.trim() || "새 블로그 상담", postId: body.postId, blogPostId: body.blogPostId }
  });
  return NextResponse.json({ session });
}
