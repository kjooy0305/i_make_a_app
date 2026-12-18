package com.kjooy0305.apkedit

import android.app.AlertDialog
import android.graphics.Color
import android.graphics.Typeface
import android.text.InputType
import android.text.SpannableString
import android.text.Spanned
import android.text.style.BackgroundColorSpan
import android.view.Gravity
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.TextView
import com.kjooy0305.apkedit.core.DexKit
import com.kjooy0305.apkedit.core.Hit
import com.kjooy0305.apkedit.core.SmaliError
import com.kjooy0305.apkedit.core.SmaliText
import java.util.concurrent.atomic.AtomicBoolean

/** 검색에서 넘어왔을 때 표시할 것 */
class Highlight(val values: Set<Long>?, val text: String?)

// ── 값 찾기 ──

fun MainActivity.searchScreen() {
    var textMode = false
    var last: Highlight? = null
    val input = edit("찾을 숫자 (예: 100 또는 1.5)", "")
    val info = small("앱 화면에 보이는 숫자를 적고 찾으면, 그 숫자가 코드에 박혀 있는 곳이 나옵니다.")
    val rows = Rows<Hit> { h, v ->
        val cls = DexKit.pretty(h.type)
        val where = cls.substringAfterLast('.') + (if (h.method.isEmpty()) "" else " · " + h.method.substringBefore('('))
        v.set(where, h.preview + "\n" + cls)
    }
    val list = rowList(rows, onClick = { h -> openHit(h, last) })

    fun go() {
        hideKeyboard()
        val q = input.text.toString().trim()
        if (q.isEmpty()) return
        val values = if (textMode) null else DexKit.numberForms(q)
        if (values != null && values.isEmpty()) { alert("값 찾기", "숫자가 아닙니다. 글자를 찾으려면 '글자'를 고르세요."); return }
        val cancel = AtomicBoolean(false)
        val limit = 500
        work("찾는 중…", cancel, job = { say ->
            DexKit.search(Session.dexes(), values, if (textMode) q else null, limit, { cancel.get() }) { d, t -> say("찾는 중…  $d / $t 클래스") }
        }) { hits ->
            last = Highlight(values, if (textMode) q else null)
            rows.items = hits
            info.text = when {
                hits.isEmpty() -> "찾지 못했습니다. 이 값은 코드에 고정돼 있지 않고 계산되거나, 네이티브 코드 · 서버에 있을 수 있습니다."
                hits.size >= limit -> "${limit}곳 넘게 나와서 앞의 ${limit}곳만 보여 줍니다. 더 드문 값으로 좁혀 보세요."
                else -> "${hits.size}곳에서 찾았습니다. 눌러서 값을 바꿉니다."
            }
        }
    }

    val root = column().apply {
        layoutParams = lp(MATCH, MATCH)
        addView(column().apply {
            setPadding(dp(18), 0, dp(18), dp(4))
            addView(row().apply {
                addView(input, lp(0, WRAP, 1f))
                addView(button("찾기") { go() }, lp(WRAP).apply { marginStart = dp(8) })
            })
            addView(row().apply {
                setPadding(0, dp(2), 0, dp(4))
                lateinit var a: TextView
                lateinit var b: TextView
                a = chip("숫자", true) { textMode = false; styleChip(a, true); styleChip(b, false); input.hint = "찾을 숫자 (예: 100 또는 1.5)" }
                b = chip("글자", false) { textMode = true; styleChip(a, false); styleChip(b, true); input.hint = "찾을 글자 (예: http, 레벨)" }
                addView(a); addView(b)
            })
            addView(info)
        })
        addView(list, lp(MATCH, 0, 1f))
    }
    push("값 찾기", root)
}

private fun MainActivity.openHit(h: Hit, hl: Highlight?) {
    val ref = TypeRef(h.dex, h.type)
    val chunks = try { SmaliText.split(Session.smali(ref)) } catch (t: Throwable) { fail(t); return }
    val idx = if (h.method.isEmpty()) 0 else chunks.indexOfFirst { it.method == h.method }
    if (idx < 0) classScreen(ref) else editScreen(ref, idx, hl)
}

// ── 클래스 목록 ──

private sealed class CodeItem {
    class Pkg(val name: String, val prefix: String, val count: Int) : CodeItem()
    class Cls(val ref: TypeRef) : CodeItem()
}

/** prefix 는 "" 또는 "com/foo/" 꼴 */
fun MainActivity.classesScreen(prefix: String) {
    val p = Session.p
    val all = Session.types()
    var query = ""
    var edited: Set<TypeRef> = emptySet()
    val rows = Rows<CodeItem> { it, v ->
        when (it) {
            is CodeItem.Pkg -> v.set("📁  " + it.name, null, it.count.toString())
            is CodeItem.Cls -> {
                val full = DexKit.pretty(it.ref.type)
                v.set(if (query.isEmpty()) full.substringAfterLast('.') else full, it.ref.dex, if (it.ref in edited) "고침" else null, tailColor = RED)
            }
        }
    }

    fun fill() {
        edited = p.classEdits().map { TypeRef(it.dex, it.type) }.toSet()
        val items = ArrayList<CodeItem>()
        val head = "L$prefix"
        val q = query.trim().lowercase()
        if (q.isNotEmpty()) {
            all.asSequence().filter { it.type.startsWith(head) && it.type.lowercase().replace('/', '.').contains(q) }.take(300).forEach { items.add(CodeItem.Cls(it)) }
        } else {
            val pkgs = LinkedHashMap<String, Int>()
            val classes = ArrayList<TypeRef>()
            for (t in all) {
                if (!t.type.startsWith(head)) continue
                val rest = t.type.substring(head.length)
                val slash = rest.indexOf('/')
                if (slash >= 0) pkgs.merge(rest.substring(0, slash), 1, Int::plus) else classes.add(t)
            }
            pkgs.forEach { (n, c) -> items.add(CodeItem.Pkg(n, "$prefix$n/", c)) }
            classes.forEach { items.add(CodeItem.Cls(it)) }
        }
        rows.items = items
    }

    val list = rowList(rows, onClick = { it ->
        when (it) {
            is CodeItem.Pkg -> classesScreen(it.prefix)
            is CodeItem.Cls -> classScreen(it.ref)
        }
    })
    val root = column().apply {
        layoutParams = lp(MATCH, MATCH)
        addView(column().apply {
            setPadding(dp(18), 0, dp(18), dp(4))
            addView(edit("클래스 이름 검색", "").apply { onText { query = it; fill() } })
        })
        addView(list, lp(MATCH, 0, 1f))
    }
    push(if (prefix.isEmpty()) "코드" else prefix.trimEnd('/').replace('/', '.'), root) { fill() }
}

// ── 클래스 하나: 메서드 목록 ──

private class ChunkRow(val index: Int, val chunk: SmaliText.Chunk, val lines: Int, val numbers: Int)

fun MainActivity.classScreen(ref: TypeRef) {
    val p = Session.p
    val rows = Rows<ChunkRow> { c, v ->
        v.set(c.chunk.title, "${c.lines}줄" + (if (c.numbers > 0) "  ·  숫자 ${c.numbers}개" else ""))
        v.title.typeface = Typeface.MONOSPACE
        v.title.textSize = 13f
    }
    val head = column().apply { setPadding(dp(18), 0, dp(18), dp(6)) }
    val list = rowList(rows, onClick = { c -> editScreen(ref, c.index, null) })
    val root = column().apply {
        layoutParams = lp(MATCH, MATCH)
        addView(head)
        addView(list, lp(MATCH, 0, 1f))
    }
    push(DexKit.pretty(ref.type).substringAfterLast('.'), root) {
        head.removeAllViews()
        head.addView(small(DexKit.pretty(ref.type) + "  ·  " + ref.dex))
        if (p.editedSmali(ref.dex, ref.type) != null) {
            head.addView(row().apply {
                addView(small("고친 클래스입니다", RED).apply { layoutParams = lp(0, weight = 1f) })
                addView(chip("원본으로 되돌리기") {
                    confirm("되돌리기", "이 클래스에서 고친 것을 모두 버릴까요?", "되돌리기") { p.revertSmali(ref.dex, ref.type); refresh() }
                })
            })
        }
        try {
            rows.items = SmaliText.split(Session.smali(ref)).mapIndexed { i, c ->
                ChunkRow(i, c, c.text.count { it == '\n' } + 1, SmaliText.allLiteralLines(c.text).size)
            }
        } catch (t: Throwable) {
            rows.items = emptyList()
            head.addView(body("이 클래스를 풀지 못했습니다: ${t.message}"))
        }
    }
}

// ── 메서드 하나 고치기 ──

private class SaveError(val message: String, val localLine: Int?)

fun MainActivity.editScreen(ref: TypeRef, idx: Int, hl: Highlight?) {
    val p = Session.p
    val first = SmaliText.split(Session.smali(ref))
    if (idx !in first.indices) { alert("코드", "이 부분을 찾지 못했습니다"); return }
    val chunk = first[idx]
    var chunkText = chunk.text
    val isHead = chunk.method == null
    val box = FrameLayout(this)
    var rawMode = isHead || hl?.text != null || SmaliText.allLiteralLines(chunkText).isEmpty()
    val myDepth = depth + 1

    /** 이 조각을 newChunk 로 바꿔 클래스 전체를 조립해 보고, 되면 저장한다. */
    fun save(newChunk: String): SaveError? {
        val chunks = SmaliText.split(Session.smali(ref)).map { it.text.trim('\n') }.toMutableList()
        if (idx !in chunks.indices) return SaveError("이 부분을 찾지 못했습니다", null)
        val start = 1 + chunks.take(idx).sumOf { it.count { ch -> ch == '\n' } + 2 }
        val count = newChunk.trim('\n').count { it == '\n' } + 1
        chunks[idx] = newChunk
        val joined = SmaliText.join(chunks)
        val dex = Session.dexes()[ref.dex] ?: return SaveError("${ref.dex} 없음", null)
        try {
            val cls = DexKit.assemble(joined, dex.opcodes)
            if (cls.type != ref.type) return SaveError("클래스 이름은 바꿀 수 없습니다", null)
        } catch (e: SmaliError) {
            var line: Int? = null
            val msg = e.messages.joinToString("\n") { m ->
                Regex("\\[(\\d+),(\\d+)]").replace(m) { r ->
                    val n = r.groupValues[1].toInt()
                    if (n in start until start + count) { if (line == null) line = n - start + 1; "[${n - start + 1}번째 줄]" } else "[클래스 전체의 ${n}번째 줄]"
                }
            }
            return SaveError(msg, line)
        } catch (t: Throwable) {
            return SaveError(t.message ?: t.javaClass.simpleName, null)
        }
        val orig = try { SmaliText.join(SmaliText.split(Session.original(ref)).map { it.text }) } catch (_: Throwable) { null }
        if (joined == orig) p.revertSmali(ref.dex, ref.type) else p.saveSmali(ref.dex, ref.type, joined)
        chunkText = newChunk.trim('\n')
        return null
    }

    lateinit var renderNumbers: () -> Unit

    fun changeDialog(lineIdx: Int) {
        val lines = chunkText.split("\n")
        val line = lines[lineIdx]
        val lit = SmaliText.literalOf(line) ?: return
        var asFloat = lit.floatHint
        val input = edit("새 값", SmaliText.show(lit, asFloat)).apply {
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_SIGNED or InputType.TYPE_NUMBER_FLAG_DECIMAL
            selectAll()
        }
        val view = column().apply {
            setPadding(dp(22), dp(10), dp(22), 0)
            addView(mono(line.trim()))
            addView(small(if (lit.constFamily) "변수에 넣는 값입니다. 큰 수로 바꿔도 됩니다." else "연산에 쓰는 숫자입니다. -32768 ~ 32767 (일부는 -128 ~ 127) 사이만 됩니다."))
            addView(input)
            if (lit.constFamily) addView(row().apply {
                addView(chip("소수(실수)로 넣기", asFloat) { tv ->
                    asFloat = !asFloat; styleChip(tv, asFloat); input.setText(SmaliText.show(lit, asFloat)); input.selectAll()
                })
            })
        }
        AlertDialog.Builder(this).setTitle("값 바꾸기").setView(view).setNegativeButton("취소", null)
            .setPositiveButton("바꾸기") { _, _ ->
                try {
                    val bits = SmaliText.toBits(input.text.toString(), lit.wide, asFloat)
                    val out = lines.toMutableList()
                    out[lineIdx] = SmaliText.rewrite(line, bits)
                    val err = save(out.joinToString("\n"))
                    if (err != null) alert("바꾸지 못했습니다", err.message) else { toast("바꿨습니다"); renderNumbers() }
                } catch (e: SmaliText.EditError) {
                    alert("바꾸지 못했습니다", e.message ?: "")
                }
            }.show()
    }

    renderNumbers = {
        box.removeAllViews()
        val lines = chunkText.split("\n")
        val nums = SmaliText.allLiteralLines(chunkText)
        val found = hl?.values?.let { SmaliText.literalLines(chunkText, it) }?.toSet() ?: emptySet()
        box.addView(page {
            if (nums.isEmpty()) addView(body("이 메서드에는 바꿀 수 있는 숫자가 없습니다. '직접 고치기'에서 코드를 볼 수 있습니다."))
            fun item(i: Int) = card(if (i in found) MARK else Color.WHITE).apply {
                val lit = SmaliText.literalOf(lines[i])!!
                addView(mono(lines[i].trim()).apply { setTextIsSelectable(false) })
                val asInt = SmaliText.show(lit, false)
                val shown = if (lit.floatHint) SmaliText.show(lit, true) + "  (소수)" else asInt
                addView(TextView(context).apply { text = "값  $shown"; textSize = 16f; typeface = Typeface.DEFAULT_BOLD; setTextColor(Color.BLACK); setPadding(0, dp(4), 0, 0) })
                setOnClickListener { changeDialog(i) }
            }
            val a = nums.filter { it in found }
            val b = nums.filter { it !in found }
            if (a.isNotEmpty()) { addView(section("찾은 값")); a.forEach { addView(item(it)) } }
            if (b.isNotEmpty()) { addView(section(if (a.isEmpty()) "이 메서드의 숫자" else "같은 메서드의 다른 숫자")); b.forEach { addView(item(it)) } }
            if (nums.isNotEmpty()) addView(small("숫자를 누르면 바꿀 수 있습니다. 바꿀 때마다 문법을 검사하고 저장합니다."))
        })
    }

    fun renderRaw() {
        box.removeAllViews()
        val marks: List<Int> = when {
            hl?.text != null -> SmaliText.textLines(chunkText, hl.text)
            hl?.values != null -> if (isHead) SmaliText.fieldLines(chunkText, hl.values) else SmaliText.literalLines(chunkText, hl.values)
            else -> emptyList()
        }
        val starts = ArrayList<Int>()
        var off = 0
        for (l in chunkText.split("\n")) { starts.add(off); off += l.length + 1 }
        val span = SpannableString(chunkText)
        for (i in marks) if (i < starts.size) {
            val s = starts[i]
            val e = (if (i + 1 < starts.size) starts[i + 1] - 1 else chunkText.length).coerceAtLeast(s)
            span.setSpan(BackgroundColorSpan(MARK), s, e, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        val editor = EditText(this).apply {
            setText(span); textSize = 12.5f; typeface = Typeface.MONOSPACE; setTextColor(Color.BLACK)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            gravity = Gravity.TOP or Gravity.START
            setHorizontallyScrolling(true)
            background = null
            setPadding(dp(14), dp(6), dp(14), dp(6))
        }
        fun jump(line: Int) {
            if (line in 1..starts.size) try { editor.requestFocus(); editor.setSelection(starts[line - 1].coerceAtMost(editor.length())) } catch (_: Exception) {}
        }
        box.addView(column().apply {
            layoutParams = FrameLayout.LayoutParams(MATCH, MATCH)
            if (isHead) addView(small("필드 초깃값은 '= 0x64' 부분입니다. 16진수 대신 '= 100' 처럼 10진수로 적어도 됩니다.").apply { setPadding(dp(18), 0, dp(18), dp(4)) })
            addView(editor, lp(MATCH, 0, 1f))
            addView(column().apply {
                setPadding(dp(18), 0, dp(18), dp(8))
                addView(button("문법 검사하고 저장") {
                    val err = save(editor.text.toString())
                    if (err != null) {
                        alert("문법이 맞지 않습니다", err.message + (if (err.localLine != null) "\n\n커서를 그 줄로 옮겼습니다." else ""))
                        err.localLine?.let { jump(it) }
                    } else {
                        hideKeyboard(); toast("저장했습니다")
                        if (depth == myDepth) pop()
                    }
                })
            })
        })
        if (marks.isNotEmpty()) editor.post { jump(marks[0] + 1) }
    }

    fun render() = if (rawMode) renderRaw() else renderNumbers()

    val root = column().apply {
        layoutParams = lp(MATCH, MATCH)
        addView(row().apply {
            setPadding(dp(18), 0, dp(18), dp(6))
            lateinit var a: TextView
            lateinit var b: TextView
            a = chip("숫자 바꾸기", !rawMode) { hideKeyboard(); rawMode = false; styleChip(a, true); styleChip(b, false); render() }
            b = chip("직접 고치기", rawMode) { rawMode = true; styleChip(a, false); styleChip(b, true); render() }
            if (!isHead) addView(a)
            addView(b)
        })
        addView(box, lp(MATCH, 0, 1f))
    }
    push(chunk.method?.substringBefore('(') ?: "클래스 머리", root)
    render()
}
