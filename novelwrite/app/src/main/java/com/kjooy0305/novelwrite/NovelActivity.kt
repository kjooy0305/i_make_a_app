package com.kjooy0305.novelwrite

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView

class NovelActivity : Activity() {
    private lateinit var novel: Novel
    private lateinit var sum: TextView
    private lateinit var q: EditText
    private lateinit var chips: LinearLayout
    private lateinit var rv: RecyclerView
    private var filter = 0 // 0 전체, 1 미달만, 2 달성만
    private var shown: List<Episode> = emptyList()
    private var query = TextIO.Query('0')
    private val adapter = EpAdapter()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Store.init(this)
        val n = Store.novel(intent.getLongExtra("id", -1))
        if (n == null) { finish(); return }
        novel = n
        val root = FrameLayout(this).apply { setBackgroundColor(Pal.BG) }
        val col = vbox()
        col.add(topBar(n.title, true, pill("⤓ 다운") { export() }).first)
        sum = tv("", 12.5f, Pal.SUB)
        col.add(sum, l = 16, r = 16, b = 8)
        q = EditText(this).apply {
            hint = "🔍 화수(12) · 범위(10~20) · 키워드 · 내용"
            setHintTextColor(Pal.SUB); setTextColor(Pal.INK); textSize = 14f; setSingleLine(true)
            background = rect(Pal.PAPER, Pal.LINE, 1f, 12f); setPadding(dp(14), 0, dp(14), 0)
            addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(s: Editable?) { refresh() }
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            })
        }
        col.add(q, MATCH, dp(44), l = 16, r = 16, b = 8)
        chips = hbox()
        col.add(chips, l = 16, r = 16, b = 8)
        rv = RecyclerView(this).apply {
            layoutManager = LinearLayoutManager(this@NovelActivity); adapter = this@NovelActivity.adapter
            setPadding(dp(16), dp(4), dp(16), dp(100)); clipToPadding = false
        }
        col.add(rv, MATCH, 0, 1f)
        root.addView(col, FrameLayout.LayoutParams(MATCH, MATCH))
        root.addView(bigButton("＋ 새 화 작성", true) { openEditor(-1) }.apply {
            setPadding(dp(22), 0, dp(22), 0); elevation = dpf(6f)
        }, FrameLayout.LayoutParams(WRAP, dp(50), Gravity.BOTTOM or Gravity.END).apply { setMargins(0, 0, dp(16), dp(20)) })
        setContentView(root)
    }

    override fun onResume() { super.onResume(); refresh() }

    private fun openEditor(n: Int) =
        startActivity(Intent(this, EditorActivity::class.java).putExtra("id", novel.id).putExtra("n", n))

    private fun refresh() {
        val u = novel.underCount()
        sum.text = "${novel.eps.size}화 · ${"%,d".format(novel.total())}자 · 최소 ${"%,d".format(novel.goal)}자/화" + if (u > 0) " · 미달 ${u}화" else ""
        sum.text.let { }
        chips.removeAllViews()
        listOf("전체", "미달만", "달성만").forEachIndexed { i, l ->
            val on = filter == i
            chips.add(tv(l, 12.5f, if (on) Pal.PAPER else Pal.INK).apply {
                setPadding(dp(12), dp(6), dp(12), dp(6))
                background = ripple(rect(if (on) Pal.ACCENT else Pal.PAPER, if (on) Pal.ACCENT else Pal.LINE, 1f, 16f))
                setOnClickListener { filter = i; refresh() }
            }, r = 6)
        }
        query = TextIO.query(q.text.toString())
        var l = novel.eps.filter { TextIO.matches(it, query) }
        if (filter == 1) l = l.filter { countChars(it.body) < novel.goal }
        if (filter == 2) l = l.filter { countChars(it.body) >= novel.goal }
        shown = l.sortedByDescending { it.n }
        adapter.notifyDataSetChanged()
    }

    // ----- 내보내기 -----
    private fun export() {
        if (novel.eps.isEmpty()) { toast("내보낼 화가 없어요"); return }
        val name = novel.title.replace(Regex("[\\\\/:*?\"<>|]"), "_") + ".txt"
        startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("text/plain").putExtra(Intent.EXTRA_TITLE, name), 1)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        val uri: Uri = data?.data ?: return
        if (req != 1 || res != RESULT_OK) return
        try {
            contentResolver.openOutputStream(uri, "wt")!!.use {
                it.write(byteArrayOf(0xEF.toByte(), 0xBB.toByte(), 0xBF.toByte()))
                it.write(TextIO.export(novel).toByteArray(Charsets.UTF_8))
            }
            toast("${novel.eps.size}화를 txt 한 파일로 저장했어요")
        } catch (e: Exception) { toast("저장하지 못했어요") }
    }

    // ----- 목록 -----
    private inner class EpAdapter : RecyclerView.Adapter<RecyclerView.ViewHolder>() {
        override fun getItemCount() = if (shown.isEmpty()) 1 else shown.size
        override fun getItemViewType(position: Int) = if (shown.isEmpty()) 1 else 0
        override fun onCreateViewHolder(p: ViewGroup, t: Int): RecyclerView.ViewHolder {
            val v = if (t == 1) tv("", 14f, Pal.SUB).apply { gravity = Gravity.CENTER; setPadding(0, dp(50), 0, 0) }
            else hbox().apply { layoutParams = RecyclerView.LayoutParams(MATCH, WRAP) }
            if (t == 1) v.layoutParams = RecyclerView.LayoutParams(MATCH, WRAP)
            return object : RecyclerView.ViewHolder(v) {}
        }
        override fun onBindViewHolder(h: RecyclerView.ViewHolder, i: Int) {
            if (shown.isEmpty()) {
                (h.itemView as TextView).text = if (novel.eps.isEmpty()) "아직 쓴 화가 없어요.\n아래 버튼으로 1화를 써 보세요" else "찾는 화가 없어요"
                return
            }
            val e = shown[i]
            val c = countChars(e.body)
            val under = Store.settings.showBorder && c < novel.goal
            val row = h.itemView as LinearLayout
            row.removeAllViews()
            row.setPadding(0, 0, 0, dp(7))
            val card = hbox().apply {
                setPadding(dp(14), dp(10), dp(12), dp(10))
                background = ripple(rect(Pal.PAPER, Pal.LINE, 1f, 10f))
                setOnClickListener { openEditor(e.n) }
                setOnLongClickListener {
                    confirm("${e.n}화 '${e.title}'을(를) 지울까요? 되돌릴 수 없어요.") {
                        novel.eps.remove(e); Store.save(); refresh()
                    }
                    true
                }
            }
            val band = View(this@NovelActivity).apply {
                background = rect(if (under) Store.settings.under else if (Store.settings.showBorder) Store.settings.done else Pal.LINE, radiusDp = 3f)
            }
            card.add(band, dp(5), dp(40), r = 10)
            card.add(tv("${e.n}화", 15f, bold = true), dp(46))
            val mid = vbox()
            mid.add(tv(e.title, 15f).apply { maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
            if (e.kw.isNotEmpty()) mid.add(tv(e.kw.joinToString(" ") { "#$it" }, 11.5f, Pal.SUB).apply { maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
            if (query.type == 't') {
                val sn = TextIO.snippet(e, query.text)
                if (sn.isNotEmpty()) mid.add(tv(sn, 12f, 0xFF6B5A45.toInt()).apply { maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END }, t = 2)
            }
            card.add(mid, 0, WRAP, 1f)
            card.add(tv("${"%,d".format(c)}자", 12.5f, if (under) Store.settings.under else Pal.INK, true), l = 8)
            row.addView(card, LinearLayout.LayoutParams(MATCH, WRAP))
        }
    }
}
