package com.kjooy0305.apkedit

import android.app.AlertDialog
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.ListView
import android.widget.TextView
import com.kjooy0305.apkedit.core.DexKit
import com.kjooy0305.apkedit.core.Importer
import com.kjooy0305.apkedit.core.Project
import com.kjooy0305.apkedit.core.Signer
import com.kjooy0305.apkedit.core.SmaliText
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowAlertDialog
import java.io.File

/** 가상 안드로이드에서 화면을 실제로 눌러 가며: 찾기 → 값 바꾸기 → 직접 고치기 → 빌드까지 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class SmokeTest {
    private fun <T : View> all(v: View, cls: Class<T>, out: MutableList<T> = ArrayList()): MutableList<T> {
        if (cls.isInstance(v)) out.add(cls.cast(v)!!)
        if (v is ViewGroup) for (i in 0 until v.childCount) all(v.getChildAt(i), cls, out)
        return out
    }

    private fun root(a: MainActivity): View = a.window.decorView

    private fun texts(a: MainActivity) = all(root(a), TextView::class.java).map { it.text.toString() }

    private fun click(v: View, text: String): Boolean {
        val t = all(v, TextView::class.java).firstOrNull { it.text.toString() == text || it.text.toString().startsWith(text) } ?: return false
        var cur: View? = t
        while (cur != null) { if (cur.hasOnClickListeners()) { cur.performClick(); return true }; cur = cur.parent as? View }
        return false
    }

    private fun settle(a: MainActivity) {
        val main = shadowOf(Looper.getMainLooper())
        main.idle()
        var n = 0
        while (a.busy.get() > 0 && n++ < 3000) { Thread.sleep(10); main.idle() }
        main.idle()
        assertEquals("일이 끝나지 않음", 0, a.busy.get())
    }

    private fun drawLists(a: MainActivity): Int {
        var n = 0
        for (l in all(root(a), ListView::class.java)) for (i in 0 until l.adapter.count) { l.adapter.getView(i, null, l); n++ }
        return n
    }

    private fun dialog(): AlertDialog = ShadowAlertDialog.getLatestAlertDialog()!!

    @Test fun editFlowWorksEndToEnd() {
        val a = Robolectric.buildActivity(MainActivity::class.java).setup().get()
        settle(a)
        assertTrue(texts(a).any { it.startsWith("APK 파일 열기") })
        drawLists(a)
        assertTrue(click(root(a), "알아둘 것")); dialog().dismiss()

        // 샘플 APK 로 작업을 하나 만든다
        val p = Project.create(Session.root, "샘플")
        File("../core/src/test/resources/sample.apk").copyTo(p.base)
        Importer.fillInfo(p)
        a.refresh(); drawLists(a)
        Session.open(p)
        a.projectScreen()
        assertTrue(texts(a).any { it.contains("com.kjooy0305.notictl") })
        val base = a.depth

        // 값 찾기: 숫자가 있는 메서드를 미리 골라 그 값을 찾는다
        val dexes = DexKit.load(p.base)
        var want: Long? = null
        outer@ for ((_, dex) in dexes) for (c in dex.classes) for (ch in SmaliText.split(DexKit.disassemble(c, dex.opcodes.api))) {
            if (ch.method == null) continue
            val l = ch.text.split("\n").mapNotNull { SmaliText.literalOf(it) }.firstOrNull { it.constFamily && !it.wide && it.value > 1000 && !it.floatHint } ?: continue
            want = l.value; break@outer
        }
        assertNotNull(want)
        assertTrue(click(root(a), "값 찾기")); settle(a)
        all(root(a), EditText::class.java).first().setText(want.toString())
        assertTrue(click(root(a), "찾기")); settle(a)
        val results = all(root(a), ListView::class.java).first()
        assertTrue("검색 결과 없음", results.adapter.count > 0)
        drawLists(a)
        var hitIndex = -1
        for (i in 0 until results.adapter.count) if (!(results.adapter.getItem(i) as com.kjooy0305.apkedit.core.Hit).method.isEmpty()) { hitIndex = i; break }
        assertTrue(hitIndex >= 0)
        results.performItemClick(results.adapter.getView(hitIndex, null, results), hitIndex, hitIndex.toLong()); settle(a)

        // 숫자 바꾸기 화면: 찾은 값 카드 → 값 바꾸기
        assertTrue(texts(a).toString(), texts(a).contains("찾은 값"))
        assertTrue(click(root(a), "값  $want")); settle(a)
        val d = dialog()
        val input = all(shadowOf(d).view, EditText::class.java).first()
        assertEquals(want.toString(), input.text.toString())
        input.setText("777777")
        d.getButton(AlertDialog.BUTTON_POSITIVE).performClick(); settle(a)
        assertEquals(1, p.changeCount())
        assertTrue(texts(a).toString(), texts(a).any { it == "값  777777" })

        // 직접 고치기: 틀린 문법은 거절, 고치면 저장하고 앞 화면으로
        assertTrue(click(root(a), "직접 고치기")); settle(a)
        val editor = all(root(a), EditText::class.java).first()
        val good = editor.text.toString()
        assertTrue(good.contains(".method") && good.contains("0xbde31"))
        editor.setText(good.replace("0xbde31", "zzz"))
        assertTrue(click(root(a), "문법 검사하고 저장")); settle(a)
        assertTrue(shadowOf(dialog()).message.toString(), shadowOf(dialog()).message.toString().contains("번째 줄"))
        dialog().dismiss()
        val depthBefore = a.depth
        editor.setText(good.replace("0xbde31", "0x2a"))
        assertTrue(click(root(a), "문법 검사하고 저장")); settle(a)
        assertEquals(depthBefore - 1, a.depth)
        val edit = p.classEdits().single()
        assertTrue(p.readEdit(edit).contains("0x2a"))

        // 나머지 화면들이 죽지 않고 그려지는지
        a.popTo(base)
        a.withCode { a.classesScreen("") }; settle(a)
        assertTrue(drawLists(a) > 0)
        all(root(a), EditText::class.java).first().setText("main"); settle(a); drawLists(a)
        a.classScreen(TypeRef(edit.dex, edit.type)); settle(a)
        assertTrue(texts(a).contains("고친 클래스입니다"))
        assertTrue(drawLists(a) > 0)
        a.popTo(base)
        a.filesScreen(""); settle(a)
        assertTrue(drawLists(a) > 0)
        val entries = Session.entries()
        a.fileScreen(entries.first { it.name == "AndroidManifest.xml" }); settle(a)
        assertTrue(click(root(a), "글로 풀어서 보기")); settle(a)
        assertTrue(texts(a).any { it.contains("<manifest") })
        a.popTo(base)
        a.fileScreen(entries.first { it.name == "resources.arsc" }); settle(a)
        a.fileScreen(entries.first { it.name.endsWith(".dex") }); settle(a)
        entries.firstOrNull { it.name.endsWith(".png") }?.let { a.fileScreen(it); settle(a) }
        a.popTo(base)
        a.changesScreen(); settle(a)
        assertTrue(texts(a).any { it == DexKit.pretty(edit.type) })
        a.popTo(base)

        // 빌드 → 결과 화면, 서명 확인
        assertTrue(texts(a).contains("고친 곳 1개"))
        assertTrue(click(root(a), "다시 묶고 서명하기")); settle(a)
        assertTrue(texts(a).toString(), texts(a).contains("설치"))
        val out = p.built()
        assertEquals(1, out.size)
        assertEquals(Session.signer().fingerprint(), Signer.verify(out[0], 26))
        assertEquals(1, DexKit.search(DexKit.load(out[0]), setOf(0x2aL), null, limit = 100000).count { it.type == edit.type })
    }
}
