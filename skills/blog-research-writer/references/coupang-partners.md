# Coupang Partners Guidance

Use this reference when adding affiliate product recommendations or Coupang Partners links to blog posts.

## Placement

- Add products only when they naturally fit the topic.
- Prefer 1 to 3 products.
- Put product blocks near the end unless the post is explicitly a product recommendation.
- Do not turn restaurant or issue posts into obvious ad copy.
- If the app requirement is "always include a Coupang link", still omit the block when no valid affiliate URL is created.

## Product Selection

Choose products that are:

- Closely related to the post topic.
- Easy for readers to understand.
- Not medical, unsafe, adult, or misleading.
- Reasonable to recommend without exaggerated claims.

For food/restaurant posts, suitable product angles include:

- Related meal kits.
- Sauces or ingredients.
- Home cooking tools.
- Similar ready-to-eat products.

For issue posts:

- Prefer product links only when the issue naturally maps to a product category.
- Use user-provided Coupang keywords first when available.
- Otherwise use the selected issue/title as a fallback keyword, but avoid irrelevant or sensitive topics.

## Disclosure

Include this disclosure whenever affiliate links are present:

`이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받을 수 있습니다.`

## Writing Rules

- Do not claim a product is the best unless supported and current.
- Do not fabricate prices, ratings, shipping terms, or discounts.
- If using API data, reflect only fields returned by the API.
- Keep affiliate sections concise and visibly separate from the editorial content.

## API Flow

When `COUPANG_PARTNERS_ACCESS_KEY` and `COUPANG_PARTNERS_SECRET_KEY` are available:

1. Build a Coupang search URL from the selected keyword.
2. Call the Coupang Partners deeplink API.
3. Use only returned affiliate URLs such as `link.coupang.com` or `coupa.ng`.
4. Append the affiliate block and disclosure.

## Browser Fallback Flow

When API keys are unavailable but login credentials are configured:

1. Open Chrome with the `.coupang-partners-browser` persistent profile.
2. Log in to Coupang Partners using environment variables.
3. Navigate to `링크 생성`.
4. Open `상품 링크`.
5. Search with the chosen keyword.
6. Click the first suitable `링크 생성` button.
7. Click `URL 복사` or `링크 복사`.
8. Read the copied URL from the browser clipboard.
9. Insert the affiliate block only if a valid affiliate URL is found.

Environment variables:

```env
COUPANG_PARTNERS_ACCESS_KEY=...
COUPANG_PARTNERS_SECRET_KEY=...
COUPANG_PARTNERS_SUB_ID=...

COUPANG_PARTNERS_LOGIN_ID=...
COUPANG_PARTNERS_LOGIN_PASSWORD=...
```

## Failure Handling

- Do not insert plain Coupang search URLs as affiliate links.
- Log browser fallback steps with `[coupang-partners]`.
- If login, search, link generation, or URL copy fails, return no affiliate block and keep the draft usable.
- Captcha, 2FA, or site layout changes require manual browser interaction or selector updates.
