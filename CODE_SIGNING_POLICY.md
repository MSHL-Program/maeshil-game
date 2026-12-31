# Code signing policy

**Status: the releases are not signed yet.** We plan to apply for free code signing for open source
projects at [SignPath Foundation](https://signpath.org/). This page says how signing will work once it is granted.

## Signed artifacts

Only the Windows installer (`MaeshilGame_Setup_*.exe`) and the program it installs (`MaeshilGame.exe`).
Both are built from this repository by the GitHub Actions workflow in
[`.github/workflows/build.yml`](.github/workflows/build.yml) and published on the
[Releases](https://github.com/MSHL-Program/maeshil-game/releases) page.
Nothing that was built on a personal machine is signed or released.

## Team roles

| Role | Members |
|---|---|
| Committers and reviewers | [MSHwild](https://github.com/MSHwild) |
| Approvers | [MSHwild](https://github.com/MSHwild) |

Members must use multi-factor authentication for GitHub and for the signing service.
An approver approves every signing request by hand before a release is published.

## Privacy policy

This program will not transfer any information to other networked systems unless specifically requested by the
user or the person installing or operating it, except for the update check described in [PRIVACY.md](PRIVACY.md),
which can be turned off.

## Changes to the system

The installer needs no administrator rights. It installs for the current user only and shows a checkbox for
starting with Windows. The uninstaller in Windows Settings removes the program and the start entry.

## Third-party components

All bundled components are open source: Python, Tcl/Tk, Pillow, the PyInstaller bootloader and the NSIS installer runtime.

---

## 한국어 요약

- **아직 서명이 없어요.** SignPath Foundation의 오픈소스 무료 서명을 신청할 계획이에요.
- 서명할 파일은 GitHub Actions가 이 저장소에서 만든 설치 파일과 프로그램뿐이에요. 개인 PC에서 만든 파일은 서명하거나 배포하지 않아요.
- 서명은 매번 관리자(MSHwild)가 직접 승인해야 해요.
