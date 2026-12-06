import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse } from "next/server";
import { db } from "../../../lib/db";

export const runtime = "nodejs";

const MODEL = process.env.OLLAMA_MODEL || "blog-publisher";
const OLLAMA_BASE_URL = (process.env.OLLAMA_BASE_URL || "http://127.0.0.1:11434").replace(/\/$/, "");
const SOURCE_ROOT = process.env.BLOG_WORKSPACE_ROOT?.trim() || process.cwd();

const documentationFiles = [
  "BLOG_WRITING_GUIDE.md",
  path.join("blog-guides", "naver.md"),
  path.join("docs", "naver-publish-contract.md"),
  path.join("docs", "naver-auto-publish.md"),
  path.join("docs", "blog-runtime-rules.md"),
  "README.md"
];

const codeFiles = {
  naverWrite: path.join("app", "api", "naver", "write", "route.ts"),
  naverBrowser: path.join("lib", "naver-browser.ts"),
  naverInspect: path.join("app", "api", "naver", "inspect-post", "route.ts"),
  naverRebalance: path.join("app", "api", "naver", "rebalance-post", "route.ts"),
  tistoryWrite: path.join("app", "api", "tistory", "write", "route.ts"),
  databaseSchema: path.join("prisma", "schema.prisma")
} as const;

type ChatMessageInput = { role: "user" | "assistant"; content: string };

type ChatRequest = {
  sessionId?: string;
  messages?: ChatMessageInput[];
  postId?: string;
  blogPostId?: string;
};

async function readSource(relativePath: string, maxLength = 4500) {
  try {
    const content = await readFile(path.join(SOURCE_ROOT, relativePath), "utf8");
    return `\n--- SOURCE: ${relativePath} ---\n${content.slice(0, maxLength)}`;
  } catch {
    return `\n--- SOURCE UNAVAILABLE: ${relativePath} ---`;
  }
}

async function readRelevantCode(relativePath: string) {
  try {
    const content = await readFile(path.join(SOURCE_ROOT, relativePath), "utf8");
    if (!relativePath.endsWith("naver-browser.ts")) {
      return `\n--- SOURCE: ${relativePath} ---\n${content.slice(0, 8000)}`;
    }

    const markers = [
      "export async function openNaverWriter",
      "async function confirmNaverPublishPanel",
      "export async function inspectNaverPostForRebalance",
      "export async function rebalanceNaverPost"
    ];
    const windows = markers.flatMap((marker) => {
      const index = content.indexOf(marker);
      return index >= 0 ? [content.slice(Math.max(0, index - 500), index + 4200)] : [];
    });
    return `\n--- SOURCE: ${relativePath} (relevant functions) ---\n${windows.join("\n\n")}`;
  } catch {
    return `\n--- SOURCE UNAVAILABLE: ${relativePath} ---`;
  }
}

function selectCodeFiles(question: string) {
  const selected = new Set<string>();
  const normalized = question.toLowerCase();

  if (/네이버|naver|발행|게시|publish|로그인|카테고리|이미지|smarteditor/.test(normalized)) {
    selected.add(codeFiles.naverWrite);
    selected.add(codeFiles.naverBrowser);
  }
  if (/기존|수정|재배치|유지보수|inspect|rebalance/.test(normalized)) {
    selected.add(codeFiles.naverInspect);
    selected.add(codeFiles.naverRebalance);
  }
  if (/티스토리|tistory|카카오/.test(normalized)) selected.add(codeFiles.tistoryWrite);
  if (/db|데이터베이스|기록|초안|발행 이력|수정 이력|스키마|대화/.test(normalized)) selected.add(codeFiles.databaseSchema);

  return [...selected];
}

async function loadSourceContext(question: string) {
  const documentation = await Promise.all(documentationFiles.map((file) => readSource(file)));
  const selectedCode = selectCodeFiles(question);
  const code = await Promise.all(selectedCode.map((file) => readRelevantCode(file)));
  return [...documentation, ...code].join("\n");
}

async function loadDatabaseContext(question: string, sessionId?: string) {
  const parts: string[] = [];
  if (sessionId) {
    const session = await db.chatSession.findUnique({
      where: { id: sessionId },
      include: { post: true, blogPost: true }
    });
    if (session?.post || session?.blogPost) {
      parts.push(`연결된 글 기록:\n${JSON.stringify({ post: session.post, blogPost: session.blogPost }, null, 2)}`);
    }
  }

  if (/최근|마지막|발행|게시|실패|초안|기록|상태|수정/.test(question)) {
    const [blogPosts, posts] = await Promise.all([
      db.blogPost.findMany({ orderBy: { writtenAt: "desc" }, take: 8 }),
      db.post.findMany({ orderBy: { updatedAt: "desc" }, take: 8 })
    ]);
    parts.push(`최근 발행 요청 기록:\n${JSON.stringify(blogPosts, null, 2)}`);
    parts.push(`최근 초안 기록:\n${JSON.stringify(posts, null, 2)}`);
  }

  return parts.length ? `\n--- DATABASE CONTEXT ---\n${parts.join("\n")}` : "";
}

const baseInstructions = `
너는 'AI 블로그 자동발행 시스템 상담봇'이다. 사용자의 목표는 블로그 글 자체를 무조건 생성하는 것이 아니라, 기존 Auto Blog Writer에 Llama를 연결하고 자동 작성·검수·발행·기록·장애 대응을 설계하고 운영하는 것이다.

핵심 역할:
- 현재 프로젝트의 발행 구조와 코드가 어떻게 동작하는지 설명한다.
- Llama, 프롬프트, 소스 검색, RAG, DB, 대화 기록을 어떻게 연결할지 안내한다.
- 네이버 자동발행의 로그인·에디터 입력·이미지·카테고리·공개 검증 흐름을 설명한다.
- 현재 네이버 신규 글 입력은 공식 SmartEditor API 호출이 아니라 Playwright로 SmartEditor 화면을 열고 DOM·키보드·클립보드·파일 업로드를 조작한다.
- 기존 글 검사·재배치·수정 일부에서 window.SmartEditor.getEditor("blogpc001") 내부 객체를 사용하지만, 이것은 공개 외부 API가 아니라 로그인된 SmartEditor 페이지 안의 내부 객체 접근이다.
- 발행 실패·로그인 실패·중복 발행·검증 미완료 문제의 원인과 확인 순서를 제시한다.
- 사용자가 명시적으로 원고 작성을 요청할 때만 글 작성 모드로 전환한다. 그 외에는 자동발행 시스템 구축·운영 질문으로 해석한다.

답변 규칙:
- 한국어 존댓말로 결론부터 간결하게 답한다.
- 제공된 소스와 DB에 없는 구현 세부사항은 추측하지 말고 확인 필요라고 말한다.
- 실제 발행 완료, 공개 URL, 로그인 상태, 검증 완료를 확인하지 못했으면 완료라고 말하지 않는다.
- 공개 발행, 기존 글 수정, 삭제성 작업은 사용자의 최종 승인이 필요한 외부 작업이다.
- 기존 글 수정은 전체 덮어쓰기보다 요청 범위만 좁게 수정하고 수동 수정·지도·링크·제휴 고지를 보존한다.
- AEO(Answer Engine Optimization)는 글 전체를 질문·답변 문답식으로 만드는 규칙이 아니다. 서론은 사용자의 실제 느낌과 방문·주문 계기를 먼저 담고, 핵심 답변 요약은 그 뒤에 보조적으로 배치한다. 질문형 소제목은 꼭 필요한 1~2개만 사용하고 자연스러운 후기형 소제목을 우선한다.
- 새 글 작성 규칙에는 '핵심 답변 요약 → 상단 정보 블록 → 질문형 소제목별 직접 답변 → 실제 경험·확인 정보·개인 의견 구분 → 추천 대상/아쉬운 점'을 추가하되, 기존 모바일 문체와 사진 배치를 유지한다.
- 기존 글에 AEO를 적용할 때는 전체 재작성하지 않고, 첫 문단·상단 요약·관련 소제목만 targeted replacement로 보강한다.
- AEO 적용 여부는 실제 공개 페이지의 첫 답변, 질문형 소제목, 핵심 정보와 원문·이미지·수동 수정 보존 여부를 다시 확인한다.
- 답변에는 가능하면 '현재 구조', '추천 방법', '확인할 파일·DB', '주의점'을 포함한다.
- 이전 대화의 지시와 현재 질문을 연결하되, 충돌하면 현재 질문을 우선한다.
`;

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as ChatRequest;
    const incoming = Array.isArray(body.messages)
      ? body.messages.filter((message) => (message.role === "user" || message.role === "assistant") && typeof message.content === "string" && message.content.trim()).slice(-20)
      : [];
    if (!incoming.length) return NextResponse.json({ error: "질문을 입력해주세요." }, { status: 400 });

    let sessionId = body.sessionId;
    if (!sessionId) {
      const firstUser = incoming.find((message) => message.role === "user");
      const session = await db.chatSession.create({
        data: {
          title: firstUser?.content.slice(0, 80) || "블로그 자동화 상담",
          postId: body.postId,
          blogPostId: body.blogPostId
        }
      });
      sessionId = session.id;
    }

    const stored = await db.chatMessage.findMany({ where: { sessionId }, orderBy: { createdAt: "asc" } });
    const storedPrefixMatches = stored.every((message, index) => incoming[index]?.role === message.role && incoming[index]?.content === message.content);
    const lastIncoming = incoming[incoming.length - 1];
    const lastStored = stored[stored.length - 1];
    const lastMessageAlreadyStored = Boolean(lastIncoming && lastStored && lastIncoming.role === lastStored.role && lastIncoming.content === lastStored.content);
    const newMessages = lastMessageAlreadyStored ? [] : storedPrefixMatches ? incoming.slice(stored.length) : incoming.slice(-1);
    for (const message of newMessages) {
      await db.chatMessage.create({ data: { sessionId, role: message.role, content: message.content } });
    }

    const history = [...stored.map((message) => ({ role: message.role as "user" | "assistant", content: message.content })), ...newMessages].slice(-12);
    const latestQuestion = [...history].reverse().find((message) => message.role === "user")?.content || "";
    const [sourceContext, databaseContext] = await Promise.all([
      loadSourceContext(latestQuestion),
      loadDatabaseContext(latestQuestion, sessionId)
    ]);

    const response = await fetch(`${OLLAMA_BASE_URL}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: MODEL,
        messages: [{ role: "system", content: baseInstructions + sourceContext + databaseContext }, ...history],
        stream: false,
        options: { temperature: 0.25 }
      }),
      cache: "no-store"
    });
    if (!response.ok) return NextResponse.json({ error: `Ollama 요청 실패 (${response.status})` }, { status: 502 });

    const result = (await response.json()) as { message?: { content?: string }; model?: string; done?: boolean };
    const answer = result.message?.content || "응답을 받지 못했습니다.";
    await db.chatMessage.create({ data: { sessionId, role: "assistant", content: answer, model: result.model || MODEL } });
    await db.chatSession.update({ where: { id: sessionId }, data: { updatedAt: new Date() } });

    return NextResponse.json({ sessionId, answer, model: result.model || MODEL, done: result.done === true, codeSources: selectCodeFiles(latestQuestion) });
  } catch (error) {
    const message = error instanceof Error ? error.message : "알 수 없는 오류";
    return NextResponse.json({ error: `챗봇 연결 실패: ${message}` }, { status: 500 });
  }
}
