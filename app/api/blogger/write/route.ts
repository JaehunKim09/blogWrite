import { NextResponse } from "next/server";
import {
  BloggerApiError,
  formatBloggerContent,
  insertBloggerPost,
  normalizeBloggerLabels,
  prependGoogleMap,
  resolveBloggerAccessToken,
  resolveBloggerBlogId,
} from "../../../../lib/blogger";
import {
  completeBlogPostRecord,
  createBlogPostRecord,
  failBlogPostRecord,
} from "../../../../lib/blog-post-record";
import { notifyHermesBlogPublished } from "../../../../lib/hermes-discord-notification";

export const runtime = "nodejs";

type WriteRequest = {
  contentType?: "GENERAL" | "RESTAURANT" | "ISSUE";
  blogId?: string;
  title?: string;
  body?: string;
  tags?: string[];
  address?: string;
  placeName?: string;
  publish?: boolean;
};

export async function POST(request: Request) {
  let body: WriteRequest;

  try {
    body = (await request.json()) as WriteRequest;
  } catch {
    return NextResponse.json({ error: "요청 본문은 유효한 JSON이어야 합니다." }, { status: 400 });
  }

  if (!body.body?.trim()) {
    return NextResponse.json({ error: "블로그 본문 내용이 필요합니다." }, { status: 400 });
  }

  if (body.contentType === "RESTAURANT" && !body.address?.trim()) {
    return NextResponse.json({ error: "맛집 Blogger 글에는 정확한 주소가 필요합니다." }, { status: 400 });
  }

  const title = body.title?.trim() || "제목 없음";
  const content = body.body.trim();
  const labels = normalizeBloggerLabels(body.tags);
  const bloggerContent = prependGoogleMap(formatBloggerContent(content), body.address, body.placeName);
  const publishRequested = body.publish === true;
  const accessToken = await resolveBloggerAccessToken();

  if (!accessToken) {
    return NextResponse.json(
      { error: "Blogger OAuth 인증정보를 확인할 수 없습니다." },
      { status: 400 },
    );
  }

  let blogId: string;

  try {
    blogId = await resolveBloggerBlogId(accessToken, body.blogId);
  } catch (error) {
    return bloggerErrorResponse(error);
  }

  const record = await createBlogPostRecord({
    contentType: body.contentType,
    platform: "BLOGGER",
    blogIdentifier: blogId,
    title,
    content: bloggerContent,
    tags: labels,
    publishRequested,
  });

  try {
    const post = await insertBloggerPost({
      accessToken,
      blogId,
      title,
      content: bloggerContent,
      labels,
      publish: publishRequested,
    });
    const result = {
      loggedIn: true,
      filled: true,
      published: publishRequested && post.status !== "DRAFT",
      currentUrl: post.url ?? post.selfLink,
    };
    const savedRecord = await completeBlogPostRecord(record.id, result);
    const notification = result.published
      ? await notifyHermesBlogPublished({
          platform: "Blogger",
          title,
          blogIdentifier: blogId,
          url: post.url,
          publishedAt: savedRecord.writtenAt,
        })
      : { sent: false as const, reason: "not-published" };

    if (!notification.sent && notification.reason !== "not-published") {
      console.error("[blogger/write] Hermes Discord notification failed:", notification.reason);
    }

    return NextResponse.json({
      ok: true,
      blogId,
      postId: post.id,
      title: post.title ?? title,
      url: post.url,
      status: post.status ?? (publishRequested ? "LIVE" : "DRAFT"),
      published: result.published,
      databaseId: savedRecord.id,
      writtenAt: savedRecord.writtenAt,
      notification,
    });
  } catch (error) {
    await failBlogPostRecord(record.id, error).catch(console.error);
    return bloggerErrorResponse(error, record.id);
  }
}

function bloggerErrorResponse(error: unknown, databaseId?: string) {
  if (error instanceof BloggerApiError) {
    const status = error.status >= 400 && error.status < 600 ? error.status : 502;
    return NextResponse.json(
      { error: error.message, details: error.details, databaseId },
      { status },
    );
  }

  return NextResponse.json(
    {
      error: "Blogger 글쓰기 요청을 처리하지 못했습니다.",
      details: error instanceof Error ? error.message : String(error),
      databaseId,
    },
    { status: 502 },
  );
}
