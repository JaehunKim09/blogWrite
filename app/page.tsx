import Link from "next/link";
import { DashboardShell, SummaryCard } from "./components/dashboard-ui";

const workspaces = [
  {
    href: "/restaurant",
    label: "맛집 글쓰기",
    description: "방문 메뉴, 키워드, 추가 조건을 바탕으로 네이버와 Blogger용 초안을 만듭니다.",
    accent: "coral"
  },
  {
    href: "/issues",
    label: "이슈 글쓰기",
    description: "오늘의 이슈를 고르고 플랫폼별 제목과 본문, 썸네일까지 준비합니다.",
    accent: "mint"
  }
];

export default function Home() {
  return (
    <DashboardShell
      active="home"
      title="블로그 자동 작성 워크스페이스"
      subtitle="글 생성부터 편집, 발행 화면 연결까지 한 곳에서 관리합니다."
    >
      <section className="home-grid">
        {workspaces.map((workspace) => (
          <Link className={`workspace-card ${workspace.accent}`} href={workspace.href} key={workspace.href}>
            <span>Workspace</span>
            <h2>{workspace.label}</h2>
            <p>{workspace.description}</p>
          </Link>
        ))}
      </section>

      <SummaryCard>
        <div className="summary-row">
          <div>
            <span className="card-kicker">Current setup</span>
            <h2>공통 컴포넌트 기반 화면</h2>
          </div>
          <p>좌측 내비게이션, 작업 헤더, 입력 패널, 에디터, 미리보기는 재사용 컴포넌트로 구성했습니다.</p>
        </div>
      </SummaryCard>
    </DashboardShell>
  );
}
