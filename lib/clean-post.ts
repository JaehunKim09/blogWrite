export function removeSourceSections(text: string) {
  const lines = text.split(/\r?\n/);
  const cleaned: string[] = [];
  const bannedHeading = /^(#{1,6}\s*)?[\s✅✔️▶️\-–—•*]*(출처|참고\s*자료|참고한\s*자료|관련\s*링크|관련\s*자료|기사\s*출처|sources|references|related links)\b/i;
  const sourcePhrase = /(출처\s*:|참고\s*:|자료\s*:|source\s*:|reference\s*:|according to|뉴스에 따르면|보도에 따르면|기사 원문|원문 보기|관련 기사)/i;

  for (const line of lines) {
    const trimmed = removeInlineSourceArtifacts(line).trim();

    if (bannedHeading.test(trimmed)) {
      break;
    }

    if (!trimmed) {
      cleaned.push("");
      continue;
    }

    if (containsUrl(trimmed)) {
      continue;
    }

    if (sourcePhrase.test(trimmed)) {
      continue;
    }

    cleaned.push(trimmed);
  }

  return cleaned.join("\n").replace(/\n{4,}/g, "\n\n\n").trim();
}

function containsUrl(text: string) {
  return /https?:\/\/|www\./i.test(text);
}

function removeInlineSourceArtifacts(text: string) {
  return text
    .replace(/【[^】]*†[^】]*】/g, "")
    .replace(/\[[^\]]+\]\(https?:\/\/[^)]+\)/gi, "")
    .replace(/https?:\/\/\S+/gi, "")
    .replace(/www\.\S+/gi, "");
}
