---
name: blog-research-writer
description: Research Korean blog topics, gather current facts or product candidates, and draft Korean Naver/Tistory-ready posts. Use when Codex needs to write blog content, select yesterday/today issues, collect supporting data, add Coupang Partners-style affiliate product blocks, or adapt content for Korean blog publishing workflows.
---

# Blog Research Writer

Use this skill for Korean blog research and drafting tasks, especially when the output will be used in Naver Blog, Tistory, or the local Auto Blog Writer app.

## Core Workflow

1. Clarify the publishing target: Naver, Tistory, or both.
2. Identify the content type: restaurant review, issue/trend post, product recommendation, informational post, or affiliate-supported post.
3. Gather current facts when the topic is time-sensitive, product-related, price-related, or news-related.
4. Separate confirmed facts from inference. Do not invent dates, prices, product specs, claims, or rankings.
5. Draft in Korean with short mobile-friendly lines and scannable section labels.
6. Remove source URLs, citation artifacts, reference sections, and article-source blocks from final blog drafts unless the user explicitly asks for citations.
7. Add platform-specific formatting.
8. Add disclosure text when affiliate links are included.
9. Leave final publishing actions manual unless the user explicitly asks for automation.

## References

- For Naver/Tistory post structure and tone, read `references/korean-blog-style.md`.
- For issue/trend research workflow, read `references/issue-research.md`.
- For Coupang Partners product/link insertion guidance, read `references/coupang-partners.md`.

## Output Rules

- Write the final post in Korean unless the user requests another language.
- Prefer natural blog tone over report tone.
- Use one sentence per line for drafts intended for the app.
- Keep headings short and useful.
- Do not include source URLs, markdown citation links, OpenAI citation markers, or article-source sections in the body unless the user asks for citations.
- Do not overstuff keywords or hashtags.
- For affiliate content, include a clear compensation disclosure near the product block or end of the post.
- If an AI response is expected as JSON but includes prose/code fences around it, recover the first valid JSON object before failing.

## App Integration Notes

When updating the local app, prefer changing these files:

- `app/api/generate/route.ts` for restaurant/general blog drafting.
- `app/api/issues/generate/route.ts` for issue research and dual Naver/Tistory drafts.
- `lib/clean-post.ts` for source/citation cleanup.
- `lib/coupang-partners.ts` for Coupang Partners API and affiliate block assembly.
- `lib/coupang-partners-browser.ts` for browser-based Coupang Partners fallback automation.
- Add affiliate or product-search logic behind an explicit UI option when possible. If the product link must be always included, make failure visible through logs and never add a broken or non-affiliate link.
