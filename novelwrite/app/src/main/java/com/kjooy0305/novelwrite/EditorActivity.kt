package com.kjooy0305.novelwrite

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Typeface
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.Gravity
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView

class EditorActivity : Activity() {
    private lateinit var novel: Novel
    private var ep: Episode? = null     // 이미 저장된 화
    private var number = 1
    private lateinit var title: EditText
    private lateinit var kw: EditText
    private lateinit var body: EditText
    private lateinit var box: FrameLayout
    private lateinit var cur: TextView
    private lateinit var remain: TextView
    private lateinit var bar: Bar

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Store.init(this)
        val n = Store.novel(intent.getLongExtra("id", -1))
        if (n == null) { finish(); return }
        novel = n
        val want = intent.getIntExtra("n", -1)
        ep = novel.eps.firstOrNull { it.n == want }
        number = ep?.n ?: ((novel.eps.maxOfOrNull { it.n } ?: 0) + 1)

        val col = vbox().apply { setBackgroundColor(Pal.BG) }
        col.add(topBar("${novel.title} · ${number}화", true,
            pill("⧉ 복사") { copy() }, pill("저장", true) { save(true) }).first)
        title = input("이번 화 제목").apply { setText(ep?.title ?: "") }
        col.add(title, l = 16, r = 16, b = 8)
        kw = input("키워드 (쉼표로 구분)").apply { setText(ep?.kw?.joinToString(", ") ?: "") }
        col.add(kw, l = 16, r = 16, b = 8)
        body = EditText(this).apply {
            hint = "여기에 이야기를 써 내려가세요…"
            setHintTextColor(Pal.SUB); setTextColor(Pal.INK); textSize = 16f
            // 한글이 없는 명조(SERIF) 글꼴은 글자마다 다른 글꼴로 대체되어 크기가 들쭉날쭉해진다 → 기본 글꼴 하나만 쓴다.
            typeface = Typeface.DEFAULT; setLineSpacing(0f, 1.5f); includeFontPadding = false
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            gravity = Gravity.TOP or Gravity.START; background = null
            setPadding(dp(14), dp(12), dp(14), dp(12))
            setText(ep?.body ?: "")
            addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(s: Editable?) { update() }
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            })
        }
        box = FrameLayout(this).apply { addView(body, FrameLayout.LayoutParams(MATCH, MATCH)) }
        col.add(box, MATCH, 0, 1f, l = 16, r = 16)
        val stat = vbox().apply { setPadding(dp(16), dp(10), dp(16), dp(14)) }
        val row = hbox()
        cur = tv("0", 22f, bold = true)
        row.add(cur)
        row.add(tv(" / ${"%,d".format(novel.goal)}자 (공백·줄바꿈 제외)", 12.5f, Pal.SUB), l = 4)
        remain = tv("", 12f, Pal.SUB, true).apply { gravity = Gravity.END }
        row.add(remain, 0, WRAP, 1f)
        stat.add(row)
        bar = Bar(this)
        stat.add(bar, t = 6)
        col.add(stat)
        setContentView(col)
        update()
        if (ep == null) title.requestFocus()
    }

    private fun update() {
        val c = countChars(body.text.toString())
        val ok = c >= novel.goal
        val s = Store.settings
        cur.text = "%,d".format(c)
        box.background = rect(Pal.PAPER, if (!s.showBorder) Pal.LINE else if (ok) s.done else s.under, 3f, 12f)
        bar.color = if (ok) s.done else s.under
        bar.fraction = c.toFloat() / novel.goal
        remain.text = if (ok) "목표 달성 ✓" else "${"%,d".format(novel.goal - c)}자 남음"
        remain.setTextColor(if (ok) s.done else s.under)
    }

    private fun keywords() = kw.text.toString().split(',', '，', '#', '\n').map { it.trim() }.filter { it.isNotEmpty() }.toMutableList()

    private fun save(show: Boolean) {
        val t = title.text.toString().trim().ifEmpty { "${number}화" }
        val e = ep ?: Episode(number, t, mutableListOf(), "").also { novel.eps.add(it); ep = it }
        e.title = t; e.body = body.text.toString(); e.kw = keywords()
        Store.save()
        if (show) toast("저장했어요 · ${"%,d".format(countChars(e.body))}자")
    }

    private fun copy() {
        val b = body.text.toString()
        if (b.isBlank()) { toast("복사할 내용이 없어요"); return }
        val t = title.text.toString().trim().ifEmpty { "${number}화" }
        val text = "${number}화 $t\n\n$b"
        (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("웹소설", text))
        toast("${number}화를 복사했어요 · ${"%,d".format(countChars(b))}자")
    }

    override fun onPause() {
        super.onPause()
        // 새 화는 아무것도 안 썼으면 저장하지 않는다.
        if (ep == null && body.text.isBlank() && title.text.isBlank()) return
        save(false)
    }
}
