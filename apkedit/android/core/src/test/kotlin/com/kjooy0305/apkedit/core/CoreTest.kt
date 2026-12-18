package com.kjooy0305.apkedit.core

import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile
import com.android.tools.smali.dexlib2.iface.instruction.WideLiteralInstruction
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.util.zip.ZipEntry
import java.util.zip.ZipFile

class CoreTest {
    private fun tmpDir(): File = Files.createTempDirectory("apkedit").toFile()

    private fun sample(dir: File): File {
        val f = File(dir, "sample.apk")
        javaClass.getResourceAsStream("/sample.apk")!!.use { i -> f.outputStream().use { i.copyTo(it) } }
        return f
    }

    private val demo = """
        .class public Lt/Demo;
        .super Ljava/lang/Object;

        .field public static final MAX:I = 0x64

        .method public static hp()I
            .registers 1
            const/16 v0, 0x64
            return v0
        .end method

        .method public static rate()F
            .registers 1
            const v0, 0x3fc00000    # 1.5f
            return v0
        .end method

        .method public static big()J
            .registers 2
            const-wide/16 v0, 0x64
            return-wide v0
        .end method

        .method public static add(I)I
            .registers 2
            add-int/lit8 v0, p0, 0xa
            return v0
        .end method
    """.trimIndent() + "\n"

    @Test fun roundTripEveryClass() {
        val dir = tmpDir()
        val dexes = DexKit.load(sample(dir))
        assertTrue(dexes.isNotEmpty())
        var n = 0
        for ((_, dex) in dexes) {
            val replaced = HashMap<String, com.android.tools.smali.dexlib2.iface.ClassDef>()
            for (c in dex.classes) {
                val text = DexKit.disassemble(c, dex.opcodes.api)
                val joined = SmaliText.join(SmaliText.split(text).map { it.text })
                val back = DexKit.assemble(joined, dex.opcodes)
                assertEquals(c.type, back.type)
                assertEquals(c.methods.count(), back.methods.count())
                assertEquals(c.fields.count(), back.fields.count())
                replaced[c.type] = back
                n++
            }
            val bytes = DexKit.rebuild(dex, replaced)
            assertEquals(dex.classes.size, DexBackedDexFile(null, bytes).classes.size)
        }
        assertTrue("classes=$n", n > 20)
    }

    @Test fun assembleErrorHasMessage() {
        try {
            DexKit.assemble(demo.replace("const/16 v0, 0x64", "const/16 v0, oops"), com.android.tools.smali.dexlib2.Opcodes.forApi(26))
            fail("should fail")
        } catch (e: SmaliError) {
            assertTrue(e.messages.toString(), e.messages.isNotEmpty() && e.messages.any { it.contains("[") })
        }
        try {
            // const/4 는 -8~7 만 된다 → 조립 단계 오류
            DexKit.assemble(demo.replace("const/16 v0, 0x64", "const/4 v0, 0x64"), com.android.tools.smali.dexlib2.Opcodes.forApi(26))
            fail("should fail")
        } catch (e: SmaliError) {
            assertTrue(e.messages.isNotEmpty())
        }
    }

    @Test fun splitFindsMethods() {
        val chunks = SmaliText.split(demo)
        assertEquals(5, chunks.size)
        assertEquals(null, chunks[0].method)
        assertEquals("hp()I", chunks[1].method)
        assertEquals("add(I)I", chunks[4].method)
        assertTrue(chunks[0].text.contains(".field"))
        assertEquals(listOf(2), SmaliText.literalLines(chunks[1].text, setOf(100L)))
        assertEquals(listOf(3), SmaliText.fieldLines(chunks[0].text, setOf(100L)))
        assertEquals(listOf(0), SmaliText.fieldLines(".field static R:F = 1.5f", DexKit.numberForms("1.5")))
    }

    @Test fun rewriteLiterals() {
        assertEquals("    const v0, 0x1869f", SmaliText.rewrite("    const/16 v0, 0x64", 99999))
        assertEquals("    const v0, -0x1", SmaliText.rewrite("    const/4 v0, 0x1", -1))
        assertEquals("    const-wide v0, 0x174876e800L", SmaliText.rewrite("    const-wide/16 v0, 0x64", 100000000000L))
        assertEquals("    add-int/lit8 v0, p0, 0x14", SmaliText.rewrite("    add-int/lit8 v0, p0, 0xa", 20))
        assertEquals("    add-int/lit16 v0, p0, 0x3e8", SmaliText.rewrite("    add-int/lit8 v0, p0, 0xa", 1000))
        try { SmaliText.rewrite("    shl-int/lit8 v0, p0, 0x2", 1000); fail() } catch (_: SmaliText.EditError) {}
        try { SmaliText.rewrite("    return v0", 1); fail() } catch (_: SmaliText.EditError) {}
        // 실수
        val lit = SmaliText.literalOf("    const v0, 0x3fc00000    # 1.5f")!!
        assertTrue(lit.floatHint)
        assertEquals("1.5", SmaliText.show(lit, true))
        val bits = SmaliText.toBits("2.5", wide = false, asFloat = true)
        assertEquals("    const v0, 0x40200000", SmaliText.rewrite("    const v0, 0x3fc00000    # 1.5f", bits))
        assertEquals(null, SmaliText.literalOf("    const-string v0, \"100\""))
        assertEquals(-1L, SmaliText.literalOf("    const v0, 0xffffffff")!!.value)
        assertTrue(DexKit.numberForms("1.5").contains(0x3fc00000L))
        assertTrue(DexKit.numberForms("100").contains(100L))
    }

    @Test fun rewrittenSmaliAssembles() {
        val op = com.android.tools.smali.dexlib2.Opcodes.forApi(26)
        val chunks = SmaliText.split(demo).map { it.text }.toMutableList()
        for (i in chunks.indices) {
            chunks[i] = chunks[i].split("\n").joinToString("\n") { l ->
                if (SmaliText.literalOf(l) != null) SmaliText.rewrite(l, 12345) else l
            }
        }
        val cls = DexKit.assemble(SmaliText.join(chunks), op)
        val lits = cls.methods.flatMap { m -> m.implementation!!.instructions.filterIsInstance<WideLiteralInstruction>().map { it.wideLiteral } }
        assertEquals(listOf(12345L, 12345L, 12345L, 12345L), lits)
    }

    @Test fun searchFindsNumbersAndStrings() {
        val op = com.android.tools.smali.dexlib2.Opcodes.forApi(26)
        val cls = DexKit.assemble(demo.replace("return v0\n.end method\n\n.method public static rate", "const-string v0, \"Hello World\"\n    const/4 v0, 0x0\n    return v0\n.end method\n\n.method public static rate"), op)
        val pool = com.android.tools.smali.dexlib2.writer.pool.DexPool(op)
        pool.internClass(cls)
        val ds = com.android.tools.smali.dexlib2.writer.io.MemoryDataStore()
        pool.writeTo(ds)
        val dexes = mapOf("classes.dex" to DexBackedDexFile(op, ds.data))
        val h = DexKit.search(dexes, DexKit.numberForms("100"), null)
        assertEquals(setOf("", "hp()I", "big()J"), h.map { it.method }.toSet())
        val f = DexKit.search(dexes, DexKit.numberForms("1.5"), null)
        assertEquals(listOf("rate()F"), f.map { it.method })
        val s = DexKit.search(dexes, null, "hello")
        assertEquals(listOf("hp()I"), s.map { it.method })
    }

    @Test fun signerMakesValidCertificate() {
        val dir = tmpDir()
        val a = Signer.loadOrCreate(dir)
        a.cert.checkValidity()
        a.cert.verify(a.cert.publicKey)
        assertEquals(a.cert.subjectX500Principal, a.cert.issuerX500Principal)
        val b = Signer.loadOrCreate(dir)
        assertEquals(a.fingerprint(), b.fingerprint())
    }

    @Test fun manifestDecodes() {
        val dir = tmpDir()
        ApkRes(sample(dir)).use { r ->
            val info = r.info()
            assertEquals("com.kjooy0305.notictl", info.pkg)
            assertEquals("1.0.0", info.versionName)
            assertEquals(26, info.minSdk)
            val xml = r.decodeXml("AndroidManifest.xml")
            assertTrue(xml, xml.contains("<manifest") && xml.contains("android.permission.POST_NOTIFICATIONS"))
            assertTrue(xml, xml.contains("android:name"))
        }
    }

    @Test fun fullEditBuildSignCycle() {
        val dir = tmpDir()
        val apk = sample(dir)
        val p = Project.create(File(dir, "projects"), "sample")
        apk.copyTo(p.base)
        p.minSdk = 26

        // 숫자 상수가 있는 메서드를 하나 골라 값을 바꾼다
        val dexes = DexKit.load(p.base)
        val marker = 0x1234567L
        var target: Hit? = null
        var before = 0L
        outer@ for ((dn, dex) in dexes) for (c in dex.classes) {
            val text = DexKit.disassemble(c, dex.opcodes.api)
            for (ch in SmaliText.split(text)) {
                if (ch.method == null) continue
                val line = ch.text.split("\n").firstOrNull { SmaliText.literalOf(it)?.constFamily == true && !SmaliText.literalOf(it)!!.wide } ?: continue
                before = SmaliText.literalOf(line)!!.value
                val chunks = SmaliText.split(text).map { x ->
                    if (x.method == ch.method) x.text.replaceFirst(line, SmaliText.rewrite(line, marker)) else x.text
                }
                p.saveSmali(dn, c.type, SmaliText.join(chunks))
                target = Hit(dn, c.type, ch.method!!, "")
                break@outer
            }
        }
        assertNotNull(target)
        assertNotEquals(marker, before)
        // 파일도 하나 바꾼다
        p.saveFile("assets/note.txt", "hello".toByteArray())
        assertEquals(2, p.changeCount())
        assertTrue(p.editedSmali(target!!.dex, target!!.type)!!.startsWith(".class"))
        assertEquals(1, p.classEdits().size)
        assertEquals(listOf("assets/note.txt"), p.fileEdits())

        val signer = Signer.loadOrCreate(File(dir, "keys"))
        val steps = ArrayList<String>()
        val out = p.build(signer) { steps.add(it) }
        assertTrue(steps.any { it.contains("서명") })
        assertEquals(1, out.size)
        assertEquals(signer.fingerprint(), Signer.verify(out[0], 26))
        assertNotEquals(signer.fingerprint(), Signer.verify(apk, 26))

        // 결과물에서 바뀐 값이 보여야 한다
        val t = target!!
        val hits = DexKit.search(DexKit.load(out[0]), setOf(marker), null)
        assertEquals(listOf(t.type to t.method), hits.map { it.type to it.method })
        assertTrue(DexKit.search(DexKit.load(apk), setOf(marker), null).isEmpty())

        ZipFile(apk).use { a -> ZipFile(out[0]).use { b ->
            assertEquals("hello", b.getInputStream(b.getEntry("assets/note.txt")).readBytes().toString(Charsets.UTF_8))
            // 손대지 않은 항목은 내용과 압축 방식이 같아야 한다
            var same = 0
            for (e in a.entries()) {
                if (Repack.isSignatureFile(e.name) || e.name == t.dex) continue
                val o = b.getEntry(e.name)
                assertNotNull(e.name, o)
                assertEquals(e.name, e.method, o.method)
                assertEquals(e.name, e.crc, o.crc)
                same++
            }
            assertTrue(same > 5)
            val arsc = b.getEntry("resources.arsc")
            assertEquals(ZipEntry.STORED, arsc.method)
        } }
        // 저장 정렬: 압축 안 한 항목의 데이터 시작 위치가 4의 배수
        assertTrue(storedOffsets(out[0]).all { it % 4 == 0L })

        // 되돌리면 바뀐 것이 없어진다
        p.revertSmali(t.dex, t.type); p.revertFile("assets/note.txt")
        assertEquals(0, p.changeCount())
        assertFalse(Project.list(File(dir, "projects")).isEmpty())
    }

    @Test fun importsSingleApkAndBundle() {
        val dir = tmpDir()
        val apk = sample(dir)
        val root = File(dir, "projects")
        val a = Project.create(root, "one")
        val inA = File(a.srcDir, "incoming.tmp"); apk.copyTo(inA)
        Importer.arrange(a, inA)
        assertTrue(a.base.exists()); assertFalse(inA.exists())
        assertEquals("com.kjooy0305.notictl", a.pkg); assertEquals(26, a.minSdk)

        Thread.sleep(5)
        val b = Project.create(root, "bundle")
        val inB = File(b.srcDir, "incoming.tmp")
        java.util.zip.ZipOutputStream(inB.outputStream()).use { z ->
            z.putNextEntry(ZipEntry("icon.png")); z.write(byteArrayOf(1, 2, 3)); z.closeEntry()
            z.putNextEntry(ZipEntry("com.kjooy0305.notictl.apk")); z.write(apk.readBytes()); z.closeEntry()
        }
        Importer.arrange(b, inB)
        assertTrue(b.base.exists()); assertTrue(b.splits.isEmpty())
        assertEquals("1.0.0", b.version)

        val c = Project.create(root, "bad")
        val inC = File(c.srcDir, "incoming.tmp")
        java.util.zip.ZipOutputStream(inC.outputStream()).use { z -> z.putNextEntry(ZipEntry("a.txt")); z.write(1); z.closeEntry() }
        try { Importer.arrange(c, inC); fail() } catch (_: Importer.NotApk) {}
    }

    /** 압축 안 한 항목들의 데이터 시작 위치 */
    private fun storedOffsets(apk: File): List<Long> {
        val raf = java.io.RandomAccessFile(apk, "r")
        val out = ArrayList<Long>()
        raf.use {
            val len = it.length()
            var eocd = len - 22
            while (eocd >= 0) { it.seek(eocd); if (Integer.reverseBytes(it.readInt()) == 0x06054b50) break; eocd-- }
            it.seek(eocd + 10); val count = java.lang.Short.reverseBytes(it.readShort()).toInt() and 0xFFFF
            it.seek(eocd + 16); var pos = Integer.reverseBytes(it.readInt()).toLong() and 0xFFFFFFFFL
            repeat(count) { _ ->
                it.seek(pos + 10); val method = java.lang.Short.reverseBytes(it.readShort()).toInt()
                it.seek(pos + 28)
                val n = java.lang.Short.reverseBytes(it.readShort()).toInt() and 0xFFFF
                val x = java.lang.Short.reverseBytes(it.readShort()).toInt() and 0xFFFF
                val c = java.lang.Short.reverseBytes(it.readShort()).toInt() and 0xFFFF
                it.seek(pos + 42); val lho = Integer.reverseBytes(it.readInt()).toLong() and 0xFFFFFFFFL
                it.seek(lho + 26)
                val ln = java.lang.Short.reverseBytes(it.readShort()).toInt() and 0xFFFF
                val lx = java.lang.Short.reverseBytes(it.readShort()).toInt() and 0xFFFF
                if (method == 0) out.add(lho + 30 + ln + lx)
                pos += 46 + n + x + c
            }
        }
        return out
    }
}
