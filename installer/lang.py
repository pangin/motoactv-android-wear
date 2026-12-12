"""Korean for the texts of motoactv.py and gui.py. The English text is the key."""

KO = {
    "Could not verify the backup in %s.": "%s 폴더에 있는 백업을 검증하지 못했습니다.",
    "The USB connection does not match the watch's hardware serial.":
        "USB 연결과 워치 자체의 일련번호가 일치하지 않습니다.",
    "The boot partition does not match the supported stock layout.": "지원하는 순정 부트 배치인지 확인할 수 없습니다.",
    "The boot partition differs from this watch's original backup. Recovery was left in place.":
        "부트 파티션이 이 워치의 원본 백업과 다릅니다. 복구 파티션을 그대로 보존했습니다.",
    "Restore original recovery": "원래 복구 이미지 복원",
    "Restore the recovery image from this watch's backup? Its boot partition and data will be preserved.":
        "이 워치의 백업에서 복구 이미지를 복원할까요? 부트 파티션과 데이터는 보존됩니다.",
    "Verify backup on this PC": "이 PC의 백업 검증",
    "Original boot and recovery backup verified: %s": "순정 부트 및 복구 백업 확인 완료: %s",
    "There is no verified original boot and recovery backup. Check the backup folder.":
        "검증된 순정 부트 및 복구 백업을 찾지 못했습니다. 백업 폴더를 확인하세요.",
    "Could not read the partition header. Check the USB connection.": "파티션 헤더를 읽지 못했습니다. USB 연결을 확인하세요.",
    "%s is missing. Use the installer of a release, or build the parts and set ACTV_PREBUILT (docs/install.md).":
        "%s 파일이 없습니다. 릴리즈의 설치 프로그램을 쓰거나, 직접 빌드한 뒤 ACTV_PREBUILT를 지정하세요(docs/install.md).",
    "%s is damaged. Download the installer again.": "%s 파일이 손상됐습니다. 설치 프로그램을 다시 받아 주세요.",
    "Could not download %s.\n  %s": "%s 파일을 내려받지 못했습니다.\n  %s",
    "There is no backup of this watch from before the port. Run: motoactv.py backup":
        "Wear를 설치하기 전의 워치 백업이 없습니다. 먼저 백업해 주세요.",
    "This computer": "이 컴퓨터",
    "  Python %s on %s": "  Python %s, %s",
    "  parts of the port: complete": "  설치 파일: 모두 있음",
    "  %s: %d MiB free": "  %s: %d MiB 남음",
    "The watch": "워치",
    "  stock firmware, rooted, battery %d %%": "  순정 펌웨어, 루트 있음, 배터리 %d%%",
    "  storage: %d MiB free": "  저장 공간: %d MiB 남음",
    "Backup: about four minutes, nothing is written to the watch": "백업: 4분쯤 걸리며 워치에는 아무것도 쓰지 않습니다",
    "\n  %s\n  Copy this folder somewhere else as well. It holds this watch's identity: never publish it.":
        "\n  %s\n  이 폴더를 다른 곳에도 복사해 두세요. 이 워치의 고유 정보가 들어 있으니 공개하면 안 됩니다.",
    "Downloads: what may not be passed on, about 110 MB the first time":
        "내려받기: 함께 배포할 수 없는 파일, 처음에 약 110 MB",
    "System image": "시스템 이미지",
    "  system.img: %d MiB": "  system.img: %d MiB",
    "Boot image": "부팅 이미지",
    "  slot.img: %s": "  slot.img: %s",
    "for development: back to the stock firmware after 7 minutes, root over adb":
        "개발용: 7분 뒤 순정으로 돌아오고 adb로 루트 사용 가능",
    "for wearing: no adb, no root": "평소 사용용: adb와 루트 없음",
    "Data image and battery calibration": "데이터 이미지와 배터리 보정값",
    "  built in %s": "  만든 위치: %s",
    "  %s ...": "  %s 복사 중...",
    "  %s: already there": "  %s: 이미 있음",
    "  %s": "  %s",
    "  %-12s %-10s %9d KiB  %s": "  %-12s %-10s %9d KiB  %s",
    "system image": "시스템 이미지",
    "The recovery partition does not hold what was written. Do not start the recovery. What it held before is in %s.":
        "복구 영역에 쓴 내용이 맞지 않습니다. 복구 모드로 시작하지 마세요. 원래 내용은 %s에 있습니다.",
    "Installing: about five minutes. Leave the cable in": "설치: 5분쯤 걸립니다. 케이블을 빼지 마세요",
    "\nDone. Start Android Wear with the app \"Android Wear\" on the watch, or with: motoactv.py start\n"
    "The first start takes about two minutes. Then pair the watch in the Wear OS app of the phone.\n"
    "Back to the stock firmware: restart the watch. If it hangs, hold START and POWER for seven seconds.":
        "\n설치가 끝났습니다. 워치의 \"Android Wear\" 앱이나 [Wear 켜기] 버튼으로 시작하세요.\n"
        "처음에는 2분쯤 걸립니다. 그다음 폰의 Wear OS 앱에서 워치를 연결하세요.\n"
        "순정으로 돌아가려면 워치를 재시작하세요. 멈추면 START와 POWER를 7초 동안 누르세요.",
    "The watch restarts into Android Wear.": "워치가 Android Wear로 재시작합니다.",
    "Restoring the recovery partition": "복구 영역 되돌리기",
    "No MOTOACTV answers over USB. Start its stock firmware, switch USB debugging on and connect it.":
        "USB로 연결된 MOTOACTV를 찾지 못했습니다. 순정 펌웨어로 켜고 USB 디버깅을 켠 뒤 연결해 주세요.",
    "A device is connected, but it does not answer yet. Is Android Wear running on it, or does it ask for permission? "
    "Start the stock firmware and switch USB debugging on.":
        "기기가 연결됐지만 응답하지 않습니다. Android Wear가 켜져 있거나 연결 허용을 묻고 있을 수 있습니다. "
        "순정 펌웨어로 켜고 USB 디버깅을 켜 주세요.",
    "Python 3.8 or newer is needed.": "Python 3.8 이상이 필요합니다.",
    "At least 2 GB are needed in %s. Choose another folder with --home.":
        "%s에 2 GB 이상의 공간이 필요합니다. 공간을 비우거나 --home으로 다른 폴더를 지정하세요.",
    "The recovery partition already holds Android Wear, so a backup made now could not bring the watch back. "
    "Use the one from before, with --home.":
        "복구 영역에 이미 Android Wear가 있어, 지금 백업해도 순정으로 되돌릴 수 없습니다. 설치하기 전에 만든 백업이 필요합니다.",
    "donors.tsv has no factory image of %s.": "donors.tsv에 %s 이미지가 없습니다.",
    "The Bluetooth chip's firmware is not in this watch's stock firmware.": "이 워치의 순정 펌웨어에 블루투스 펌웨어가 없습니다.",
    "The watch has too little storage for %s. Remove some music.": "%s 파일을 넣을 워치 공간이 부족합니다. 음악 등을 지워 주세요.",
    "%s arrived damaged on the watch. Try again.": "%s 파일이 워치로 온전히 전송되지 않았습니다. 다시 시도해 주세요.",
    "Could not put %s in its place.": "%s 파일을 제자리에 넣지 못했습니다.",
    "This installer writes the recovery partition only.": "이 설치 프로그램은 복구 영역에만 씁니다.",
    "%s is not a boot image.": "%s 파일은 부팅 이미지가 아닙니다.",
    "The image is larger than the recovery partition.": "이미지가 복구 영역보다 큽니다.",
    "The recovery partition could not be saved, so nothing was written.":
        "복구 영역을 미리 저장하지 못해 아무것도 쓰지 않았습니다.",
    "These images were built from another watch's backup. Run: motoactv.py build":
        "다른 워치의 백업으로 만든 이미지입니다. 이미지를 다시 만들어 주세요.",
    "Nothing was written to the watch.": "워치에는 아무것도 쓰지 않았습니다.",
    "  data image: kept, with its pairing and settings": "  데이터 이미지: 페어링과 설정을 그대로 둠",
    "  data image ...": "  데이터 이미지 만드는 중...",
    "  the app that starts Android Wear without a computer: %s": "  컴퓨터 없이 Wear를 켜는 앱: %s",
    "installed": "설치됨",
    "could not be installed": "설치하지 못함",
    "Android Wear is not installed.": "Android Wear가 설치되어 있지 않습니다.",
    "The backup of the recovery partition is damaged.": "복구 영역 백업이 손상됐습니다.",
    "  Android Wear's files are removed, with its pairing and settings": "  Wear 파일과 페어링, 설정을 모두 지웠습니다",
    "  Android Wear's files stay in actv-wear/ (--files removes them, with pairing and settings)":
        "  Wear 파일은 actv-wear/에 그대로 있습니다. 페어링과 설정도 남아 있습니다",
    "adb was not found. Install Google's platform-tools and put them into the PATH: "
    "https://developer.android.com/tools/releases/platform-tools":
        "adb를 찾지 못했습니다. 구글의 platform-tools를 설치해 주세요: "
        "https://developer.android.com/tools/releases/platform-tools",
    "More than one MOTOACTV is connected. Choose one with --serial.": "MOTOACTV가 두 대 이상 연결되어 있습니다. 한 대만 연결해 주세요.",
    "Could not copy %s to the watch: %s": "%s 파일을 워치로 복사하지 못했습니다: %s",
    "Could not read %s from the watch: %s": "워치에서 %s을(를) 읽지 못했습니다: %s",
    "The watch has to run its stock firmware (2.3.4) for this. Restart it.":
        "워치가 순정 펌웨어(2.3.4)로 켜져 있어야 합니다. 워치를 재시작해 주세요.",
    "The stock firmware has to be rooted: adb shell is not root.": "순정 펌웨어가 루팅되어 있어야 합니다. adb 셸에 루트 권한이 없습니다.",
    "busybox was not found on the watch.": "워치에 busybox가 없습니다.",
    "This watch does not name its partitions the way the others do.": "이 워치의 파티션 구성이 알려진 것과 달라 진행할 수 없습니다.",
    "The media partition of this watch is not mmcblk1p22. The build would not find its files.":
        "이 워치의 저장 공간이 mmcblk1p22가 아니라서 Wear가 파일을 찾지 못합니다. 진행할 수 없습니다.",
    "The watch's storage is not mounted. Switch USB storage off.": "워치 저장 공간을 쓸 수 없습니다. USB 저장소 모드를 꺼 주세요.",
    "Android Wear is in this watch's boot partition, and the recovery partition is its only way back to the stock firmware. "
    "This installer does not write there.":
        "이 워치는 부팅 영역에 Android Wear가 있고 복구 영역이 순정으로 돌아갈 유일한 길입니다. "
        "그래서 이 설치 프로그램은 쓰지 않고 멈춥니다.",
    "The battery is at %d %%. Charge it to %d %% first.": "배터리가 %d%%입니다. %d%%까지 충전한 뒤 다시 시도해 주세요.",
    "The battery is at %s °C. Let the watch cool down first.": "배터리 온도가 %s °C입니다. 워치를 식힌 뒤 다시 시도해 주세요.",
    "The watch has a pending recovery request. Restart it once and try again.":
        "워치에 처리되지 않은 복구 요청이 있습니다. 한 번 재시작한 뒤 다시 시도해 주세요.",
    "Could not read how much storage is free on the watch.": "워치의 남은 공간을 읽지 못했습니다.",
    "  a backup of this watch is there: %s": "  이 워치의 백업이 있음: %s",
    "%s could not be read twice the same way. Try again; if it stays so, do not go on.":
        "%s을(를) 읽을 때마다 내용이 다릅니다. 다시 시도해 보고, 계속 그러면 설치하지 마세요.",
    "%s is not in this watch's stock firmware. Is it 2.3.4?": "이 워치의 순정 펌웨어에 %s이(가) 없습니다. 2.3.4가 맞나요?",
    "The battery calibration is not in the backup. Without it the watch would not charge.":
        "백업에 배터리 보정값이 없습니다. 이것이 없으면 워치가 충전되지 않습니다.",
    "Nothing is built yet. Run: motoactv.py build": "아직 만든 이미지가 없습니다. 먼저 이미지를 만들어 주세요.",
    "The watch needs %d MiB of free storage. Remove some music.": "워치에 %d MiB의 빈 공간이 필요합니다. 음악 등을 지워 주세요.",
    "The data image arrived damaged on the watch. Try again.": "데이터 이미지가 워치로 온전히 전송되지 않았습니다. 다시 시도해 주세요.",
    "The watch did not answer in %d seconds (adb %s).": "워치가 %d초 동안 응답하지 않았습니다(adb %s).",
    "%s failed: %s\n%s": "%s 실패: %s\n%s",
    "The image arrived damaged on the watch. Nothing was written.": "이미지가 워치로 온전히 전송되지 않았습니다. 아무것도 쓰지 않았습니다.",
    "  recovery partition: written and read back": "  복구 영역: 쓰고 다시 읽어 확인함",

    # gui.py
    "Android Wear for MOTOACTV": "MOTOACTV용 Android Wear",
    "Connect the watch with its stock firmware running and USB debugging on.":
        "순정 펌웨어로 켠 워치를 USB 디버깅을 켜고 연결하세요.",
    "Check": "연결 확인",
    "Back up": "백업",
    "Build": "이미지 만들기",
    "Install": "설치",
    "Install Android Wear": "Android Wear 설치",
    "Start Wear": "Wear 켜기",
    "Remove Wear": "Wear 제거",
    "Open folder": "폴더 열기",
    "Find adb ...": "adb 찾기...",
    "Details": "자세히",
    "Ready.": "준비됐습니다.",
    "Working. Leave the cable in.": "작업 중입니다. 케이블을 빼지 마세요.",
    "Finished.": "끝났습니다.",
    "Stopped.": "중단됐습니다.",
    "The watch is being written to. Please wait until it is finished.": "워치에 쓰는 중입니다. 끝날 때까지 기다려 주세요.",
    "Stop and close?": "작업을 멈추고 닫을까요?",
    "This writes the watch's recovery partition and puts Android Wear's files on its storage. The stock firmware stays and "
    "still starts at a normal power-on.\n\nThere is no factory image for this watch, so keep a copy of the backup on another "
    "disk:\n%s\n\nInstall now?":
        "워치의 복구 영역을 바꾸고 저장 공간에 Wear 파일을 넣습니다. 순정 펌웨어는 그대로 있고, 평소처럼 켜면 순정이 뜹니다.\n\n"
        "이 워치는 공장 초기화 이미지가 없으니 백업을 다른 디스크에도 복사해 두세요:\n%s\n\n지금 설치할까요?",
    "This puts the recovery partition back as it was before. Android Wear can no longer be started.\n\nRemove it now?":
        "복구 영역을 설치 전으로 되돌립니다. Android Wear를 더는 켤 수 없습니다.\n\n지금 제거할까요?",
    "An error in the installer:\n%s": "설치 프로그램 오류:\n%s",
}
