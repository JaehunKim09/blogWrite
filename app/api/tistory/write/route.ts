import { NextResponse } from "next/server";
import {
  completeBlogPostRecord,
  createBlogPostRecord,
  failBlogPostRecord,
} from "../../../../lib/blog-post-record";
import { notifyHermesBlogPublished } from "../../../../lib/hermes-discord-notification";
import { openTistoryWriter } from "../../../../lib/tistory-browser";

export const runtime = "nodejs";

type WriteRequest = {
  contentType?: "GENERAL" | "RESTAURANT" | "ISSUE";
  blogName?: string;
  title?: string;
  body?: string;
  tags?: string[];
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
    platform: "TISTORY",
    blogIdentifier: body.blogName,
    title,
    content,
    tags: body.tags,
    imagePaths: body.imagePaths,
    publishRequested,
  });

  try {
    const result = await openTistoryWriter({
      blogName: body.blogName,
      title,
      body: content,
      tags: body.tags ?? [],
      imagePaths: body.imagePaths ?? [],
      categoryName: body.categoryName?.trim(),
      publish: publishRequested,
    });
    const savedRecord = await completeBlogPostRecord(record.id, result);
    const notification = result.published
      ? await notifyHermesBlogPublished({
          platform: "Tistory",
          title,
          blogIdentifier: body.blogName,
          url: result.currentUrl,
          publishedAt: savedRecord.writtenAt,
        })
      : { sent: false as const, reason: "not-published" };

    if (!notification.sent && notification.reason !== "not-published") {
      console.error("[tistory/write] Hermes Discord notification failed:", notification.reason);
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
      { error: "티스토리 글쓰기 요청을 처리하지 못했습니다.", databaseId: record.id },
      { status: 500 },
    );
  }
}
