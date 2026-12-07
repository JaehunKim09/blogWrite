"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { Button, DashboardShell } from "../components/dashboard-ui";

type Message = { role: "user" | "assistant"; content: string };
type Session = { id: string; title: string | null; updatedAt: string; _count?: { messages: number } };
type ChatResponse = { answer?: string; model?: string; sessionId?: string; error?: string; codeSources?: string[] };

const starterQuestions = [
  "현재 블로그 자동발행 프로그램은 어떤 구조로 동작해?",
  "Llama를 기존 네이버 발행 코드에 어떻게 연결해야 해?",
  "발행 실패가 발생하면 어떤 코드와 DB 기록을 확인해야 해?"
];

export default function ChatbotPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [model, setModel] = useState("blog-publisher");
  const [codeSources, setCodeSources] = useState<string[]>([]);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftBody, setDraftBody] = useState("");
  const [draftBlogId, setDraftBlogId] = useState("kknuhet");
  const [linkedPostId, setLinkedPostId] = useState("");
  const [linkedBlogPostId, setLinkedBlogPostId] = useState("");
  const [draftStatus, setDraftStatus] = useState("");
  const [isPreparingDraft, setIsPreparingDraft] = useState(false);
  const messagesRef = useRef<HTMLDivElement>(null);
  const shouldFollowBottomRef = useRef(true);

  useEffect(() => {
    void loadSessions();
  }, []);

  async function loadSessions() {
    const response = await fetch("/api/chatbot/sessions");
    if (!response.ok) return;
    const result = (await response.json()) as { sessions: Session[] };
    setSessions(result.sessions);
    if (result.sessions[0]) await loadSession(result.sessions[0].id);
  }

  async function loadSession(id: string) {
    const response = await fetch(`/api/chatbot/sessions/${id}`);
    if (!response.ok) return;
    const result = await response.json() as { session: { id: string; messages: Array<{ role: string; content: string }> } };
    setSessionId(result.session.id);
    setMessages(result.session.messages.filter((message) => message.role === "user" || message.role === "assistant").map((message) => ({ role: message.role as Message["role"], content: message.content })));
    shouldFollowBottomRef.current = true;
    setError("");
  }

  useEffect(() => {
    const element = messagesRef.current;
    if (!element || !shouldFollowBottomRef.current) return;
    requestAnimationFrame(() => {
      element.scrollTop = element.scrollHeight;
    });
  }, [messages, isLoading]);

  function handleMessagesScroll() {
    const element = messagesRef.current;
    if (!element) return;
    const distanceFromBottom = element.scrollHeight - element.scrollTop - element.clientHeight;
    shouldFollowBottomRef.current = distanceFromBottom < 80;
  }

  async function ask(question: string) {
    const trimmed = question.trim();
    if (!trimmed || isLoading) return;
    const nextMessages: Message[] = [...messages, { role: "user", content: trimmed }];
    shouldFollowBottomRef.current = true;
    setMessages(nextMessages);
    setInput("");
    setError("");
    setIsLoading(true);

    try {
      const response = await fetch("/api/chatbot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId: sessionId || undefined, messages: nextMessages, postId: linkedPostId || undefined, blogPostId: linkedBlogPostId || undefined })
      });
      const result = (await response.json()) as ChatResponse;
      if (!response.ok || !result.answer) throw new Error(result.error || "응답을 받지 못했습니다.");
      setMessages([...nextMessages, { role: "assistant", content: result.answer }]);
      if (result.sessionId) setSessionId(result.sessionId);
      if (result.model) setModel(result.model);
      setCodeSources(result.codeSources || []);
      await loadSessions();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "챗봇 요청에 실패했습니다.");
    } finally {
      setIsLoading(false);
    }
  }

  async function prepareNaverDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draftTitle.trim() || !draftBody.trim() || isPreparingDraft) return;
    setIsPreparingDraft(true);
    setDraftStatus("네이버 글쓰기 화면에 초안을 입력하는 중입니다. 공개 발행은 하지 않습니다.");
    try {
      const response = await fetch("/api/naver/write", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ blogId: draftBlogId, title: draftTitle, body: draftBody, publish: false, visibility: "PRIVATE" })
      });
      const result = await response.json() as { error?: string; filled?: boolean; loggedIn?: boolean; currentUrl?: string };
      if (!response.ok) throw new Error(result.error || "네이버 초안 입력에 실패했습니다.");
      setDraftStatus(result.filled ? `초안 입력 완료 · ${result.currentUrl || "네이버 글쓰기 화면"}` : result.loggedIn === false ? "네이버 로그인이 필요합니다." : "글쓰기 화면을 열었지만 입력 결과를 확인하지 못했습니다.");
    } catch (requestError) {
      setDraftStatus(requestError instanceof Error ? requestError.message : "네이버 초안 입력에 실패했습니다.");
    } finally {
      setIsPreparingDraft(false);
    }
  }

  function newConversation() {
    setSessionId("");
    setMessages([]);
    setCodeSources([]);
    shouldFollowBottomRef.current = true;
    setError("");
  }

  return (
    <DashboardShell active="chatbot" title="AI 블로그 자동발행 상담봇" subtitle="기존 발행 소스·DB·Llama 구조를 근거로 자동화 구축과 운영 방법을 설명합니다.">
      <section className="chatbot-shell">
        <div className="chatbot-toolbar">
          <div>
            <strong>소스·DB 기반 상담</strong>
            <p>이 대화의 최근 기록과 질문에 맞는 발행 코드·가이드·DB 기록을 함께 참고합니다.</p>
          </div>
          <div className="chatbot-toolbar-actions">
            <span className="status-pill">{model}</span>
            <button className="button" type="button" onClick={newConversation}>새 대화</button>
          </div>
        </div>

        <div className="chatbot-context-bar">
          {sessionId ? `대화 기록 연결됨 · 최근 맥락 ${Math.min(messages.length, 12)}개` : "새 대화 · 첫 질문부터 기록합니다"}
          {codeSources.length > 0 ? ` · 이번 답변에 코드 ${codeSources.length}개 참조` : ""}
        </div>

        <div className="chatbot-session-list">
          {sessions.slice(0, 6).map((session) => <button key={session.id} className={session.id === sessionId ? "active" : ""} type="button" onClick={() => void loadSession(session.id)}>{session.title || "제목 없는 상담"}</button>)}
        </div>

        <div className="chatbot-messages" ref={messagesRef} onScroll={handleMessagesScroll} aria-live="polite">
          {messages.length === 0 ? (
            <div className="chatbot-empty">
              <strong>기존 블로그 발행 소스에 대해 질문해보세요.</strong>
              <span>새로고침해도 저장된 대화방을 다시 불러옵니다.</span>
              <div className="chatbot-starters">{starterQuestions.map((question) => <button key={question} type="button" onClick={() => void ask(question)}>{question}</button>)}</div>
            </div>
          ) : messages.map((message, index) => <div className={`chatbot-message ${message.role}`} key={`${message.role}-${index}`}><span className="chatbot-role">{message.role === "user" ? "나" : "도우미"}</span><div className="chatbot-bubble">{message.content}</div></div>)}
          {isLoading && <div className="chatbot-message assistant"><span className="chatbot-role">도우미</span><div className="chatbot-bubble">진행중...</div></div>}
        </div>

        {error && <p className="chatbot-error">{error}</p>}
        <form className="chatbot-form" onSubmit={(event) => { event.preventDefault(); void ask(input); }}>
          <textarea value={input} onChange={(event) => setInput(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void ask(input); } }} placeholder="예: 아까 말한 발행 검증에서 이미지 순서는 어떻게 확인해? (Shift+Enter: 줄바꿈)" rows={3} />
          <div className="chatbot-actions"><Button type="submit" disabled={isLoading || !input.trim()}>{isLoading ? "답변 중" : "질문하기"}</Button></div>
        </form>

        <details className="chatbot-action-card">
          <summary>네이버 글쓰기 화면에 초안 입력하기 (공개 발행 안 함)</summary>
          <form onSubmit={prepareNaverDraft}>
            <div className="chatbot-link-fields">
              <input value={linkedPostId} onChange={(event) => setLinkedPostId(event.target.value)} placeholder="연결할 Post ID (선택)" />
              <input value={linkedBlogPostId} onChange={(event) => setLinkedBlogPostId(event.target.value)} placeholder="연결할 BlogPost ID (선택)" />
            </div>
            <input value={draftBlogId} onChange={(event) => setDraftBlogId(event.target.value)} placeholder="네이버 블로그 ID" />
            <input value={draftTitle} onChange={(event) => setDraftTitle(event.target.value)} placeholder="제목" />
            <textarea value={draftBody} onChange={(event) => setDraftBody(event.target.value)} placeholder="본문" rows={5} />
            <Button type="submit" disabled={isPreparingDraft || !draftTitle.trim() || !draftBody.trim()}>{isPreparingDraft ? "입력 중" : "초안 입력"}</Button>
          </form>
          <p>{draftStatus || "publish:false와 비공개 설정으로 글쓰기 화면만 준비합니다."}</p>
        </details>
      </section>
    </DashboardShell>
  );
}
