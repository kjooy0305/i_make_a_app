package com.kjooy0305.apkedit.core

import java.io.File

/** 실제 큰 앱으로 가져오기 → 전 클래스 변환 → 검색 → 한 곳 고쳐 빌드까지 돌려 본다 (수동 실행용). */
fun main(args: Array<String>) {
    val src = File(args[0])
    val work = File(args[1]).apply { deleteRecursively(); mkdirs() }
    val t0 = System.currentTimeMillis()
    fun lap(s: String) = println("[${System.currentTimeMillis() - t0}ms, heap ${(Runtime.getRuntime().totalMemory() - Runtime.getRuntime().freeMemory()) shr 20}MB] $s")
    val p = Project.create(File(work, "projects"), src.name)
    val incoming = File(p.srcDir, "incoming.tmp"); src.copyTo(incoming)
    Importer.arrange(p, incoming)
    lap("imported pkg=${p.pkg} ver=${p.version} minSdk=${p.minSdk} base=${p.base.length() shr 20}MB splits=${p.splits.size}")
    ApkRes(p.base).use { r -> lap("info=${r.info()} manifest chars=${r.decodeXml("AndroidManifest.xml").length}") }
    val dexes = DexKit.load(p.base)
    lap("dex=${dexes.keys} classes=${dexes.values.sumOf { it.classes.size }}")
    var ok = 0; var bad = 0; var firstBad: String? = null
    var edited = false
    for ((dn, dex) in dexes) for (c in dex.classes) {
        try {
            val text = DexKit.disassemble(c, dex.opcodes.api)
            DexKit.assemble(SmaliText.join(SmaliText.split(text).map { it.text }), dex.opcodes)
            ok++
            if (!edited && dn == dexes.keys.first()) {
                val line = text.split("\n").firstOrNull { SmaliText.literalOf(it)?.constFamily == true && SmaliText.literalOf(it)?.wide == false }
                if (line != null) { p.saveSmali(dn, c.type, text.replaceFirst(line, SmaliText.rewrite(line, 0x1234567))); edited = true; println("edit ${c.type}: ${line.trim()}") }
            }
        } catch (e: Exception) { bad++; if (firstBad == null) firstBad = c.type + ": " + e.message?.take(300) }
    }
    lap("roundtrip ok=$ok bad=$bad first=$firstBad")
    val hits = DexKit.search(dexes, DexKit.numberForms("100"), null, limit = 100000)
    lap("search 100 → ${hits.size} hits")
    val out = p.build(Signer.loadOrCreate(File(work, "keys"))) { lap(it) }
    lap("built ${out.map { it.name + "=" + (it.length() shr 10) + "KB" }}")
    val found = DexKit.search(DexKit.load(out[0]), setOf(0x1234567L), null)
    lap("marker hits in output: ${found.size} ${found.firstOrNull()}")
}
