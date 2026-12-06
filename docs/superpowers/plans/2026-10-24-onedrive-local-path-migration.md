# OneDrive Local Path Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** OneDrive 폴더 백업을 중단하고 사용자 폴더와 블로그 개발 경로를 로컬 `C:\Users\kknuh` 경로로 안전하게 전환한다.

**Architecture:** OneDrive 원본은 보존한 채 로컬 기본 폴더로 파일을 먼저 복사하고, Windows Known Folder 레지스트리와 개발 파일의 절대 경로를 순서대로 바꾼다. 시스템 설정, 파일 복사, 소스 경로 수정, 실행 프로세스 검증을 각각 독립적으로 확인하며 공식 OneDrive UI로 마지막 연결 해제를 수행한다.

**Tech Stack:** Windows PowerShell, NTFS, OneDrive desktop client, Git, Next.js/Node.js, Python

**Spec:** `docs/superpowers/specs/2026-10-24-onedrive-local-path-migration-design.md`

## Global Constraints

- OneDrive 원본 및 온라인 파일을 삭제하지 않는다.
- 기존 로컬 파일과 사용자의 Git 변경사항을 덮어쓰지 않는다.
- 정확한 OneDrive 절대 경로 문자열만 기계적으로 치환한다.
- `officeWorkspace`에는 해당 참조가 없으므로 수정하지 않는다.
- 계정 연결 해제는 Microsoft 공식 OneDrive 설정 UI를 사용한다.

## Review Focus

- 클라우드 전용 파일이 새로 생겼으면 복사를 중단하고 먼저 로컬 다운로드 상태를 확보한다.
- 같은 상대 경로의 로컬 파일이 생겼으면 덮어쓰지 않고 충돌을 보고한다.
- 사용자 폴더 레지스트리가 OneDrive에 남아 있으면 탐색기 재시작만으로 완료 처리하지 않는다.
- Git 비추적·수정 파일의 기존 내용을 보존하고 경로 문자열 외에는 바꾸지 않는다.
- 실행 중인 자동화가 `C:\workspace` 밖의 사라진 경로를 참조하면 재시작 전에 수정한다.

---

### Task 1: 전환 전 안전 검사

**Files:**
- Inspect: `C:\Users\kknuh\OneDrive\Desktop`
- Inspect: `C:\Users\kknuh\OneDrive\문서`
- Inspect: `C:\Users\kknuh\OneDrive\그림`
- Inspect: `C:\workspace`

**Interfaces:**
- Consumes: 승인된 경로 매핑과 현재 OneDrive 상태
- Produces: 파일 수·용량·클라우드 전용 수·충돌 수·정확한 참조 파일 목록

- [ ] **Step 1: 실패 상태를 증명하는 사전 검사 실행**

  Windows Known Folder 세 개가 OneDrive를 가리키고 개발 파일에 정확한 OneDrive 절대 경로가 존재하는지 검사한다.

- [ ] **Step 2: 복사 안전 조건 검사**

  클라우드 전용 파일이 0개이고 목적지 충돌이 0개인지 확인한다. 조건이 달라졌으면 변경을 중단한다.

- [ ] **Step 3: 현재 Git 상태와 실행 프로세스 기록**

  `git status --short`, 예약 작업, 블로그 서버 및 홈페이지 개발 서버 명령행을 기록한다.

### Task 2: 사용자 파일을 로컬 기본 폴더로 복사

**Files:**
- Copy from: `C:\Users\kknuh\OneDrive\Desktop`
- Copy to: `C:\Users\kknuh\Desktop`
- Copy from: `C:\Users\kknuh\OneDrive\문서`
- Copy to: `C:\Users\kknuh\Documents`
- Copy from: `C:\Users\kknuh\OneDrive\그림`
- Copy to: `C:\Users\kknuh\Pictures`

**Interfaces:**
- Consumes: Task 1의 안전 검사 결과
- Produces: 덮어쓰기 없는 로컬 파일 복사본

- [ ] **Step 1: OneDrive 동기화 프로세스 종료**

  OneDrive 공식 `/shutdown` 동작을 사용하고 프로세스 종료를 확인한다.

- [ ] **Step 2: 목적지 폴더 생성**

  없는 로컬 기본 폴더만 생성한다.

- [ ] **Step 3: 덮어쓰기 없이 세 폴더 복사**

  `robocopy`를 사용하고 종료 코드 0~7만 성공으로 인정한다.

- [ ] **Step 4: 원본과 복사본 검증**

  각 상대 경로의 존재와 파일 크기를 비교해 누락·불일치가 0개인지 확인한다.

### Task 3: Windows Known Folder를 로컬 경로로 전환

**Files:**
- Modify: `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders`
- Modify: `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders`

**Interfaces:**
- Consumes: 검증된 로컬 복사본
- Produces: Desktop, Personal, My Pictures 로컬 경로

- [ ] **Step 1: 현재 레지스트리 값 백업**

  작업 전 두 키를 사용자 프로필의 임시 백업 파일로 내보낸다.

- [ ] **Step 2: 세 Known Folder 경로 변경**

  Desktop=`C:\Users\kknuh\Desktop`, Personal=`C:\Users\kknuh\Documents`, My Pictures=`C:\Users\kknuh\Pictures`로 설정한다.

- [ ] **Step 3: 탐색기 재시작 후 새 프로세스에서 확인**

  Explorer를 다시 시작하고 `[Environment]::GetFolderPath()` 결과에 `OneDrive`가 없는지 확인한다.

### Task 4: 블로그 개발 경로 참조 수정

**Files:**
- Modify: `BLOG_WRITING_GUIDE.md`
- Modify: `blog-guides/blogger.md`
- Modify: `blogger-migration-state.json`
- Modify: `blogger-migration/migrate_one.py`
- Modify: `blogger-migration/correct_222453726255.py`
- Modify: `blogger-migration/correct_vips_224165905083.py`
- Modify: `blogger-migration/extracted-222248225314.json`
- Modify: `blogger-migration/run-one.mjs`
- Modify: `scripts/publish-udon-caden-hapjeong-english.mjs`
- Modify: `.debug/aside-install-discovery.ps1`
- Modify: `.debug/aside-permission-check.ps1`
- Modify: `.debug/aside-resume-private-publish.ps1`
- Modify: `.debug/aside-run-private-publish.ps1`
- Modify: `.debug/carpet-contact-sheet.ps1`
- Modify: `.debug/carpet-contact-sheet-v2.ps1`
- Modify: `.debug/hanbit-carpet/make-contact.cjs`
- Modify: `.debug/hanbit-publish-payload.json`
- Modify: `.debug/publish-shikanoie.mjs`
- Modify: `.debug/replace-shikanoie-food-photos.mjs`
- Modify: `hermes-notes/automation/instagram-plan.md`

**Interfaces:**
- Consumes: 새 Windows/WSL 블로그 사진 경로
- Produces: OneDrive 절대 경로가 없는 개발 파일

- [ ] **Step 1: 정확한 기존 문자열 검사가 실패함을 확인**

  `/mnt/c/Users/kknuh/OneDrive`, `C:/Users/kknuh/OneDrive`, `C:\Users\kknuh\OneDrive`가 대상 파일에 존재하는지 확인한다.

- [ ] **Step 2: 경로 문자열만 바이트 보존 방식으로 치환**

  각 접두사에서 `OneDrive/` 또는 `OneDrive\` 구간만 제거한다.

- [ ] **Step 3: 치환 후 참조 0개 및 새 경로 존재 확인**

  정확한 기존 경로 검색 결과가 0개이고 `C:\Users\kknuh\Desktop\블로그사진`이 존재하는지 확인한다.

- [ ] **Step 4: 변경 차이 검토**

  `git diff`로 기존 사용자 변경과 경로 치환 외 변경이 섞이지 않았는지 확인한다.

### Task 5: 실행 자동화와 홈페이지 검증

**Files:**
- Verify: `scripts/run-auto-blog-server.ps1`
- Verify: `scripts/run-next-dev.cmd`
- Verify: `package.json`
- Verify: `officeWorkspace/package.json`

**Interfaces:**
- Consumes: 로컬 Known Folder와 수정된 개발 경로
- Produces: 실행 중 자동화 및 홈페이지 개발 서버의 정상 상태 증거

- [ ] **Step 1: 직접 경로 참조 재검사**

  실행 스크립트와 예약 작업에 OneDrive 참조가 0개인지 확인한다.

- [ ] **Step 2: 프로젝트 정의 검증 실행**

  루트 프로젝트는 관련 경로를 사용하는 최소 검사와 타입 검사를 실행하고, `officeWorkspace`는 `npm run verify` 또는 그중 최소 관련 검사를 실행한다.

- [ ] **Step 3: 실행 프로세스 상태 확인**

  `AutoBlogServer` 예약 작업과 Next.js 개발 서버가 `C:\workspace`에서 실행 중인지 확인한다.

### Task 6: OneDrive 연결 해제 및 최종 검증

**Files:**
- Modify through UI: OneDrive account settings
- Modify: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`의 OneDrive 자동 시작 상태

**Interfaces:**
- Consumes: 검증된 로컬 사용자 폴더와 개발 경로
- Produces: 동기화가 중단된 PC와 보존된 온라인 원본

- [ ] **Step 1: OneDrive 설정 UI에서 `이 PC 연결 해제` 실행**

  공식 UI를 열고 계정 연결 해제를 확인한다. 온라인 파일 삭제 작업은 수행하지 않는다.

- [ ] **Step 2: 자동 시작 해제 확인**

  OneDrive 연결 해제 후 시작 프로그램 상태를 확인하고 필요할 때만 OneDrive 사용자 시작 항목을 비활성화한다.

- [ ] **Step 3: 최종 상태 검증**

  Known Folder 경로, 로컬 파일 비교, 정확한 OneDrive 개발 경로 검색, 실행 프로세스, Git diff를 새 명령으로 다시 확인한다.

- [ ] **Step 4: 재부팅 필요성 판단**

  탐색기 재시작 후 경로가 반영되면 재부팅 불필요로 보고하고, 셸 캐시가 남은 경우에만 로그아웃 또는 재부팅을 안내한다.
