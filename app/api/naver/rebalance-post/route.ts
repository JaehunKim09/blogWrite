import { NextResponse } from "next/server";
import {
  addOpeningQuoteToCoupangDisclosureInExistingPost,
  addRepresentativeImageToExistingNaverPost,
  clickCurrentNaverPage,
  confirmCurrentNaverPostUpdate,
  getCurrentNaverControls,
  inspectNaverPostForRebalance,
  insertCoupangOglinkIntoExistingPost,
  insertTextIntoExistingNaverPost,
  makeExistingNaverPostMoreReadable,
  makeExistingNaverPostReadableAndInterleaved,
  moveExistingNaverImageAfterHeading,
  rebalanceNaverPost,
  removeExistingNaverImageByFileName,
  removeCoupangLinkFromExistingPost,
  replaceExistingNaverPostContentWithImages,
  replaceTextInExistingNaverPost,
  seoUpdateExistingNaverRestaurantPost,
  setExistingNaverPostCategory,
} from "../../../../lib/naver-browser";
import { createNaverRepresentativeThumbnail } from "../../../../lib/naver-thumbnail";

export const runtime = "nodejs";

type MaintenanceMode =
  | "rebalance"
  | "readability"
  | "readableRebalance"
  | "replace"
  | "insertText"
  | "replaceText"
  | "category"
  | "inspect"
  | "moveImageAfterHeading"
  | "removeImageByFileName"
  | "coupangCard"
  | "publishCurrent"
  | "controls"
  | "click"
  | "representativeImage"
  | "representativeStyle"
  | "seoUpdate"
  | "removeCoupang"
  | "fixCoupangDisclosureQuote";

type MaintenanceRequest = {
  blogId?: string;
  logNo?: string;
  mode?: unknown;
  x?: number;
  y?: number;
  title?: string;
  postBody?: string;
  insertText?: string;
  replacements?: Array<{ from: string; to: string }>;
  imagePaths?: string[];
  imagePath?: string;
  imageFileName?: string;
  headingText?: string;
  representativeTitle?: string;
  representativeSubtitle?: string;
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
};

const maintenanceModes = new Set<MaintenanceMode>([
  "rebalance",
  "readability",
  "readableRebalance",
  "replace",
  "insertText",
  "replaceText",
  "category",
  "inspect",
  "moveImageAfterHeading",
  "removeImageByFileName",
  "coupangCard",
  "publishCurrent",
  "controls",
  "click",
  "representativeImage",
  "representativeStyle",
  "seoUpdate",
  "removeCoupang",
  "fixCoupangDisclosureQuote",
]);

function isMaintenanceMode(value: unknown): value is MaintenanceMode {
  return typeof value === "string" && maintenanceModes.has(value as MaintenanceMode);
}

export async function POST(request: Request) {
  if (process.env.NAVER_MAINTENANCE_API_ENABLED !== "true") {
    return NextResponse.json({ error: "maintenance API disabled" }, { status: 404 });
  }

  const body = (await request.json().catch(() => null)) as MaintenanceRequest | null;
  if (!body) {
    return NextResponse.json({ error: "valid JSON body is required" }, { status: 400 });
  }

  const mode = body.mode === undefined ? "rebalance" : body.mode;
  if (!isMaintenanceMode(mode)) {
    return NextResponse.json({ error: "unsupported maintenance mode" }, { status: 400 });
  }

  if (mode === "publishCurrent") {
    return NextResponse.json(await confirmCurrentNaverPostUpdate({
      categoryName: body.categoryName,
      visibility: body.visibility,
    }));
  }

  if (mode === "controls") {
    return NextResponse.json(await getCurrentNaverControls());
  }

  if (mode === "click") {
    if (typeof body.x !== "number" || typeof body.y !== "number" || !Number.isFinite(body.x) || !Number.isFinite(body.y)) {
      return NextResponse.json({ error: "finite x and y coordinates are required" }, { status: 400 });
    }
    return NextResponse.json(await clickCurrentNaverPage({ x: body.x, y: body.y }));
  }

  const logNo = body.logNo?.trim() ?? "";
  if (!/^\d{6,20}$/.test(logNo)) {
    return NextResponse.json({ error: "a numeric logNo is required" }, { status: 400 });
  }

  let result;
  switch (mode) {
    case "replace":
      result = await replaceExistingNaverPostContentWithImages({
        blogId: body.blogId,
        logNo,
        title: body.title ?? "",
        body: body.postBody ?? "",
        imagePaths: Array.isArray(body.imagePaths) ? body.imagePaths : [],
        categoryName: body.categoryName,
        visibility: body.visibility,
      });
      break;
    case "readableRebalance":
      result = await makeExistingNaverPostReadableAndInterleaved({
        blogId: body.blogId,
        logNo,
        title: body.title,
      });
      break;
    case "insertText":
      result = await insertTextIntoExistingNaverPost({
        blogId: body.blogId,
        logNo,
        insertText: body.insertText ?? "",
      });
      break;
    case "replaceText":
      result = await replaceTextInExistingNaverPost({ blogId: body.blogId, logNo, replacements: body.replacements ?? [] });
      break;
    case "category":
      result = await setExistingNaverPostCategory({
        blogId: body.blogId,
        logNo,
        categoryName: body.categoryName ?? "AI뉴스로드",
      });
      break;
    case "seoUpdate":
      result = await seoUpdateExistingNaverRestaurantPost({
        blogId: body.blogId,
        logNo,
        title: body.title ?? "",
        categoryName: body.categoryName,
        visibility: body.visibility,
      });
      break;
    case "representativeStyle": {
      if (!body.imagePath?.trim()) {
        return NextResponse.json({ error: "대표사진 원본 imagePath가 필요합니다." }, { status: 400 });
      }
      const generated = await createNaverRepresentativeThumbnail({
        sourcePath: body.imagePath,
        title: body.representativeTitle?.trim() || body.title?.trim() || "맛집 후기",
        subtitle: body.representativeSubtitle?.trim() || "맛집 후기",
      });
      const updated = await addRepresentativeImageToExistingNaverPost({
        blogId: body.blogId,
        logNo,
        imagePath: generated.outputPath,
        categoryName: body.categoryName,
        visibility: body.visibility,
      });
      result = { ...updated, representativeImage: generated };
      break;
    }
    case "representativeImage":
      result = await addRepresentativeImageToExistingNaverPost({
        blogId: body.blogId,
        logNo,
        imagePath: body.imagePath ?? "",
        categoryName: body.categoryName,
        visibility: body.visibility,
      });
      break;
    case "inspect":
      result = await inspectNaverPostForRebalance({ blogId: body.blogId, logNo });
      break;
    case "moveImageAfterHeading":
      result = await moveExistingNaverImageAfterHeading({
        blogId: body.blogId,
        logNo,
        imageFileName: body.imageFileName ?? "",
        headingText: body.headingText ?? "",
        categoryName: body.categoryName,
        visibility: body.visibility,
      });
      break;
    case "removeImageByFileName":
      result = await removeExistingNaverImageByFileName({
        blogId: body.blogId,
        logNo,
        imageFileName: body.imageFileName ?? "",
        categoryName: body.categoryName,
        visibility: body.visibility,
      });
      break;
    case "coupangCard":
      result = await insertCoupangOglinkIntoExistingPost({
        blogId: body.blogId,
        logNo,
        link: body.insertText ?? "",
        categoryName: body.categoryName,
        visibility: body.visibility,
      });
      break;
    case "removeCoupang":
      result = await removeCoupangLinkFromExistingPost({
        blogId: body.blogId,
        logNo,
        link: body.insertText ?? "",
        categoryName: body.categoryName,
        visibility: body.visibility,
      });
      break;
    case "fixCoupangDisclosureQuote":
      result = await addOpeningQuoteToCoupangDisclosureInExistingPost({ blogId: body.blogId, logNo });
      break;
    case "readability":
      result = await makeExistingNaverPostMoreReadable({ blogId: body.blogId, logNo });
      break;
    case "rebalance":
      result = await rebalanceNaverPost({ blogId: body.blogId, logNo });
      break;
  }

  return NextResponse.json(result);
}
