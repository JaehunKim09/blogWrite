# Google Blogger

이 파일은 Google Blogger용 원고일 때만 읽는다.

## 언어 원칙

- Google Blogger에 작성·발행하는 글은 기본적으로 영어로 쓴다.
- 네이버 블로그 등 한국어 원문을 이전할 때도 Blogger 본문, 제목, 소제목, 검색 설명, 라벨은 영어 독자를 기준으로 자연스럽게 번역·재작성한다.
- 사용자가 명시적으로 한국어 발행을 요청한 경우에만 한국어로 작성한다.
- 상호명, 메뉴명, 지명은 검색에 필요한 원어를 괄호로 병기할 수 있다. 예: `Hamji Garden (함지가든)`, `Osam Bulgogi (오삼불고기)`.

## 이미지 이전 규칙

- 네이버 블로그 글을 Blogger로 이전할 때는 원문 사진을 먼저 로컬에 저장한다.
- 저장 위치는 Windows 기준 `C:\Users\kknuh\OneDrive\Desktop\블로그사진\YYMMDD상호명`이다.
- WSL에서는 `/mnt/c/Users/kknuh/OneDrive/Desktop/블로그사진/YYMMDD상호명` 경로를 사용한다.
- 예: `C:\Users\kknuh\OneDrive\Desktop\블로그사진\260622함지가든`.
- 사진 파일명은 원문 순서가 유지되도록 `01_원본파일명`, `02_원본파일명`처럼 저장한다.
- Blogger 본문에서도 원문 사진 순서를 유지하고, 이미지 대체 텍스트는 영어로 작성한다.

## 문체와 구성

- 검색 유입과 장기적인 정보 탐색을 우선한다.
- 제목과 첫 2~4문장에서 검색 질문에 직접 답한다.
- 글 제목 → H2 → H3 순서로 제목 계층을 지킨다.
- 요약 → 핵심 정보 → 위치/가까운 지하철역 → 세부 설명 → 내부 링크 → 결론 순으로 구성한다.
- 개인 경험보다 검색자가 필요한 정보를 먼저 보여준다.
- 맛집·카페 글에는 가능한 경우 가까운 지하철역 또는 대중교통 접근 정보를 표시한다.
- 지하철역 정보는 확인 가능한 경우만 쓰고, 불확실하면 `nearest subway station was not confirmed`처럼 단정하지 않는다.
- 직접 경험 정보인 메뉴, 방문 당시 가격, 주차, 역에서 거리, 혼밥·데이트·회식 적합성, 실제 주문 메뉴와 맛 평가를 우선적으로 넣는다.
- 제목에는 검색 의도를 포함한다. 기본 형식은 `Restaurant + Area + Review + Menu/Price/Parking` 흐름을 우선한다.

## 편집과 SEO

- 게시물별 검색 설명을 짧고 정확하게 작성한다.
- 블로그 홈 설명은 다음 방향을 기준으로 유지한다: `Honesty Road reviews Seoul and Korea restaurants with menus, prices, parking, maps, and practical dining tips.`
- 맞춤 퍼머링크는 짧고 의미가 분명한 영문 단어로 제안한다.
- 관련성이 높은 라벨만 사용하고 유사 라벨을 중복 생성하지 않는다.
- 외국인 독자가 찾기 쉬운 영어 해시태그를 본문 하단에 추가한다. 예: `#KoreaFood`, `#SeoulFood`, `#KoreanRestaurant`, `#KoreaTravel`, `#FoodInKorea`, 지역명·음식명 기반 태그.
- 해시태그는 과도하게 넣지 말고 8~15개 정도로 유지하며, 글 내용과 맞지 않는 인기 태그는 넣지 않는다.
- 이미지마다 실제 내용을 설명하는 대체 텍스트를 작성한다.
- 관련 기존 글이 있으면 내부 링크를 추가한다.
- 지역·음식 주제별 콘텐츠 묶음을 만든다. 예: `Hapjeong Restaurants`, `Gwacheon Restaurants`, `Seoul Hotel Buffets`, `Korean Pork Rice Bowls`.
- 같은 지역이나 같은 음식 주제의 기존 Blogger 글이 있으면 본문에 직접 내부 링크 2~3개를 넣는다. 단순 라벨보다 본문 직접 링크를 우선한다.
- 핵심 태그에 구체적인 음식명, 식당명, 지역명, 여행 의도 태그를 조합한다. 예: `#KoreanBBQ`, `#Bulgogi`, `#SeoulFood`, `#RestaurantsInSeoul`, `#WhereToEatInSeoul`, `#KoreaTravelFood`.
- 모든 글에 같은 해시태그 세트를 복사하지 않는다. 실제로 다루지 않은 음식명·지역명·`best` 표현은 넣지 않으며, 같은 의미의 변형 태그를 과도하게 반복하지 않는다.
- Blogger 라벨과 본문 해시태그를 구분한다. 라벨은 소수의 일관된 카테고리로 유지하고, 해시태그는 해당 게시물의 세부 검색어를 반영한다.
- 외부 사실은 공식 또는 신뢰할 수 있는 원문 링크를 우선한다.
- HTML 편집 시 제목 태그, 링크, 이미지 속성을 훼손하지 않는다.

## 사이트 운영 체크리스트

- Blogger 사이트 언어는 영어 글 중심 운영에 맞게 영어로 설정하는 것을 권장한다. HTML `lang`이 `ko`로 남아 있으면 Blogger 설정에서 언어를 영어로 바꾼다.
- Search Console에 `https://hunystyload.blogspot.com/sitemap.xml`을 제출하고, 새 글 발행 후 색인 요청을 진행하는 것을 권장한다.
- Blogger는 영어 글로 통일하고, 네이버는 한국어 글로 분리해 독자층을 명확하게 유지한다.
- 품질 판단을 위해 영어 맛집 글 30~50개 이상을 꾸준히 축적한다.

## 기본 결과물

- 최종 제목과 게시 가능한 본문
- 검색 설명
- 퍼머링크 제안
- 라벨, 영어 해시태그 8~15개와 이미지 대체 텍스트
- 관련 내부 링크 제안
