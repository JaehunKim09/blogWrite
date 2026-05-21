import { NextResponse } from "next/server";
import { checkNaverSession } from "../../../../lib/naver-browser";

export const runtime = "nodejs";

export async function POST() {
  const result = await checkNaverSession();
  return NextResponse.json(result);
}
