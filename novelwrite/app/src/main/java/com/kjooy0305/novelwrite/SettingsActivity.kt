package com.kjooy0305.novelwrite

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.provider.OpenableColumns
import android.widget.EditText
import android.widget.ScrollView
import android.widget.Switch

class SettingsActivity : Activity() {
    private lateinit var goal: EditText

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Store.init(this)
        val s = Store.settings
        val col = vbox().apply { setBackgroundColor(Pal.BG) }
        col.add(topBar("설정", true).first)
        val body = vbox().apply { setPadding(dp(16), dp(4), dp(16), dp(40)) }

        fun card(title: String, build: android.widget.LinearLayout.() -> Unit) {
            val c = vbox().apply { setPadding(dp(14), dp(14), dp(14), dp(14)); background = rect(Pal.PAPER, Pal.LINE, 1f, 14f) }
            c.add(tv(title, 14f, bold = true), b = 10)
            c.build()
            body.add(c, b = 12)
        }
        card("새 웹소설 기본 최소 자수") {
            add(tv("새 웹소설을 만들 때 미리 채워지는 값이에요. 작품마다 따로 정해요.", 12f, Pal.SUB), b = 8)
            goal = input("3000", number = true).apply { setText(s.goal.toString()) }
            add(goal)
        }
        card("미달 테두리 표시") {
            val sw = Switch(this@SettingsActivity).apply { isChecked = s.showBorder; setOnCheckedChangeListener { _, v -> s.showBorder = v; Store.save() } }
            val r = hbox(); r.add(tv("목표를 못 채운 화를 색으로 표시", 13f), 0, WRAP, 1f); r.add(sw); add(r)
        }
        card("미달 색") { add(swatchRow(Pal.UNDER, s.under) { s.under = it; Store.save() }) }
        card("달성 색") { add(swatchRow(Pal.DONE, s.done) { s.done = it; Store.save() }) }
        card("소설 들여보내기") {
            add(tv("txt 파일을 고르면 화별로 나눠 새 웹소설로 만들어요. 이 앱에서 내보낸 파일은 그대로 복원되고, 다른 파일은 \"N화 제목\" 줄로 화를 나눠요(없으면 1개 화).", 12f, Pal.SUB), b = 10)
            add(bigButton("⤒ txt 파일 선택", true) {
                startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("text/*"), 1)
            })
        }
        col.add(ScrollView(this).apply { addView(body) }, MATCH, 0, 1f)
        setContentView(col)
    }

    override fun onPause() {
        super.onPause()
        goal.text.toString().toIntOrNull()?.takeIf { it > 0 }?.let { Store.settings.goal = it }
        Store.save()
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        val uri = data?.data ?: return
        if (req != 1 || res != RESULT_OK) return
        val name = try {
            contentResolver.query(uri, null, null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(c.getColumnIndexOrThrow(OpenableColumns.DISPLAY_NAME)) else null
            }
        } catch (_: Exception) { null } ?: "소설.txt"
        val raw = try { contentResolver.openInputStream(uri)!!.use { String(it.readBytes(), Charsets.UTF_8) } }
        catch (_: Exception) { toast("파일을 읽지 못했어요"); return }
        val p = TextIO.parse(raw, name)
        if (p.eps.isEmpty()) { toast("내용이 비어 있어요"); return }
        val tot = p.eps.sumOf { countChars(it.body) }
        val title = input("제목").apply { setText(p.title) }
        val goalIn = input("3000", number = true).apply { setText(Store.settings.goal.toString()) }
        val box = vbox()
        box.add(tv("$name · ${p.eps.size}화 · ${"%,d".format(tot)}자를 찾았어요", 12.5f, Pal.SUB), b = 12)
        box.add(labeled("제목", title))
        box.add(labeled("한 화 최소 자수 (공백·줄바꿈 제외)", goalIn))
        formDialog("소설 들여보내기", box, "들여보내기") {
            val t = title.text.toString().trim()
            val g = goalIn.text.toString().toIntOrNull() ?: 0
            when {
                t.isEmpty() -> { toast("제목을 입력해 주세요"); false }
                g <= 0 -> { toast("최소 자수를 입력해 주세요"); false }
                else -> {
                    val n = Novel(System.currentTimeMillis(), t, "판타지", Pal.COVERS[Store.novels.size % Pal.COVERS.size], g)
                    n.eps.addAll(p.eps)
                    Store.novels.add(0, n); Store.save()
                    toast("${p.eps.size}화를 들여왔어요"); finish(); true
                }
            }
        }
    }
}
