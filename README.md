# 자동 블로그 글 작성기

네이버 블로그와 티스토리용 한국어 초안을 생성·편집하고 게시 준비를 돕는 로컬 Next.js 애플리케이션입니다.

현재 두 가지 작업 흐름을 지원합니다.

- 맛집 글: 주제, 키워드, 방문 메뉴와 메모를 바탕으로 한국어 맛집 후기 초안을 생성합니다.
- 이슈 글: 최신 국내 이슈를 선정해 네이버·티스토리용 초안을 각각 생성하고, 선택적으로 AI 썸네일을 만든 뒤 플랫폼 글쓰기 화면을 엽니다.

텍스트 생성과 웹 검색에는 OpenAI Responses API를 사용하고, 이슈 썸네일에는 OpenAI 이미지 생성을 사용합니다. 로컬 브라우저 자동화는 Playwright를 사용하며 쿠팡 파트너스 제휴 블록을 선택적으로 추가할 수 있습니다.

## 현재 상태

이 저장소는 비공개 Next.js App Router 프로젝트(`auto-blog-writer`)입니다. 게시 보조 기능이 실제 데스크톱 브라우저를 열고 로그인 세션을 로컬 프로필에 저장하므로 로컬 실행을 전제로 합니다.

세부 설계와 구현 내용은 `docs/project-summary.md`에서 확인할 수 있습니다.

## 주요 기능

### 대시보드

- `/`에서 작업공간을 선택합니다.
- 공통 대시보드 레이아웃, 탐색, 동작 모음, 입력 영역, 편집기, 미리보기와 요약 카드는 `app/components/dashboard-ui.tsx`에 있습니다.
- `app/layout.tsx`는 전역 CSS를 불러오고 선택적 자동 이슈 스케줄러를 클라이언트에서 시작합니다.

### 맛집 블로그 작업 흐름

구현 파일은 `app/restaurant/page.tsx`와 `app/api/generate/route.ts`입니다.

- 주제·제목, 키워드, 방문 메뉴, 네이버 블로그 ID, 티스토리 블로그 이름과 추가 메모를 입력받습니다.
- 네이버 형식의 한국어 맛집 후기 초안을 생성합니다.
- `OPENAI_API_KEY`가 설정되어 있으면 OpenAI 웹 검색을 사용합니다.
- API 키가 없으면 예시 초안을 반환합니다.
- 생성 프롬프트로 메뉴 가격 확인을 시도하며, 불확실한 가격은 확인이 필요하다고 표시합니다.
- 초안 복사와 네이버·티스토리 글쓰기 화면 열기를 지원합니다.
- 연동 기능이 활성화되고 유효한 제휴 링크가 생성되면 쿠팡 파트너스 블록을 추가할 수 있습니다.

### 이슈 블로그 작업 흐름

구현 파일은 `app/issues/page.tsx`, `app/api/issues/generate/route.ts`, `app/api/issues/image/route.ts`입니다.

- 선택적인 관심 분야와 제외할 주제를 입력받습니다.
- 한국 시간 기준 날짜로 이슈를 선정합니다.
- OpenAI 웹 검색으로 다음 날에도 검색 수요가 이어질 가능성이 있는 국내 이슈를 선택합니다.
- 검색 의도, 클릭 이유, 다음 날 후속 수요와 사실 안전성을 점수화해 네이버용 초안을 생성합니다.
- 생성된 Markdown은 `generated-posts/issues/<날짜>/`에 저장합니다.
- 검색형 세로 요약 포스터는 `public/generated/issues/`에 저장합니다.
- 복사, 미리보기와 네이버 글쓰기 화면 열기를 지원합니다.

### 네이버 블로그 자동화

구현 위치는 `app/api/naver/*`와 `lib/naver-browser.ts`입니다.

- `POST /api/naver/login`: 네이버 로그인 페이지를 엽니다.
- `POST /api/naver/status`: 로컬 브라우저 프로필의 로그인 상태를 확인합니다.
- `POST /api/naver/write`: 네이버 글쓰기 화면을 열고 제목, 본문과 선택적 이미지를 입력합니다.
- `.naver-browser/`의 영구 Playwright 프로필을 사용합니다.
- Windows에 설치된 Microsoft Edge 또는 Google Chrome을 사용합니다.
- 환경 변수 기반 로그인과 열린 브라우저에서의 수동 로그인을 모두 지원합니다.
- 요청에 `publish: true`가 있을 때만 게시를 시도할 수 있습니다.

### 티스토리 자동화

구현 위치는 `app/api/tistory/*`와 `lib/tistory-browser.ts`입니다.

- `POST /api/tistory/login`: 티스토리·카카오 로그인 화면을 엽니다.
- `POST /api/tistory/write`: 글쓰기 화면을 열고 제목, 본문, 태그와 선택적 이미지를 입력합니다.
- `.tistory-browser/`의 영구 Playwright 프로필을 사용합니다.
- Windows의 Microsoft Edge 또는 Google Chrome을 사용합니다.
- 환경 변수 기반 로그인과 수동 로그인을 모두 지원합니다.
- 요청에 `publish: true`가 있을 때만 게시를 시도할 수 있습니다.

### 선택적 일일 이슈 스케줄러

구현 파일은 `app/components/scheduler-boot.tsx`, `app/api/scheduler/start/route.ts`, `lib/auto-issue-scheduler.ts`입니다.

- 앱을 불러오면 클라이언트가 `/api/scheduler/start`를 호출합니다.
- `AUTO_ISSUE_ENABLED=true`이고 `AUTO_ISSUE_TIME`이 올바른 `HH:mm` 형식일 때만 실행됩니다.
- 30초마다 확인하며 한국 날짜 기준 하루에 최대 한 번 실행됩니다.
- 이슈 글과 선택적 이미지를 생성하고 네이버 글쓰기 화면을 열 수 있습니다.
- 상태는 `.auto-issue-scheduler/state.json`에 저장합니다.
- `AUTO_ISSUE_PUBLISH_ENABLED=true`가 아니면 자동 게시하지 않습니다.

### 쿠팡 파트너스 연동

구현 파일은 `lib/coupang-partners.ts`와 `lib/coupang-partners-browser.ts`입니다.

- `COUPANG_PARTNERS_ENABLED=true`일 때만 활성화됩니다.
- 접근 키와 비밀 키가 있으면 쿠팡 파트너스 API를 사용합니다.
- API 키가 없고 로그인 정보가 있으면 브라우저 자동화를 사용합니다.
- 유효한 제휴 URL이 생성된 경우에만 필수 수수료 고지 문구를 추가합니다.
- 브라우저 대체 처리에는 `.coupang-partners-browser/` 영구 프로필을 사용합니다.

## 프로젝트 구조

```text
app/
  layout.tsx                       루트 레이아웃, 메타데이터, 스케줄러 시작
  page.tsx                         홈 및 작업공간 선택
  restaurant/page.tsx             맛집 글 작성 화면
  issues/page.tsx                 이슈 글 작성 화면
  globals.css                     전역 스타일
  components/
    dashboard-ui.tsx              공통 대시보드, 입력 양식, 편집기, 버튼
    scheduler-boot.tsx            클라이언트 스케줄러 시작 처리
  api/
    generate/route.ts             맛집 및 일반 초안 생성
    issues/generate/route.ts       최신 이슈 선정과 초안 생성
    issues/image/route.ts          검색형 요약 포스터 생성 및 PNG 저장
    naver/                         네이버 로그인·상태·글쓰기 API
    tistory/                       티스토리 로그인·글쓰기 API
    scheduler/start/route.ts       스케줄러 시작 및 상태 반환
lib/
  auto-issue-scheduler.ts          일일 이슈 스케줄러
  clean-post.ts                    출처 URL과 인용 표식 정리
  coupang-partners.ts              쿠팡 API 딥링크 연동
  coupang-partners-browser.ts      쿠팡 파트너스 브라우저 대체 처리
  naver-browser.ts                 네이버 Playwright 자동화
  tistory-browser.ts               티스토리 Playwright 자동화
docs/                              프로젝트 문서
blogger-migration/                 네이버 글의 Blogger 이전 도구
scripts/instagram/                 Instagram 로그인·피드 게시 도구
skills/blog-research-writer/       블로그 작성 스킬과 참고 자료
generated-posts/                   생성된 이슈 Markdown 출력
public/generated/                  생성된 공개 이미지 출력
```

## 생성 파일 및 로컬 전용 경로

다음 경로는 `.gitignore`로 제외됩니다.

- `node_modules/`: npm 의존성
- `.next/`, `.next-*/`, `out/`: Next.js 빌드 결과
- `.env`, `.env*.local`: 로컬 비밀 값과 환경 설정
- `.naver-browser*/`, `.tistory-browser/`, `.coupang-partners-browser/`, `.auth/`: 브라우저 프로필과 로그인 세션
- `.auto-issue-scheduler/`: 스케줄러 상태
- `.debug/`, `blogger-migration-state.json`: 디버그 출력과 로컬 이전 상태
- `generated-posts/`: 생성된 이슈 글 보관소
- `public/generated/`: 생성된 이미지
- `*.log`, `*.tsbuildinfo`: 로그와 TypeScript 빌드 메타데이터

브라우저 프로필, 생성 결과, 로그 또는 실제 인증 정보가 포함된 환경 파일을 커밋하지 마세요.

## 의존성

주요 실행 의존성은 다음과 같습니다.

- `next`: Next.js App Router
- `react`, `react-dom`: UI 실행 환경
- `playwright`: 네이버·티스토리·쿠팡 파트너스 브라우저 자동화
- `fast-xml-parser`: 스타일 분석 중 네이버 블로그 RSS 처리

개발 의존성은 `typescript`, `eslint`, `eslint-config-next`와 Node·React 타입 패키지입니다. 잠금 파일은 버전 3 형식의 `package-lock.json`이므로 npm을 사용합니다.

## 환경 설정

`.env.example`을 `.env.local`로 복사하고 필요한 값을 설정합니다.

```powershell
Copy-Item .env.example .env.local
```

### SQLite 데이터베이스

별도 데이터베이스 서버 없이 Prisma와 SQLite를 사용합니다. 로컬 DB 파일은 `prisma/dev.db`에 생성되며 Git에서 제외됩니다.

```env
DATABASE_URL="file:./dev.db"
```

현재 스키마에는 생성 글(`Post`), 글 수정 이력(`PostRevision`), 자동 실행 기록(`SchedulerRun`), 플랫폼 글쓰기 기록(`BlogPost`)이 정의되어 있습니다.

네이버 또는 티스토리 글쓰기 API를 호출하면 `BlogPost`에 다음 정보를 자동 저장합니다.

- 작성 요청 날짜와 시간
- 네이버 또는 티스토리 플랫폼 구분
- 블로그 ID 또는 블로그 이름
- 제목과 본문
- 태그와 이미지 경로
- 게시 요청 여부
- 편집기 입력 및 실제 게시 시도 결과
- 글쓰기 화면 URL과 오류 내용

글쓰기 상태는 `REQUESTED`, `EDITOR_OPENED`, `EDITOR_FILLED`, `PUBLISHED`, `LOGIN_REQUIRED`, `FAILED` 중 하나로 기록됩니다. 브라우저 자동화에서 게시 완료를 확인하지 못하면 `PUBLISHED`로 단정하지 않습니다.

초기 설치 또는 스키마 변경 후 다음 명령을 실행합니다.

```bash
npm run db:generate
npm run db:migrate -- --name 변경_이름
```

저장된 데이터를 화면으로 확인하려면 다음 명령을 실행합니다.

```bash
npm run db:studio
```

### OpenAI

```env
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-5-mini
OPENAI_IMAGE_MODEL=gpt-image-1
OPENAI_IMAGE_SIZE=1024x1536
OPENAI_IMAGE_QUALITY=high
```

- 이슈·이미지 생성과 AI 기반 스타일 분석에는 `OPENAI_API_KEY`가 필요합니다.
- 맛집 초안 생성은 API 키가 없으면 예시 초안을 반환합니다.
- 설정이 없을 때 경로 처리기의 기본 모델은 `gpt-5-mini`입니다.
- 이미지 모델, 크기, 품질의 기본값은 각각 `gpt-image-1`, `1024x1536`, `high`입니다.

### 네이버 블로그

```env
NAVER_LOGIN_ID=...
NAVER_LOGIN_PASSWORD=...
NAVER_ID=...
NAVER_PASSWORD=...
NAVER_BLOG_ID=...
AUTO_NAVER_BLOG_ID=...
```

자동화는 `NAVER_LOGIN_ID`와 `NAVER_LOGIN_PASSWORD`를 먼저 확인한 뒤 `NAVER_ID`와 `NAVER_PASSWORD`를 확인합니다. 영구 프로필을 사용하므로 열린 브라우저에서 수동으로 로그인해도 세션이 유지됩니다.

### 티스토리·카카오

```env
KAKAO_LOGIN_ID=...
KAKAO_LOGIN_PASSWORD=...
TISTORY_LOGIN_ID=...
TISTORY_LOGIN_PASSWORD=...
TISTORY_BLOG_NAME=...
AUTO_TISTORY_BLOG_NAME=...
```

카카오 또는 티스토리 로그인 환경 변수 이름을 지원합니다. `.env.example`의 `TISTORY_ACCESS_TOKEN`은 현재 경로 처리기에서 사용하지 않습니다.

### 쿠팡 파트너스

```env
COUPANG_PARTNERS_ENABLED=false
COUPANG_PARTNERS_ACCESS_KEY=...
COUPANG_PARTNERS_SECRET_KEY=...
COUPANG_PARTNERS_SUB_ID=...
COUPANG_PARTNERS_LOGIN_ID=...
COUPANG_PARTNERS_LOGIN_PASSWORD=...
```

기능이 활성화되어 있고 API 인증 정보 또는 브라우저 로그인 정보가 있을 때만 제휴 블록 생성을 시도합니다.

### 자동 이슈 스케줄러

```env
AUTO_ISSUE_ENABLED=false
AUTO_ISSUE_TIME=09:00
AUTO_ISSUE_IMAGE_ENABLED=true
AUTO_ISSUE_PUBLISH_ENABLED=false
AUTO_ISSUE_FOCUS=
AUTO_ISSUE_AVOID=정치적 갈등, 사건·사고의 자극적인 내용, 확인되지 않은 루머
AUTO_ISSUE_BASE_URL=http://localhost:3000
AUTO_NAVER_BLOG_ID=...
```

- 스케줄러가 로컬 API를 호출하려면 서버가 실행 중이어야 합니다.
- `AUTO_ISSUE_BASE_URL`의 기본값은 `http://localhost:3000`입니다.
- 현재 스케줄러 대상은 네이버로 고정되어 있습니다.
- 이미지를 생성하지 않으려면 `AUTO_ISSUE_IMAGE_ENABLED=false`로 설정합니다.
- 의도적으로 자동 게시할 때만 `AUTO_ISSUE_PUBLISH_ENABLED=true`로 설정합니다.

## 설치와 실행

```bash
npm install
npm run dev
```

Next.js가 출력한 로컬 주소(일반적으로 `http://localhost:3000`)를 엽니다.

브라우저 자동화를 사용하려면 다음 위치 중 하나에 Microsoft Edge 또는 Google Chrome이 설치되어 있어야 합니다.

- `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`
- `C:\Program Files\Google\Chrome\Application\chrome.exe`

### 사용 가능한 명령

```bash
npm run dev     # 개발 서버
npm run build   # 프로덕션 빌드
npm run start   # 프로덕션 서버(먼저 빌드 필요)
npm run lint    # 현재 설정된 린트 명령
npm run db:generate  # Prisma Client 생성
npm run db:migrate   # SQLite 스키마 마이그레이션
npm run db:studio    # DB 관리 화면 실행
npm run db:check     # DB 연결과 테이블 조회 확인
npm run instagram:login    # Instagram 로그인 세션 저장
npm run instagram:publish  # Instagram 피드 게시 도구 실행
```

`npm run lint`는 Next.js Core Web Vitals 규칙을 포함한 ESLint 검사를 실행합니다.

테스트 스크립트와 테스트 프레임워크 설정은 아직 없습니다.

## 일반적인 로컬 작업 순서

1. `npm install`로 의존성을 설치합니다.
2. `.env.example`을 `.env.local`로 복사합니다.
3. 실제 AI 생성을 사용하려면 `OPENAI_API_KEY`를 설정합니다.
4. `npm run dev`로 개발 서버를 시작합니다.
5. 맛집 글은 `/restaurant`, 이슈 글은 `/issues`에서 작성합니다.
6. 네이버·티스토리 글쓰기를 사용하려면 로그인 버튼을 누르고 열린 브라우저에서 로그인을 완료합니다.

## API 경로 요약

- `POST /api/generate`: 맛집 및 일반 한국어 초안 생성
- `POST /api/issues/generate`: 후보 이슈 점수화, 네이버 초안 생성 및 Markdown 저장
- `POST /api/issues/image`: 검색형 요약 포스터 생성 및 저장
- `POST /api/naver/login`: 네이버 로그인 브라우저 열기
- `POST /api/naver/status`: 네이버 로그인 상태 확인
- `POST /api/naver/write`: 네이버 글쓰기 화면 열기 및 입력
- `POST /api/naver/inspect-post`: 기존 글 구조 검사(유지보수 플래그 필요)
- `POST /api/naver/rebalance-post`: 기존 글 수정·재배치(유지보수 플래그 필요)
- `POST /api/tistory/login`: 티스토리 로그인 브라우저 열기
- `POST /api/tistory/write`: 티스토리 글쓰기 화면 열기 및 입력
- `GET`, `POST /api/scheduler/start`: 자동 이슈 스케줄러 시작 및 상태 조회

## 안전 및 게시 주의 사항

- 플랫폼 편집기 구조가 바뀌면 브라우저 자동화가 동작하지 않을 수 있습니다.
- 기본 설정에서는 사용자가 UI에서 최종 게시합니다.
- `publish: true` 요청에서만 게시를 시도하며, 스케줄러는 `AUTO_ISSUE_PUBLISH_ENABLED=true`일 때만 이를 전달합니다.
- 실제 인증 정보는 커밋하지 말고 Git에서 제외되는 로컬 환경 파일에 저장합니다.
- 생성된 글과 이미지는 로컬 출력이며 Git에서 제외됩니다.
- 기존 글 유지보수 API는 기본 비활성화이며, 로컬에서 필요한 동안만 `NAVER_MAINTENANCE_API_ENABLED=true`로 설정합니다.

## 검증 상태

저장소 루트에서 다음 명령으로 빌드를 검증합니다.

```bash
npm run build
```

이 문서 작성 시점 기준 상태는 다음과 같습니다.

- `npm run build` 성공
- `npm run lint`는 위에 설명한 `next lint` 문제로 실패
- 등록된 테스트 명령 없음
