"use client";

import { FormEvent, useMemo, useState } from "react";
import { Button, ControlPanel, DashboardShell, Field, LoadingNotice, SummaryCard, WorkspaceHeader } from "../components/dashboard-ui";

type Candidate = {
  blogId: string;
  blogUrl: string;
  sourceUrl: string;
  keyword: string;
  title: string;
  snippet: string;
  score: number;
};

type CandidateResponse = {
  error?: string;
  ok?: boolean;
  candidateCount?: number;
  candidateFile?: string;
  candidates?: Candidate[];
};

type RequestResponse = {
  error?: string;
  ok?: boolean;
  dryRun?: boolean;
  plannedCount?: number;
  logFile?: string;
  manualLoginRequired?: boolean;
  results?: Array<{
    blogId: string;
    blogUrl: string;
    ok: boolean;
    status: string;
    reason?: string;
    currentUrl?: string;
  }>;
};

const DEFAULT_MESSAGE = "안녕하세요. 맛집과 생활 후기 블로그를 운영하고 있습니다. 글 잘 보고 서로 소통하고 싶어 서로이웃 신청드립니다 :)";

export default function NeighborsPage() {
  const [keywords, setKeywords] = useState("수서역 맛집\n강남 맛집 후기\n돈가스 후기");
  const [limit, setLimit] = useState(20);
  const [dailyLimit, setDailyLimit] = useState(10);
  const [message, setMessage] = useState(DEFAULT_MESSAGE);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [status, setStatus] = useState("대기 중");
  const [error, setError] = useState("");
  const [isCollecting, setIsCollecting] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [lastResult, setLastResult] = useState<RequestResponse | null>(null);
  const [candidateFile, setCandidateFile] = useState("");

  const approvedCandidates = useMemo(
    () => candidates.filter((candidate) => selected[candidate.blogId]),
    [candidates, selected]
  );

  async function handleCollect(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setError("");
    setStatus("후보 블로그 수집 중");
    setIsCollecting(true);
    setLastResult(null);

    try {
      const response = await fetch("/api/naver/neighbors/candidates", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keywords, limit, perKeywordLimit: Math.min(limit, 12), excludeBlogIds: ["kknuhet"] })
      });
      const data = (await response.json()) as CandidateResponse;

      if (!response.ok) throw new Error(data.error ?? "후보 수집에 실패했습니다.");
      const nextCandidates = data.candidates ?? [];
      setCandidates(nextCandidates);
      setSelected(Object.fromEntries(nextCandidates.slice(0, Math.min(5, nextCandidates.length)).map((candidate) => [candidate.blogId, true])));
      setCandidateFile(data.candidateFile ?? "");
      setStatus(`후보 ${data.candidateCount ?? nextCandidates.length}개 수집 완료. 신청 전 목록을 확인하세요.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "후보 수집에 실패했습니다.");
    } finally {
      setIsCollecting(false);
    }
  }

  async function handleDryRun() {
    if (!approvedCandidates.length) {
      setError("먼저 후보를 수집한 뒤 신청할 블로그를 1개 이상 체크해주세요.");
      setStatus("신청 대상이 선택되지 않았습니다.");
      return;
    }
    await sendRequests(true);
  }

  async function handleSend() {
    if (!approvedCandidates.length) {
      setError("먼저 후보를 수집한 뒤 신청할 블로그를 1개 이상 체크해주세요.");
      setStatus("신청 대상이 선택되지 않았습니다.");
      return;
    }

    const ok = window.confirm(`선택한 ${approvedCandidates.length}명에게 서로이웃 신청을 보낼까요?\n하루 제한: ${dailyLimit}명`);
    if (!ok) {
      setStatus("서로이웃 신청을 취소했습니다.");
      return;
    }
    await sendRequests(false);
  }

  async function sendRequests(dryRun: boolean) {
    setError("");
    setStatus(dryRun ? "신청 계획 점검 중" : `승인된 ${approvedCandidates.length}명에게 서로이웃 신청 발송 중`);
    setIsSending(true);
    setLastResult(null);

    try {
      const response = await fetch("/api/naver/neighbors/request", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          candidates: approvedCandidates.map(({ blogId, blogUrl, sourceUrl, keyword }) => ({ blogId, blogUrl, sourceUrl, keyword })),
          message,
          dailyLimit,
          dryRun,
          confirmToken: dryRun ? undefined : "SEND_APPROVED_NAVER_NEIGHBORS"
        })
      });
      const data = (await response.json()) as RequestResponse;

      if (!response.ok || data.error) throw new Error(data.error ?? "서로이웃 신청 처리에 실패했습니다.");
      setLastResult(data);
      if (data.manualLoginRequired) {
        setStatus("네이버 로그인이 필요합니다. 열린 브라우저에서 인증 후 다시 발송하세요.");
      } else if (dryRun) {
        setStatus(`발송 전 점검 완료: ${data.plannedCount ?? data.results?.length ?? 0}명`);
      } else {
        const failedResult = data.results?.find((result) => !result.ok);
        const summary = (data.results ?? []).reduce(
          (acc, result) => {
            acc[result.status] = (acc[result.status] ?? 0) + 1;
            return acc;
          },
          {} as Record<string, number>
        );
        if (failedResult) {
          setError(`${failedResult.blogId}: ${failedResult.reason ?? "신청 실패"}`);
        }
        setStatus(`신청 결과: 성공 ${summary.sent ?? 0}명, 이미/건너뜀 ${summary.skipped ?? 0}명, 실패 ${summary.failed ?? 0}명, 로그인필요 ${summary["login-required"] ?? 0}명`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "서로이웃 신청 처리에 실패했습니다.");
    } finally {
      setIsSending(false);
    }
  }

  function toggleCandidate(blogId: string) {
    setSelected((prev) => ({ ...prev, [blogId]: !prev[blogId] }));
  }

  function selectTop(count: number) {
    setSelected(Object.fromEntries(candidates.slice(0, count).map((candidate) => [candidate.blogId, true])));
  }

  return (
    <DashboardShell
      active="neighbors"
      title="네이버 서로이웃 반자동 신청"
      subtitle="후보를 먼저 수집하고, 확인한 블로그만 제한적으로 신청합니다."
    >
      <WorkspaceHeader
        status={isCollecting ? "후보 수집 중" : isSending ? "신청 처리 중" : status}
        error={error}
        actions={
          <>
            <Button type="button" onClick={handleDryRun} disabled={isSending}>
              발송 전 점검
            </Button>
            <Button type="button" variant="primary" onClick={handleSend} disabled={isSending}>
              승인한 대상 신청{approvedCandidates.length ? ` (${approvedCandidates.length}명)` : ""}
            </Button>
          </>
        }
      />

      <div className="content-grid">
        <ControlPanel title="후보 수집 조건" description="키워드별 네이버 블로그 후보를 수집하고 중복을 제거합니다.">
          <form onSubmit={handleCollect}>
            <Field id="keywords" label="검색 키워드" required>
              <textarea id="keywords" value={keywords} onChange={(event) => setKeywords(event.target.value)} />
            </Field>
            <Field id="limit" label="후보 수">
              <input id="limit" type="number" min={1} max={100} value={limit} onChange={(event) => setLimit(Number(event.target.value))} />
            </Field>
            <Field id="dailyLimit" label="하루 신청 제한">
              <input id="dailyLimit" type="number" min={1} max={20} value={dailyLimit} onChange={(event) => setDailyLimit(Number(event.target.value))} />
            </Field>
            <Field id="message" label="신청 문구" required>
              <textarea id="message" value={message} onChange={(event) => setMessage(event.target.value)} />
            </Field>
            <Button type="submit" variant="primary" disabled={isCollecting}>
              {isCollecting ? "수집 중..." : "후보 수집"}
            </Button>
            {isCollecting ? <LoadingNotice>네이버 블로그 검색 결과를 확인하고 있습니다.</LoadingNotice> : null}
          </form>
        </ControlPanel>

        <SummaryCard>
          <span className="card-kicker">안전 장치</span>
          <h3>완전 자동 대량 신청 방지</h3>
          <p>선택한 후보만 신청하고, 실제 발송은 확인창과 서버 confirmToken을 모두 통과해야 합니다.</p>
          <p>기본 지연은 신청 사이 45~90초이며, 하루 신청 제한은 최대 20명입니다.</p>
          <p>현재 선택: {approvedCandidates.length}명 / 후보: {candidates.length}개</p>
          {candidateFile ? <p>후보 저장: {candidateFile}</p> : null}
          {lastResult?.logFile ? <p>신청 로그: {lastResult.logFile}</p> : null}
        </SummaryCard>
      </div>

      {candidates.length ? (
        <section className="control-panel">
          <div className="panel-heading">
            <h2>후보 목록</h2>
            <p>처음에는 상위 5개만 선택됩니다. 실제 신청할 대상만 체크하세요.</p>
          </div>
          <div className="action-row">
            <Button type="button" onClick={() => selectTop(5)}>상위 5개 선택</Button>
            <Button type="button" onClick={() => selectTop(10)}>상위 10개 선택</Button>
            <Button type="button" onClick={() => setSelected({})}>전체 해제</Button>
          </div>
          <div className="preview-body">
            {candidates.map((candidate) => (
              <label key={candidate.blogId} className="summary-card" style={{ display: "block", cursor: "pointer" }}>
                <input type="checkbox" checked={Boolean(selected[candidate.blogId])} onChange={() => toggleCandidate(candidate.blogId)} />
                <strong> {candidate.title}</strong>
                <p>{candidate.blogId} · 점수 {candidate.score} · 키워드 {candidate.keyword}</p>
                <p>{candidate.snippet}</p>
                <a href={candidate.blogUrl} target="_blank" rel="noreferrer">{candidate.blogUrl}</a>
              </label>
            ))}
          </div>
        </section>
      ) : null}

      {lastResult?.results?.length ? (
        <section className="control-panel">
          <div className="panel-heading">
            <h2>처리 결과</h2>
            <p>발송/점검 결과와 실패 이유를 확인합니다.</p>
          </div>
          <div className="preview-body">
            {lastResult.results.map((result) => (
              <SummaryCard key={result.blogId}>
                <span className="card-kicker">{result.status}</span>
                <h3>{result.blogId}</h3>
                <p>{result.reason ?? (result.ok ? "정상 처리" : "처리 실패")}</p>
                <a href={result.blogUrl} target="_blank" rel="noreferrer">{result.blogUrl}</a>
              </SummaryCard>
            ))}
          </div>
        </section>
      ) : null}
    </DashboardShell>
  );
}
