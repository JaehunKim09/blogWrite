# Naver Auto Publish Guide

이 문서는 현재 소스 기준으로 네이버 블로그 자동발행이 어떻게 동작하는지 설명한다. 지금은 월드컵/이슈성 경기 결과 글을 자동 발행하는 흐름으로 쓰고 있지만, 나중에 다른 주제로 바꿀 때는 `title`, `body`, `imagePaths`를 만드는 생성부만 교체하고 네이버 발행부는 그대로 재사용한다.

## 핵심 구조

네이버 자동발행은 두 단계로 나뉜다.

1. 글 생성부
   - 주제에 맞는 제목, 본문, 이미지 경로를 만든다.
   - 현재 자동 스케줄러는 `lib/auto-issue-scheduler.ts`에서 `/api/issues/generate`와 `/api/issues/image`를 호출한다.
   - 월드컵 경기 결과, 오늘 이슈, 맛집, 상품 추천 등 주제가 바뀌어도 이 단계의 출력 형식만 맞추면 된다.

2. 네이버 발행부
   - `app/api/naver/write/route.ts`가 입력을 받아 `lib/naver-browser.ts`의 `openNaverWriter()`를 호출한다.
   - Playwright로 실제 브라우저를 열고 네이버 글쓰기 화면에 제목, 본문, 이미지, 카테고리, 공개 범위를 입력한다.
   - `publish: true`이면 발행 버튼까지 누르고, `publish: false`이면 글쓰기 화면에 입력만 한다.

기본 흐름은 아래와 같다.

```text
콘텐츠 생성부
  -> POST /api/naver/write
  -> openNaverWriter()
  -> 네이버 로그인 확인
  -> 글쓰기 화면 열기
  -> 제목/본문/이미지 입력
  -> 발행 패널 열기
  -> 카테고리/공개 범위 선택
  -> publish=true일 때 최종 발행
  -> DB 기록 및 Hermes Discord 알림
```

## 재사용 입력 계약

다른 자동발행 주제로 바꿀 때는 최종적으로 아래 JSON을 `/api/naver/write`에 보내면 된다.

```json
{
  "contentType": "ISSUE",
  "blogId": "kknuhet",
  "title": "네이버 글 제목",
  "body": "네이버 본문",
  "imagePaths": ["C:/workspace/generated-posts/example.png"],
  "categoryName": "AI뉴스로드",
  "visibility": "PUBLIC",
  "publish": true
}
```

필드 의미:

- `contentType`: DB 기록용 분류다. 현재 타입은 `GENERAL`, `RESTAURANT`, `ISSUE`를 받는다.
- `blogId`: 네이버 블로그 ID다. 없으면 글쓰기 URL에 blogId를 붙이지 않는다.
- `title`: 글쓰기 제목 칸에 들어간다.
- `body`: 본문 칸에 들어간다. 자동화 엔진은 이 값을 그대로 붙여넣는다.
- `imagePaths`: 로컬 이미지 파일 경로 목록이다. 존재하는 파일만 업로드된다.
- `categoryName`: 발행 패널에서 선택할 네이버 카테고리 이름이다.
- `visibility`: `PUBLIC` 또는 `PRIVATE`다. 생략하면 공개 발행 기준으로 동작한다.
- `publish`: `true`면 최종 발행까지 진행하고, `false`면 입력/카테고리 선택까지만 시도한다.

## 재사용 응답 계약

`/api/naver/write`는 발행 시도 결과를 구조화해서 반환한다. 자동화 코드나 Hermes/Codex 작업에서는 아래 값을 기준으로 성공 여부를 판단한다.

```ts
type NaverWriteResult = {
  ok: true;
  filled: boolean;
  categoryFilled: boolean;
  imagesUploaded: boolean;
  published: boolean;
  copied: boolean;
  loggedIn: boolean;
  currentUrl: string;
  databaseId?: string;
  writtenAt?: string;
  notification?: unknown;
};
```

성공 판단 기준:

- 로그인 필요 여부: `loggedIn === true`
- 제목/본문 입력 성공: `filled === true`
- 이미지가 필요한 글: `imagesUploaded === true`
- 카테고리 필수 글: `categoryFilled === true`
- 공개/비공개 최종 발행 성공: `published === true`
- 최종 URL: `currentUrl`에 `PostView.naver` 또는 `logNo=`가 포함되어야 한다.

주의:

- `published: true`여도 `categoryFilled: false`일 수 있다. 이 경우 글은 발행됐지만 원하는 카테고리에 들어갔는지 별도 확인이 필요하다.
- `publish: false` 테스트에서는 `published: false`가 정상이다. 이때는 `filled`, `imagesUploaded`, `categoryFilled` 중심으로 확인한다.

## 현재 자동 스케줄러

현재 예약 자동발행은 `lib/auto-issue-scheduler.ts`가 담당한다.

환경변수:

- `AUTO_ISSUE_ENABLED=true`: 스케줄러 활성화
- `AUTO_ISSUE_TIME=HH:mm`: 한국시간 기준 실행 시각
- `AUTO_ISSUE_PUBLISH_ENABLED=true`: 네이버 최종 발행까지 진행
- `AUTO_ISSUE_BASE_URL=http://localhost:3000`: API 서버 주소
- `AUTO_ISSUE_FOCUS`: 생성할 주제 힌트
- `AUTO_ISSUE_AVOID`: 피해야 할 주제
- `AUTO_ISSUE_IMAGE_ENABLED=false`: 이미지 생성을 끄고 싶을 때 사용
- `AUTO_NAVER_BLOG_ID` 또는 `NAVER_BLOG_ID`: 네이버 블로그 ID

스케줄러는 30초마다 현재 한국시간을 확인하고, 지정된 시각에 하루 한 번만 실행한다. 실행 여부는 `.auto-issue-scheduler/state.json`에 저장된다.

## 네이버 브라우저 세션

`lib/naver-browser.ts`는 Playwright의 persistent context를 사용한다.

기본 프로필 폴더:

```text
C:\workspace\.naver-browser
```

관련 환경변수:

- `NAVER_BROWSER_PROFILE_DIR`: 네이버 자동화용 브라우저 프로필 경로를 직접 지정
- `NAVER_BROWSER_EXECUTABLE_PATH`: Chrome 또는 Edge 실행 파일 경로를 직접 지정
- `NAVER_LOGIN_ID` 또는 `NAVER_ID`: 자동 로그인 ID
- `NAVER_LOGIN_PASSWORD` 또는 `NAVER_PASSWORD`: 자동 로그인 비밀번호
- `NAVER_DEBUG_ENABLED=false`: 디버그 스냅샷 저장 끄기

로그인이 풀리면 `/api/naver/write` 결과에서 `loggedIn: false`가 나올 수 있다. 이 경우 열린 브라우저에서 수동 로그인 후 다시 실행하면 된다.

### Windows Node 실행 권장

네이버 자동화는 Windows Chrome/Edge와 `C:\workspace\.naver-browser` 프로필을 사용한다. 따라서 서버는 가능하면 WSL Node가 아니라 **Windows Node/PowerShell**에서 실행한다.

권장 실행 방식:

```powershell
C:\workspace\scripts\run-auto-blog-server.ps1
```

또는 Hermes/WSL에서 실행할 때도 Windows Node를 명시적으로 사용한다.

WSL Node로 서버를 띄우면 다음 문제가 날 수 있다.

- Playwright `Remote debugging pipe file descriptors are not open`
- Windows Chrome 프로필 잠금
- `/api/naver/login` 또는 `/api/naver/status` 500 오류
- 새 임시 프로필을 열어 로그인 세션을 잃는 문제

문제가 나면 3000 포트의 기존 프로세스를 정리하고, Windows Node로 서버를 다시 띄운 뒤 아래를 확인한다.

```text
POST http://127.0.0.1:3000/api/naver/status
```

정상 기준:

```json
{
  "ok": true,
  "loggedIn": true
}
```

## 발행 엔진 동작 원리

`openNaverWriter()`의 주요 순서:

1. `https://blog.naver.com/PostWriteForm.naver`를 연다.
2. 로그인 페이지로 이동되면 환경변수 계정으로 자동 로그인을 시도한다.
3. 제목과 본문을 클립보드에 넣고 네이버 에디터의 보이는 입력 영역에 붙여넣는다.
4. 이미지가 있으면 파일 업로드 입력 또는 사진 버튼을 찾아 업로드한다.
5. 발행 패널을 연다.
6. `categoryName`이 있으면 발행 패널에서 해당 카테고리를 선택한다.
7. `visibility`가 `PRIVATE`이면 비공개를 선택한다.
8. `publish`가 `true`이면 최종 발행 버튼을 누른다.
9. 발행 URL을 찾으면 `published: true`, `currentUrl`에 글 URL을 담아 반환한다.

네이버 에디터의 DOM과 버튼 문구는 바뀔 수 있으므로 코드에는 여러 selector와 좌표 fallback이 들어 있다. 실패 시 `.debug/naver` 아래에 스크린샷, HTML, 컨트롤 덤프가 저장된다.

## 다른 주제로 바꿀 때 지켜야 할 규칙

새 자동발행 주제를 만들 때는 네이버 자동화 코드를 수정하지 말고, 생성부만 아래 형식으로 맞춘다.

```ts
type NaverPublishInput = {
  contentType?: "GENERAL" | "RESTAURANT" | "ISSUE";
  blogId?: string;
  title: string;
  body: string;
  imagePaths?: string[];
  categoryName?: string;
  visibility?: "PUBLIC" | "PRIVATE";
  publish?: boolean;
};
```

권장 방식:

- 월드컵 경기 결과: 경기 데이터 수집/요약 후 `title`, `body`, 대표 이미지 생성
- 맛집 글: 방문 메모/사진 폴더를 읽고 `title`, `body`, `imagePaths` 생성
- 상품 추천 글: 상품 후보/제휴 링크를 만든 뒤 `body` 끝에 고지 문구 포함
- 일반 이슈 글: 최신 이슈 조사 후 확인된 사실과 전망을 분리해서 본문 생성

이미지 카드 생성 규칙:

- HTML/SVG/Playwright로 카드 이미지를 만들 때 로컬 `file://` 이미지를 직접 `<img src>`에 넣지 않는다.
- Windows Chrome/Playwright에서 `file://` 이미지가 `naturalWidth: 0`으로 로드되어 검은 박스로 캡처될 수 있다.
- 로컬 이미지는 base64 `data:` URI로 변환해서 넣고, 캡처 전 모든 이미지의 `naturalWidth > 0`을 확인한다.
- 대표선수/인물 사진처럼 라이선스 표시가 필요한 이미지는 본문에 `사진 출처` 섹션을 1회만 넣는다.

발행 단계는 항상 아래 API를 호출한다.

```ts
await fetch(`${baseUrl}/api/naver/write`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    contentType: "ISSUE",
    blogId: "kknuhet",
    title,
    body,
    imagePaths,
    categoryName: "AI뉴스로드",
    visibility: "PUBLIC",
    publish: true
  })
});
```

## 안전한 테스트 순서

새 주제 자동발행을 만들 때는 바로 발행하지 말고 아래 순서로 확인한다.

1. `publish: false`로 실행해서 네이버 글쓰기 화면에 제목/본문/이미지가 들어가는지 확인한다.
2. 카테고리 선택이 되는지 확인한다.
3. 본문 줄바꿈, 해시태그, 광고 고지, 이미지 위치를 확인한다.
4. 문제가 없으면 `publish: true`로 바꾼다.
5. 자동 스케줄러에 붙일 때는 하루 1회 실행 상태 파일을 확인한다.

## 기존 글 수정 주의사항

기존 공개 글 수정은 신규 발행보다 위험하다. `postupdate?logNo=...` 편집 화면에서 `Ctrl+A`/Backspace가 SmartEditor 전체 컴포넌트를 선택하지 못할 수 있고, 이 상태에서 전체 원고를 다시 붙여넣으면 이미지/본문 세트가 중복으로 누적될 수 있다.

기존 글 검사와 수정 API는 기본적으로 비활성화되어 있다. 로컬 유지보수 작업 중에만 아래 환경 변수를 켠다.

```env
NAVER_MAINTENANCE_API_ENABLED=true
```

- `POST /api/naver/inspect-post`: `blogId`와 숫자형 `logNo`를 받아 현재 글 구조를 검사한다.
- `POST /api/naver/rebalance-post`: 명시한 `mode`에 따라 재배치, 가독성 보정, 카테고리 변경 또는 본문 교체를 수행한다.
- 작업을 마치면 플래그를 다시 `false`로 돌린다.
- 인터넷에 공개된 서버에서는 유지보수 API를 활성화하지 않는다.

기존 글 수정 원칙:

1. 가능하면 문제난 이미지/문단만 수술적으로 수정한다.
2. 전체 원고 재붙여넣기는 피한다.
3. 수정 전후 공개 HTML에서 중복 마커를 확인한다.
   - 이미지 수
   - `사진 출처` 반복 횟수
   - 주요 본문 문장 반복 횟수
   - 제목이 본문 일부로 바뀌지 않았는지
4. 중복이 생겼다면 DOM에서 임의로 `el.remove()`만 하지 말고 SmartEditor 문서 모델을 확인한다.

SmartEditor 모델 정리 방식:

```js
const ed = window.SmartEditor.getEditor('blogpc001');
const d = ed.getDocumentData();

// d.document.components를 원하는 구조로 재구성한 뒤
ed.setDocumentData(d);
```

월드컵 리뷰 글 중복 정리 시 안전한 모델 구조:

```text
documentTitle
image: vs-card
image: score-card
image: summary-card
text: payload.body 전체
```

발행 전 내부 검증 기준:

```js
const d = ed.getDocumentData();
d.document.components.length === 5;
d.document.components.filter(c => c['@ctype'] === 'image').length === 3;
(ed.getContentText().match(/사진 출처/g) || []).length === 1;
```

발행 후 공개 검증 기준:

```text
se-image-resource: 3
사진 출처: 1
핵심 본문 문장: 1
```

## 실패 시 확인할 것

- 브라우저가 이미 잠겨 있으면 `.naver-browser` 프로필을 쓰는 창을 닫고 다시 실행한다.
- 로그인 실패 시 열린 브라우저에서 직접 로그인한다.
- 카테고리 선택 실패 시 `categoryName`이 네이버 블로그의 실제 카테고리명과 같은지 확인한다.
- 이미지 업로드 실패 시 `imagePaths`가 실제 존재하는 로컬 파일인지 확인한다.
- 발행 버튼을 못 찾으면 `.debug/naver`의 스크린샷과 HTML을 확인한다.
- 디버그 파일이 너무 쌓이면 `.debug` 폴더는 삭제해도 된다.

## 토큰 절약용 작업 지시 예시

나중에 Codex나 Hermes에 자동발행을 시킬 때는 이 문서를 기준으로 짧게 지시한다.

```text
docs/naver-auto-publish.md 기준으로 새 자동발행 주제만 추가해줘.
네이버 발행 엔진은 수정하지 말고, 생성 결과를 /api/naver/write 입력 계약에 맞춰 연결해줘.
처음에는 publish:false로 테스트 가능하게 만들어줘.
```

```text
월드컵 경기 결과 대신 [새 주제]를 자동발행하게 바꿔줘.
title/body/imagePaths/categoryName/publish 입력만 맞추고 lib/naver-browser.ts는 건드리지 마.
```

토큰 절약 원칙:

- 긴 배경 설명을 매번 프롬프트에 붙여넣지 말고 이 문서 경로를 참조한다.
- 코드 전체를 채팅에 복붙하지 말고 파일 경로를 알려준다.
- 범용 규칙은 문서에 남기고, 요청 프롬프트에는 이번 작업의 차이점만 적는다.
- 대부분의 새 주제 추가 작업은 `네이버 발행 엔진 수정 금지 + 생성부만 추가 + /api/naver/write 입력 계약 준수`로 충분하다.

더 토큰을 줄이고 싶다면 문서를 둘로 나눌 수 있다.

```text
docs/naver-publish-contract.md     # 짧은 입력/응답 계약, 성공 기준, 금지사항
docs/naver-auto-publish.md         # 상세 운영/디버깅/스케줄러/기존글 수정 가이드
```

짧은 작업은 `docs/naver-publish-contract.md`만 읽게 하고, 장애나 구조 변경 때만 상세 문서를 읽게 하면 토큰을 더 아낄 수 있다.

## 관련 파일

- `docs/naver-publish-contract.md`: 토큰 절약용 짧은 입력/응답 계약 문서
- `app/api/naver/write/route.ts`: 네이버 글쓰기 API 엔드포인트
- `lib/naver-browser.ts`: Playwright 기반 네이버 글쓰기/발행 엔진
- `lib/auto-issue-scheduler.ts`: 현재 예약 자동발행 스케줄러
- `app/issues/page.tsx`: 수동 생성/발행 UI
- `lib/blog-post-record.ts`: 발행 요청과 결과 DB 기록
- `lib/hermes-discord-notification.ts`: 발행 성공 시 Hermes Discord 알림
