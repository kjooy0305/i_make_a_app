"""웹소설 작성 (Windows) — 시안과 같은 화면(ui/index.html)을 창에 띄우는 프로그램.

화면은 Edge WebView2(윈도우 10·11에 들어 있음)가 그려서 한글 입력(조합)이 브라우저와 똑같이 동작한다.
저장 파일: %APPDATA%\\NovelWrite\\novelwrite.json
"""
import os
import sys


def base_dir():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def data_path():
    root = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(root, "NovelWrite", "novelwrite.json")


class Api:
    """화면(JS)에서 부르는 파일 입출력."""

    def __init__(self):
        self._window = None
        self._path = data_path()

    def read_state(self):
        try:
            with open(self._path, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    def write_state(self, text):
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        tmp = self._path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, self._path)
        return True

    def save_text(self, name, text):
        import webview
        kind = webview.FileDialog.SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG
        res = self._window.create_file_dialog(kind, save_filename=name, file_types=("텍스트 파일 (*.txt)",))
        if not res:
            return False
        path = res if isinstance(res, str) else res[0]
        with open(path, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(text)
        return True


def main():
    try:
        import webview
        api = Api()
        win = webview.create_window("웹소설 작성", os.path.join(base_dir(), "ui", "index.html"), js_api=api,
                                    width=1040, height=780, min_size=(420, 520), background_color="#d9d2c4")
        api._window = win
        webview.start()
    except Exception as e:  # WebView2 가 없는 오래된 PC 등
        try:
            import tkinter
            from tkinter import messagebox
            tkinter.Tk().withdraw()
            messagebox.showerror("웹소설 작성", "화면을 열지 못했어요.\nMicrosoft Edge WebView2 런타임이 필요해요.\n"
                                 "https://go.microsoft.com/fwlink/p/?LinkId=2124703 에서 설치해 주세요.\n\n" + str(e))
        except Exception:
            raise


if __name__ == "__main__":
    main()
