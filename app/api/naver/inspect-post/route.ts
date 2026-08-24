import { NextResponse } from "next/server";
import { inspectNaverPostForRebalance } from "../../../../lib/naver-browser";

export const runtime = "nodejs";

export async function POST(request: Request) {
  if (process.env.NAVER_MAINTENANCE_API_ENABLED !== "true") {
    return NextResponse.json({ error: "maintenance API disabled" }, { status: 404 });
  }

  const body = (await request.json().catch(() => null)) as { blogId?: string; logNo?: string } | null;
  const logNo = body?.logNo?.trim() ?? "";

  if (!/^\d{6,20}$/.test(logNo)) {
    return NextResponse.json({ error: "a numeric logNo is required" }, { status: 400 });
  }

  const result = await inspectNaverPostForRebalance({
    blogId: body?.blogId,
    logNo,
  });

  return NextResponse.json(result);
}
