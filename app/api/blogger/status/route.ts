import { NextResponse } from "next/server";
import { checkBloggerAuth, resolveBloggerAccessToken } from "../../../../lib/blogger";

export const runtime = "nodejs";

export async function POST() {
  const accessToken = await resolveBloggerAccessToken();

  if (!accessToken) {
    return NextResponse.json(
      {
        ok: false,
        error:
          "No Blogger access token could be resolved. Set BLOGGER_ACCESS_TOKEN or BLOGGER_CLIENT_ID + BLOGGER_CLIENT_SECRET + BLOGGER_REFRESH_TOKEN.",
      },
      { status: 400 },
    );
  }

  try {
    const result = await checkBloggerAuth(accessToken);

    if (!result.ok) {
      return NextResponse.json(result, { status: result.status });
    }

    return NextResponse.json(result);
  } catch (error) {
    return NextResponse.json(
      {
        ok: false,
        error: "Failed to call Blogger API.",
        details: error instanceof Error ? error.message : String(error),
      },
      { status: 502 },
    );
  }
}
