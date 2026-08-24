# Blogger Migration Tools

네이버 맛집 글을 영어 Blogger 글로 이전하거나 이전 결과를 점검·보정하는 로컬 운영 도구입니다.

- `migrate_one.py`: 이전되지 않은 오래된 글 한 건을 선택해 이미지 저장, Blogger 발행과 공개 결과 검증까지 수행합니다.
- `run-one.mjs`: Node.js 기반 단건 이전 흐름입니다.
- 나머지 `discover`, `extract`, `probe`, `correct`, `fix` 스크립트는 특정 이전 작업을 진단하거나 보정할 때 사용합니다.

OAuth 값은 저장소 루트의 Git 제외 환경 파일에서 읽습니다. 실제 토큰이나 클라이언트 비밀 값은 이 디렉터리에 저장하지 마세요.

HTML 원본, 추출 JSON, Python 캐시와 루트의 `blogger-migration-state.json`은 로컬 실행 결과이므로 Git에서 제외됩니다.
