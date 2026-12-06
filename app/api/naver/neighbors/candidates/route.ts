import { NextResponse } from "next/server";
import { collectNaverNeighborCandidates } from "../../../../../lib/naver-browser";

export const runtime = "nodejs";

type CandidateRequest = {
  keywords?: string[] | string;
  limit?: number;
  perKeywordLimit?: number;
  excludeBlogIds?: string[];
};

function normalizeKeywords(value: CandidateRequest["keywords"]) {
  if (Array.isArray(value)) {
    return value.map((keyword) => keyword.trim()).filter(Boolean);
  }

  if (typeof value === "string") {
    return value
      .split(/[,\n]/)
      .map((keyword) => keyword.trim())
      .filter(Boolean);
  }

  return [];
}

export async function POST(request: Request) {
  const body = (await request.json().catch(() => null)) as CandidateRequest | null;
  const keywords = normalizeKeywords(body?.keywords);

  if (!keywords.length) {
    return NextResponse.json({ error: "keywords가 필요합니다." }, { status: 400 });
  }

  const result = await collectNaverNeighborCandidates({
    keywords,
    limit: body?.limit,
    perKeywordLimit: body?.perKeywordLimit,
    excludeBlogIds: body?.excludeBlogIds,
  });

  return NextResponse.json(result);
}
