import { db } from "./db";

type WriteResult = {
  loggedIn?: boolean;
  filled?: boolean;
  published?: boolean;
  currentUrl?: string;
};

type CreateBlogPostRecordInput = {
  contentType?: "GENERAL" | "RESTAURANT" | "ISSUE";
  platform: "NAVER" | "TISTORY" | "BLOGGER";
  blogIdentifier?: string;
  title: string;
  content: string;
  tags?: string[];
  imagePaths?: string[];
  publishRequested: boolean;
};

export function createBlogPostRecord(input: CreateBlogPostRecordInput) {
  return db.blogPost.create({
    data: {
      contentType: input.contentType ?? "GENERAL",
      platform: input.platform,
      blogIdentifier: input.blogIdentifier?.trim() || null,
      title: input.title,
      content: input.content,
      tags: JSON.stringify(input.tags ?? []),
      imagePaths: JSON.stringify(input.imagePaths ?? []),
      publishRequested: input.publishRequested,
    },
  });
}

function writeStatus(result: WriteResult) {
  if (result.published) return "PUBLISHED";
  if (result.loggedIn === false) return "LOGIN_REQUIRED";
  if (result.filled) return "EDITOR_FILLED";
  return "EDITOR_OPENED";
}

export function completeBlogPostRecord(id: string, result: WriteResult) {
  return db.blogPost.update({
    where: { id },
    data: {
      filled: result.filled === true,
      published: result.published === true,
      status: writeStatus(result),
      editorUrl: result.currentUrl ?? null,
      errorMessage: null,
    },
  });
}

export function failBlogPostRecord(id: string, error: unknown) {
  return db.blogPost.update({
    where: { id },
    data: {
      status: "FAILED",
      errorMessage: error instanceof Error ? error.message : "알 수 없는 오류",
    },
  });
}
