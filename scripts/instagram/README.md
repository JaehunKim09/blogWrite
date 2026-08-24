# Instagram Playwright Publisher

무료로 인스타그램 웹을 브라우저 자동화해서 피드 게시물을 올리는 프로세스입니다.
공식 Instagram Graph API를 쓰지 않으므로, 로그인 세션이 만료되거나 Instagram UI가 바뀌면 수동 재로그인/셀렉터 수정이 필요할 수 있습니다.

## 파일 구성

- `setup-session.mjs` — Instagram 웹에 수동 로그인하고 Playwright 로그인 세션을 저장합니다.
- `publish-feed.mjs` — JSON 입력을 받아 이미지와 캡션을 Instagram 피드 작성 화면에 넣습니다.
- `sample-post.json` — 테스트용 입력 예시입니다.

## 1) 최초 1회 로그인 세션 만들기

```bash
npm run instagram:login
```

브라우저 창이 뜨면 Instagram에 직접 로그인한 뒤, 터미널에서 Enter를 누르세요.
로그인 쿠키는 아래 경로에 저장됩니다.

```text
.auth/instagram-storage-state.json
```

이 파일은 계정 세션이므로 Git에 커밋하면 안 됩니다.

## 2) 게시물 JSON 준비

형식:

```json
{
  "imagePaths": ["public/generated/issues/example.png"],
  "caption": "본문 캡션\n\n#해시태그 #Instagram"
}
```

- `imagePaths`: 로컬 이미지 경로. 1장 또는 여러 장 가능.
- `caption`: 인스타그램 캡션 전체 텍스트.

## 3) 드라이런 실행

기본값은 안전을 위해 실제 공유 버튼을 누르지 않습니다.

```bash
npm run instagram:publish -- --input scripts/instagram/sample-post.json
```

이 명령은 Instagram 작성 화면에 이미지와 캡션을 넣고, 공유 직전에서 멈춥니다.
브라우저 화면에서 직접 확인한 뒤 수동으로 공유할 수 있습니다.

## 4) 실제 자동 게시

외부 공개 게시이므로 실행 전에 원고와 이미지를 반드시 확인하세요.

```bash
npm run instagram:publish -- --input path/to/post.json --publish
```

`--publish`를 붙인 경우 마지막 공유 버튼까지 자동 클릭합니다.

## 운영 권장사항

- 처음에는 `--publish` 없이 드라이런으로만 테스트하세요.
- 하루 1~3개 정도로 시작하세요.
- 같은 해시태그/캡션 구조를 반복하지 마세요.
- 로그인 확인, 2FA, 보안 인증이 뜨면 자동화가 멈추는 것이 정상입니다.
- 계정 세션 파일 `.auth/instagram-storage-state.json`은 민감정보로 취급하세요.

## 네이버 블로그 → Blogger → Instagram 연결 아이디어

1. 네이버 블로그 최신 글 감지
2. 이미지 저장
3. Blogger API로 발행
4. 블로그 본문을 Instagram 캡션으로 요약
5. 대표 이미지 1장 선택 또는 카드뉴스 이미지 생성
6. `publish-feed.mjs`에 JSON 입력으로 전달
7. 성공/실패를 state 파일에 기록
