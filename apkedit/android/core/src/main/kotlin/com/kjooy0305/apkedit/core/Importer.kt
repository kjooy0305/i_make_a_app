package com.kjooy0305.apkedit.core

import com.reandroid.arsc.chunk.xml.AndroidManifestBlock
import java.io.File
import java.util.zip.ZipFile

/** 가져온 파일(APK 한 개 또는 .apks/.xapk 묶음)을 프로젝트의 src/ 에 풀어 놓는다. */
object Importer {
    class NotApk(msg: String) : Exception(msg)

    /** file 은 src/ 안에 임시 이름으로 복사해 둔 것. 끝나면 base.apk (+분할) 만 남는다. */
    fun arrange(p: Project, file: File) {
        val names = ZipFile(file).use { zf -> zf.entries().asSequence().filter { !it.isDirectory }.map { it.name }.toList() }
        if ("AndroidManifest.xml" in names) {
            if (file != p.base) { p.base.delete(); if (!file.renameTo(p.base)) { file.copyTo(p.base, true); file.delete() } }
        } else {
            val apks = names.filter { it.endsWith(".apk", true) }
            if (apks.isEmpty()) throw NotApk("APK 가 아닙니다 (AndroidManifest.xml 이 없음)")
            val made = ArrayList<File>()
            ZipFile(file).use { zf ->
                for ((i, n) in apks.withIndex()) {
                    val o = File(p.srcDir, "part$i-" + n.substringAfterLast('/').replace(Regex("[^A-Za-z0-9._-]"), "_"))
                    zf.getInputStream(zf.getEntry(n)).use { ins -> o.outputStream().use { ins.copyTo(it) } }
                    made.add(o)
                }
            }
            file.delete()
            val base = made.firstOrNull { !isSplit(it) } ?: throw NotApk("묶음 안에서 본체 APK 를 찾지 못했습니다")
            base.renameTo(p.base)
        }
        fillInfo(p)
    }

    private fun isSplit(apk: File): Boolean = try {
        ZipFile(apk).use { zf ->
            val e = zf.getEntry("AndroidManifest.xml") ?: return true
            zf.getInputStream(e).use { AndroidManifestBlock.load(it).isSplit }
        }
    } catch (_: Exception) { true }

    /** 매니페스트에서 패키지·버전을 읽어 프로젝트에 적는다. */
    fun fillInfo(p: Project) {
        ZipFile(p.base).use { zf ->
            val e = zf.getEntry("AndroidManifest.xml") ?: throw NotApk("AndroidManifest.xml 이 없습니다")
            val m = zf.getInputStream(e).use { AndroidManifestBlock.load(it) }
            p.pkg = m.packageName ?: ""
            p.version = m.versionName ?: ""
            p.minSdk = m.minSdkVersion
        }
    }
}
