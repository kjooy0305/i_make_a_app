# APK 편집기 (apkedit)

설치된 앱이나 APK 파일을 가져와 **코드 속 숫자·글자를 찾아 바꾸고 → 다시 묶고 → 서명 → 설치**까지 폰에서 하는 안드로이드 앱.

- 패키지 `com.kjooy0305.apkedit`, 안드로이드 8.0 이상, 루트 불필요
- 설치 파일: [Releases](https://github.com/kjooy0305/i_make_a_app/releases?q=apkedit) 의 `ApkEdit-vX.Y.Z.apk`
- 내가 만든 앱·공개 소스 앱·혼자 쓰는 용도 전용. 서명 검사 우회 같은 보호 해제 기능은 없다.

## 쓰는 순서

1. 홈에서 설치된 앱을 고르거나 `APK 파일 열기` (.apk / .apks / .xapk)
2. `값 찾기` — 숫자(정수·소수)나 글자를 적으면 코드에서 그 상수가 있는 메서드 목록이 나온다
3. 결과를 누르면 `숫자 바꾸기` 화면 — 값을 눌러 새 값을 적는다 (바꿀 때마다 문법 검사 후 저장)
4. `직접 고치기` — smali 글을 메서드 단위로 직접 수정
5. `다시 묶고 서명하기` → `설치` 또는 `파일로 저장`

그 밖: `코드 보기`(패키지·클래스 탐색), `파일 보기`(그림 미리보기, 글 파일 수정, 다른 파일로 바꾸기, 꺼내기),
`매니페스트 보기`(보기 전용), `고친 곳`(하나씩 되돌리기).

## 한계

- 서명이 바뀌므로 원본이 깔려 있으면 먼저 삭제해야 한다 (원본 데이터는 지워짐).
- 서명을 스스로 검사하는 앱, 코드가 암호화된 앱은 고쳐도 실행되지 않을 수 있다.
- Unity·Flutter 등 본체가 네이티브(.so)인 앱의 값, 서버에 저장되는 값은 못 바꾼다.
- 바이너리 XML(매니페스트·레이아웃)은 보기만 된다.

## 구조 (`android/`)

- `core/` — 안드로이드 무의존 Kotlin 모듈 (JVM 테스트 가능)
  - `DexKit` DEX 읽기, smali 변환(baksmali)·조립(smali)·DEX 다시 만들기(dexlib2), 숫자·글자 검색
  - `SmaliText` 메서드 단위 자르기, 숫자 상수 찾기·바꾸기 (const 계열은 const/const-wide 로 넓힘)
  - `Repack` zip 다시 묶기 (압축 방식 유지, 옛 서명 제거), `Signer` 전용 키 생성 + apksig v1/v2/v3 서명·확인
  - `ApkRes` 매니페스트·바이너리 XML 풀기 (ARSCLib), `Importer` .apk / 묶음 가져오기, `Project` 작업 폴더
- `app/` — 화면. `MainActivity`(화면 쌓기·뒤에서 일하기) + `Screens*.kt`, `Installer`(PackageInstaller), 프로그램형 흑백 뷰

## 빌드·테스트

```
cd android
JAVA_HOME=~/.local/android-dev/jdk21 ./gradlew :core:test :app:testDebugUnitTest :app:assembleRelease
```

- `core` 테스트 10개: 샘플 APK 전 클래스 변환↔조립, 값 바꿔 빌드·서명 확인, 묶음 가져오기 등
- `app` 테스트 1개(Robolectric): 화면을 눌러 값 찾기 → 바꾸기 → 틀린 문법 거절 → 저장 → 빌드
- 큰 앱 수동 시험: `./gradlew :core:bench "-PbenchArgs=<apk 경로>|<작업 폴더>"` (힙 512MB 제한)
- 서명: 로컬은 `android/apkedit.jks` + `keystore.properties` (gitignore), 릴리즈는 CI 의 공용 키
- 릴리즈: `git tag apkedit-vX.Y.Z && git push origin apkedit-vX.Y.Z` → `release-apkedit.yml`
