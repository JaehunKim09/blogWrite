import { existsSync } from "node:fs";
import path from "node:path";
import sharp from "sharp";

export type NaverThumbnailOptions = {
  sourcePath: string;
  title: string;
  subtitle?: string;
};

function escapeXml(value: string) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/\"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function safeBaseName(value: string) {
  return value.replace(/[\\/:*?\"<>|]/g, "_").replace(/\s+/g, " ").trim().slice(0, 80) || "대표사진";
}

export async function createNaverRepresentativeThumbnail({
  sourcePath,
  title,
  subtitle,
}: NaverThumbnailOptions) {
  const resolvedSource = path.resolve(sourcePath);
  if (!existsSync(resolvedSource)) {
    throw new Error(`대표사진 원본을 찾을 수 없습니다: ${resolvedSource}`);
  }

  const outputPath = path.join(
    path.dirname(resolvedSource),
    `${path.parse(resolvedSource).name}-대표-좌정렬.jpg`,
  );
  const safeTitle = escapeXml(title.trim());
  const safeSubtitle = subtitle?.trim() ? escapeXml(subtitle.trim()) : "";
  const subtitleMarkup = safeSubtitle
    ? `<text x="100" y="956" text-anchor="start" font-family="Malgun Gothic, Arial, sans-serif" font-size="62" font-weight="800" fill="#ffffff" stroke="#111111" stroke-width="4" paint-order="stroke">${safeSubtitle}</text>`
    : "";

  const overlay = Buffer.from(`<svg width="1080" height="1080" xmlns="http://www.w3.org/2000/svg">
    <rect x="18" y="18" width="1044" height="1044" rx="8" fill="none" stroke="#ffffff" stroke-width="12"/>
    <rect x="48" y="72" width="235" height="54" rx="27" fill="#111111" fill-opacity="0.62"/>
    <text x="166" y="108" text-anchor="middle" font-family="Malgun Gothic, Arial, sans-serif" font-size="25" font-weight="700" fill="#ffffff">맛집 후기</text>
    <rect x="48" y="788" width="984" height="222" rx="18" fill="#000000" fill-opacity="0.48"/>
    <text x="100" y="870" text-anchor="start" font-family="Malgun Gothic, Arial, sans-serif" font-size="70" font-weight="800" fill="#ffffff" stroke="#111111" stroke-width="4" paint-order="stroke">${safeTitle}</text>
    ${subtitleMarkup}
  </svg>`);

  await sharp(resolvedSource)
    .rotate()
    .resize(1080, 1080, { fit: "cover", position: "centre" })
    .composite([{ input: overlay }])
    .jpeg({ quality: 94 })
    .toFile(outputPath);

  return {
    sourcePath: resolvedSource,
    outputPath,
    fileName: path.basename(outputPath),
    title: safeBaseName(title),
    subtitle: subtitle ? safeBaseName(subtitle) : undefined,
    width: 1080,
    height: 1080,
  };
}
