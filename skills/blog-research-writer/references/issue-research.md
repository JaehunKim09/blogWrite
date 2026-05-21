# Issue Research

Use this reference when selecting Korean issues or trend topics for blog posts.

## Date Handling

- For "today's issue" in this project, the intended selection target may be yesterday in Korea if the app is configured that way.
- Always state exact dates when there is ambiguity.
- Do not rely on memory for current issues; browse or use a current-data source.

## Selection Criteria

Choose topics that are:

- Public and verifiable.
- Likely to have search demand.
- Useful to general Korean readers.
- Safe to summarize without defamation, rumor amplification, or private-person speculation.

Avoid topics that are:

- Unverified rumors.
- Graphic crime details.
- Private-person gossip.
- Politically inflammatory without clear public-interest framing.
- Medical, legal, or financial advice beyond general explanation.

## Draft Structure

For Naver:

1. Three-line quick summary.
2. What happened.
3. Why people are interested.
4. What readers should know.
5. What to watch next.
6. Hashtags.

For Tistory:

1. Summary.
2. Background.
3. Key points.
4. Why it matters.
5. Practical implications.
6. What to watch next.
7. Hashtags.

## Fact Rules

- Attribute internally while researching, but omit source links in final blog drafts unless requested.
- If facts conflict, use cautious wording.
- Never write a stronger claim than the evidence supports.

## Source Cleanup

- Final blog drafts should not include article-source sections, raw URLs, markdown links, or OpenAI citation markers unless the user asks for citations.
- Remove headings such as `출처`, `참고자료`, `참고한 자료`, `관련 링크`, `기사 출처`, `Sources`, `References`, and `Related links`.
- Remove lines containing `원문 보기`, `기사 원문`, `관련 기사`, `뉴스에 따르면`, or `보도에 따르면` when they function as source attribution rather than content.

## JSON Recovery

When an app route asks the model for JSON:

- Keep the prompt strict, but expect occasional code fences or prose around the JSON.
- Strip markdown fences.
- Extract the first balanced JSON object from the response.
- Validate required fields before using the payload.
- Do not combine Responses API `web_search` with JSON mode; web search requests must rely on prompt discipline and parser recovery.
