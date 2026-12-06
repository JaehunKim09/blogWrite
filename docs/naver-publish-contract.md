# Naver Publish Contract

네이버 자동발행 작업에서 토큰을 줄이기 위한 짧은 계약 문서다. 새 주제 자동발행을 추가할 때는 이 문서를 먼저 보고, 장애/디버깅/기존 글 수정이 필요할 때만 `docs/naver-auto-publish.md`를 본다.

## 원칙

- 네이버 발행 엔진은 기본적으로 수정하지 않는다.
  - `app/api/naver/write/route.ts`
  - `lib/naver-browser.ts`
- 새 자동발행 주제는 생성부만 만든다.
- 생성부의 최종 출력은 `/api/naver/write` 입력 계약에 맞춘다.
- 처음 검증은 `publish: false`로 한다.
- 공개 발행, 기존 글 수정, 삭제성 작업은 사용자 승인을 받은 뒤 진행한다.

## 입력 계약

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

예시:

```json
{
  "contentType": "ISSUE",
  "blogId": "kknuhet",
  "title": "네이버 글 제목",
  "body": "네이버 본문",
  "imagePaths": ["D:/workspace/generated-posts/example.png"],
  "categoryName": "AI뉴스로드",
  "visibility": "PUBLIC",
  "publish": false
}
```

## 응답 성공 기준

`/api/naver/write` 응답에서 아래를 확인한다.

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

테스트 성공 기준:

- `loggedIn === true`
- `filled === true`
- 이미지가 필요한 글이면 `imagesUploaded === true`
- 카테고리 필수면 `categoryFilled === true`

최종 발행 성공 기준:

- `published === true`
- `currentUrl`에 `PostView.naver` 또는 `logNo=` 포함

## 이미지 규칙

- `imagePaths`에는 실제 존재하는 로컬 이미지 파일 경로만 넣는다.
- 카드 이미지를 Playwright로 만들 때 로컬 `file://` 이미지를 직접 쓰지 않는다.
- 로컬 이미지는 base64 `data:` URI로 넣고, 캡처 전 `naturalWidth > 0`을 확인한다.
- 라이선스가 필요한 대표선수/인물 사진은 본문에 `사진 출처` 섹션을 1회만 넣는다.

## 안전한 요청 예시

```text
docs/naver-publish-contract.md 기준으로 [새 주제] 자동발행 생성부만 추가해줘.
네이버 발행 엔진은 건드리지 말고 /api/naver/write 입력 계약에 맞춰 연결해줘.
처음엔 publish:false로 테스트 가능하게 해줘.
```

## 상세 문서

- 상세 운영/디버깅/스케줄러/기존 글 수정: `docs/naver-auto-publish.md`
