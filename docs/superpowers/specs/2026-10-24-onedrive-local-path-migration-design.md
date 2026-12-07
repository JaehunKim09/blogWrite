# OneDrive 로컬 경로 전환 설계

## 목적

OneDrive가 현재 담당하는 바탕 화면, 문서, 그림 폴더 백업을 중단하고 Windows 기본 로컬 경로로 되돌린다. 블로그 및 홈페이지 개발 자산에서 OneDrive 절대 경로를 사용하는 참조도 새 로컬 경로로 맞춘다.

## 확정 범위

- `C:\Users\kknuh\OneDrive\Desktop` → `C:\Users\kknuh\Desktop`
- `C:\Users\kknuh\OneDrive\문서` → `C:\Users\kknuh\Documents`
- `C:\Users\kknuh\OneDrive\그림` → `C:\Users\kknuh\Pictures`
- WSL 블로그 사진 경로는 `/mnt/c/Users/kknuh/Desktop/블로그사진`으로 변경한다.
- Windows 블로그 사진 경로는 `C:\Users\kknuh\Desktop\블로그사진`으로 변경한다.
- 현재 실행 중인 블로그 서버와 홈페이지 개발 서버의 실행 경로를 검증한다.
- `officeWorkspace` 홈페이지 프로젝트에는 OneDrive 절대 경로가 없으므로 불필요한 파일 수정은 하지 않는다.

## 안전 원칙

- OneDrive 원본 파일을 먼저 삭제하거나 이동하지 않고 로컬 폴더로 복사한다.
- 기존 로컬 파일을 덮어쓰지 않는다.
- 현재 확인된 클라우드 전용 파일 수는 0개이며 대상 파일은 1,465개, 약 0.52GB다.
- 사용자가 수정 중인 Git 파일과 관련 없는 변경은 보존한다.
- OneDrive 온라인 파일은 삭제하지 않고 PC 연결만 해제한다.
- 계정 연결 해제는 Microsoft가 제공하는 OneDrive 설정 UI를 사용한다.

## 완료 조건

- Windows의 바탕 화면, 문서, 그림 경로가 모두 `C:\Users\kknuh` 아래를 가리킨다.
- 원본 대비 로컬 복사본의 상대 경로와 파일 크기가 일치한다.
- 대상 개발 파일에서 `C:\Users\kknuh\OneDrive` 및 `/mnt/c/Users/kknuh/OneDrive` 참조가 0개다.
- 블로그 서버와 홈페이지 개발 서버가 기존 `C:\workspace` 경로에서 계속 실행된다.
- OneDrive 프로세스가 종료되고 자동 시작이 해제되며, 공식 UI에서 이 PC 연결 해제가 완료된다.
