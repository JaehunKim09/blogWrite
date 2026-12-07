import { NextResponse } from "next/server";
import { openNaverLogin } from "../../../../lib/naver-browser";

export const runtime = "nodejs";

export async function POST() {
  const result = await openNaverLogin();
  return NextResponse.json(result);
}
