import { NextResponse } from "next/server";
import {
  completeBlogPostRecord,
  createBlogPostRecord,
  failBlogPostRecord,
} from "../../../../lib/blog-post-record";
import { notifyHermesBlogPublished } from "../../../../lib/hermes-discord-notification";
import { openNaverWriter } from "../../../../lib/naver-browser";

export const runtime = "nodejs";

type WriteRequest = {
  contentType?: "GENERAL" | "RESTAURANT" | "ISSUE";
  blogId?: string;
  title?: string;
  body?: string;
  imagePaths?: string[];
  categoryName?: string;
  publish?: boolean;
};

export async function POST(request: Request) {
  const body = (await request.json()) as WriteRequest;

  if (!body.body?.trim()) {
    return NextResponse.json({ error: "블로그 본문 내용이 필요합니다." }, { status: 400 });
  }

  const title = body.title?.trim() || "제목 없음";
  const content = body.body.trim();
  const publishRequested = body.publish === true;
  const record = await createBlogPostRecord({
    contentType: body.contentType,
    platform: "NAVER",
    blogIdentifier: body.blogId,
    title,
    content,
    imagePaths: body.imagePaths,
    publishRequested,
  });

  try {
    const result = await openNaverWriter({
      blogId: body.blogId,
      title,
      body: content,
      imagePaths: body.imagePaths ?? [],
      categoryName: body.categoryName?.trim(),
      publish: publishRequested,
    });
    const savedRecord = await completeBlogPostRecord(record.id, result);
    const notification = result.published
      ? await notifyHermesBlogPublished({
          platform: "Naver",
          title,
          blogIdentifier: body.blogId,
          url: result.currentUrl,
          publishedAt: savedRecord.writtenAt,
        })
      : { sent: false as const, reason: "not-published" };

    if (!notification.sent && notification.reason !== "not-published") {
      console.error("[naver/write] Hermes Discord notification failed:", notification.reason);
    }

    return NextResponse.json({
      ...result,
      databaseId: savedRecord.id,
      writtenAt: savedRecord.writtenAt,
      notification,
    });
  } catch (error) {
    await failBlogPostRecord(record.id, error).catch(console.error);
    return NextResponse.json(
      { error: "네이버 글쓰기 요청을 처리하지 못했습니다.", databaseId: record.id },
      { status: 500 },
    );
  }
}
