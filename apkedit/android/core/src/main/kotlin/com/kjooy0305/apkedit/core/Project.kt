package com.kjooy0305.apkedit.core

import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile
import com.android.tools.smali.dexlib2.iface.ClassDef
import java.io.File
import java.security.MessageDigest
import java.util.Properties

/**
 * 고치는 중인 앱 하나.
 *  src/    원본 APK (base.apk + 분할 APK)
 *  smali/  <dex 이름>/<해시>.smali  고친 클래스
 *  files/  <APK 안 경로>            바꾼 파일
 *  out/    서명까지 끝난 결과물
 */
class Project(val dir: File) {
    private val metaFile = File(dir, "meta.properties")
    private val meta = Properties().apply { if (metaFile.exists()) metaFile.inputStream().use { load(it) } }
    val srcDir = File(dir, "src")
    val smaliDir = File(dir, "smali")
    val filesDir = File(dir, "files")
    val outDir = File(dir, "out")

    var label: String
        get() = meta.getProperty("label", dir.name)
        set(v) { meta.setProperty("label", v); save() }
    var pkg: String
        get() = meta.getProperty("pkg", "")
        set(v) { meta.setProperty("pkg", v); save() }
    var version: String
        get() = meta.getProperty("version", "")
        set(v) { meta.setProperty("version", v); save() }
    var minSdk: Int?
        get() = meta.getProperty("minSdk")?.toIntOrNull()
        set(v) { if (v == null) meta.remove("minSdk") else meta.setProperty("minSdk", v.toString()); save() }
    val created: Long get() = meta.getProperty("created", "0").toLong()

    private fun save() {
        dir.mkdirs()
        metaFile.outputStream().use { meta.store(it, null) }
    }

    val base: File get() = File(srcDir, "base.apk")
    val splits: List<File> get() = srcDir.listFiles { f -> f.name.endsWith(".apk") && f.name != "base.apk" }?.sortedBy { it.name } ?: emptyList()

    data class ClassEdit(val dex: String, val type: String, val file: File)

    private fun smaliFile(dex: String, type: String): File {
        val h = MessageDigest.getInstance("SHA-1").digest(type.toByteArray()).joinToString("") { "%02x".format(it) }
        return File(File(smaliDir, dex), "$h.smali")
    }

    fun editedSmali(dex: String, type: String): String? = smaliFile(dex, type).takeIf { it.exists() }?.let { body(it) }

    /** 고친 smali 를 저장한다. 첫 줄에 원래 타입을 적어 둔다. */
    fun saveSmali(dex: String, type: String, text: String) {
        val f = smaliFile(dex, type)
        f.parentFile.mkdirs()
        f.writeText("#orig $type\n$text")
        invalidate()
    }

    /** 고친 내용이 달라졌으니 예전 결과물은 버린다. */
    fun invalidate() { outDir.deleteRecursively() }

    fun revertSmali(dex: String, type: String) { smaliFile(dex, type).delete(); invalidate() }

    fun classEdits(): List<ClassEdit> {
        val out = ArrayList<ClassEdit>()
        smaliDir.listFiles()?.sortedBy { it.name }?.forEach { d ->
            d.listFiles()?.forEach { f ->
                val first = f.useLines { it.firstOrNull() } ?: return@forEach
                if (first.startsWith("#orig ")) out.add(ClassEdit(d.name, first.removePrefix("#orig ").trim(), f))
            }
        }
        return out.sortedBy { it.type }
    }

    private fun body(f: File): String = f.readText().substringAfter('\n')

    fun readEdit(e: ClassEdit): String = body(e.file)

    fun fileEdit(path: String): File = File(filesDir, path)

    fun saveFile(path: String, data: ByteArray) {
        val f = fileEdit(path)
        f.parentFile.mkdirs()
        f.writeBytes(data)
        invalidate()
    }

    fun revertFile(path: String) { fileEdit(path).delete(); invalidate() }

    fun fileEdits(): List<String> {
        if (!filesDir.exists()) return emptyList()
        val root = filesDir.toPath()
        return filesDir.walkTopDown().filter { it.isFile }.map { root.relativize(it.toPath()).toString().replace(File.separatorChar, '/') }.sorted().toList()
    }

    fun changeCount() = classEdits().size + fileEdits().size

    /**
     * 고친 것을 반영해 다시 묶고 서명한다. 결과 APK 목록(base 가 첫째)을 돌려준다.
     * 분할 APK 는 같은 키로 서명만 다시 한다. loaded 는 이미 읽어 둔 DEX (없으면 새로 읽는다).
     */
    fun build(signer: Signer, loaded: Map<String, DexBackedDexFile>? = null, step: (String) -> Unit = {}): List<File> {
        outDir.deleteRecursively()
        outDir.mkdirs()
        val replace = LinkedHashMap<String, Repack.Src>()
        val edits = classEdits().groupBy { it.dex }
        if (edits.isNotEmpty()) {
            val dexes = loaded ?: DexKit.load(base)
            for ((dexName, list) in edits) {
                val dex: DexBackedDexFile = dexes[dexName] ?: throw IllegalStateException("$dexName 이 원본에 없습니다")
                step("$dexName 조립 (${list.size}개 클래스)")
                val replaced = LinkedHashMap<String, ClassDef>()
                for (e in list) {
                    try {
                        replaced[e.type] = DexKit.assemble(readEdit(e), dex.opcodes)
                    } catch (er: SmaliError) {
                        throw SmaliError(listOf("${DexKit.pretty(e.type)} 조립 실패") + er.messages)
                    }
                }
                replace[dexName] = Repack.Bytes(DexKit.rebuild(dex, replaced))
            }
        }
        for (p in fileEdits()) replace[p] = Repack.FromFile(fileEdit(p))

        val out = ArrayList<File>()
        val tmp = File(outDir, "unsigned.tmp")
        step("다시 묶는 중")
        Repack.repack(base, tmp, replace)
        step("서명하는 중")
        val signedBase = File(outDir, "base.apk")
        signer.sign(tmp, signedBase, minSdk)
        tmp.delete()
        out.add(signedBase)
        for (s in splits) {
            step("${s.name} 서명하는 중")
            val o = File(outDir, s.name)
            signer.sign(s, o, minSdk)
            out.add(o)
        }
        step("서명 확인 중")
        for (f in out) Signer.verify(f, minSdk)
        return out
    }

    fun built(): List<File> {
        val b = File(outDir, "base.apk")
        if (!b.exists()) return emptyList()
        return listOf(b) + (outDir.listFiles { f -> f.name.endsWith(".apk") && f.name != "base.apk" }?.sortedBy { it.name } ?: emptyList())
    }

    companion object {
        /** 새 프로젝트 폴더를 만든다. APK 복사는 호출한 쪽이 src/ 에 한다. */
        fun create(root: File, label: String): Project {
            val id = "p" + System.currentTimeMillis()
            val p = Project(File(root, id))
            p.srcDir.mkdirs()
            p.meta.setProperty("created", System.currentTimeMillis().toString())
            p.label = label
            return p
        }

        fun list(root: File): List<Project> =
            root.listFiles { f -> f.isDirectory && File(f, "meta.properties").exists() }?.map { Project(it) }?.sortedByDescending { it.created } ?: emptyList()
    }
}
