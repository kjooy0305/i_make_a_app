package com.kjooy0305.apkedit

import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile
import com.kjooy0305.apkedit.core.ApkRes
import com.kjooy0305.apkedit.core.DexKit
import com.kjooy0305.apkedit.core.Project
import com.kjooy0305.apkedit.core.Signer
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipFile

data class TypeRef(val dex: String, val type: String)
data class Entry(val name: String, val size: Long, val stored: Boolean)

/** 지금 열어 둔 프로젝트와 읽어 둔 것들 */
object Session {
    lateinit var root: File
    lateinit var keyDir: File
    var project: Project? = null
        private set
    private var dexes: LinkedHashMap<String, DexBackedDexFile>? = null
    private var typeList: List<TypeRef>? = null
    private var res: ApkRes? = null
    private var entryList: List<Entry>? = null

    val p: Project get() = project!!

    fun open(p: Project) { close(); project = p }

    fun close() {
        res?.close()
        res = null; dexes = null; typeList = null; entryList = null; project = null
    }

    val codeLoaded: Boolean get() = dexes != null

    /** 메모리를 아끼려고 리소스 표를 내려놓는다 (다음에 필요하면 다시 읽는다) */
    @Synchronized fun dropRes() { res?.close(); res = null }

    @Synchronized fun dexes(): LinkedHashMap<String, DexBackedDexFile> = dexes ?: DexKit.load(p.base).also { dexes = it }

    @Synchronized fun types(): List<TypeRef> = typeList ?: dexes().flatMap { (n, d) -> d.classes.map { TypeRef(n, it.type) } }
        .sortedBy { it.type }.also { typeList = it }

    fun original(ref: TypeRef): String {
        val dex = dexes()[ref.dex] ?: throw IllegalStateException("${ref.dex} 없음")
        val cls = DexKit.find(dex, ref.type) ?: throw IllegalStateException("클래스를 찾지 못했습니다")
        return DexKit.disassemble(cls, dex.opcodes.api)
    }

    fun smali(ref: TypeRef): String = p.editedSmali(ref.dex, ref.type) ?: original(ref)

    @Synchronized fun res(): ApkRes = res ?: ApkRes(p.base).also { res = it }

    @Synchronized fun entries(): List<Entry> = entryList ?: ZipFile(p.base).use { zf ->
        zf.entries().asSequence().filter { !it.isDirectory }.map { Entry(it.name, it.size, it.method == ZipEntry.STORED) }.sortedBy { it.name }.toList()
    }.also { entryList = it }

    /** 바꿔 둔 파일이 있으면 그것, 없으면 원본 항목 */
    fun read(name: String, max: Int = Int.MAX_VALUE): ByteArray {
        val e = p.fileEdit(name)
        if (e.exists()) return e.inputStream().use { it.readNBytesCompat(max) }
        return ZipFile(p.base).use { zf -> zf.getInputStream(zf.getEntry(name)).use { it.readNBytesCompat(max) } }
    }

    fun signer(): Signer = Signer.loadOrCreate(keyDir)
}

fun java.io.InputStream.readNBytesCompat(max: Int): ByteArray {
    val out = java.io.ByteArrayOutputStream()
    val buf = ByteArray(1 shl 15)
    while (out.size() < max) {
        val n = read(buf, 0, minOf(buf.size, max - out.size()))
        if (n < 0) break
        out.write(buf, 0, n)
    }
    return out.toByteArray()
}
