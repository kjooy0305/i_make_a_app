package com.kjooy0305.novelwrite

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast

object Pal {
    const val BG = 0xFFF4EFE6.toInt()
    const val PAPER = 0xFFFFFDF8.toInt()
    const val INK = 0xFF2B2622.toInt()
    const val SUB = 0xFF8A8076.toInt()
    const val LINE = 0xFFE4DCCD.toInt()
    const val ACCENT = 0xFF5B4636.toInt()
    const val CHIP = 0xFFEFE6D4.toInt()
    const val TRACK = 0xFFE3D8C3.toInt()
    val COVERS = listOf(0xFF4A3B6B, 0xFF2F6F73, 0xFF8A4B3A, 0xFF3D5A80, 0xFF6B7A3A, 0xFF9C3D5A, 0xFF3B3B3B).map { it.toInt() }
    val UNDER = listOf(0xFFE5484D, 0xFFF08A24, 0xFFE0B400, 0xFFD6409F, 0xFF7C5CFF).map { it.toInt() }
    val DONE = listOf(0xFF2F9E6B, 0xFF2B7FFF, 0xFF14A3A3, 0xFF8A8A8A, 0xFF6AA84F).map { it.toInt() }
}

const val MATCH = ViewGroup.LayoutParams.MATCH_PARENT
const val WRAP = ViewGroup.LayoutParams.WRAP_CONTENT

fun Context.dp(v: Int): Int = (v * resources.displayMetrics.density + 0.5f).toInt()
fun Context.dpf(v: Float): Float = v * resources.displayMetrics.density

fun Context.rect(fill: Int, stroke: Int = 0, strokeDp: Float = 0f, radiusDp: Float = 12f) = GradientDrawable().apply {
    setColor(fill)
    if (strokeDp > 0f) setStroke(dpf(strokeDp).toInt().coerceAtLeast(1), stroke)
    cornerRadius = dpf(radiusDp)
}

fun Context.ripple(base: GradientDrawable) = RippleDrawable(ColorStateList.valueOf(0x22000000), base, null)

fun Context.tv(text: CharSequence, sp: Float = 14f, color: Int = Pal.INK, bold: Boolean = false) = TextView(this).apply {
    this.text = text
    setTextColor(color)
    setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
    if (bold) typeface = Typeface.DEFAULT_BOLD
}

/** 테두리가 있는 알약 버튼 (설정·다운·복사). */
fun Context.pill(text: CharSequence, primary: Boolean = false, onClick: () -> Unit) = TextView(this).apply {
    this.text = text
    setTextColor(if (primary) Pal.PAPER else Pal.INK)
    setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
    typeface = Typeface.DEFAULT_BOLD
    gravity = Gravity.CENTER
    minHeight = dp(36)
    setPadding(dp(12), 0, dp(12), 0)
    background = ripple(if (primary) rect(Pal.ACCENT, radiusDp = 18f) else rect(Pal.PAPER, Pal.LINE, 1f, 18f))
    isClickable = true
    setOnClickListener { onClick() }
}

/** 큰 버튼. */
fun Context.bigButton(text: CharSequence, primary: Boolean = false, onClick: () -> Unit) = TextView(this).apply {
    this.text = text
    setTextColor(if (primary) Pal.PAPER else Pal.INK)
    setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
    typeface = Typeface.DEFAULT_BOLD
    gravity = Gravity.CENTER
    minHeight = dp(46)
    background = ripple(rect(if (primary) Pal.ACCENT else 0xFFECE3D1.toInt(), radiusDp = 12f))
    isClickable = true
    setOnClickListener { onClick() }
}

fun Context.vbox() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
fun Context.hbox() = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }

fun LinearLayout.add(v: View, w: Int = -3, h: Int = WRAP, weight: Float = 0f, l: Int = 0, t: Int = 0, r: Int = 0, b: Int = 0): View {
    val width = if (w != -3) w else if (orientation == LinearLayout.HORIZONTAL) WRAP else MATCH
    addView(v, LinearLayout.LayoutParams(width, h, weight).apply { setMargins(context.dp(l), context.dp(t), context.dp(r), context.dp(b)) })
    return v
}

fun View.pad(l: Int = 0, t: Int = 0, r: Int = 0, b: Int = 0): View { setPadding(context.dp(l), context.dp(t), context.dp(r), context.dp(b)); return this }

fun Context.toast(m: String) = Toast.makeText(this, m, Toast.LENGTH_SHORT).show()

fun Context.input(hint: String, number: Boolean = false, single: Boolean = true) = EditText(this).apply {
    this.hint = hint
    setTextColor(Pal.INK); setHintTextColor(Pal.SUB)
    setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
    if (number) inputType = android.text.InputType.TYPE_CLASS_NUMBER
    if (single) { setSingleLine(true) }
    background = rect(0xFFFFFFFF.toInt(), Pal.LINE, 1f, 10f)
    setPadding(dp(12), dp(10), dp(12), dp(10))
    minHeight = dp(44)
}

/** 제목줄: 왼쪽 뒤로가기(선택), 제목, 오른쪽 버튼들. */
fun Activity.topBar(title: String, back: Boolean, vararg right: View): Pair<LinearLayout, TextView> {
    val bar = hbox().apply { setPadding(dp(12), dp(10), dp(16), dp(6)); minimumHeight = dp(56) }
    if (back) bar.add(tv("‹", 26f, bold = true).apply {
        gravity = Gravity.CENTER; setOnClickListener { finish() }; contentDescription = "뒤로"
        background = ripple(rect(0, radiusDp = 20f))
    }, dp(40), dp(40))
    val t = tv(title, 20f, bold = true).apply { maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END }
    bar.add(t, 0, WRAP, 1f, l = if (back) 4 else 4)
    right.forEach { bar.add(it, l = 6) }
    return bar to t
}

fun Context.swatchRow(colors: List<Int>, selected: Int, onPick: (Int) -> Unit): LinearLayout {
    val row = hbox()
    fun fill(sel: Int) {
        row.removeAllViews()
        colors.forEach { c ->
            row.add(View(this).apply {
                background = rect(c, if (c == sel) Pal.INK else 0x00000000, 3f, 20f)
                setOnClickListener { onPick(c); fill(c) }
            }, dp(38), dp(38), r = 10)
        }
    }
    fill(selected)
    return row
}

/** 확인을 눌렀을 때 onOk 가 false 를 돌려주면 창을 닫지 않는다. */
fun Activity.formDialog(title: String, content: View, okText: String, onOk: () -> Boolean) {
    val box = vbox().apply { setPadding(dp(20), dp(8), dp(20), 0) }
    box.addView(content)
    val d = AlertDialog.Builder(this).setTitle(title).setView(android.widget.ScrollView(this).apply { addView(box) })
        .setNegativeButton("취소", null).setPositiveButton(okText, null).create()
    d.show()
    d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { if (onOk()) d.dismiss() }
}

fun Activity.confirm(msg: String, okText: String = "삭제", onOk: () -> Unit) {
    AlertDialog.Builder(this).setMessage(msg).setNegativeButton("취소", null).setPositiveButton(okText) { _, _ -> onOk() }.show()
}

fun Context.labeled(label: String, field: View): View = vbox().apply {
    add(tv(label, 12f, Pal.SUB), b = 5)
    add(field, b = 14)
}

/** 진행 막대. */
class Bar(c: Context) : View(c) {
    var fraction = 0f; set(v) { field = v.coerceIn(0f, 1f); invalidate() }
    var color = Pal.ACCENT; set(v) { field = v; invalidate() }
    private val p = Paint(Paint.ANTI_ALIAS_FLAG)
    override fun onMeasure(w: Int, h: Int) = setMeasuredDimension(getDefaultSize(0, w), context.dp(8))
    override fun onDraw(cv: Canvas) {
        val r = height / 2f
        p.color = Pal.TRACK; cv.drawRoundRect(RectF(0f, 0f, width.toFloat(), height.toFloat()), r, r, p)
        p.color = color; cv.drawRoundRect(RectF(0f, 0f, width * fraction, height.toFloat()), r, r, p)
    }
}
