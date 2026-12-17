package com.kjooy0305.novelwrite

/** txt 내보내기·들여보내기와 화 검색어 해석. */
object TextIO {
    private val H = Regex("^(\\d+)\\s*화[ \\t]*(.*)$")
    private val SEP = Regex("\\n\\s*={10,}\\s*\\n")

    fun export(n: Novel): String {
        val eps = n.eps.sortedBy { it.n }
        val sep = "\n\n" + "=".repeat(30) + "\n\n"
        val head = "${n.title}\n(${eps.size}화 · ${"%,d".format(eps.sumOf { countChars(it.body) })}자)"
        return head + sep + eps.joinToString(sep) { "${it.n}화 ${it.title}\n\n${it.body}" } + "\n"
    }

    /** 한 화를 복사할 때 쓰는 글. */
    fun episodeText(e: Episode, title: String, body: String) = "${e.n}화 $title\n\n$body"

    class Parsed(val title: String, val eps: List<Episode>)

    fun parse(raw: String, fileName: String): Parsed {
        val t = raw.removePrefix("\uFEFF").replace("\r\n", "\n").replace("\r", "\n").trim()
        val base = fileName.substringBeforeLast('.', fileName)
        var title = base
        val chunks = ArrayList<String>()
        if (SEP.containsMatchIn(t)) {
            chunks.addAll(SEP.split(t).map { it.trim() })
            val first = chunks[0].lineSequence().first()
            if (!H.matches(first)) {
                title = first.trim().ifEmpty { title }
                chunks.removeAt(0)
            }
        } else {
            val lines = t.split("\n")
            var cur: MutableList<String>? = null
            var pre: String? = null
            val groups = ArrayList<MutableList<String>>()
            lines.forEachIndexed { i, ln ->
                if (H.matches(ln) && (i == 0 || lines[i - 1].isBlank() || cur == null)) {
                    cur = mutableListOf(ln); groups.add(cur!!)
                } else if (cur != null) cur!!.add(ln)
                else if (ln.isNotBlank() && pre == null) pre = ln.trim()
            }
            groups.forEach { chunks.add(it.joinToString("\n").trim()) }
            if (groups.isNotEmpty() && pre != null) title = pre!!
        }
        var eps = chunks.map { c ->
            val ls = c.split("\n")
            val m = H.matchEntire(ls[0])
            if (m != null) Episode(m.groupValues[1].toInt(), m.groupValues[2].trim(), mutableListOf(), ls.drop(1).joinToString("\n").trim())
            else Episode(0, "", mutableListOf(), c)
        }.filter { it.body.isNotEmpty() || it.title.isNotEmpty() }
        if (eps.isEmpty() && t.isNotEmpty()) eps = listOf(Episode(0, "", mutableListOf(), t))
        val ok = eps.withIndex().all { (i, e) -> e.n > 0 && (i == 0 || e.n > eps[i - 1].n) }
        eps.forEachIndexed { i, e ->
            if (!ok) e.n = i + 1
            if (e.title.isEmpty()) e.title = "${e.n}화"
        }
        return Parsed(title, eps)
    }

    /** 검색어: 화수(12), 범위(10~20), 그 밖에는 글(제목·키워드·내용). */
    class Query(val type: Char, val a: Int = 0, val b: Int = 0, val text: String = "")

    fun query(q: String): Query {
        val s = q.trim()
        if (s.isEmpty()) return Query('0')
        Regex("^(\\d+)\\s*화?$").find(s)?.let { return Query('n', it.groupValues[1].toInt()) }
        Regex("^(\\d+)\\s*화?\\s*[~\\-]\\s*(\\d+)\\s*화?$").find(s)?.let {
            return Query('r', it.groupValues[1].toInt(), it.groupValues[2].toInt())
        }
        return Query('t', text = s)
    }

    fun matches(e: Episode, q: Query): Boolean = when (q.type) {
        'n' -> e.n == q.a
        'r' -> e.n >= minOf(q.a, q.b) && e.n <= maxOf(q.a, q.b)
        't' -> e.title.contains(q.text, true) || e.kw.any { it.contains(q.text, true) } || e.body.contains(q.text, true)
        else -> true
    }

    fun snippet(e: Episode, q: String): String {
        val t = e.body.replace(Regex("\\s+"), " ")
        val i = t.indexOf(q, ignoreCase = true)
        if (i < 0) return ""
        val s = maxOf(0, i - 18)
        return (if (s > 0) "…" else "") + t.substring(s, minOf(t.length, i + q.length + 40)) + "…"
    }
}
