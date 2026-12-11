# USB Temp Display — PC 온도계 미니 화면 무료 프로그램

AIDA64 없이, 알리·쿠팡에서 파는 **3.5인치 USB 미니 화면(PC 온도계 / 케이스 보조 화면)** 에
CPU·GPU 온도, 부하, RAM, SSD 온도를 띄워 주는 **무료 오픈소스 프로그램**입니다.
매크로 키 하나로 **게임 화면이나 다른 창**, 그리고 내 PC에서 돌아가는 **AI 에이전트 관제탑**으로 바꿔 볼 수도 있어요.
화면 디자인은 [FOUNDRY GOD](https://github.com/actorgunmin-cmd/foundry-god) 의 디자인 시스템(브래스 프레임·픽셀 폰트·상태 아이콘)을 그대로 씁니다.

<p align="center"><img src="docs/screenshot-temp.png" width="400" alt="온도 화면"> <img src="docs/screenshot-agents.png" width="400" alt="에이전트 관제탑"></p>

> English summary at the bottom.

## 내 화면이 지원되나요?

장치 관리자에서 화면을 찾아 **속성 → 자세히 → 하드웨어 ID** 를 보세요.

| 하드웨어 ID | 장치 | 지원 |
|---|---|---|
| `USB\VID_1908&PID_0102` | "USB-Display" (QDtech 등, AX206 방식), 480×320 | ✅ 테스트 완료 |
| 같은 ID, 다른 해상도 | AX206 방식 화면 | ⚠️ 동작할 가능성 높음 (해상도 자동 인식) |
| 그 외 (Turing Smart Screen 등 시리얼 방식) | — | ❌ 지원 안 함 |

드라이버가 없을 때는 장치 관리자에 **"USB-Display" (코드 28)** 로 느낌표가 떠 있어요. 정상입니다 — 설치하면 해결돼요.

## 설치 (클릭 한 번)

1. 오른쪽 위 **Code → Download ZIP** 으로 받아서 원하는 폴더에 압축을 풉니다
   (설치 후 이 폴더에서 실행되니 **바탕화면/다운로드처럼 지울 수 있는 곳은 피하세요**. 예: `C:\USBTempDisplay`)
2. 화면을 USB에 꽂습니다
3. **`install.bat`** 을 더블클릭합니다
4. 중간에 **관리자 권한 창(UAC)** 이 뜨면 **예** 를 누르세요 (드라이버 설치에 필요)

끝! 화면에 온도가 나오고, 이후로는 **PC를 켤 때마다 자동으로** 실행됩니다.

설치 프로그램이 자동으로 해 주는 일:
- Python이 없으면 설치 (winget), 필요한 패키지를 이 폴더의 `.venv` 에만 설치
- [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) + PawnIO 설치 — CPU 온도를 읽는 무료 오픈소스 프로그램입니다. 트레이에 숨어서 실행돼요
- 화면에 Windows 기본 **WinUSB** 드라이버 연결
- 로그인 시 자동 실행 등록 (작업 스케줄러 `USBTempDisplay - …`)

## 화면 전환 (온도 ↔ 게임/창)

| 단축키 | 화면 |
|---|---|
| **Ctrl+Alt+1** | 온도 |
| **Ctrl+Alt+2** | 단축키를 누른 순간 **맨 앞에 있던 창** (게임 등) |
| **Ctrl+Alt+3** | AI 에이전트 관제탑 (`agents` 모드를 설정했을 때, 아래 표 참고) |

`config.json` 을 고쳐서 모드를 바꾸거나 추가할 수 있어요 (예시는 [`config.example.json`](config.example.json)):

| type | 설명 | 옵션 |
|---|---|---|
| `temp` | 온도 대시보드 | — |
| `window` | 창 미러링 | `title`: 비우면 누를 때의 활성 창, 적으면 제목에 그 글자가 들어간 창 |
| `app` | 웹 게임/웹앱을 **화면 밖 전용 창**으로 띄워서 표시 (다른 창에 가려져도 보임) | `url`, `server_dir`·`server_cmd` (서버 자동 실행), `size`, `pos` |
| `agents` | 내 PC의 AI 에이전트(Claude Code·Codex·Gemini) 관제탑 — [FOUNDRY GOD](https://github.com/actorgunmin-cmd/foundry-god) 의 `/api/state` 를 읽어 미션 구역·상태·작업 내용을 표시 | `url`, `server_dir`·`server_cmd`, `rows` |
| `image` | 그림 한 장 | `path` |

기타 설정: `theme` (`foundry` = FOUNDRY GOD 디자인, `basic` = 단순 화면), `language` (`ko`/`en`), `hotkey` (`ctrl+alt`, `ctrl+shift`, `win+alt` …), `start_mode`, `backlight` (0~7).
`config.json` 을 고친 뒤에는 PC를 재시작하거나 작업 스케줄러에서 `USBTempDisplay - Screen` 을 끝냈다가 다시 실행하세요.

> ⚠️ 이 화면은 USB 1.1이라 **초당 2~3장** 이 한계예요. 게임 화면은 "실시간 미리보기" 정도로 생각해 주세요.

### 매크로 패드로 전환하기 (선택)

키 3개+노브 달린 저가형 매크로 패드(**USB ID `1189:8890`**, "MINI KeyBoard")가 있으면
키에 단축키를 직접 써 넣을 수 있어요 (패드 안에 저장되므로 별도 프로그램 불필요):

```bat
.venv\Scripts\python program_macropad.py                           :: 1번 키=Ctrl+Alt+1, 2번 키=Ctrl+Alt+2
.venv\Scripts\python program_macropad.py 3=ctrl+alt+3 knob-cw=volumeup knob-ccw=volumedown
```

⚠️ 지정한 키에 있던 기존 설정은 덮어써집니다 (패드에서 읽어 올 수 없어 백업 불가).
다른 매크로 패드는 그 패드 전용 프로그램에서 키를 `Ctrl+Alt+1` 등으로 지정하면 됩니다.

## 문제 해결

| 증상 | 해결 |
|---|---|
| 화면이 안 켜짐 | `temp_display.log` 확인. 화면을 뽑았다 다시 꽂기 (자동 재연결됨) |
| CPU 온도가 `--` | 트레이에 LibreHardwareMonitor가 실행 중인지 확인. 백신이 PawnIO 드라이버를 막았는지 확인 |
| 단축키가 안 먹힘 | 다른 프로그램이 같은 단축키를 사용 중 → `config.json` 의 `hotkey` 변경 |
| 창 모드가 검은 화면 | 일부 전체화면 게임은 캡처가 막혀 있어요. 창 모드/테두리 없는 창으로 실행 |
| 테스트 | `.venv\Scripts\python temp_display.py --once` (센서 값 출력 + `preview.png` 저장) |

## 삭제

`uninstall.bat` → 자동 실행, 드라이버, 인증서를 모두 지웁니다. 그 뒤 폴더를 삭제하세요.
(LibreHardwareMonitor·PawnIO·Python 은 Windows 설정 → 앱에서 따로 지울 수 있어요.)

## 동작 원리 / 보안 참고

- **드라이버**: 새 드라이버 파일은 없습니다. Windows에 들어 있는 `winusb.sys` 를 이 화면(1908:0102)에만 연결하는 `.inf` 하나뿐이에요.
  Windows는 서명 없는 `.inf` 를 받지 않기 때문에, 설치할 때 **그 PC 전용 인증서를 만들어 서명하고, 개인 키는 바로 삭제**합니다
  (Zadig/libwdi 와 같은 방식). 그래서 이 인증서로 다른 파일을 서명하는 건 불가능해요. `uninstall.bat` 이 인증서도 지웁니다.
- **통신 방식**: AX206 USB 화면 프로토콜 (USB Mass Storage BOT + 벤더 명령 `0xCD`), RGB565 전체 화면 전송.
- **센서**: LibreHardwareMonitor 내장 웹 서버(`127.0.0.1:8085`, 이 PC 안에서만 접근 가능)의 JSON을 읽고, 없으면 `nvidia-smi` / psutil 로 대체합니다.

## 만든 사람이 참고한 자료 / Credits

- AX206 프로토콜 정리: [zmilinkov/ax206mon](https://github.com/zmilinkov/ax206mon) (코드를 가져오지 않고 문서화된 프로토콜만 참고해 새로 작성)
- 매크로 패드 프로토콜: [kriomant/ch57x-keyboard-tool](https://github.com/kriomant/ch57x-keyboard-tool) (MIT)
- 센서: [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) (MPL-2.0, 별도 설치)

---

## English

Free, open-source Windows software for cheap **3.5" USB "PC temperature" mini screens** that show up as
`USB\VID_1908&PID_0102` ("USB-Display", AX206 protocol). No AIDA64 needed.

- **Install:** download ZIP → extract to a permanent folder → plug in the screen → run `install.bat` → accept the UAC prompt.
  It installs Python (if missing), LibreHardwareMonitor + PawnIO (CPU temperature), binds Windows' built-in WinUSB driver
  to the screen (locally self-signed `.inf`, private key deleted right after signing), and registers autostart at logon.
- **Modes / hotkeys:** `Ctrl+Alt+1` temperature dashboard, `Ctrl+Alt+2` mirror the window that was active when pressed.
  Edit `config.json` for `window` / `app` (web game in an off-screen browser window) / `agents` (AI agent list from FOUNDRY GOD) / `image` modes; set `"language": "en"` for English labels.
- **Macro pad:** `program_macropad.py` programs 1189:8890 CH57x macro pads to send the hotkeys.
- **Limits:** USB 1.1 → about 2–3 full frames per second.
- **Uninstall:** `uninstall.bat`.

License: MIT

## Credits

UI art in `assets/ui` comes from [FOUNDRY GOD](https://github.com/actorgunmin-cmd/foundry-god) (MIT). Fonts in `assets/fonts` (Pretendard, Galmuri11, Press Start 2P) are under the SIL Open Font License 1.1; license texts are next to the files.
