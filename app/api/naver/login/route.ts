import { NextResponse } from "next/server";
import { openNaverLogin } from "../../../../lib/naver-browser";

export const runtime = "nodejs";

export async function POST() {
  await openNaverLogin();
  return NextResponse.json({ ok: true });
}
