package com.kjooy0305.novelwrite

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.ArrayAdapter
import android.widget.TextView

class HomeActivity : Activity() {
    private lateinit var sum: TextView
    private lateinit var list: LinearLayout

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Store.init(this)
        val root = FrameLayout(this).apply { setBackgroundColor(Pal.BG) }
        val col = vbox()
        col.add(topBar("내 웹소설", false, pill("⚙︎ 설정") { startActivity(Intent(this, SettingsActivity::class.java)) }).first)
        sum = tv("", 12.5f, Pal.SUB)
        col.add(sum, l = 16, r = 16, b = 8)
        list = vbox().apply { setPadding(dp(16), dp(4), dp(16), dp(100)) }
        col.add(ScrollView(this).apply { addView(list); clipToPadding = false }, MATCH, 0, 1f)
        root.addView(col, FrameLayout.LayoutParams(MATCH, MATCH))
        root.addView(bigButton("＋ 새 웹소설", true) { newNovel() }.apply {
            setPadding(dp(22), 0, dp(22), 0); elevation = dpf(6f)
        }, FrameLayout.LayoutParams(WRAP, dp(50), Gravity.BOTTOM or Gravity.END).apply { setMargins(0, 0, dp(16), dp(20)) })
        setContentView(root)
    }

    override fun onResume() { super.onResume(); render() }

    private fun render() {
        sum.text = "작품 ${Store.novels.size}개 · 총 ${"%,d".format(Store.novels.sumOf { it.total() })}자"
        list.removeAllViews()
        if (Store.novels.isEmpty()) {
            list.add(tv("아직 작품이 없어요.\n아래 버튼으로 첫 웹소설을 만들어 보세요", 14f, Pal.SUB).apply { gravity = Gravity.CENTER }, t = 60)
        }
        for (n in Store.novels) list.add(card(n), b = 10)
    }

    private fun card(n: Novel): LinearLayout {
        val u = n.underCount()
        val c = hbox().apply {
            setPadding(dp(12), dp(12), dp(12), dp(12))
            background = ripple(rect(Pal.PAPER, Pal.LINE, 1f, 14f))
            setOnClickListener { startActivity(Intent(this@HomeActivity, NovelActivity::class.java).putExtra("id", n.id)) }
            setOnLongClickListener {
                confirm("'${n.title}' 작품과 ${n.eps.size}개 화를 모두 지울까요? 되돌릴 수 없어요.") {
                    Store.novels.remove(n); Store.save(); render()
                }
                true
            }
        }
        c.add(tv(n.title, 12f, Color.WHITE, true).apply {
            gravity = Gravity.BOTTOM; setPadding(dp(6), dp(6), dp(6), dp(6))
            background = rect(n.color, radiusDp = 8f)
        }, dp(62), dp(86), r = 14)
        val info = vbox()
        info.add(tv(n.title, 16f, bold = true).apply { maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
        info.add(tv("${n.genre} · ${n.eps.size}화 · 최소 ${"%,d".format(n.goal)}자 · ${"%,d".format(n.total())}자", 12f, Pal.SUB), t = 3)
        info.add(if (u > 0) tv("목표 미달 ${u}화", 12f, Settings0.under(), true) else tv("모든 화 목표 달성 🎉", 12f, Pal.SUB), t = 3)
        val bar = Bar(this).apply {
            color = Pal.ACCENT
            fraction = if (n.eps.isEmpty()) 0f else (n.eps.size - u).toFloat() / n.eps.size
        }
        info.add(bar, t = 10)
        c.add(info, 0, WRAP, 1f)
        return c
    }

    private fun newNovel() {
        var color = Pal.COVERS[Store.novels.size % Pal.COVERS.size]
        val title = input("예) 달빛 아래 검은 탑")
        val genres = listOf("판타지", "로맨스", "무협", "현대", "SF")
        val genre = Spinner(this).apply { adapter = ArrayAdapter(this@HomeActivity, android.R.layout.simple_spinner_dropdown_item, genres) }
        val goal = input("예) 3000", number = true).apply { setText(Store.settings.goal.toString()) }
        val box = vbox()
        box.add(labeled("제목", title))
        box.add(labeled("장르", genre))
        box.add(labeled("한 화 최소 자수 (공백·줄바꿈 제외)", goal))
        box.add(labeled("표지 색", swatchRow(Pal.COVERS, color) { color = it }))
        formDialog("새 웹소설", box, "만들기") {
            val t = title.text.toString().trim()
            val g = goal.text.toString().toIntOrNull() ?: 0
            when {
                t.isEmpty() -> { toast("제목을 입력해 주세요"); false }
                g <= 0 -> { toast("최소 자수를 입력해 주세요"); false }
                else -> {
                    Store.novels.add(0, Novel(System.currentTimeMillis(), t, genres[genre.selectedItemPosition], color, g))
                    Store.save(); render(); toast("새 웹소설을 만들었어요"); true
                }
            }
        }
    }
}

object Settings0 { fun under() = Store.settings.under; fun done() = Store.settings.done }
