<p align="center">
  <img src="assets/mark.png" width="110" alt="Maeshil Game">
</p>

<h1 align="center">Maeshil Game</h1>

<p align="center">
  <b>내 게임을 한 화면에 모아 두는 Windows 앱</b><br>
  컴퓨터를 켜면 PC방처럼 바탕화면 아래에 바로 나와요.<br>
  처음엔 비어 있어요. 카테고리를 만들고 게임을 골라 넣으면 그 자리에 올라와요.
</p>

## 설치

[Releases](../../releases/latest)에서 `MaeshilGame_Setup_x.y.z.exe` 를 받아 실행하세요. 관리자 권한은 필요 없어요.

아직 코드 서명이 없어서 "Windows의 PC 보호" 창이 뜰 수 있어요. 이 페이지에서 받은 파일이 맞다면 **[추가 정보] → [실행]** 을 누르면 돼요.
지울 때는 Windows **설정 → 앱 → 설치된 앱** 에서 Maeshil Game을 제거하세요.

## 쓰는 법

1. **[카테고리]** 를 눌러서 `FPS`, `RPG`, `친구랑 하는 게임` 같은 칸을 만들어요.
2. **[게임 추가]** 를 누르면 바탕화면에 있는 아이콘이 나와요. 넣을 게임을 눌러서 골라요. 여러 개도 돼요.
   바탕화면에 없는 게임은 **[파일에서 찾기]** 로 실행 파일(`.exe`)을 직접 골라요.
3. 올라온 게임을 누르면 바로 켜져요.

**바탕화면 바**

- 컴퓨터를 켜면 바탕화면 맨 아래에 바가 나와요. 다른 창 뒤에 있어서 방해하지 않고, `Win + D` 를 누르면 언제든 보여요.
- **[숨기기]** 를 누르면 바가 사라지고 오른쪽 아래에 작은 손잡이만 남아요. 바에 가려진 폴더나 아이콘을 쓰고, 손잡이를 누르면 다시 나와요.
- 지금 보고 있는 카테고리를 한 번 더 누르면 한 줄로 작아져요. 다시 누르면 펼쳐져요.
- 바탕화면의 Maeshil Game 아이콘을 누르면 바탕화면과 함께 바가 바로 나와요.
- [설정]에서 같이 켜기, 자동 업데이트를 끄고 켤 수 있어요.

**그 밖에**

- 게임이나 카테고리 위의 `⋯`(또는 오른쪽 클릭)에서 이름, 그림, 카테고리, 순서를 바꿀 수 있어요.
- 게임이 많으면 **[찾기]** 를 누르고 이름이나 초성(`ㄹㄱ` → 리그 오브 레전드)을 쳐 보세요. Enter를 누르면 맨 앞 게임이 켜져요.
- 바로가기로 추가한 게임은 바탕화면의 바로가기를 지워도 계속 켤 수 있어요.
- 목록에서 빼도 게임은 PC에서 지워지지 않아요.
- 목록은 이 PC의 `%USERPROFILE%\.maeshilgame` 에만 저장돼요. 새 버전이 있는지 GitHub에 물어보고 받는 것 말고는 인터넷을 쓰지 않아요. ([개인정보 안내](PRIVACY.md))

## 개발

```bash
pip install pillow
python maeshilgame_gui.py           # 실행
python tests/test_core.py      # 테스트
```

Windows에서 `build.bat` 을 실행하면 `dist\` 에 설치 파일이 만들어져요.
`main` 에 푸시하면 GitHub Actions가 테스트, 빌드, 설치 확인까지 해요. `VERSION` 숫자를 올려서 푸시하면 새 Release도 만들어요.

## 코드 서명 (Code signing policy)

아직 서명이 없고, 오픈소스 무료 서명을 신청할 계획이에요. 무엇을 누가 어떻게 서명할지는 [Code signing policy](CODE_SIGNING_POLICY.md)에 있어요.

## 라이선스

[MIT](LICENSE) · 만든 곳: [MSHL](https://github.com/MSHL-Program)
