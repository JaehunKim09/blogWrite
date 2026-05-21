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
  SummaryCard,
  WorkspaceHeader
} from "../components/dashboard-ui";

type IssueResult = {
  selectedIssue: string;
  reason: string;
  naverTitle: string;
  naverPost: string;
  tistoryTitle: string;
  tistoryPost: string;
  targetDate: string;
  issueMode?: "today-forward";
  usage?: {
    input_tokens?: number;
    output_tokens?: number;
    total_tokens?: number;
  } | null;
};

type WriteResponse = {
  error?: string;
  filled?: boolean;
  loggedIn?: boolean;
};

const ISSUE_GENERATION_TIMEOUT_MS = 130_000;

export default function IssueWriterPage() {
  const [focus, setFocus] = useState("");
  const [avoid, setAvoid] = useState("정치적 갈등, 사건사고 자극적 내용, 확인되지 않은 루머");
  const [naverBlogId, setNaverBlogId] = useState("kknuhet");
  const [tistoryBlogName, setTistoryBlogName] = useState("hoonistyload");
  const [result, setResult] = useState<IssueResult | null>(null);
  const [active, setActive] = useState<"naver" | "tistory">("naver");
  const [imageUrl, setImageUrl] = useState("");
  const [imagePath, setImagePath] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [isImageGenerating, setIsImageGenerating] = useState(false);
  const [isWriting, setIsWriting] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("대기 중");

  const activeTitle = active === "naver" ? result?.naverTitle : result?.tistoryTitle;
  const activePost = active === "naver" ? result?.naverPost : result?.tistoryPost;
  const activeDraft = useMemo(() => {
    if (!activeTitle && !activePost) return "";
    return `# ${activeTitle}\n\n${activePost}`.trim();
  }, [activePost, activeTitle]);
  const displayStatus = isGenerating
    ? "오늘 이슈 검색 및 글 생성 중"
    : isImageGenerating
      ? "AI 썸네일 이미지 생성 중"
      : isWriting
        ? "글쓰기 화면을 여는 중"
        : status;

  async function handleGenerate(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setError("");
    setStatus("오늘 이슈 검색 및 글 생성 중");
    setIsGenerating(true);
    await waitForPaint();

    try {
      const controller = new AbortController();
      const timeoutId = window.setTimeout(() => controller.abort(), ISSUE_GENERATION_TIMEOUT_MS);
      const response = await fetch("/api/issues/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ focus, avoid }),
        signal: controller.signal
      });
      window.clearTimeout(timeoutId);
      const data = (await response.json()) as IssueResult & { error?: string };

      if (!response.ok) {
        throw new Error(data.error ?? "이슈 글 생성에 실패했습니다.");
      }

      setResult(data);
      setImageUrl("");
      setImagePath("");
      setActive("naver");
      setStatus(`${data.targetDate} 오늘 이슈 + 내일 지속 가능성 기준 글 생성 완료`);
    } catch (err) {
      setError(
        err instanceof DOMException && err.name === "AbortError"
          ? "이슈 검색과 글 생성이 오래 걸려 중단했습니다. 관심 분야를 좁혀 다시 시도해주세요."
          : err instanceof Error
            ? err.message
            : "이슈 글 생성에 실패했습니다."
      );
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleGenerateImage() {
    if (!result) return;
    setError("");
    setStatus("AI 썸네일 이미지 생성 중");
    setIsImageGenerating(true);

    try {
      const response = await fetch("/api/issues/image", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          issue: result.selectedIssue,
          title: active === "naver" ? result.naverTitle : result.tistoryTitle,
          article: active === "naver" ? result.naverPost : result.tistoryPost
        })
      });
      const data = (await response.json()) as {
        error?: string;
        imageUrl?: string;
        imagePath?: string;
      };

      if (!response.ok) {
        throw new Error(data.error ?? "이미지 생성에 실패했습니다.");
      }

      setImageUrl(data.imageUrl ?? "");
      setImagePath(data.imagePath ?? "");
      setStatus("AI 썸네일 이미지 생성 완료");
    } catch (err) {
      setError(err instanceof Error ? err.message : "이미지 생성에 실패했습니다.");
    } finally {
      setIsImageGenerating(false);
    }
  }

  async function handleCopy() {
    if (!activeDraft) return;
    await navigator.clipboard.writeText(activeDraft);
    setStatus("현재 글을 클립보드에 복사했습니다.");
  }

  async function handleNaverWrite() {
    if (!result) return;
    setError("");
    setStatus("네이버 글쓰기 화면을 여는 중");
    setIsWriting(true);

    try {
      const response = await fetch("/api/naver/write", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          blogId: naverBlogId,
          title: result.naverTitle,
          body: result.naverPost,
          imagePaths: imagePath ? [imagePath] : []
        })
      });
      const data = (await response.json()) as WriteResponse;

      if (!response.ok) throw new Error(data.error ?? "네이버 글쓰기에 실패했습니다.");
      if (data.loggedIn === false) {
        setStatus("네이버 로그인이 필요합니다. 열린 브라우저에서 로그인한 뒤 다시 눌러주세요.");
        return;
      }

      setStatus(data.filled ? "네이버 글쓰기 입력을 시도했습니다." : "네이버 글쓰기 화면을 열고 글을 복사했습니다.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "네이버 글쓰기에 실패했습니다.");
    } finally {
      setIsWriting(false);
    }
  }

  async function handleTistoryWrite() {
    if (!result) return;
    setError("");
    setStatus("티스토리 글쓰기 화면을 여는 중");
    setIsWriting(true);

    try {
      const response = await fetch("/api/tistory/write", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          blogName: tistoryBlogName,
          title: result.tistoryTitle,
          body: result.tistoryPost,
          tags: extractHashtags(result.tistoryPost),
          imagePaths: imagePath ? [imagePath] : []
        })
      });
      const data = (await response.json()) as WriteResponse;

      if (!response.ok) throw new Error(data.error ?? "티스토리 글쓰기에 실패했습니다.");
      if (data.loggedIn === false) {
        setStatus("티스토리 로그인이 필요합니다. 열린 브라우저에서 로그인한 뒤 다시 눌러주세요.");
        return;
      }

      setStatus(data.filled ? "티스토리 글쓰기 입력을 시도했습니다." : "티스토리 글쓰기 화면을 열고 글을 복사했습니다.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "티스토리 글쓰기에 실패했습니다.");
    } finally {
      setIsWriting(false);
    }
  }

  function handleDraftChange(value: string) {
    if (!result) return;

    if (active === "naver") {
      setResult({ ...result, naverPost: removeMarkdownTitle(value) });
    } else {
      setResult({ ...result, tistoryPost: removeMarkdownTitle(value) });
    }
  }

  return (
    <DashboardShell
      active="issues"
      title="오늘 이슈 블로그 작성"
      subtitle="이슈 선정, 플랫폼별 본문, 썸네일 생성까지 한 번에 정리합니다."
    >
      <WorkspaceHeader
        status={displayStatus}
        error={error}
        usage={result?.usage}
        actions={
          <>
            <SegmentButton type="button" active={active === "naver"} onClick={() => setActive("naver")}>
              네이버용
            </SegmentButton>
            <SegmentButton type="button" active={active === "tistory"} onClick={() => setActive("tistory")}>
              티스토리용
            </SegmentButton>
            <Button type="button" onClick={handleCopy} disabled={!result}>
              복사
            </Button>
            <Button type="button" onClick={handleGenerateImage} disabled={!result || isImageGenerating}>
              {isImageGenerating ? "이미지 생성 중" : "AI 이미지"}
            </Button>
            <Button type="button" onClick={handleNaverWrite} disabled={!result || isWriting}>
              네이버 글쓰기
            </Button>
            <Button type="button" onClick={handleTistoryWrite} disabled={!result || isWriting}>
              티스토리 글쓰기
            </Button>
          </>
        }
      />

      <div className="content-grid">
        <ControlPanel title="이슈 조건" description="관심 분야와 제외할 주제를 정하면 오늘의 글감을 선별합니다.">
          <form onSubmit={handleGenerate}>
            <Field id="focus" label="관심 분야">
              <input
                id="focus"
                value={focus}
                onChange={(event) => setFocus(event.target.value)}
                placeholder="선택 입력, 예: IT, 경제, 생활정보, 연예"
              />
            </Field>

            <Field id="avoid" label="피할 주제" required>
              <textarea id="avoid" value={avoid} onChange={(event) => setAvoid(event.target.value)} />
            </Field>

            <Field id="naverBlogId" label="네이버 블로그 ID" required>
              <input id="naverBlogId" value={naverBlogId} onChange={(event) => setNaverBlogId(event.target.value)} />
            </Field>

            <Field id="tistoryBlogName" label="티스토리 블로그 이름" required>
              <input
                id="tistoryBlogName"
                value={tistoryBlogName}
                onChange={(event) => setTistoryBlogName(event.target.value)}
              />
            </Field>

            <Button variant="primary" type="submit" disabled={isGenerating}>
              {isGenerating ? "생성 중..." : "오늘 이슈 글 생성"}
            </Button>
            {isGenerating ? <LoadingNotice>하루 전 이슈를 검색하고 글을 생성하는 중입니다.</LoadingNotice> : null}
          </form>

          {result ? (
            <SummaryCard>
              <span className="card-kicker">선택 이슈</span>
              <h3>{result.selectedIssue}</h3>
              <p>{result.reason}</p>
              {imageUrl ? <img className="issue-image" src={imageUrl} alt="AI 생성 이슈 썸네일" /> : null}
            </SummaryCard>
          ) : null}
        </ControlPanel>

        <EditorWorkspace
          value={activeDraft}
          onChange={handleDraftChange}
          ariaLabel="이슈 글 초안 편집기"
          preview={
            <div className="rendered-draft">
              {activeDraft ? renderDraft(activeDraft) : "오늘 이슈 글을 생성하면 이곳에 미리보기가 표시됩니다."}
            </div>
          }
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

function removeMarkdownTitle(markdown: string) {
  const lines = markdown.split("\n");

  if (lines[0]?.trim().startsWith("# ")) {
    return lines.slice(1).join("\n").trim();
  }

  return markdown.trim();
}

function extractHashtags(text: string) {
  const matches = text.match(/#[^\s#]+/g) ?? [];
  return matches.map((tag) => tag.replace(/^#/, "")).filter(Boolean);
}

function renderDraft(markdown: string) {
  return markdown.split("\n").map((line, index) => {
    const key = `${index}-${line}`;

    if (!line.trim()) {
      return <br key={key} />;
    }

    if (line.startsWith("# ")) {
      return <h3 key={key}>{line.replace(/^#\s+/, "")}</h3>;
    }

    if (line.startsWith("## ")) {
      return <h4 key={key}>{line.replace(/^##\s+/, "")}</h4>;
    }

    return <p key={key}>{renderInlineBold(line)}</p>;
  });
}

function renderInlineBold(line: string) {
  const parts = line.split(/(\*\*.*?\*\*)/g);

  return parts.map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={`${part}-${index}`}>{part.slice(2, -2)}</strong>;
    }

    return part;
  });
}
