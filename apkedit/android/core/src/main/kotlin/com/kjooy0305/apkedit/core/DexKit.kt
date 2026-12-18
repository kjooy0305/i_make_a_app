package com.kjooy0305.apkedit.core

import com.android.tools.smali.baksmali.Adaptors.ClassDefinition
import com.android.tools.smali.baksmali.BaksmaliOptions
import com.android.tools.smali.baksmali.formatter.BaksmaliWriter
import com.android.tools.smali.dexlib2.Opcodes
import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile
import com.android.tools.smali.dexlib2.iface.ClassDef
import com.android.tools.smali.dexlib2.iface.instruction.ReferenceInstruction
import com.android.tools.smali.dexlib2.iface.instruction.WideLiteralInstruction
import com.android.tools.smali.dexlib2.iface.reference.StringReference
import com.android.tools.smali.dexlib2.iface.value.ByteEncodedValue
import com.android.tools.smali.dexlib2.iface.value.DoubleEncodedValue
import com.android.tools.smali.dexlib2.iface.value.FloatEncodedValue
import com.android.tools.smali.dexlib2.iface.value.IntEncodedValue
import com.android.tools.smali.dexlib2.iface.value.LongEncodedValue
import com.android.tools.smali.dexlib2.iface.value.ShortEncodedValue
import com.android.tools.smali.dexlib2.iface.value.StringEncodedValue
import com.android.tools.smali.dexlib2.writer.builder.DexBuilder
import com.android.tools.smali.dexlib2.writer.io.MemoryDataStore
import com.android.tools.smali.dexlib2.writer.pool.DexPool
import com.android.tools.smali.smali.smaliFlexLexer
import com.android.tools.smali.smali.smaliParser
import com.android.tools.smali.smali.smaliTreeWalker
import org.antlr.runtime.CommonTokenStream
import org.antlr.runtime.TokenStream
import org.antlr.runtime.tree.CommonTree
import org.antlr.runtime.tree.CommonTreeNodeStream
import org.antlr.runtime.tree.TreeNodeStream
import java.io.File
import java.io.StringReader
import java.io.StringWriter
import java.util.zip.ZipFile

/** smali 글이 문법에 맞지 않을 때. messages 에 줄 번호가 들어 있다. */
class SmaliError(val messages: List<String>) : Exception(messages.joinToString("\n"))

/** 검색 결과 한 건. method 가 비어 있으면 필드(클래스 머리)에서 찾은 것. */
data class Hit(val dex: String, val type: String, val method: String, val preview: String)

/** DEX(앱 코드) 읽기·smali 변환·다시 만들기·검색 */
object DexKit {
    private val DEX_NAME = Regex("classes(\\d*)\\.dex")

    fun isDexName(name: String) = DEX_NAME.matches(name)

    /** APK 안의 classes*.dex 를 순서대로 읽는다. */
    fun load(apk: File): LinkedHashMap<String, DexBackedDexFile> {
        val out = LinkedHashMap<String, DexBackedDexFile>()
        ZipFile(apk).use { zf ->
            val names = zf.entries().asSequence().map { it.name }.filter { isDexName(it) }
                .sortedBy { DEX_NAME.matchEntire(it)!!.groupValues[1].toIntOrNull() ?: 1 }.toList()
            for (n in names) {
                val bytes = zf.getInputStream(zf.getEntry(n)).use { it.readBytes() }
                out[n] = DexBackedDexFile(null, bytes)
            }
        }
        return out
    }

    fun find(dex: DexBackedDexFile, type: String): ClassDef? = dex.classes.firstOrNull { it.type == type }

    /** 클래스 하나를 smali 글로 바꾼다. */
    fun disassemble(cls: ClassDef, api: Int): String {
        val opt = BaksmaliOptions()
        opt.apiLevel = api
        val sw = StringWriter()
        val w = BaksmaliWriter(sw, cls.type)
        ClassDefinition(opt, cls).writeTo(w)
        w.flush()
        return sw.toString()
    }

    private class Parser(ts: TokenStream, val errs: MutableList<String>) : smaliParser(ts) {
        override fun emitErrorMessage(msg: String?) { errs.add(clean(msg)) }
    }

    private class Walker(ts: TreeNodeStream, val errs: MutableList<String>) : smaliTreeWalker(ts) {
        override fun emitErrorMessage(msg: String?) { errs.add(clean(msg)) }
    }

    private fun clean(msg: String?) = (msg ?: "알 수 없는 오류").replace("class.smali", "").trim()

    /** smali 글 하나를 클래스로 조립한다. 틀리면 SmaliError. */
    fun assemble(smali: String, opcodes: Opcodes): ClassDef {
        val errs = ArrayList<String>()
        val api = opcodes.api
        try {
            val lexer = smaliFlexLexer(StringReader(smali), api)
            lexer.setSourceFile(File("class.smali"))
            val tokens = CommonTokenStream(lexer)
            val parser = Parser(tokens, errs)
            parser.setApiLevel(api)
            val result = parser.smali_file()
            if (parser.numberOfSyntaxErrors > 0 || lexer.numberOfSyntaxErrors > 0 || errs.isNotEmpty()) {
                throw SmaliError(errs.ifEmpty { listOf("문법 오류") })
            }
            val nodes = CommonTreeNodeStream(result.tree as CommonTree)
            nodes.tokenStream = tokens
            val builder = DexBuilder(opcodes)
            val walker = Walker(nodes, errs)
            walker.setApiLevel(api)
            walker.setDexBuilder(builder)
            walker.smali_file()
            if (walker.numberOfSyntaxErrors > 0 || errs.isNotEmpty()) throw SmaliError(errs.ifEmpty { listOf("조립 오류") })
            val store = MemoryDataStore()
            builder.writeTo(store)
            val made = DexBackedDexFile(opcodes, store.data)
            return made.classes.firstOrNull() ?: throw SmaliError(listOf("클래스가 만들어지지 않았습니다"))
        } catch (e: SmaliError) {
            throw e
        } catch (e: Exception) {
            throw SmaliError(errs + listOf(e.message ?: e.javaClass.simpleName))
        }
    }

    /** 원본 DEX 에서 replaced 의 키(원래 타입)를 빼고 새 클래스를 넣어 다시 만든다. */
    fun rebuild(orig: DexBackedDexFile, replaced: Map<String, ClassDef>): ByteArray {
        val pool = DexPool(orig.opcodes)
        val newTypes = replaced.values.map { it.type }.toSet()
        for (c in orig.classes) {
            if (c.type in replaced || c.type in newTypes) continue
            pool.internClass(c)
        }
        for (c in replaced.values) pool.internClass(c)
        val store = MemoryDataStore()
        pool.writeTo(store)
        return store.data
    }

    /** 숫자 하나가 코드에서 가질 수 있는 저장 값들 (정수, float 비트, double 비트) */
    fun numberForms(text: String): Set<Long> {
        val t = text.trim().replace(",", "").replace("_", "")
        val out = LinkedHashSet<Long>()
        val asLong = if (t.startsWith("0x") || t.startsWith("-0x")) {
            val neg = t.startsWith("-")
            t.removePrefix("-").removePrefix("0x").toLongOrNull(16)?.let { if (neg) -it else it }
        } else t.toLongOrNull()
        if (asLong != null) out.add(asLong)
        val d = t.toDoubleOrNull()
        if (d != null && !t.startsWith("0x") && !t.startsWith("-0x")) {
            out.add(java.lang.Float.floatToIntBits(d.toFloat()).toLong())
            out.add(java.lang.Double.doubleToLongBits(d))
        }
        return out
    }

    /**
     * 모든 DEX 에서 숫자(values) 또는 글자(text)를 찾는다.
     * 숫자는 const·연산 명령의 상수와 static 필드 초깃값, 글자는 문자열 상수를 본다.
     */
    fun search(
        dexes: Map<String, DexBackedDexFile>,
        values: Set<Long>?,
        text: String?,
        limit: Int = 500,
        cancelled: () -> Boolean = { false },
        progress: (done: Int, total: Int) -> Unit = { _, _ -> },
    ): List<Hit> {
        val hits = ArrayList<Hit>()
        val needle = text?.lowercase()
        val total = dexes.values.sumOf { it.classes.size }
        var done = 0
        for ((dexName, dex) in dexes) {
            for (cls in dex.classes) {
                if (cancelled() || hits.size >= limit) return hits
                done++
                if (done % 200 == 0) progress(done, total)
                try {
                    for (f in cls.fields) {
                        val v = f.initialValue ?: continue
                        val shown: String? = when {
                            values != null -> {
                                val n: Long? = when (v) {
                                    is IntEncodedValue -> v.value.toLong()
                                    is LongEncodedValue -> v.value
                                    is ShortEncodedValue -> v.value.toLong()
                                    is ByteEncodedValue -> v.value.toLong()
                                    is FloatEncodedValue -> java.lang.Float.floatToIntBits(v.value).toLong()
                                    is DoubleEncodedValue -> java.lang.Double.doubleToLongBits(v.value)
                                    else -> null
                                }
                                if (n != null && n in values) "${f.name} = ${describe(v)}" else null
                            }
                            needle != null && v is StringEncodedValue && v.value.lowercase().contains(needle) -> "${f.name} = \"${v.value}\""
                            else -> null
                        }
                        if (shown != null) hits.add(Hit(dexName, cls.type, "", "필드 $shown"))
                    }
                    for (m in cls.methods) {
                        val impl = m.implementation ?: continue
                        var found: String? = null
                        var count = 0
                        for (ins in impl.instructions) {
                            if (values != null && ins is WideLiteralInstruction && ins.wideLiteral in values) {
                                if (found == null) found = "${ins.opcode.name} ${ins.wideLiteral}"
                                count++
                            } else if (needle != null && ins is ReferenceInstruction) {
                                val r = ins.reference
                                if (r is StringReference && r.string.lowercase().contains(needle)) {
                                    if (found == null) found = "\"${r.string.take(80)}\""
                                    count++
                                }
                            }
                        }
                        if (found != null) {
                            val sig = m.name + "(" + m.parameterTypes.joinToString("") + ")" + m.returnType
                            hits.add(Hit(dexName, cls.type, sig, if (count > 1) "$found 외 ${count - 1}곳" else found))
                        }
                    }
                } catch (_: Exception) {
                    // 깨진 클래스는 건너뛴다
                }
            }
        }
        progress(total, total)
        return hits
    }

    private fun describe(v: Any): String = when (v) {
        is IntEncodedValue -> v.value.toString()
        is LongEncodedValue -> v.value.toString()
        is ShortEncodedValue -> v.value.toString()
        is ByteEncodedValue -> v.value.toString()
        is FloatEncodedValue -> v.value.toString() + "f"
        is DoubleEncodedValue -> v.value.toString()
        else -> v.toString()
    }

    /** "Lcom/foo/Bar;" → "com.foo.Bar" */
    fun pretty(type: String): String =
        if (type.startsWith("L") && type.endsWith(";")) type.substring(1, type.length - 1).replace('/', '.') else type
}
