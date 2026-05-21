import { NextResponse } from "next/server";
import { openTistoryLogin } from "../../../../lib/tistory-browser";

export const runtime = "nodejs";

export async function POST() {
  const result = await openTistoryLogin();
  return NextResponse.json(result);
}
