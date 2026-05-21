import { NextResponse } from "next/server";
import { startAutoIssueScheduler } from "../../../../lib/auto-issue-scheduler";

export const runtime = "nodejs";

export async function POST() {
  return NextResponse.json(startAutoIssueScheduler());
}

export async function GET() {
  return NextResponse.json(startAutoIssueScheduler());
}
