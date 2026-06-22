# Blogger 인증 확인

이 문서는 Google Blogger API 인증이 실제로 동작하는지 확인하는 방법을 적어둔 메모입니다.

## 필요한 환경 변수

```env
BLOGGER_ACCESS_TOKEN=...
BLOGGER_CLIENT_ID=...
BLOGGER_CLIENT_SECRET=...
BLOGGER_REFRESH_TOKEN=...
```

`BLOGGER_ACCESS_TOKEN`은 바로 쓸 수 있는 access token입니다.
`BLOGGER_CLIENT_ID`, `BLOGGER_CLIENT_SECRET`, `BLOGGER_REFRESH_TOKEN`은 access token을 자동으로 갱신하기 위한 조합입니다.
`client ID`만으로는 API를 호출할 수 없습니다.

## 확인 API

서버에 다음 API가 추가되어 있습니다.

- `POST /api/blogger/status`

이 API는 내부적으로 아래 요청을 보냅니다.

```http
GET https://www.googleapis.com/blogger/v3/users/self/blogs?maxResults=20
Authorization: Bearer <access_token>
```

## 성공 기준

- 응답 코드가 `200`
- `blogs` 배열이 반환됨
- 내 블로그 목록이 보임

## 실패 기준

- `400`
  - `BLOGGER_ACCESS_TOKEN`이 설정되지 않음
- `401`
  - access token이 만료되었거나 잘못됨
- `403`
  - 권한 또는 스코프가 부족함

## 실행 방법

1. `.env.local`에 `BLOGGER_ACCESS_TOKEN`을 넣습니다.
2. 개발 서버를 실행합니다.
3. `POST /api/blogger/status`를 호출합니다.
4. 응답에서 블로그 목록이 보이면 인증이 된 상태입니다.

또는 아래 3개를 넣어도 됩니다.

1. `BLOGGER_CLIENT_ID`
2. `BLOGGER_CLIENT_SECRET`
3. `BLOGGER_REFRESH_TOKEN`

이 경우 서버가 refresh token으로 access token을 다시 발급받아서 `users/self/blogs`를 호출합니다.

## 주의할 점

- 이 확인 API는 토큰이 실제로 유효한지만 확인합니다.
- 게시물 작성까지 확인하려면 별도의 `posts.insert` 테스트가 필요합니다.
- access token은 만료될 수 있으므로, 장기 운영용이면 refresh token 흐름을 붙이는 편이 좋습니다.
- `client ID`는 식별자일 뿐이고, 비밀값이나 토큰이 아닙니다.
