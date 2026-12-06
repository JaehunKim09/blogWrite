import { NextResponse } from "next/server";
import { db } from "../../../../../lib/db";

export const runtime = "nodejs";

export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  const session = await db.chatSession.findUnique({
    where: { id },
    include: { messages: { orderBy: { createdAt: "asc" } }, post: true, blogPost: true }
  });
  if (!session) return NextResponse.json({ error: "대화방을 찾을 수 없습니다." }, { status: 404 });
  return NextResponse.json({ session });
}
