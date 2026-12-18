package com.kjooy0305.apkedit

import android.app.AlertDialog
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.graphics.drawable.Drawable
import android.net.Uri
import android.provider.Settings
import android.view.Gravity
import android.widget.LinearLayout
import com.kjooy0305.apkedit.core.Importer
import com.kjooy0305.apkedit.core.Project
import com.kjooy0305.apkedit.core.Signer
import java.io.File
import java.util.concurrent.ConcurrentHashMap

private class AppInfo(val ai: ApplicationInfo, val label: String, val system: Boolean)

private sealed class HomeItem {
    class Head(val text: String) : HomeItem()
    class Proj(val p: Project) : HomeItem()
    class App(val a: AppInfo) : HomeItem()
    class Note(val text: String) : HomeItem()
}

private val icons = ConcurrentHashMap<String, Drawable>()

fun MainActivity.homeScreen() {
    var apps: List<AppInfo>? = null
    var query = ""
    var withSystem = false
    val rows = Rows<HomeItem> { it, v ->
        when (it) {
            is HomeItem.Head -> v.set(it.text, header = true)
            is HomeItem.Note -> v.set("", it.text)
            is HomeItem.Proj -> {
                val n = it.p.changeCount()
                v.set(it.p.label, it.p.pkg + "  " + it.p.version, if (n > 0) "고친 곳 $n" else "", icons[it.p.pkg])
            }
            is HomeItem.App -> {
                val pkg = it.a.ai.packageName
                val ic = icons[pkg] ?: try { packageManager.getApplicationIcon(it.a.ai).also { d -> icons[pkg] = d } } catch (_: Exception) { null }
                v.set(it.a.label, pkg, null, ic)
            }
        }
    }

    fun fill() {
        val items = ArrayList<HomeItem>()
        val projects = Project.list(Session.root)
        if (projects.isNotEmpty()) {
            items.add(HomeItem.Head("작업 중"))
            projects.forEach { items.add(HomeItem.Proj(it)) }
        }
        items.add(HomeItem.Head("설치된 앱에서 가져오기"))
        val list = apps
        if (list == null) items.add(HomeItem.Note("앱 목록을 읽는 중…"))
        else {
            val q = query.trim().lowercase()
            val shown = list.filter { (withSystem || !it.system) && (q.isEmpty() || it.label.lowercase().contains(q) || it.ai.packageName.lowercase().contains(q)) }
            if (shown.isEmpty()) items.add(HomeItem.Note("맞는 앱이 없습니다"))
            shown.forEach { items.add(HomeItem.App(it)) }
        }
        rows.items = items
    }

    fun openProject(p: Project) { Session.open(p); projectScreen() }

    fun importApp(a: AppInfo) {
        val files = listOf(a.ai.sourceDir) + (a.ai.splitSourceDirs?.toList() ?: emptyList())
        val total = files.sumOf { File(it).length() }
        confirm(a.label, "이 앱의 설치 파일을 복사해 와서 작업을 시작합니다.\n\n크기 ${sizeText(total)}" +
            (if (files.size > 1) " · 분할 APK ${files.size - 1}개" else ""), "가져오기") {
            work("가져오는 중…", job = { _ ->
                val p = Project.create(Session.root, a.label)
                try {
                    File(files[0]).copyTo(p.base, true)
                    for (s in files.drop(1)) File(s).copyTo(File(p.srcDir, File(s).name), true)
                    Importer.fillInfo(p)
                    p
                } catch (t: Throwable) { p.dir.deleteRecursively(); throw t }
            }) { openProject(it) }
        }
    }

    fun importFile(uri: Uri) {
        val name = displayName(uri)
        work("파일을 읽는 중…", job = { _ ->
            val p = Project.create(Session.root, name.substringBeforeLast('.'))
            try {
                val tmp = File(p.srcDir, "incoming.tmp")
                contentResolver.openInputStream(uri)!!.use { i -> tmp.outputStream().use { i.copyTo(it, 1 shl 16) } }
                Importer.arrange(p, tmp)
                try {
                    val pi = packageManager.getPackageArchiveInfo(p.base.path, 0)
                    val ai = pi?.applicationInfo
                    if (ai != null) {
                        ai.sourceDir = p.base.path; ai.publicSourceDir = p.base.path
                        p.label = packageManager.getApplicationLabel(ai).toString()
                    }
                } catch (_: Exception) {}
                p
            } catch (t: Throwable) { p.dir.deleteRecursively(); throw t }
        }) { openProject(it) }
    }

    val list = rowList(rows, onClick = { it ->
        when (it) {
            is HomeItem.Proj -> openProject(it.p)
            is HomeItem.App -> importApp(it.a)
            else -> {}
        }
    }, onLong = { it ->
        if (it is HomeItem.Proj) confirm(it.p.label, "이 작업을 지울까요? 고친 내용도 함께 지워집니다.", "지우기") {
            it.p.dir.deleteRecursively(); fill()
        }
    })

    val root = column().apply {
        layoutParams = lp(MATCH, MATCH)
        addView(column().apply {
            setPadding(dp(18), dp(2), dp(18), dp(4))
            addView(button("APK 파일 열기 (.apk · .apks · .xapk)") { openDoc(arrayOf("*/*")) { u -> importFile(u) } })
            val search = edit("앱 이름 · 패키지 검색", "")
            search.onText { query = it; fill() }
            addView(search)
            addView(row().apply {
                setPadding(0, dp(4), 0, dp(4))
                addView(chip("시스템 앱 포함", false) { tv -> withSystem = !withSystem; styleChip(tv, withSystem); fill() })
                addView(chip("서명 키", false) { showSignerInfo() })
                addView(chip("알아둘 것", false) { showNotes() })
            })
        })
        addView(list, lp(MATCH, 0, 1f))
    }
    push("APK 편집기", root) { fill() }

    Thread {
        val pm = packageManager
        val loaded = try {
            pm.getInstalledApplications(0).filter { it.packageName != packageName }.map {
                val l = try { pm.getApplicationLabel(it).toString() } catch (_: Exception) { it.packageName }
                AppInfo(it, l, (it.flags and ApplicationInfo.FLAG_SYSTEM) != 0 && pm.getLaunchIntentForPackage(it.packageName) == null)
            }.sortedBy { it.label.lowercase() }
        } catch (_: Exception) { emptyList() }
        main.post { apps = loaded; fill() }
    }.start()
}

private fun MainActivity.showSignerInfo() {
    work("서명 키 확인 중…", job = { _ -> Session.signer().fingerprint() }) { fp ->
        alert("서명 키", "이 기기에서 만든 전용 키로 서명합니다. 고친 앱끼리는 같은 키라서 덮어 설치(업데이트)가 됩니다.\n\n" +
            "앱 데이터를 지우거나 이 앱을 다시 깔면 키가 새로 만들어집니다.\n\nSHA-256\n$fp")
    }
}

private fun MainActivity.showNotes() {
    alert("알아둘 것", "· 고친 앱은 서명이 달라집니다. 원본이 깔려 있으면 원본을 삭제한 뒤에 설치해야 하고, 그때 원본의 데이터는 지워집니다.\n\n" +
        "· 서명을 스스로 검사하는 앱, 코드가 암호화된 앱은 고쳐도 실행되지 않을 수 있습니다.\n\n" +
        "· Unity · Flutter 처럼 본체가 네이티브(.so)인 앱은 숫자가 이 코드 안에 없습니다.\n\n" +
        "· 서버에 저장되는 값은 앱을 고쳐도 바뀌지 않습니다.\n\n" +
        "· 내가 만든 앱, 공개 소스 앱, 혼자 쓰는 용도로만 사용하세요. 남의 앱을 고쳐서 나눠 주면 저작권 침해가 됩니다.")
}
