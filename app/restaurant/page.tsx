"use client";

import { FormEvent, useMemo, useState } from "react";
import {
  Button,
  ControlPanel,
  DashboardShell,
  EditorWorkspace,
  Field,
  LoadingNotice,
  SegmentButton,
  WorkspaceHeader
} from "../components/dashboard-ui";

type GenerateResponse = {
  naverDraft: string;
  bloggerDraft: string;
  bloggerLabels: string[];
  source: "openai" | "sample";
  usage?: {
    input_tokens?: number;
    output_tokens?: number;
    total_tokens?: number;
  } | null;
};

type WriteResponse = {
  error?: string;
  filled?: boolean;
  copied?: boolean;
  loggedIn?: boolean;
  ok?: boolean;
  status?: string;
  url?: string;
};

const defaultNaverDraft = "주제를 입력하고 생성 버튼을 누르면 네이버용 한국어 초안이 표시됩니다.";
const defaultBloggerDraft = "Enter a topic and generate a post to see the English Blogger draft.";

export default function RestaurantWriterPage() {
  const [topic, setTopic] = useState("");
  const [keywords, setKeywords] = useState("");
  const [visitedMenus, setVisitedMenus] = useState("");
  const [address, setAddress] = useState("");
  const [notes, setNotes] = useState("");
  const [blogId, setBlogId] = useState("kknuhet");
  const [naverDraft, setNaverDraft] = useState(defaultNaverDraft);
  const [bloggerDraft, setBloggerDraft] = useState(defaultBloggerDraft);
  const [bloggerLabels, setBloggerLabels] = useState<string[]>([]);
  const [active, setActive] = useState<"naver" | "blogger">("naver");
  const [source, setSource] = useState<GenerateResponse["source"] | null>(null);
  const [usage, setUsage] = useState<GenerateResponse["usage"]>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isNaverLoading, setIsNaverLoading] = useState(false);
  const [isBloggerLoading, setIsBloggerLoading] = useState(false);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const activeDraft = active === "naver" ? naverDraft : bloggerDraft;

  const status = useMemo(() => {
    if (source === "openai") return "AI 초안 생성 완료";
    if (source === "sample") return "샘플 초안 생성 완료";
    return "대기 중";
  }, [source]);
  const displayStatus = isLoading
    ? "블로그 글 생성 중"
    : isNaverLoading
      ? "네이버 작업 처리 중"
      : isBloggerLoading
        ? "Blogger 작업 처리 중"
        : statusMessage || status;

  async function handleGenerate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setStatusMessage("");

    if (!topic.trim()) {
      setError("글 주제 또는 제목을 입력해주세요.");
      return;
    }

    if (!address.trim()) {
      setError("정확한 도로명 주소를 입력해주세요.");
      return;
    }

    setIsLoading(true);
    await waitForPaint();

    try {
      const response = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          audience: "네이버 블로그 맛집 후기 독자",
          tone: "자연스러운 방문 후기 말투",
          keywords,
          notes: [
            notes,
            `정확한 주소: ${address.trim()}`,
            visitedMenus ? `내가 먹은 메뉴: ${visitedMenus}` : "",
            visitedMenus
              ? "내가 먹은 메뉴의 가격은 웹 검색으로 확인 가능한 경우 정확히 적고, 확인하지 못하면 추측하지 말고 '가격 확인 필요'라고 표시."
              : ""
          ]
            .filter(Boolean)
            .join("\n"),
          styleGuide: ""
        })
      });
      const data = (await response.json()) as Partial<GenerateResponse> & { error?: string };

      if (!response.ok) {
        throw new Error(data.error ?? "블로그 초안 생성에 실패했습니다.");
      }

      setNaverDraft(data.naverDraft ?? "");
      setBloggerDraft(data.bloggerDraft ?? "");
      setBloggerLabels(data.bloggerLabels ?? []);
      setActive("naver");
      setSource(data.source ?? null);
      setUsage(data.usage ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "알 수 없는 오류가 발생했습니다.");
    } finally {
      setIsLoading(false);
    }
  }

  async function handleCopy() {
    await navigator.clipboard.writeText(activeDraft);
    setStatusMessage("초안을 클립보드에 복사했습니다.");
  }

  async function handleNaverLogin() {
    setError("");
    setStatusMessage("");
    setIsNaverLoading(true);

    try {
      const response = await fetch("/api/naver/login", { method: "POST" });
      const data = (await response.json()) as { error?: string };

      if (!response.ok) throw new Error(data.error ?? "네이버 로그인 창을 열지 못했습니다.");
      setStatusMessage("열린 브라우저에서 네이버 로그인을 완료한 뒤 세션 확인을 눌러주세요.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "네이버 로그인 창을 열지 못했습니다.");
    } finally {
      setIsNaverLoading(false);
    }
  }

  async function handleCheckNaverSession() {
    setError("");
    setStatusMessage("");
    setIsNaverLoading(true);

    try {
      const response = await fetch("/api/naver/status", { method: "POST" });
      const data = (await response.json()) as { error?: string; loggedIn?: boolean };

      if (!response.ok) throw new Error(data.error ?? "세션 확인에 실패했습니다.");
      setStatusMessage(
        data.loggedIn
          ? "네이버 로그인 세션을 확인했습니다."
          : "아직 전용 브라우저 프로필에 로그인되어 있지 않습니다."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "세션 확인에 실패했습니다.");
    } finally {
      setIsNaverLoading(false);
    }
  }

  async function handleOpenNaverBlog() {
    const title = extractTitle(naverDraft) || topic || "제목 없음";
    const body = removeMarkdownTitle(naverDraft);
    setError("");
    setStatusMessage("");
    setIsNaverLoading(true);

    try {
      await navigator.clipboard.writeText(naverDraft);
      const response = await fetch("/api/naver/write", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contentType: "RESTAURANT", blogId, title, body })
      });
      const data = (await response.json()) as WriteResponse;

      if (!response.ok) throw new Error(data.error ?? "네이버 글쓰기 화면을 열지 못했습니다.");
      if (data.loggedIn === false) {
        setStatusMessage("네이버 로그인이 필요합니다. 열린 브라우저에서 로그인한 뒤 다시 눌러주세요.");
        return;
      }

      setStatusMessage(
        data.filled
          ? "네이버 글쓰기 화면을 열고 자동 입력을 시도했습니다."
          : "네이버 글쓰기 화면을 열었습니다. 초안은 클립보드에 복사했습니다."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "네이버 글쓰기 화면을 열지 못했습니다.");
    } finally {
      setIsNaverLoading(false);
    }
  }

  async function handleCheckBlogger() {
    setError("");
    setStatusMessage("");
    setIsBloggerLoading(true);

    try {
      const response = await fetch("/api/blogger/status", { method: "POST" });
      const data = (await response.json()) as { error?: string; ok?: boolean; totalItems?: number };

      if (!response.ok) throw new Error(data.error ?? "Blogger 연결을 확인하지 못했습니다.");
      setStatusMessage(`Blogger 연결 정상 · 블로그 ${data.totalItems ?? 0}개`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Blogger 연결을 확인하지 못했습니다.");
    } finally {
      setIsBloggerLoading(false);
    }
  }

  async function handleSaveBloggerDraft() {
    const title = extractTitle(bloggerDraft) || topic || "Untitled";
    const body = removeMarkdownTitle(bloggerDraft);
    setError("");
    setStatusMessage("");
    setIsBloggerLoading(true);

    try {
      const response = await fetch("/api/blogger/write", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contentType: "RESTAURANT",
          title,
          body,
          tags: bloggerLabels,
          placeName: topic,
          address: address.trim(),
          publish: false
        })
      });
      const data = (await response.json()) as WriteResponse;

      if (!response.ok) throw new Error(data.error ?? "Blogger 초안 저장에 실패했습니다.");
      setStatusMessage("Blogger에 초안으로 저장했습니다.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Blogger 초안 저장에 실패했습니다.");
    } finally {
      setIsBloggerLoading(false);
    }
  }

  return (
    <DashboardShell
      active="restaurant"
      title="맛집 블로그 작성"
      subtitle="방문 정보와 키워드를 정리해 플랫폼별 발행까지 이어갑니다."
    >
      <WorkspaceHeader
        status={displayStatus}
        error={error}
        usage={usage}
        actions={
          <>
            <SegmentButton type="button" active={active === "naver"} onClick={() => setActive("naver")}>
              네이버 한국어
            </SegmentButton>
            <SegmentButton type="button" active={active === "blogger"} onClick={() => setActive("blogger")}>
              Blogger English
            </SegmentButton>
            <Button type="button" onClick={handleCopy}>
              복사
            </Button>
            <Button type="button" onClick={handleNaverLogin} disabled={isNaverLoading}>
              네이버 로그인
            </Button>
            <Button type="button" onClick={handleCheckNaverSession} disabled={isNaverLoading}>
              세션 확인
            </Button>
            <Button type="button" onClick={handleOpenNaverBlog} disabled={isNaverLoading}>
              네이버 글쓰기
            </Button>
            <Button type="button" onClick={handleCheckBlogger} disabled={isBloggerLoading}>
              Blogger 연결 확인
            </Button>
            <Button type="button" onClick={handleSaveBloggerDraft} disabled={isBloggerLoading}>
              Blogger 초안 저장
            </Button>
          </>
        }
      />

      <div className="content-grid">
        <ControlPanel title="입력 정보" description="초안 생성에 필요한 방문 정보와 발행 계정을 입력합니다.">
          <form onSubmit={handleGenerate}>
            <Field id="topic" label="글 주제 또는 제목" required>
              <input
                id="topic"
                value={topic}
                onChange={(event) => setTopic(event.target.value)}
                placeholder="예: 강남역 대파새우 맛집 후기"
              />
            </Field>

            <Field id="address" label="정확한 주소 · Google Maps" required>
              <input
                id="address"
                value={address}
                onChange={(event) => setAddress(event.target.value)}
                placeholder="예: 서울 송파구 법원로 90"
              />
            </Field>

            <Field id="keywords" label="키워드">
              <input
                id="keywords"
                value={keywords}
                onChange={(event) => setKeywords(event.target.value)}
                placeholder="예: 강남역 맛집, 강남 새우, 대파새우"
              />
            </Field>

            <Field id="visitedMenus" label="내가 먹은 메뉴">
              <textarea
                id="visitedMenus"
                value={visitedMenus}
                onChange={(event) => setVisitedMenus(event.target.value)}
                placeholder="예: 새우 튀김 2인분, 시장찌개, 물냉면"
              />
            </Field>

            <Field id="blogId" label="네이버 블로그 ID">
              <input id="blogId" value={blogId} onChange={(event) => setBlogId(event.target.value)} />
            </Field>

            <Field id="notes" label="추가 조건">
              <textarea
                id="notes"
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                placeholder="예: 강남역 근처 매장, 주말 방문, 내부가 깔끔했고 고기가 부드러웠음."
              />
            </Field>

            <Button variant="primary" type="submit" disabled={isLoading}>
              {isLoading ? "생성 중..." : "블로그 글 생성"}
            </Button>
            {isLoading ? <LoadingNotice>블로그 초안을 생성하는 중입니다.</LoadingNotice> : null}
          </form>
        </ControlPanel>

        <EditorWorkspace
          value={activeDraft}
          onChange={(value) => active === "naver" ? setNaverDraft(value) : setBloggerDraft(value)}
          ariaLabel={active === "naver" ? "네이버 한국어 초안 편집기" : "Blogger 영어 초안 편집기"}
          preview={<pre>{activeDraft}</pre>}
        />
      </div>
    </DashboardShell>
  );
}

function waitForPaint() {
  return new Promise<void>((resolve) => {
    window.requestAnimationFrame(() => resolve());
  });
}

function extractTitle(markdown: string) {
  const titleLine = markdown.split("\n").find((line) => line.trim().startsWith("# "));
  return titleLine?.replace(/^#\s+/, "").trim() ?? "";
}

function removeMarkdownTitle(markdown: string) {
  const lines = markdown.split("\n");

  if (lines[0]?.trim().startsWith("# ")) {
    return lines.slice(1).join("\n").trim();
  }

  return markdown.trim();
}
