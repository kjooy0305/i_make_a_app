package com.kjooy0305.apkedit

import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.provider.Settings
import android.view.View
import android.widget.HorizontalScrollView
import android.widget.ScrollView
import android.widget.TextView
import com.kjooy0305.apkedit.core.DexKit
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** 코드(DEX)를 아직 안 읽었으면 읽고 나서 then 을 부른다. */
fun MainActivity.withCode(then: () -> Unit) {
    if (Session.codeLoaded) then()
    else work("코드를 읽는 중…", job = { _ -> Session.dexes(); Session.types() }) { then() }
}

/** 가로·세로로 밀어 보는 글 */
fun MainActivity.codeView(text: CharSequence): View = ScrollView(this).apply {
    addView(HorizontalScrollView(this@codeView).apply {
        addView(mono(text).apply { setPadding(dp(14), dp(8), dp(14), dp(28)) })
    })
}

fun MainActivity.projectScreen() {
    val p = Session.p
    pushDynamic(p.label) {
        page {
            addView(card().apply {
                addView(TextView(context).apply { text = p.label; textSize = 18f; typeface = Typeface.DEFAULT_BOLD; setTextColor(Color.BLACK) })
                addView(small(p.pkg + "  ·  " + p.version))
                val splits = p.splits
                addView(small("APK " + sizeText(p.base.length()) + (if (splits.isNotEmpty()) "  ·  분할 APK ${splits.size}개" else "")))
                if (Session.codeLoaded) addView(small("코드 파일 ${Session.dexes().size}개  ·  클래스 ${Session.types().size}개"))
            })
            addView(linkRow("값 찾기", "숫자나 글자가 코드 어디에 있는지 찾아서 바꿉니다") { withCode { searchScreen() } })
            addView(linkRow("코드 보기", "패키지 · 클래스를 따라가며 직접 고칩니다") { withCode { classesScreen("") } })
            addView(linkRow("파일 보기", "APK 안의 그림 · 설정 · 자료 파일을 보고 바꿉니다") { filesScreen("") })
            addView(linkRow("매니페스트 보기", "권한 · 화면 목록 (보기 전용)") { xmlScreen("AndroidManifest.xml") })
            addView(divider())
            val n = p.changeCount()
            addView(linkRow("고친 곳 ${n}개", if (n == 0) "아직 고친 것이 없습니다" else "되돌리려면 여기서") { changesScreen() })
            addView(button("다시 묶고 서명하기") {
                if (n == 0) confirm("고친 곳이 없습니다", "그래도 서명만 새로 해서 만들까요?", "만들기") { buildNow() } else buildNow()
            })
            if (p.built().isNotEmpty()) addView(outline("만들어 둔 결과물 보기") { resultScreen() })
        }
    }
}

private fun MainActivity.buildNow() {
    val p = Session.p
    work("준비 중…", job = { say ->
        Session.dropRes()
        p.build(Session.signer(), if (Session.codeLoaded) Session.dexes() else null) { say(it) }
    }) { resultScreen() }
}

fun MainActivity.resultScreen() {
    val p = Session.p
    pushDynamic("결과물", onResume = true) {
        val out = p.built()
        page {
            if (out.isEmpty()) {
                addView(body("결과물이 없습니다. 고친 뒤에는 다시 묶어야 합니다."))
                return@page
            }
            addView(card().apply {
                for (f in out) addView(small(f.name + "  ·  " + sizeText(f.length()), Color.BLACK))
                addView(small("이 기기의 전용 키로 서명했고, 서명 확인까지 통과했습니다."))
            })
            val mine = try { Session.signer().fingerprint() } catch (_: Exception) { "" }
            val installed = Installer.installedFingerprint(this@resultScreen, p.pkg)
            if (installed != null && installed != mine) {
                addView(card(0xFFFFF4F4.toInt()).apply {
                    addView(body("같은 앱이 다른 서명(원본)으로 설치돼 있습니다. 원본을 먼저 삭제해야 설치됩니다."))
                    addView(small("삭제하면 그 앱에 저장된 데이터도 함께 지워집니다.", RED))
                    addView(outline("원본 앱 삭제") {
                        try { startActivity(Intent(Intent.ACTION_DELETE, Uri.parse("package:" + p.pkg))) } catch (e: Exception) { alert("삭제", "삭제 화면을 열지 못했습니다") }
                    })
                })
            } else if (installed != null) {
                addView(small("이미 고친 버전이 설치돼 있습니다. 덮어서 설치됩니다."))
            }
            addView(button("설치") {
                if (!packageManager.canRequestPackageInstalls()) {
                    confirm("설치 권한", "이 앱이 다른 앱을 설치하도록 허용해야 합니다. 설정 화면을 열까요?", "열기") {
                        try { startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName"))) } catch (_: Exception) {}
                    }
                } else work("설치를 준비하는 중…", job = { _ -> Installer.install(this@resultScreen, out) }) { }
            })
            val name = p.pkg.ifEmpty { "app" } + "-mod" + (if (out.size > 1) ".apks" else ".apk")
            addView(outline("파일로 저장 ($name)") {
                createDoc(name) { uri ->
                    work("저장하는 중…", job = { _ -> contentResolver.openOutputStream(uri)!!.use { o -> writeOut(out, o) } }) { toast("저장했습니다") }
                }
            })
            if (out.size > 1) addView(small("분할 APK 가 있어서 .apks 묶음(zip)으로 저장됩니다. 이 앱의 'APK 파일 열기'나 SAI 같은 설치 앱으로 열 수 있습니다."))
        }
    }
}

private fun writeOut(files: List<File>, o: java.io.OutputStream) {
    if (files.size == 1) { files[0].inputStream().use { it.copyTo(o, 1 shl 16) }; return }
    ZipOutputStream(o).use { z ->
        z.setLevel(0)
        for (f in files) {
            z.putNextEntry(ZipEntry(f.name))
            f.inputStream().use { it.copyTo(z, 1 shl 16) }
            z.closeEntry()
        }
    }
}

fun MainActivity.changesScreen() {
    val p = Session.p
    pushDynamic("고친 곳") {
        page {
            val classes = p.classEdits()
            val files = p.fileEdits()
            if (classes.isEmpty() && files.isEmpty()) addView(body("아직 고친 것이 없습니다."))
            if (classes.isNotEmpty()) addView(section("코드"))
            for (e in classes) addView(row().apply {
                setPadding(0, dp(8), 0, dp(8))
                addView(column().apply {
                    layoutParams = lp(0, weight = 1f)
                    addView(body(DexKit.pretty(e.type)))
                    addView(small(e.dex))
                    setOnClickListener { withCode { classScreen(TypeRef(e.dex, e.type)) } }
                })
                addView(chip("되돌리기") { confirm("되돌리기", DexKit.pretty(e.type) + " 을(를) 원본으로 되돌릴까요?", "되돌리기") { p.revertSmali(e.dex, e.type); refresh() } })
            })
            if (files.isNotEmpty()) addView(section("파일"))
            for (f in files) addView(row().apply {
                setPadding(0, dp(8), 0, dp(8))
                addView(body(f).apply { layoutParams = lp(0, weight = 1f) })
                addView(chip("되돌리기") { confirm("되돌리기", "$f 을(를) 원본으로 되돌릴까요?", "되돌리기") { p.revertFile(f); refresh() } })
            })
        }
    }
}

/** 바이너리 XML 을 글로 풀어 보여 준다 (보기 전용) */
fun MainActivity.xmlScreen(path: String) {
    work("푸는 중…", job = { _ -> Session.res().decodeXml(path) }) { xml ->
        val max = 150_000
        val shown = if (xml.length > max) xml.substring(0, max) + "\n\n… (너무 길어서 앞부분만 보여 줍니다. 전체는 '글로 저장'으로 꺼내세요)" else xml
        val root = column().apply {
            layoutParams = lp(MATCH, MATCH)
            addView(row().apply {
                setPadding(dp(18), 0, dp(18), dp(4))
                addView(chip("글로 저장") {
                    createDoc(path.substringAfterLast('/')) { uri ->
                        work("저장하는 중…", job = { _ -> contentResolver.openOutputStream(uri)!!.use { it.write(xml.toByteArray()) } }) { toast("저장했습니다") }
                    }
                })
                addView(small("보기 전용입니다"))
            })
            addView(codeView(shown), lp(MATCH, 0, 1f))
        }
        push(path.substringAfterLast('/'), root)
    }
}
