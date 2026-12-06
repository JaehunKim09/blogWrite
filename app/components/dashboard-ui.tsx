import Link from "next/link";
import type { ReactNode } from "react";

type NavKey = "home" | "restaurant" | "issues" | "neighbors" | "chatbot";

type Usage = {
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
} | null;

const navItems: Array<{ key: NavKey; href: string; label: string; marker: string }> = [
  { key: "home", href: "/", label: "홈", marker: "H" },
  { key: "restaurant", href: "/restaurant", label: "맛집 글쓰기", marker: "R" },
  { key: "issues", href: "/issues", label: "이슈 글쓰기", marker: "I" },
  { key: "neighbors", href: "/neighbors", label: "서로이웃", marker: "N" },
  { key: "chatbot", href: "/chatbot", label: "블로그 챗봇", marker: "C" }
];

export function DashboardShell({
  active,
  title,
  subtitle,
  children
}: {
  active: NavKey;
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <main className="dashboard-shell">
      <aside className="dashboard-nav" aria-label="주요 메뉴">
        <Link className="dashboard-logo" href="/">
          <span className="logo-mark">A</span>
          <span>
            <strong>Auto Blog</strong>
            <small>Writer Studio</small>
          </span>
        </Link>

        <nav className="nav-list">
          {navItems.map((item) => (
            <Link key={item.key} className={item.key === active ? "nav-link active" : "nav-link"} href={item.href}>
              <span>{item.marker}</span>
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="nav-footer">
          <strong>Draft workflow</strong>
          <span>생성, 편집, 발행까지 한 화면에서 처리합니다.</span>
        </div>
      </aside>

      <section className="dashboard-main">
        <header className="page-title">
          <p>Content workspace</p>
          <h1>{title}</h1>
          <span>{subtitle}</span>
        </header>
        {children}
      </section>
    </main>
  );
}

export function WorkspaceHeader({
  status,
  error,
  usage,
  actions
}: {
  status: string;
  error?: string;
  usage?: Usage;
  actions?: ReactNode;
}) {
  return (
    <section className="workspace-header">
      <div>
        <span className={error ? "status-pill error" : "status-pill"} aria-live="polite">
          {error || status}
        </span>
        {usage?.total_tokens ? (
          <p className="usage">
            입력 {usage.input_tokens?.toLocaleString() ?? "-"} / 출력{" "}
            {usage.output_tokens?.toLocaleString() ?? "-"} / 총 {usage.total_tokens.toLocaleString()} 토큰
          </p>
        ) : null}
      </div>
      {actions ? <div className="action-row">{actions}</div> : null}
    </section>
  );
}

export function ControlPanel({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <section className="control-panel">
      <div className="panel-heading">
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
      {children}
    </section>
  );
}

export function Field({
  id,
  label,
  required,
  children
}: {
  id?: string;
  label: string;
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <label className="field" htmlFor={id}>
      <span>
        {label}
        {required ? <em>필수</em> : null}
      </span>
      {children}
    </label>
  );
}

export function Button({
  children,
  variant = "secondary",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost";
}) {
  return (
    <button className={`button ${variant}`} {...props}>
      {children}
    </button>
  );
}

export function EditorWorkspace({
  value,
  onChange,
  preview,
  ariaLabel
}: {
  value: string;
  onChange: (value: string) => void;
  preview: ReactNode;
  ariaLabel: string;
}) {
  return (
    <section className="editor-workspace">
      <div className="editor-pane">
        <div className="pane-title">
          <span>Draft</span>
          <strong>편집</strong>
        </div>
        <textarea value={value} onChange={(event) => onChange(event.target.value)} aria-label={ariaLabel} />
      </div>
      <div className="preview-pane">
        <div className="pane-title">
          <span>Preview</span>
          <strong>미리보기</strong>
        </div>
        <div className="preview-body">{preview}</div>
      </div>
    </section>
  );
}

export function SummaryCard({ children }: { children: ReactNode }) {
  return <section className="summary-card">{children}</section>;
}

export function SegmentButton({
  active,
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { active?: boolean }) {
  return (
    <button className={active ? "segment-button active" : "segment-button"} {...props}>
      {children}
    </button>
  );
}

export function LoadingNotice({ children }: { children: ReactNode }) {
  return (
    <div className="loading-notice" role="status" aria-live="polite">
      <span className="loading-spinner" aria-hidden="true" />
      <strong>{children}</strong>
    </div>
  );
}
