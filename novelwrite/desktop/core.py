"""웹소설 작성 (Windows) — 화면과 상관없는 저장·변환 로직."""
import json
import os
import re
import sys
import time

COVERS = ["#4a3b6b", "#2f6f73", "#8a4b3a", "#3d5a80", "#6b7a3a", "#9c3d5a", "#3b3b3b"]
UNDER = ["#e5484d", "#f08a24", "#e0b400", "#d6409f", "#7c5cff"]
DONE = ["#2f9e6b", "#2b7fff", "#14a3a3", "#8a8a8a", "#6aa84f"]
GENRES = ["판타지", "로맨스", "무협", "현대", "SF"]


def count_chars(s):
    """공백·줄바꿈을 뺀 글자 수."""
    return sum(1 for c in s if not c.isspace())


class Episode:
    def __init__(self, n, title="", kw=None, body=""):
        self.n, self.title, self.kw, self.body = n, title, kw or [], body

    def chars(self):
        return count_chars(self.body)


class Novel:
    def __init__(self, id, title, genre="판타지", color=COVERS[0], goal=3000, eps=None):
        self.id, self.title, self.genre, self.color, self.goal = id, title, genre, color, goal
        self.eps = eps if eps is not None else []

    def total(self):
        return sum(e.chars() for e in self.eps)

    def under_count(self):
        return sum(1 for e in self.eps if e.chars() < self.goal)


class Store:
    def __init__(self, path=None):
        if path is None:
            base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
            path = os.path.join(base, "NovelWrite", "novelwrite.json")
        self.path = path
        self.novels = []
        self.goal, self.show_border, self.under, self.done = 3000, True, UNDER[0], DONE[0]
        self.load()

    def find(self, id):
        return next((n for n in self.novels if n.id == id), None)

    def load(self):
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                o = json.load(f)
            s = o.get("settings", {})
            self.goal = s.get("goal", 3000)
            self.show_border = s.get("show_border", True)
            self.under = s.get("under", self.under)
            self.done = s.get("done", self.done)
            self.novels = [
                Novel(n["id"], n["title"], n.get("genre", "판타지"), n.get("color", COVERS[0]), n.get("goal", 3000),
                      [Episode(e["n"], e.get("title", ""), e.get("kw", []), e.get("body", "")) for e in n.get("eps", [])])
                for n in o.get("novels", [])
            ]
        except Exception:
            try:  # 깨진 파일은 백업해 두고 빈 상태로 시작
                os.replace(self.path, self.path + ".broken")
            except OSError:
                pass

    def save(self):
        o = {
            "settings": {"goal": self.goal, "show_border": self.show_border, "under": self.under, "done": self.done},
            "novels": [
                {"id": n.id, "title": n.title, "genre": n.genre, "color": n.color, "goal": n.goal,
                 "eps": [{"n": e.n, "title": e.title, "kw": e.kw, "body": e.body} for e in n.eps]}
                for n in self.novels
            ],
        }
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(o, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    def new_id(self):
        return int(time.time() * 1000)


# ---------- txt 내보내기·들여보내기 ----------
_H = re.compile(r"^(\d+)\s*화[ \t]*(.*)$")
_SEP = re.compile(r"\n\s*={10,}\s*\n")


def export_text(novel):
    eps = sorted(novel.eps, key=lambda e: e.n)
    sep = "\n\n" + "=" * 30 + "\n\n"
    head = f"{novel.title}\n({len(eps)}화 · {sum(e.chars() for e in eps):,}자)"
    return head + sep + sep.join(f"{e.n}화 {e.title}\n\n{e.body}" for e in eps) + "\n"


def episode_text(n, title, body):
    return f"{n}화 {title}\n\n{body}"


def safe_filename(title):
    return re.sub(r'[\\/:*?"<>|]', "_", title) + ".txt"


def parse_text(raw, file_name):
    """(제목, [Episode]) 를 돌려준다. 내보낸 파일은 그대로 복원된다."""
    t = raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    base = os.path.splitext(file_name)[0]
    title = base
    chunks = []
    if _SEP.search(t):
        chunks = [c.strip() for c in _SEP.split(t)]
        first = chunks[0].split("\n")[0]
        if not _H.match(first):
            title = first.strip() or title
            chunks.pop(0)
    else:
        lines = t.split("\n")
        groups, cur, pre = [], None, None
        for i, ln in enumerate(lines):
            if _H.match(ln) and (i == 0 or not lines[i - 1].strip() or cur is None):
                cur = [ln]
                groups.append(cur)
            elif cur is not None:
                cur.append(ln)
            elif ln.strip() and pre is None:
                pre = ln.strip()
        chunks = ["\n".join(g).strip() for g in groups]
        if groups and pre:
            title = pre
    eps = []
    for c in chunks:
        ls = c.split("\n")
        m = _H.match(ls[0])
        if m:
            e = Episode(int(m.group(1)), m.group(2).strip(), [], "\n".join(ls[1:]).strip())
        else:
            e = Episode(0, "", [], c)
        if e.body or e.title:
            eps.append(e)
    if not eps and t:
        eps = [Episode(0, "", [], t)]
    ok = all(e.n > 0 and (i == 0 or e.n > eps[i - 1].n) for i, e in enumerate(eps))
    for i, e in enumerate(eps):
        if not ok:
            e.n = i + 1
        if not e.title:
            e.title = f"{e.n}화"
    return title, eps


# ---------- 검색 ----------
def parse_query(q):
    s = q.strip()
    if not s:
        return ("none",)
    m = re.match(r"^(\d+)\s*화?$", s)
    if m:
        return ("n", int(m.group(1)))
    m = re.match(r"^(\d+)\s*화?\s*[~\-]\s*(\d+)\s*화?$", s)
    if m:
        return ("r", int(m.group(1)), int(m.group(2)))
    return ("t", s)


def matches(e, q):
    if q[0] == "n":
        return e.n == q[1]
    if q[0] == "r":
        return min(q[1], q[2]) <= e.n <= max(q[1], q[2])
    if q[0] == "t":
        k = q[1].lower()
        return k in e.title.lower() or any(k in w.lower() for w in e.kw) or k in e.body.lower()
    return True


def snippet(e, q):
    t = re.sub(r"\s+", " ", e.body)
    i = t.lower().find(q.lower())
    if i < 0:
        return ""
    s = max(0, i - 18)
    return ("…" if s else "") + t[s:i + len(q) + 40] + "…"


def parse_keywords(s):
    return [w.strip() for w in re.split(r"[,，#\n]", s) if w.strip()]
