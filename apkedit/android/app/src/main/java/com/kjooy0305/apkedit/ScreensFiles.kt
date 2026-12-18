package com.kjooy0305.apkedit

import android.graphics.BitmapFactory
import android.graphics.Typeface
import android.view.Gravity
import android.widget.ImageView
import com.kjooy0305.apkedit.core.ApkRes
import com.kjooy0305.apkedit.core.DexKit
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction

private sealed class FileItem {
    class Dir(val name: String, val prefix: String, val count: Int) : FileItem()
    class F(val e: Entry) : FileItem()
}

fun MainActivity.filesScreen(prefix: String) {
    work("파일 목록을 읽는 중…", job = { _ -> Session.entries() }) { all ->
        val p = Session.p
        var query = ""
        val rows = Rows<FileItem> { it, v ->
            when (it) {
                is FileItem.Dir -> v.set("📁  " + it.name, null, it.count.toString())
                is FileItem.F -> {
                    val edited = p.fileEdit(it.e.name).exists()
                    val shown = if (query.isEmpty()) it.e.name.substring(prefix.length) else it.e.name
                    v.set(shown, sizeText(it.e.size) + (if (it.e.stored) " · 압축 안 함" else ""), if (edited) "바꿈" else null, tailColor = RED)
                }
            }
        }

        fun fill() {
            val items = ArrayList<FileItem>()
            val q = query.trim().lowercase()
            if (q.isNotEmpty()) {
                all.asSequence().filter { it.name.startsWith(prefix) && it.name.lowercase().contains(q) }.take(300).forEach { items.add(FileItem.F(it)) }
            } else {
                val dirs = LinkedHashMap<String, Int>()
                val files = ArrayList<Entry>()
                for (e in all) {
                    if (!e.name.startsWith(prefix)) continue
                    val rest = e.name.substring(prefix.length)
                    val slash = rest.indexOf('/')
                    if (slash >= 0) dirs.merge(rest.substring(0, slash), 1, Int::plus) else files.add(e)
                }
                dirs.forEach { (n, c) -> items.add(FileItem.Dir(n, "$prefix$n/", c)) }
                files.forEach { items.add(FileItem.F(it)) }
            }
            rows.items = items
        }

        val list = rowList(rows, onClick = { it ->
            when (it) {
                is FileItem.Dir -> filesScreen(it.prefix)
                is FileItem.F -> fileScreen(it.e)
            }
        })
        val root = column().apply {
            layoutParams = lp(MATCH, MATCH)
            addView(column().apply {
                setPadding(dp(18), 0, dp(18), dp(4))
                addView(edit("파일 이름 검색", "").apply { onText { query = it; fill() } })
            })
            addView(list, lp(MATCH, 0, 1f))
        }
        push(if (prefix.isEmpty()) "파일" else prefix.trimEnd('/'), root) { fill() }
    }
}

private fun isText(b: ByteArray): Boolean {
    if (b.isEmpty()) return true
    if (b.any { it == 0.toByte() }) return false
    return try {
        Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(b)); true
    } catch (_: Exception) { false }
}

private fun hexDump(b: ByteArray, max: Int = 1024): String {
    val sb = StringBuilder()
    var i = 0
    val n = minOf(b.size, max)
    while (i < n) {
        sb.append("%06x  ".format(i))
        val end = minOf(i + 8, n)
        for (j in i until end) sb.append("%02x ".format(b[j]))
        for (j in end until i + 8) sb.append("   ")
        sb.append(' ')
        for (j in i until end) { val c = b[j].toInt() and 0xFF; sb.append(if (c in 32..126) c.toChar() else '.') }
        sb.append('\n')
        i += 8
    }
    if (b.size > max) sb.append("…")
    return sb.toString()
}

private val IMAGE = setOf("png", "jpg", "jpeg", "webp", "gif", "bmp")
private const val PREVIEW_MAX = 1 shl 20

fun MainActivity.fileScreen(e: Entry) {
    val p = Session.p
    val name = e.name
    val ext = name.substringAfterLast('.', "").lowercase()
    pushDynamic(name.substringAfterLast('/')) {
        val editFile = p.fileEdit(name)
        val edited = editFile.exists()
        val size = if (edited) editFile.length() else e.size
        page {
            addView(small(name))
            addView(small(sizeText(size) + (if (e.stored) " · 압축 안 함" else "") + (if (edited) " · 바꾼 파일" else ""), if (edited) RED else GRAY))
            addView(row().apply {
                setPadding(0, dp(6), 0, dp(2))
                addView(chip("꺼내기") {
                    createDoc(name.substringAfterLast('/')) { uri ->
                        work("저장하는 중…", job = { _ -> contentResolver.openOutputStream(uri)!!.use { it.write(Session.read(name)) } }) { toast("저장했습니다") }
                    }
                })
                addView(chip("다른 파일로 바꾸기") {
                    openDoc(arrayOf("*/*")) { uri ->
                        work("바꾸는 중…", job = { _ ->
                            editFile.parentFile?.mkdirs()
                            contentResolver.openInputStream(uri)!!.use { i -> editFile.outputStream().use { i.copyTo(it, 1 shl 16) } }
                            p.invalidate()
                        }) { toast("바꿨습니다"); refresh() }
                    }
                })
                if (edited) addView(chip("되돌리기") { confirm("되돌리기", "원본 파일로 되돌릴까요?", "되돌리기") { p.revertFile(name); refresh() } })
            })
            addView(divider())
            if (DexKit.isDexName(name)) {
                addView(body("앱의 코드 파일입니다. 내용은 앞 화면의 '코드 보기'나 '값 찾기'에서 보고 고칩니다."))
                return@page
            }
            if (size > PREVIEW_MAX) {
                addView(body("커서 미리 보지 않습니다. 꺼내거나 다른 파일로 바꿀 수 있습니다."))
                return@page
            }
            val bytes = try { Session.read(name, PREVIEW_MAX) } catch (t: Throwable) { addView(body("읽지 못했습니다: ${t.message}")); return@page }
            if (ext in IMAGE) {
                val bmp = try { BitmapFactory.decodeByteArray(bytes, 0, bytes.size) } catch (_: Throwable) { null }
                if (bmp != null) {
                    addView(small("${bmp.width} × ${bmp.height}"))
                    addView(ImageView(context).apply {
                        setImageBitmap(bmp); adjustViewBounds = true; setBackgroundColor(0xFFEEEEEE.toInt())
                    }, lp().apply { gravity = Gravity.CENTER_HORIZONTAL; topMargin = dp(6) })
                    return@page
                }
            }
            if (ApkRes.isBinaryXml(bytes)) {
                addView(body("안드로이드 바이너리 XML 입니다."))
                if (!edited) addView(outline("글로 풀어서 보기") { xmlScreen(name) })
                return@page
            }
            if (isText(bytes)) {
                val box = edit("", String(bytes, Charsets.UTF_8), multiline = true).apply { typeface = Typeface.MONOSPACE; textSize = 13f }
                addView(box)
                addView(button("저장") {
                    p.saveFile(name, box.text.toString().toByteArray(Charsets.UTF_8))
                    hideKeyboard(); toast("저장했습니다"); refresh()
                })
                return@page
            }
            addView(small("글자가 아닌 파일입니다. 앞부분:"))
            addView(mono(hexDump(bytes), 11.5f))
        }
    }
}
