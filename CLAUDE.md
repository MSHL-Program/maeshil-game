# MSHLbar

게임을 한 화면에 모아 두는 Windows 앱. 브랜드는 **MSHL**, 형제 앱은 매실락(`MSHL-Program/maeshillock`)과 매가드(`MSHL-Program/megad`). 코드는 서로 공유하지 않는다.

## 소유자가 정한 방향 (바꾸기 전에 물어볼 것)
- 처음엔 **빈 화면**. 사용자가 카테고리와 게임을 직접 추가하면 그 게임이 화면에 올라간다.
- **설치된 게임을 자동으로 찾아 채우지 않는다.**
- PC방 런처처럼 색깔 타일로 카테고리를 보여 준다.
- **컴퓨터를 켜자마자 PC방처럼 바탕화면 아래쪽에 바로 보인다.** 자동 업데이트를 한다.
- **큰 창은 없다. 바탕화면의 바만 있다.** 바를 숨기고 다시 꺼낼 수 있어야 한다 (바 아래에 있는 폴더를 써야 하니까).

## 파일
- `mshlbar_core.py`: 목록, 검색(초성), 저장. OS와 무관하고 테스트 대상.
- `mshlbar_win.py`: 바탕화면 목록, 파일 창, 아이콘, 실행 (ctypes). 다른 OS에선 빈 값.
- `mshlbar_update.py`: 자동 업데이트. `releases/latest`에서 설치 파일을 받아 크기·SHA-256을 확인하고 `/S /UPDATE /BAR`로 실행 (`/SHOW`는 0.2.0이 쓰던 것, 설치 프로그램은 계속 받아 준다). **저장소가 공개일 때만 동작한다** (앱에 토큰을 넣지 말 것). CI는 `MSHLBAR_NO_UPDATE=1`.
- `mshlbar_gui.py`: tkinter 화면. `Dock`이 바탕화면 바, `App`은 목록·메뉴·대화상자·업데이트 (Tk root는 늘 숨어 있다). 사용자가 직접 켜면 바탕화면을 보여 주고(`App.show`), `--bar`(로그인·업데이트 뒤)면 다른 창을 건드리지 않는다. 한 번만 실행(포트 47394, 47392·47393은 매실락이 쓴다).
- `tools/make_icon.py`: 아이콘 생성. `tools/version_info.py`: exe 속성(이름, 버전, 만든 곳)을 만든다. `installer.nsi`(UTF-8 BOM 필수), `build.bat`, `.github/workflows/build.yml`.
- 사용자 데이터: `%USERPROFILE%\.mshlbar\` (library.json, shortcuts, images, log.txt).

## 알아 둘 것
- [게임 추가]는 앱 안의 `DesktopPicker`로 바탕화면 바로가기를 보여 준다. Windows 파일 창에는 공용 바탕화면(`C:\Users\Public\Desktop`, 여러 게임 런처가 쓰는 곳)이 안 보인다. 바탕화면에 없을 때만 파일 창을 쓴다.
- 파일 창은 Tk 것을 쓰지 않는다. Tk는 `.lnk`를 풀어서 실행 인자가 사라진다.
- 바로가기는 `.mshlbar\shortcuts`에 복사해서 실행한다. 바탕화면을 정리해도 켜진다.
- 바는 다른 창 뒤에 있고 포커스를 가져가지 않는다 (`WS_EX_NOACTIVATE`, `HWND_BOTTOM`). Win+D를 누르면 바탕화면이 바를 덮어서 `win.keep_on_desktop`이 0.3초마다 확인하고 바탕화면 바로 위 칸으로 옮긴다. **`HWND_TOPMOST`는 쓰지 말 것** (Windows가 가끔 무시하고, 작업 표시줄을 쓰는 동안 깜빡인다). 바꾸면 `tests/win_check.py`의 [bar] 검사를 꼭 볼 것.
- 숨긴 상태는 저장하지 않는다. 컴퓨터를 켜면 늘 보인다. 자동 업데이트로 다시 켜질 때만 숨긴 채로 돌아온다(`stay_hidden`).
- 자동 업데이트는 열린 대화상자와 전체 화면 게임이 없을 때만 설치한다. 같은 버전은 두 번까지만 시도한다.
- 자동 실행 여부는 레지스트리 Run 키가 기준이다 (설치 프로그램이 등록, 설정에서 끄고 켬).
- 목록에서 빼기는 우리 복사본만 지운다. 게임 파일은 절대 지우지 않는다.

## 개발 / 배포
- 테스트: `python tests/test_core.py` (pillow 필요). `tests/win_check.py`는 진짜 Windows에서 파일 창·아이콘·실행·화면을 확인한다 (CI에서 실행, 실패하면 스크린샷을 로그에 남긴다).
- **릴리스:** `VERSION`, `mshlbar_gui.py`의 `VERSION`, `installer.nsi`의 `VERSION`을 같은 숫자로 올리고 `RELEASE_NOTES.md`를 고쳐서 `main`에 푸시한다. CI가 통과하면 `MSHLbar-x.y.z` 릴리스를 만든다.
- Artifacts는 쓰지 않는다. 조직 저장 용량이 꽉 차 있다. 설치 파일은 Releases에만 올린다.
- 화면 문구는 한국어 해요체, 짧고 친근하게. 색은 매실 초록(`ACCENT #86c46b`).

## 이름 (옛 이름 Maeshil Game, 0.4.0부터 MSHLbar)
- 옛 앱(0.2.0, 0.3.0)은 이 저장소의 `MaeshilGame_Setup_x.y.z.exe`만 받는다. 그래서 릴리스마다 같은 설치 파일을 그 이름으로도 올린다.
- 설치 프로그램의 `RemoveOldName`이 옛 앱을 지우고, 앱의 `core.adopt_old_data`가 `.maeshilgame`을 `.mshlbar`로 옮긴다.
- **저장소 이름은 아직 `maeshil-game`이다.** `MSHLbar`로 바꾸면 GitHub이 주는 다운로드 주소도 바뀌어서 옛 앱은 업데이트를 못 받는다. 소유자 PC가 MSHLbar로 바뀐 것을 확인하고 바꿀 것. MSHLbar는 저장소 번호로 찾고 두 이름을 다 받아서 괜찮다. 바꾼 뒤에는 옛 이름 파일을 그만 올려도 된다.

## 유료와 서명 (소유자 결정, 2026-12)
- 나중에 **유료 버전**을 만든다. 지금은 무료이고 유료 기능은 아직 만들지 않는다.
- 유료 기능 코드를 이 공개 저장소에 올리지 말 것. 그때는 이 저장소를 설치 파일만 두는 곳으로 남기고(업데이트가 저장소 번호로 찾아온다) 코드는 새 비공개 저장소로 옮기는 것을 제안해 두었다.
- 아직 서명이 없다. SignPath 무료 서명은 유료 앱에 맞지 않아서 신청하지 않는다. 팔기 시작할 때 유료 인증서를 산다.
- **Microsoft Store는 소유자가 안 하기로 함. 먼저 꺼내지 말 것.**

## 남은 일
- [ ] 진짜 게임(롤, Steam 등) 바로가기로 소유자 PC에서 확인.
- [x] 저장소를 공개로 바꿈 (소유자, 2026-12). 다시 비공개로 바꾸면 자동 업데이트와 릴리스 링크가 멈춘다.
- 릴리스 뒤에는 Actions의 `Auto update check`를 한 번 돌려서 옛 버전이 스스로 바뀌는지 볼 것.
