"""웹소설 작성 (Windows 데스크톱) — tkinter. 설치 없이 exe 한 개로 실행."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import core
from core import Episode, Novel

BG, PAPER, INK, SUB, LINE, ACCENT = "#f4efe6", "#fffdf8", "#2b2622", "#8a8076", "#e4dccd", "#5b4636"
FONT = ("맑은 고딕", 10)
BOLD = ("맑은 고딕", 10, "bold")
BIG = ("맑은 고딕", 18, "bold")
SERIF = ("맑은 고딕", 12)  # 한글이 있는 글꼴 하나만 쓴다 (글자마다 글꼴이 바뀌면 크기가 들쭉날쭉해진다)


def _dpi_aware():
    """Windows 가 앱 화면을 늘려 그리면(DPI 가상화) 한글 조합 중인 글자만 원래 크기로 그려져
    '커졌다가 확정되면 작아지는' 현상이 생긴다. Tk 를 만들기 전에 화면 배율을 직접 처리하도록 알린다."""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


_dpi_aware()


def _ime_font(ev):
    """한글 조합 중인 글자는 Tk 가 아니라 Windows(IME)가 자기 글꼴로 그린다. 그 글꼴이 입력칸 글꼴과 다르면
    '조합 중에는 크게(또는 작게), 확정되면 원래 크기'로 보인다. 입력칸 글꼴과 똑같이 맞춰 준다."""
    try:
        import ctypes
        import tkinter.font as tkfont
        from ctypes import wintypes
        w = ev.widget
        f = tkfont.Font(root=w, font=w.cget("font"))
        size = f.actual("size")
        px = -size if size < 0 else round(size * w.winfo_fpixels("1i") / 72)

        class LOGFONTW(ctypes.Structure):
            _fields_ = [("lfHeight", wintypes.LONG), ("lfWidth", wintypes.LONG), ("lfEscapement", wintypes.LONG),
                        ("lfOrientation", wintypes.LONG), ("lfWeight", wintypes.LONG), ("lfItalic", wintypes.BYTE),
                        ("lfUnderline", wintypes.BYTE), ("lfStrikeOut", wintypes.BYTE), ("lfCharSet", wintypes.BYTE),
                        ("lfOutPrecision", wintypes.BYTE), ("lfClipPrecision", wintypes.BYTE), ("lfQuality", wintypes.BYTE),
                        ("lfPitchAndFamily", wintypes.BYTE), ("lfFaceName", ctypes.c_wchar * 32)]

        lf = LOGFONTW()
        lf.lfHeight = -abs(px)
        lf.lfWeight = 700 if f.actual("weight") == "bold" else 400
        lf.lfCharSet = 129  # HANGUL_CHARSET
        lf.lfFaceName = f.actual("family")[:31]
        imm = ctypes.windll.imm32
        imm.ImmGetContext.restype = wintypes.HANDLE
        imm.ImmGetContext.argtypes = [wintypes.HWND]
        imm.ImmSetCompositionFontW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        imm.ImmReleaseContext.argtypes = [wintypes.HWND, wintypes.HANDLE]
        h = imm.ImmGetContext(w.winfo_id())
        if h:
            imm.ImmSetCompositionFontW(h, ctypes.byref(lf))
            imm.ImmReleaseContext(w.winfo_id(), h)
    except Exception:
        pass  # Windows 가 아니거나 실패해도 입력에는 영향 없음


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.f = max(1.0, self.winfo_fpixels("1i") / 96)  # 화면 배율
        self.title("웹소설 작성")
        self.geometry(f"{int(980 * self.f)}x{int(680 * self.f)}")
        self.minsize(int(720 * self.f), int(480 * self.f))
        self.configure(bg=BG)
        self.store = core.Store()
        self.option_add("*Font", FONT)
        for cls in ("Text", "Entry", "TCombobox"):
            self.bind_class(cls, "<FocusIn>", _ime_font, add="+")
            self.bind_class(cls, "<KeyPress>", _ime_font, add="+")
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("Treeview", rowheight=int(28 * self.f), background=PAPER, fieldbackground=PAPER, foreground=INK, bordercolor=LINE)
        st.configure("Treeview.Heading", font=BOLD, background="#ece3d1", foreground=INK)
        st.map("Treeview", background=[("selected", "#d8c9ad")], foreground=[("selected", INK)])
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.cur_save = None  # 화면을 떠날 때 부를 함수
        self.home()

    # ----- 공통 -----
    def clear(self):
        if self.cur_save:
            f, self.cur_save = self.cur_save, None
            f()
        for w in self.body.winfo_children():
            w.destroy()
        self.unbind("<Control-s>")
        self.unbind("<Delete>")
        self.unbind("<Return>")

    def btn(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd, font=BOLD, relief="flat", cursor="hand2", padx=14, pady=5,
                         bg=ACCENT if primary else PAPER, fg=PAPER if primary else INK,
                         activebackground="#7a604b" if primary else "#efe6d4", activeforeground=PAPER if primary else INK,
                         highlightthickness=1, highlightbackground=ACCENT if primary else LINE)

    def topbar(self, title, back=None, right=()):
        bar = tk.Frame(self.body, bg=BG)
        bar.pack(fill="x", padx=18, pady=(14, 6))
        if back:
            self.btn(bar, "‹ 뒤로", back).pack(side="left", padx=(0, 10))
        tk.Label(bar, text=title, font=BIG, bg=BG, fg=INK).pack(side="left")
        for text, cmd, primary in reversed(right):
            self.btn(bar, text, cmd, primary).pack(side="right", padx=(8, 0))
        return bar

    def label(self, parent, text, color=SUB, **kw):
        return tk.Label(parent, text=text, bg=BG, fg=color, anchor="w", **kw)

    def entry(self, parent, var=None, **kw):
        return tk.Entry(parent, textvariable=var, relief="flat", bg="#fff", fg=INK, insertbackground=INK,
                        highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT, **kw)

    def swatches(self, parent, colors, selected, on_pick):
        row = tk.Frame(parent, bg=PAPER)
        btns = {}

        def pick(c):
            on_pick(c)
            for k, b in btns.items():
                b.config(highlightbackground=INK if k == c else PAPER)

        for c in colors:
            b = tk.Button(row, bg=c, width=3, relief="flat", cursor="hand2", activebackground=c, highlightthickness=3,
                          highlightbackground=INK if c == selected else PAPER, command=lambda c=c: pick(c))
            b.pack(side="left", padx=4)
            btns[c] = b
        return row

    def dialog(self, title, w=420, h=330):
        d = tk.Toplevel(self)
        d.title(title)
        d.configure(bg=PAPER, padx=20, pady=16)
        d.transient(self)
        d.grab_set()
        d.geometry(f"{int(w * self.f)}x{int(h * self.f)}+{self.winfo_x() + 80}+{self.winfo_y() + 80}")
        return d

    # ----- 홈 -----
    def home(self):
        self.clear()
        s = self.store
        self.topbar("내 웹소설", None, [("⚙ 설정", self.settings, False), ("＋ 새 웹소설", self.new_novel, True)])
        self.label(self.body, f"작품 {len(s.novels)}개 · 총 {sum(n.total() for n in s.novels):,}자").pack(fill="x", padx=20)
        cols = ("title", "genre", "eps", "goal", "total", "under")
        tree = ttk.Treeview(self.body, columns=cols, show="headings", selectmode="browse")
        for c, t, w in zip(cols, ("제목", "장르", "화수", "최소 자수", "총 자수", "목표 미달"), (320, 80, 70, 100, 110, 100)):
            tree.heading(c, text=t)
            tree.column(c, width=w, anchor="w" if c == "title" else "e")
        tree.pack(fill="both", expand=True, padx=18, pady=10)
        for n in s.novels:
            u = n.under_count()
            tree.insert("", "end", iid=str(n.id), values=(n.title, n.genre, f"{len(n.eps)}화", f"{n.goal:,}자",
                                                          f"{n.total():,}자", f"{u}화" if u else "달성 🎉"))
        if not s.novels:
            self.label(self.body, "아직 작품이 없어요. 오른쪽 위 ＋ 새 웹소설로 시작하세요.").place(relx=.5, rely=.5, anchor="center")

        def sel():
            x = tree.selection()
            return s.find(int(x[0])) if x else None

        def delete(_=None):
            n = sel()
            if n and messagebox.askyesno("삭제", f"'{n.title}' 작품과 {len(n.eps)}개 화를 모두 지울까요?\n되돌릴 수 없어요."):
                s.novels.remove(n)
                s.save()
                self.home()

        tree.bind("<Double-1>", lambda e: sel() and self.novel(sel()))
        tree.bind("<Return>", lambda e: sel() and self.novel(sel()))
        tree.bind("<Delete>", delete)
        foot = tk.Frame(self.body, bg=BG)
        foot.pack(fill="x", padx=18, pady=(0, 14))
        self.btn(foot, "열기", lambda: sel() and self.novel(sel()), True).pack(side="left")
        self.btn(foot, "삭제", delete).pack(side="left", padx=8)
        self.label(foot, "더블클릭으로 열기 · Delete 키로 삭제").pack(side="left", padx=10)

    def new_novel(self):
        d = self.dialog("새 웹소설", 440, 400)
        color = [core.COVERS[len(self.store.novels) % len(core.COVERS)]]
        title, goal, genre = tk.StringVar(), tk.StringVar(value=str(self.store.goal)), tk.StringVar(value=core.GENRES[0])
        for text, w in (("제목", self.entry(d, title)),
                        ("장르", ttk.Combobox(d, textvariable=genre, values=core.GENRES, state="readonly")),
                        ("한 화 최소 자수 (공백·줄바꿈 제외)", self.entry(d, goal))):
            tk.Label(d, text=text, bg=PAPER, fg=SUB, anchor="w").pack(fill="x")
            w.pack(fill="x", pady=(2, 10), ipady=4)
        tk.Label(d, text="표지 색", bg=PAPER, fg=SUB, anchor="w").pack(fill="x")
        self.swatches(d, core.COVERS, color[0], lambda c: color.__setitem__(0, c)).pack(anchor="w", pady=(4, 12))
        d.focus_force()

        def ok():
            t = title.get().strip()
            try:
                g = int(goal.get())
            except ValueError:
                g = 0
            if not t:
                return messagebox.showinfo("새 웹소설", "제목을 입력해 주세요", parent=d)
            if g <= 0:
                return messagebox.showinfo("새 웹소설", "최소 자수를 입력해 주세요", parent=d)
            self.store.novels.insert(0, Novel(self.store.new_id(), t, genre.get(), color[0], g))
            self.store.save()
            d.destroy()
            self.home()

        row = tk.Frame(d, bg=PAPER)
        row.pack(fill="x", side="bottom")
        self.btn(row, "만들기", ok, True).pack(side="right")
        self.btn(row, "취소", d.destroy).pack(side="right", padx=8)
        d.bind("<Return>", lambda e: ok())

    # ----- 화 목록 -----
    def novel(self, n):
        self.clear()
        s = self.store
        self.topbar(n.title, self.home, [("⤓ 다운", lambda: self.export(n), False), ("＋ 새 화 작성", lambda: self.editor(n, None), True)])
        info = self.label(self.body, "")
        info.pack(fill="x", padx=20)
        sbar = tk.Frame(self.body, bg=BG)
        sbar.pack(fill="x", padx=18, pady=8)
        q = tk.StringVar()
        flt = tk.IntVar(value=0)
        tk.Label(sbar, text="🔍", bg=BG).pack(side="left")
        e = self.entry(sbar, q)
        e.pack(side="left", fill="x", expand=True, padx=6, ipady=4)
        for i, t in enumerate(("전체", "미달만", "달성만")):
            tk.Radiobutton(sbar, text=t, variable=flt, value=i, bg=BG, activebackground=BG, selectcolor=PAPER,
                           command=lambda: fill()).pack(side="left", padx=4)
        self.label(self.body, "화수(12) · 범위(10~20) · 키워드 · 내용으로 검색").pack(fill="x", padx=20)
        cols = ("n", "title", "kw", "chars")
        tree = ttk.Treeview(self.body, columns=cols, show="headings", selectmode="browse")
        for c, t, w in zip(cols, ("화", "제목", "키워드 / 검색된 내용", "글자 수"), (70, 260, 430, 100)):
            tree.heading(c, text=t)
            tree.column(c, width=w, anchor="e" if c in ("n", "chars") else "w")
        tree.tag_configure("under", foreground=s.under)
        tree.pack(fill="both", expand=True, padx=18, pady=(4, 8))
        shown = {}

        def fill(*_):
            tree.delete(*tree.get_children())
            qq = core.parse_query(q.get())
            lst = [x for x in n.eps if core.matches(x, qq)]
            if flt.get() == 1:
                lst = [x for x in lst if x.chars() < n.goal]
            if flt.get() == 2:
                lst = [x for x in lst if x.chars() >= n.goal]
            tree.tag_configure("under", foreground=s.under)
            for x in sorted(lst, key=lambda x: -x.n):
                under = s.show_border and x.chars() < n.goal
                extra = " ".join("#" + w for w in x.kw)
                if qq[0] == "t" and core.snippet(x, qq[1]):
                    extra = (extra + "  " if extra else "") + core.snippet(x, qq[1])
                tree.insert("", "end", iid=str(x.n), tags=("under",) if under else (),
                            values=(f"{x.n}화", x.title, extra, f"{x.chars():,}자"))
            u = n.under_count()
            info.config(text=f"{len(n.eps)}화 · {n.total():,}자 · 최소 {n.goal:,}자/화" + (f" · 미달 {u}화" if u else "") +
                        (f" · 검색 결과 {len(lst)}화" if qq[0] != "none" else ""))
            if not lst:
                tree.insert("", "end", values=("", "아직 쓴 화가 없어요" if not n.eps else "찾는 화가 없어요", "", ""))

        def sel():
            x = tree.selection()
            return next((y for y in n.eps if str(y.n) == x[0]), None) if x else None

        def delete(_=None):
            x = sel()
            if x and messagebox.askyesno("삭제", f"{x.n}화 '{x.title}'을(를) 지울까요?\n되돌릴 수 없어요."):
                n.eps.remove(x)
                s.save()
                fill()

        q.trace_add("write", fill)
        tree.bind("<Double-1>", lambda ev: sel() and self.editor(n, sel()))
        tree.bind("<Return>", lambda ev: sel() and self.editor(n, sel()))
        tree.bind("<Delete>", delete)
        fill()
        foot = tk.Frame(self.body, bg=BG)
        foot.pack(fill="x", padx=18, pady=(0, 14))
        self.btn(foot, "열기", lambda: sel() and self.editor(n, sel()), True).pack(side="left")
        self.btn(foot, "삭제", delete).pack(side="left", padx=8)
        self.label(foot, "더블클릭으로 열기 · Delete 키로 삭제").pack(side="left", padx=10)

    def export(self, n):
        if not n.eps:
            return messagebox.showinfo("다운", "내보낼 화가 없어요")
        p = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=core.safe_filename(n.title),
                                         filetypes=[("텍스트 파일", "*.txt")])
        if not p:
            return
        try:
            with open(p, "w", encoding="utf-8-sig", newline="\r\n") as f:
                f.write(core.export_text(n))
            messagebox.showinfo("다운", f"{len(n.eps)}화를 txt 한 파일로 저장했어요")
        except OSError as ex:
            messagebox.showerror("다운", f"저장하지 못했어요\n{ex}")

    # ----- 작성 -----
    def editor(self, n, ep):
        self.clear()
        s = self.store
        number = ep.n if ep else (max((x.n for x in n.eps), default=0) + 1)
        state = {"ep": ep}
        self.topbar(f"{n.title} · {number}화", lambda: self.novel(n),
                    [("⧉ 복사", lambda: copy(), False), ("저장", lambda: save(True), True)])
        f = tk.Frame(self.body, bg=BG)
        f.pack(fill="x", padx=20)
        tvar = tk.StringVar(value=ep.title if ep else "")
        kvar = tk.StringVar(value=", ".join(ep.kw) if ep else "")
        self.label(f, "이번 화 제목").pack(fill="x")
        self.entry(f, tvar, font=("맑은 고딕", 12, "bold")).pack(fill="x", pady=(2, 8), ipady=4)
        self.label(f, "키워드 (쉼표로 구분)").pack(fill="x")
        self.entry(f, kvar).pack(fill="x", pady=(2, 8), ipady=4)
        box = tk.Frame(self.body, bg=PAPER, highlightthickness=3)
        box.pack(fill="both", expand=True, padx=20, pady=4)
        text = tk.Text(box, wrap="word", font=SERIF, bg=PAPER, fg=INK, insertbackground=INK, relief="flat",
                       padx=14, pady=10, spacing2=6, undo=True, borderwidth=0)
        sb = ttk.Scrollbar(box, command=text.yview)
        text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", ep.body if ep else "")
        text.edit_reset()
        stat = tk.Frame(self.body, bg=BG)
        stat.pack(fill="x", padx=20, pady=(6, 14))
        cur = tk.Label(stat, text="0", font=BIG, bg=BG, fg=INK)
        cur.pack(side="left")
        tk.Label(stat, text=f" / {n.goal:,}자 (공백·줄바꿈 제외)", bg=BG, fg=SUB).pack(side="left")
        remain = tk.Label(stat, text="", bg=BG, font=BOLD)
        remain.pack(side="right")
        bar = tk.Canvas(self.body, height=8, bg=BG, highlightthickness=0)
        bar.pack(fill="x", padx=20, pady=(0, 14))

        def update(*_):
            c = core.count_chars(text.get("1.0", "end-1c"))
            ok = c >= n.goal
            col = s.done if ok else s.under
            cur.config(text=f"{c:,}")
            box.config(highlightbackground=col if s.show_border else LINE, highlightcolor=col if s.show_border else LINE)
            remain.config(text="목표 달성 ✓" if ok else f"{n.goal - c:,}자 남음", fg=col)
            bar.delete("all")
            w = max(bar.winfo_width(), 10)
            bar.create_rectangle(0, 0, w, 8, fill="#e3d8c3", width=0)
            bar.create_rectangle(0, 0, w * min(1, c / n.goal), 8, fill=col, width=0)

        def on_mod(_):
            if text.edit_modified():
                text.edit_modified(False)
                update()

        def save(show):
            body = text.get("1.0", "end-1c")
            if show is False and not state["ep"] and not body.strip() and not tvar.get().strip():
                return
            t = tvar.get().strip() or f"{number}화"
            e = state["ep"]
            if not e:
                e = Episode(number, t)
                n.eps.append(e)
                state["ep"] = e
            e.title, e.body, e.kw = t, body, core.parse_keywords(kvar.get())
            s.save()
            if show:
                messagebox.showinfo("저장", f"저장했어요 · {core.count_chars(body):,}자")

        def copy():
            body = text.get("1.0", "end-1c")
            if not body.strip():
                return messagebox.showinfo("복사", "복사할 내용이 없어요")
            self.clipboard_clear()
            self.clipboard_append(core.episode_text(number, tvar.get().strip() or f"{number}화", body))
            self.update()
            messagebox.showinfo("복사", f"{number}화를 복사했어요 · {core.count_chars(body):,}자")

        text.bind("<<Modified>>", on_mod)
        bar.bind("<Configure>", update)
        self.bind("<Control-s>", lambda e: save(True))
        self.cur_save = lambda: save(False)
        update()
        (text if ep else f.winfo_children()[1]).focus_set()

    # ----- 설정 -----
    def settings(self):
        s = self.store
        d = self.dialog("설정", 520, 560)
        goal = tk.StringVar(value=str(s.goal))
        show = tk.BooleanVar(value=s.show_border)

        def card(title):
            c = tk.Frame(d, bg=PAPER, highlightthickness=1, highlightbackground=LINE, padx=12, pady=10)
            c.pack(fill="x", pady=5)
            tk.Label(c, text=title, bg=PAPER, fg=INK, font=BOLD).pack(anchor="w", pady=(0, 6))
            return c

        c = card("새 웹소설 기본 최소 자수")
        tk.Label(c, text="새 웹소설을 만들 때 미리 채워지는 값이에요. 작품마다 따로 정해요.", bg=PAPER, fg=SUB).pack(anchor="w")
        self.entry(c, goal).pack(fill="x", pady=4, ipady=3)
        c = card("미달 테두리 표시")
        tk.Checkbutton(c, text="목표를 못 채운 화를 색으로 표시", variable=show, bg=PAPER, activebackground=PAPER).pack(anchor="w")
        c = card("미달 색")
        self.swatches(c, core.UNDER, s.under, lambda col: setattr(s, "under", col)).pack(anchor="w")
        c = card("달성 색")
        self.swatches(c, core.DONE, s.done, lambda col: setattr(s, "done", col)).pack(anchor="w")
        c = card("소설 들여보내기")
        tk.Label(c, text='txt 파일을 고르면 화별로 나눠 새 웹소설로 만들어요. 이 앱에서 내보낸 파일은 그대로 복원되고,\n다른 파일은 "N화 제목" 줄로 화를 나눠요(없으면 1개 화).',
                 bg=PAPER, fg=SUB, justify="left").pack(anchor="w", pady=(0, 6))
        self.btn(c, "⤒ txt 파일 선택", lambda: self.import_txt(d), True).pack(anchor="w")

        def close():
            try:
                g = int(goal.get())
                if g > 0:
                    s.goal = g
            except ValueError:
                pass
            s.show_border = show.get()
            s.save()
            d.destroy()
            self.home()

        d.protocol("WM_DELETE_WINDOW", close)
        self.btn(d, "닫기", close).pack(side="bottom", anchor="e", pady=(8, 0))

    def import_txt(self, parent):
        p = filedialog.askopenfilename(parent=parent, filetypes=[("텍스트 파일", "*.txt"), ("모든 파일", "*.*")])
        if not p:
            return
        raw = None
        for enc in ("utf-8-sig", "cp949"):
            try:
                with open(p, encoding=enc) as f:
                    raw = f.read()
                break
            except (UnicodeDecodeError, OSError):
                continue
        if raw is None:
            return messagebox.showerror("들여보내기", "파일을 읽지 못했어요", parent=parent)
        import os
        name = os.path.basename(p)
        title, eps = core.parse_text(raw, name)
        if not eps:
            return messagebox.showinfo("들여보내기", "내용이 비어 있어요", parent=parent)
        d = self.dialog("소설 들여보내기", 440, 280)
        tk.Label(d, text=f"{name} · {len(eps)}화 · {sum(e.chars() for e in eps):,}자를 찾았어요", bg=PAPER, fg=SUB).pack(anchor="w", pady=(0, 10))
        tv, gv = tk.StringVar(value=title), tk.StringVar(value=str(self.store.goal))
        tk.Label(d, text="제목", bg=PAPER, fg=SUB, anchor="w").pack(fill="x")
        self.entry(d, tv).pack(fill="x", pady=(2, 10), ipady=4)
        tk.Label(d, text="한 화 최소 자수 (공백·줄바꿈 제외)", bg=PAPER, fg=SUB, anchor="w").pack(fill="x")
        self.entry(d, gv).pack(fill="x", pady=(2, 10), ipady=4)

        def ok():
            t = tv.get().strip()
            try:
                g = int(gv.get())
            except ValueError:
                g = 0
            if not t or g <= 0:
                return messagebox.showinfo("들여보내기", "제목과 최소 자수를 확인해 주세요", parent=d)
            self.store.novels.insert(0, Novel(self.store.new_id(), t, "판타지", core.COVERS[len(self.store.novels) % len(core.COVERS)], g, eps))
            self.store.save()
            d.destroy()
            parent.destroy()
            self.home()
            messagebox.showinfo("들여보내기", f"{len(eps)}화를 들여왔어요")

        row = tk.Frame(d, bg=PAPER)
        row.pack(fill="x", side="bottom")
        self.btn(row, "들여보내기", ok, True).pack(side="right")
        self.btn(row, "취소", d.destroy).pack(side="right", padx=8)


if __name__ == "__main__":
    App().mainloop()
