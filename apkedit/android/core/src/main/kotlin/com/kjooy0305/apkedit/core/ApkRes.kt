package com.kjooy0305.apkedit.core

import com.reandroid.apk.ApkModule
import com.reandroid.arsc.chunk.xml.ResXmlDocument
import java.io.Closeable
import java.io.File

/** APK 의 매니페스트·바이너리 XML 을 사람이 읽는 글로 바꾼다. */
class ApkRes(apk: File) : Closeable {
    private val module: ApkModule = ApkModule.loadApkFile(apk)

    data class Info(val pkg: String, val versionName: String, val versionCode: Int, val minSdk: Int?, val label: String?, val mainActivity: String?)

    fun info(): Info {
        val m = module.androidManifest
        val label = try { m.applicationLabelString } catch (_: Exception) { null }
        return Info(
            m.packageName ?: "?", m.versionName ?: "", m.versionCode ?: 0, m.minSdkVersion,
            label, try { m.mainActivityClassName } catch (_: Exception) { null },
        )
    }

    /** 바이너리 XML 항목(AndroidManifest.xml, res/ 아래 xml)을 글로 */
    fun decodeXml(path: String): String = module.loadResXmlDocument(path).serializeToXml()

    override fun close() { try { module.close() } catch (_: Exception) {} }

    companion object {
        fun isBinaryXml(bytes: ByteArray): Boolean = try { ResXmlDocument.isResXmlBlock(bytes) } catch (_: Exception) { false }
    }
}
