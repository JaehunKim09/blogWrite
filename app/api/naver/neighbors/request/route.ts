import { NextResponse } from "next/server";
import { sendNaverNeighborRequests } from "../../../../../lib/naver-browser";

export const runtime = "nodejs";

type NeighborTarget = {
  blogId?: string;
  blogUrl?: string;
  sourceUrl?: string;
  keyword?: string;
};

type RequestBody = {
  candidates?: NeighborTarget[];
  message?: string;
  dryRun?: boolean;
  dailyLimit?: number;
  delayRangeMs?: [number, number];
  confirmToken?: string;
};

export async function POST(request: Request) {
  const body = (await request.json().catch(() => null)) as RequestBody | null;
  const candidates = Array.isArray(body?.candidates) ? body.candidates : [];
  const normalizedCandidates = candidates
    .map((candidate) => ({
      blogId: candidate.blogId?.trim() ?? "",
      blogUrl: candidate.blogUrl,
      sourceUrl: candidate.sourceUrl,
      keyword: candidate.keyword,
    }))
    .filter((candidate) => candidate.blogId);

  if (!normalizedCandidates.length) {
    return NextResponse.json({ error: "승인된 candidates가 필요합니다." }, { status: 400 });
  }

  const result = await sendNaverNeighborRequests({
    candidates: normalizedCandidates,
    message: body?.message ?? "",
    dryRun: body?.dryRun !== false,
    dailyLimit: body?.dailyLimit,
    delayRangeMs: body?.delayRangeMs,
    confirmToken: body?.confirmToken,
  });

  return NextResponse.json(result);
}
