# Blogger 글 작성 API

`POST /api/blogger/write`는 Blogger API로 글을 초안 저장하거나 공개 발행합니다.

```json
{
  "title": "글 제목",
  "body": "<p>HTML 본문</p>",
  "tags": ["태그1", "태그2"],
  "publish": false
}
```

- `body`는 필수이며 Blogger에 HTML 본문으로 전달됩니다.
- `publish: false` 또는 생략 시 초안으로 저장합니다.
- `publish: true`이면 즉시 공개 발행합니다.
- 연결된 블로그가 하나면 `blogId`를 생략할 수 있습니다.
- 블로그가 여러 개면 요청에 `blogId`를 지정해야 합니다.
- `tags`는 Blogger 라벨로 저장되며 중복과 빈 값은 제거됩니다.

성공 응답에는 Blogger의 `postId`, `url`, `status`와 로컬 데이터베이스의 `databaseId`가 포함됩니다.
