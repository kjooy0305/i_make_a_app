# 나만의 단어장

Android와 Windows에서 인터넷 없이 사용하는 개인 단어장입니다. 단어는 기기 내부의 SQLite에 저장되며, 기기 사이에서는 JSON 파일을 주고받습니다.

## 첫 버전

- 홈에서 폴더를 만든 뒤, 폴더 안에서 하위 폴더나 단어장을 만듭니다. 최근 연 단어장은 홈에서 다시 열 수 있습니다.
- 단어장 아래에서 단어를 입력하고 Enter를 누르면 뜻으로 이동합니다. 뜻에서 Enter를 누르면 저장하고 다음 단어를 받습니다. `+ 뜻 추가`로 뜻을 여러 개 입력할 수 있습니다.
- 단어를 누르면 수정할 수 있고, 길게 누르거나 우클릭하면 이동·삭제 메뉴가 열립니다. Windows에서 `Ctrl+N`은 단어 입력, `Ctrl+F`는 검색입니다.
- 설정에서 전체 백업 또는 복원, 테마·글자 크기 변경을 할 수 있습니다. 폴더·단어장 메뉴에서 범위별 백업도 할 수 있습니다. Windows에서는 홈에 JSON 파일을 끌어다 놓아도 됩니다.
- CSV와 학습 화면(플래시카드, 퀴즈)은 후속 범위입니다. 불러온 학습 기록은 보존합니다.

## 설치 파일 다운로드

[GitHub Releases](https://github.com/kjooy0305/i_make_a_app/releases?q=wordbook-v)에서 `Wordbook-Android-*.apk` 또는 `Wordbook-Windows-Setup-*.exe`를 받습니다. Windows 설치 파일은 Windows 10·11 64비트용입니다.

## 직접 빌드하기

Flutter 3.38.9를 사용합니다. Android 빌드는 Android SDK와 JDK 17, Windows 빌드는 Windows와 Visual Studio 2022의 **C++를 사용한 데스크톱 개발** 워크로드가 필요합니다. `flutter doctor`로 먼저 점검해 주세요. 아래 명령은 `wordbook/`에서 실행합니다.

### Android APK

```sh
flutter create --empty --no-pub --platforms=android --org=com.kjooy0305 --project-name=personal_wordbook .
flutter pub get
flutter build apk --release
```

결과는 `build/app/outputs/flutter-apk/app-release.apk`입니다. 로컬 템플릿의 서명은 테스트용입니다. 같은 앱으로 계속 업데이트를 배포하려면 지속적으로 같은 릴리즈 키를 사용해야 합니다. 이 저장소의 릴리즈 작업은 저장소의 기존 릴리즈 키로 APK를 서명·검증합니다.

### Windows EXE

```powershell
flutter create --empty --no-pub --platforms=windows --org=com.kjooy0305 --project-name=personal_wordbook .
flutter pub get
flutter build windows --release
```

`build/windows/x64/runner/Release/` 안의 `personal_wordbook.exe`를 실행합니다. 단일 실행 파일만 옮기면 안 되며 폴더 안 DLL과 데이터가 함께 필요합니다. 배포용 설치 EXE에는 이 폴더 전체가 들어 있습니다. Windows에서 수동으로 설치 파일을 만들려면 Inno Setup 6을 설치한 뒤 PowerShell 7에서 다음을 실행합니다.

```powershell
$inno = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
$source = (Resolve-Path 'build/windows/x64/runner/Release').Path
$script = Join-Path $env:TEMP 'wordbook.iss'
Get-Content 'installer.iss' -Raw -Encoding utf8 | Set-Content $script -Encoding utf8BOM
& $inno '/DAppVersion=1.0.0' "/DAppSource=$source" "/O$PWD\dist" $script
```

### GitHub 릴리즈

`.github/workflows/release-wordbook.yml`이 포함된 커밋에 `wordbook-v1.0.0` 같은 태그를 붙여 원격으로 올립니다. Android APK 서명 검증과 Windows 설치 파일 생성이 모두 성공해야 두 다운로드가 하나의 GitHub Release에 올라갑니다. 다음 버전에서는 `pubspec.yaml`의 앱 버전과 빌드 번호도 함께 올립니다.

## JSON 호환 형식

- 최상위 키는 `schemaVersion`(정수 `1`), `folders`, `wordbooks`, `words`, `studyRecords`입니다. 학습 기록을 제외하면 `studyRecords`는 빈 배열로 내보냅니다. 생략된 배열도 빈 배열로 취급합니다.
- 각 객체의 필드 이름은 명세 그대로 사용합니다. ID는 UUID, 날짜·시간은 시간대가 포함된 ISO 8601, `tags`와 `meanings`는 문자열 배열입니다. 비어 있는 단어 선택 필드는 내보내지 않습니다.
- 단어장이나 하위 폴더만 내보내도 원래 경로를 복원할 수 있도록 필요한 상위 폴더를 포함합니다. 형제 항목은 포함하지 않습니다.
- 중복은 같은 ID를 우선하고, 없으면 상위 경로와 이름 또는 단어를 비교합니다. 건너뛰기는 중복 단어를 유지하고 새 단어만 넣습니다. 덮어쓰기는 더 최신인 항목을 유지하는 것이 기본입니다. 둘 다 유지는 폴더 경로를 재사용하고 중복 단어장은 새 ID의 복사본으로 만듭니다. 병합은 단어의 뜻과 태그를 합칩니다. 학습 기록은 중복 합산하지 않습니다.
- 관계가 끊어졌거나 순환이 있는 파일, 지원하지 않는 버전의 파일은 저장 전에 차단합니다. 불러오기는 성공한 경우에만 저장합니다.
