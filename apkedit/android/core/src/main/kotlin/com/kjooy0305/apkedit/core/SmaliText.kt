package com.kjooy0305.apkedit.core

/** smali 글을 메서드 단위로 자르고, 숫자 상수를 찾아 바꾼다. */
object SmaliText {
    /** method 가 null 이면 클래스 머리(선언·필드) */
    data class Chunk(val title: String, val method: String?, val text: String)

    class EditError(msg: String) : Exception(msg)

    /** 한 줄에서 찾은 숫자 상수 */
    data class Literal(val value: Long, val wide: Boolean, val constFamily: Boolean, val floatHint: Boolean)

    fun split(smali: String): List<Chunk> {
        val lines = smali.replace("\r\n", "\n").split("\n")
        val out = ArrayList<Chunk>()
        val cur = StringBuilder()
        var title = "클래스 머리 · 필드"
        var method: String? = null
        var inMethod = false
        fun flush() {
            val t = cur.toString().trim('\n')
            if (t.isNotBlank() || out.isEmpty()) out.add(Chunk(title, method, t))
            cur.setLength(0)
        }
        for (line in lines) {
            val s = line.trimStart()
            if (!inMethod && s.startsWith(".method ")) {
                flush()
                inMethod = true
                method = s.substringAfterLast(' ')
                title = s.removePrefix(".method ")
            }
            cur.append(line).append('\n')
            if (inMethod && s.startsWith(".end method")) {
                flush()
                inMethod = false
                method = null
                title = "그 밖"
            }
        }
        if (cur.isNotBlank()) flush()
        return out
    }

    fun join(chunks: List<String>): String = chunks.joinToString("\n\n") { it.trim('\n') } + "\n"

    private val LIT = Regex("(-?0x[0-9a-fA-F]+|-?\\d+)([LlSsTt]?)")
    private val INSN = Regex("^\\s*([a-z][a-z0-9\\-/]*)\\s+(.*?)\\s*(#.*)?$")

    /** 명령 줄의 마지막 인자가 숫자면 돌려준다. */
    fun literalOf(line: String): Literal? {
        val m = INSN.find(line) ?: return null
        val op = m.groupValues[1]
        val isConst = op == "const" || op.startsWith("const/") || op.startsWith("const-wide")
        if (!isConst && !op.contains("/lit") && op != "rsub-int") return null
        val last = m.groupValues[2].substringAfterLast(',').trim()
        val lm = LIT.matchEntire(last) ?: return null
        val v = parse(lm.groupValues[1]) ?: return null
        val wide = op.startsWith("const-wide")
        val value = if (wide) v else v.toInt().toLong()
        return Literal(value, wide, isConst, m.groupValues[3].contains('.'))
    }

    private fun parse(s: String): Long? {
        val neg = s.startsWith("-")
        val body = s.removePrefix("-")
        val v = if (body.startsWith("0x")) java.lang.Long.parseUnsignedLong(body.substring(2), 16) else body.toLongOrNull() ?: return null
        return if (neg) -v else v
    }

    /** 숫자 상수가 values 중 하나인 줄 번호들 (0부터) */
    fun literalLines(text: String, values: Set<Long>): List<Int> {
        val out = ArrayList<Int>()
        text.split("\n").forEachIndexed { i, l ->
            val lit = literalOf(l)
            if (lit != null && lit.value in values) out.add(i)
        }
        return out
    }

    private val FIELD = Regex("^\\s*\\.field\\s.*=\\s*(\\S+)\\s*$")

    /** 초깃값이 values 중 하나인 .field 줄 번호들 */
    fun fieldLines(text: String, values: Set<Long>): List<Int> {
        val out = ArrayList<Int>()
        text.split("\n").forEachIndexed { i, l ->
            val tok = FIELD.find(l)?.groupValues?.get(1) ?: return@forEachIndexed
            val lm = LIT.matchEntire(tok)
            val v: Long? = when {
                lm != null -> parse(lm.groupValues[1])
                tok.endsWith("f") -> tok.dropLast(1).toFloatOrNull()?.let { java.lang.Float.floatToIntBits(it).toLong() }
                else -> tok.toDoubleOrNull()?.let { java.lang.Double.doubleToLongBits(it) }
            }
            if (v != null && v in values) out.add(i)
        }
        return out
    }

    /** 글자가 들어간 줄 번호들 (대소문자 무시) */
    fun textLines(text: String, needle: String): List<Int> {
        val n = needle.lowercase()
        val out = ArrayList<Int>()
        text.split("\n").forEachIndexed { i, l -> if (l.lowercase().contains(n)) out.add(i) }
        return out
    }

    /** 숫자 상수가 있는 모든 줄 번호 */
    fun allLiteralLines(text: String): List<Int> {
        val out = ArrayList<Int>()
        text.split("\n").forEachIndexed { i, l -> if (literalOf(l) != null) out.add(i) }
        return out
    }

    private fun hex(v: Long) = if (v < 0) "-0x" + java.lang.Long.toHexString(-v) else "0x" + java.lang.Long.toHexString(v)

    private val LIT16 = setOf("add-int", "mul-int", "div-int", "rem-int", "and-int", "or-int", "xor-int")

    /**
     * 한 줄의 숫자를 newValue(저장될 비트 값)로 바꾼 줄을 돌려준다.
     * const 계열은 값이 커져도 되도록 const / const-wide 로 넓힌다.
     */
    fun rewrite(line: String, newValue: Long): String {
        val m = INSN.find(line) ?: throw EditError("숫자가 있는 줄이 아닙니다")
        val lit = literalOf(line) ?: throw EditError("숫자가 있는 줄이 아닙니다")
        val indent = line.takeWhile { it == ' ' || it == '\t' }
        val op = m.groupValues[1]
        val args = m.groupValues[2]
        val head = args.substringBeforeLast(',').trim()
        if (lit.constFamily) {
            return if (lit.wide) "${indent}const-wide $head, ${hex(newValue)}L"
            else {
                if (newValue < Int.MIN_VALUE || newValue > 0xFFFFFFFFL) throw EditError("이 변수는 32비트라 ${Int.MIN_VALUE} ~ ${Int.MAX_VALUE} 사이만 됩니다")
                "${indent}const $head, ${hex(newValue.toInt().toLong())}"
            }
        }
        val base = op.substringBefore("/lit")
        if (newValue in -128..127 && op.endsWith("/lit8")) return "$indent$op $head, ${hex(newValue)}"
        if (newValue !in -32768..32767) throw EditError("이 연산의 숫자는 -32768 ~ 32767 사이만 됩니다")
        val wideOp = when {
            op == "rsub-int" || op.endsWith("/lit16") -> op
            base in LIT16 -> "$base/lit16"
            base == "rsub-int" -> "rsub-int"
            else -> throw EditError("이 연산의 숫자는 -128 ~ 127 사이만 됩니다")
        }
        return "$indent$wideOp $head, ${hex(newValue)}"
    }

    /** 사용자가 적은 값을 저장 비트로. asFloat 이면 float/double 비트. */
    fun toBits(input: String, wide: Boolean, asFloat: Boolean): Long {
        val t = input.trim().replace(",", "")
        if (asFloat) {
            val d = t.toDoubleOrNull() ?: throw EditError("숫자가 아닙니다: $input")
            return if (wide) java.lang.Double.doubleToLongBits(d) else java.lang.Float.floatToIntBits(d.toFloat()).toLong()
        }
        return parse(t) ?: throw EditError("정수가 아닙니다: $input")
    }

    /** 저장 비트를 사람이 읽는 글자로 */
    fun show(lit: Literal, asFloat: Boolean): String =
        if (!asFloat) lit.value.toString()
        else if (lit.wide) java.lang.Double.longBitsToDouble(lit.value).toString()
        else java.lang.Float.intBitsToFloat(lit.value.toInt()).toString()
}
