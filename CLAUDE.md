# Maeshil Game

게임을 한 화면에 모아 두는 Windows 앱. 브랜드는 **MSHL**, 형제 앱은 매실락(`MSHL-Program/maeshillock`)과 매가드(`MSHL-Program/megad`). 코드는 서로 공유하지 않는다.

## 소유자가 정한 방향 (바꾸기 전에 물어볼 것)
- 처음엔 **빈 화면**. 사용자가 카테고리와 게임을 직접 추가하면 그 게임이 화면에 올라간다.
- **설치된 게임을 자동으로 찾아 채우지 않는다.**
- PC방 런처처럼 색깔 타일로 카테고리를 보여 준다.
- **컴퓨터를 켜자마자 PC방처럼 바탕화면 아래쪽에 바로 보인다.** 자동 업데이트를 한다.
- **큰 창은 없다. 바탕화면의 바만 있다.** 바를 숨기고 다시 꺼낼 수 있어야 한다 (바 아래에 있는 폴더를 써야 하니까).

## 파일
- `maeshilgame_core.py`: 목록, 검색(초성), 저장. OS와 무관하고 테스트 대상.
- `maeshilgame_win.py`: 바탕화면 목록, 파일 창, 아이콘, 실행 (ctypes). 다른 OS에선 빈 값.
- `maeshilgame_update.py`: 자동 업데이트. `releases/latest`에서 설치 파일을 받아 크기·SHA-256을 확인하고 `/S /UPDATE /BAR`로 실행 (`/SHOW`는 0.2.0이 쓰던 것, 설치 프로그램은 계속 받아 준다). **저장소가 공개일 때만 동작한다** (앱에 토큰을 넣지 말 것). CI는 `MAESHILGAME_NO_UPDATE=1`.
- `maeshilgame_gui.py`: tkinter 화면. `Dock`이 바탕화면 바, `App`은 목록·메뉴·대화상자·업데이트 (Tk root는 늘 숨어 있다). 사용자가 직접 켜면 바탕화면을 보여 주고(`App.show`), `--bar`(로그인·업데이트 뒤)면 다른 창을 건드리지 않는다. 한 번만 실행(포트 47394, 47392·47393은 매실락이 쓴다).
- `tools/make_icon.py`: 아이콘 생성. `tools/version_info.py`: exe 속성(이름, 버전, 만든 곳)을 만든다. 서명에 필요하다. `installer.nsi`(UTF-8 BOM 필수), `build.bat`, `.github/workflows/build.yml`.
- 사용자 데이터: `%USERPROFILE%\.maeshilgame\` (library.json, shortcuts, images, log.txt).

## 알아 둘 것
- [게임 추가]는 앱 안의 `DesktopPicker`로 바탕화면 바로가기를 보여 준다. Windows 파일 창에는 공용 바탕화면(`C:\Users\Public\Desktop`, 여러 게임 런처가 쓰는 곳)이 안 보인다. 바탕화면에 없을 때만 파일 창을 쓴다.
- 파일 창은 Tk 것을 쓰지 않는다. Tk는 `.lnk`를 풀어서 실행 인자가 사라진다.
- 바로가기는 `.maeshilgame\shortcuts`에 복사해서 실행한다. 바탕화면을 정리해도 켜진다.
- 바는 다른 창 뒤에 있고 포커스를 가져가지 않는다 (`WS_EX_NOACTIVATE`, `HWND_BOTTOM`). Win+D를 누르면 바탕화면이 바를 덮어서 `win.keep_on_desktop`이 0.3초마다 확인하고 바탕화면 바로 위 칸으로 옮긴다. **`HWND_TOPMOST`는 쓰지 말 것** (Windows가 가끔 무시하고, 작업 표시줄을 쓰는 동안 깜빡인다). 바꾸면 `tests/win_check.py`의 [bar] 검사를 꼭 볼 것.
- 숨긴 상태는 저장하지 않는다. 컴퓨터를 켜면 늘 보인다. 자동 업데이트로 다시 켜질 때만 숨긴 채로 돌아온다(`stay_hidden`).
- 자동 업데이트는 열린 대화상자와 전체 화면 게임이 없을 때만 설치한다. 같은 버전은 두 번까지만 시도한다.
- 자동 실행 여부는 레지스트리 Run 키가 기준이다 (설치 프로그램이 등록, 설정에서 끄고 켬).
- 목록에서 빼기는 우리 복사본만 지운다. 게임 파일은 절대 지우지 않는다.

## 개발 / 배포
- 테스트: `python tests/test_core.py` (pillow 필요). `tests/win_check.py`는 진짜 Windows에서 파일 창·아이콘·실행·화면을 확인한다 (CI에서 실행, 실패하면 스크린샷을 로그에 남긴다).
- **릴리스:** `VERSION`, `maeshilgame_gui.py`의 `VERSION`, `installer.nsi`의 `VERSION`을 같은 숫자로 올리고 `RELEASE_NOTES.md`를 고쳐서 `main`에 푸시한다. CI가 통과하면 `MaeshilGame-x.y.z` 릴리스를 만든다.
- Artifacts는 쓰지 않는다. 조직 저장 용량이 꽉 차 있다. 설치 파일은 Releases에만 올린다.
- 화면 문구는 한국어 해요체, 짧고 친근하게. 색은 매실 초록(`ACCENT #86c46b`).

## 코드 서명 (소유자: 이 앱부터 서명, 2026-12)
- 아직 서명이 없다. `CODE_SIGNING_POLICY.md`, `PRIVACY.md`는 써 두었다. 서명을 받기 전에는 "서명됨"이라고 쓰지 말 것.
- **SignPath Foundation(무료)**: 약관이 실행 프로그램에 "확인할 수 있는 평판"을 요구한다. 2026년에 만든 별 0~4개짜리 프로젝트들이 거절됐다. 사용자와 별이 모인 뒤 신청한다.
- **Microsoft Store(MSIX)**: **소유자가 안 하기로 함 (2026-12). 먼저 꺼내지 말 것.** 참고: 개인 등록 무료, Store가 직접 서명한다. EXE 설치 파일은 서명해 주지 않는다. MSIX로 만들면 자동 실행은 startupTask, 업데이트는 Store가 맡아야 한다.
- 유료(Certum 오픈소스, 1년 약 69유로)는 인증서에 실명이 보인다.

## 남은 일
- [ ] 진짜 게임(롤, Steam 등) 바로가기로 소유자 PC에서 확인.
- [x] 저장소를 공개로 바꿈 (소유자, 2026-12). 다시 비공개로 바꾸면 자동 업데이트와 릴리스 링크가 멈춘다.
- 릴리스 뒤에는 Actions의 `Auto update check`를 한 번 돌려서 옛 버전이 스스로 바뀌는지 볼 것.
