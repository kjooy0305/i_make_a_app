# 웹소설 작성 (Windows)

안드로이드 앱과 같은 기능의 PC용 프로그램입니다. 파이썬 표준 라이브러리(tkinter)만 쓰며, 릴리스의 `NovelWrite.exe` 하나만 받아 더블클릭하면 실행됩니다.

- 작품별 최소 자수 · 글자 수/남은 자수 · 미달/달성 테두리 색
- 화 검색(화수 · 범위 · 키워드 · 내용), 미달/달성 필터
- 작성 화면의 [복사], 화 목록의 [다운](작품 전체를 txt 한 파일로), 설정의 [txt 들여보내기]
- 단축키: 작성 화면 Ctrl+S 저장, 목록 Delete 삭제, Enter/더블클릭 열기
- 데이터: `%APPDATA%\NovelWrite\novelwrite.json` (내보낸 txt는 안드로이드 앱에서도 그대로 들여올 수 있습니다)

직접 실행: `py -3 app.py` · 테스트: `python -m unittest test_core` · exe 만들기: `exe만들기.bat`
태그 `novelwrite-win-vX.Y.Z` 를 푸시하면 CI가 exe 를 릴리스합니다.
