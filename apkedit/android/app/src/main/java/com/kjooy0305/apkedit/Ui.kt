package com.kjooy0305.apkedit

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.text.Editable
import android.text.InputType
import android.text.TextUtils
import android.text.TextWatcher
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

const val MATCH = LinearLayout.LayoutParams.MATCH_PARENT
const val WRAP = LinearLayout.LayoutParams.WRAP_CONTENT
const val GRAY = 0xFF666666.toInt()
const val RED = 0xFFC62828.toInt()
const val MARK = 0xFFFFF2A8.toInt()

fun Context.dp(v: Int): Int = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()

fun Context.toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()

fun lp(w: Int = MATCH, h: Int = WRAP, weight: Float = 0f) = LinearLayout.LayoutParams(w, h, weight)

fun Context.section(text: String) = TextView(this).apply {
    this.text = text; textSize = 17f; typeface = Typeface.DEFAULT_BOLD; setTextColor(Color.BLACK)
    setPadding(0, dp(20), 0, dp(6))
}

fun Context.body(text: CharSequence) = TextView(this).apply {
    this.text = text; textSize = 14.5f; setTextColor(0xFF222222.toInt()); setLineSpacing(0f, 1.25f)
    setPadding(0, dp(2), 0, dp(4))
}

fun Context.small(text: CharSequence, color: Int = GRAY) = TextView(this).apply {
    this.text = text; textSize = 12.5f; setTextColor(color); setLineSpacing(0f, 1.2f)
    setPadding(0, dp(1), 0, dp(4))
}

fun Context.mono(text: CharSequence, size: Float = 12.5f) = TextView(this).apply {
    this.text = text; textSize = size; typeface = Typeface.MONOSPACE; setTextColor(Color.BLACK)
    setTextIsSelectable(true)
}

/** 검은 바탕 흰 글자 버튼 */
fun Context.button(text: String, onClick: (View) -> Unit) = Button(this).apply {
    this.text = text; isAllCaps = false; textSize = 15f
    setTextColor(Color.WHITE)
    background = GradientDrawable().apply { setColor(Color.BLACK); cornerRadius = dp(10).toFloat() }
    setPadding(dp(16), dp(12), dp(16), dp(12))
    layoutParams = lp().apply { topMargin = dp(6); bottomMargin = dp(6) }
    stateListAnimator = null
    setOnClickListener(onClick)
}

/** 테두리만 있는 버튼 */
fun Context.outline(text: String, onClick: (View) -> Unit) = Button(this).apply {
    this.text = text; isAllCaps = false; textSize = 14.5f
    setTextColor(Color.BLACK)
    background = GradientDrawable().apply { setColor(Color.WHITE); setStroke(dp(1), Color.BLACK); cornerRadius = dp(10).toFloat() }
    setPadding(dp(14), dp(10), dp(14), dp(10))
    layoutParams = lp().apply { topMargin = dp(4); bottomMargin = dp(4) }
    stateListAnimator = null
    setOnClickListener(onClick)
}

fun Context.styleChip(tv: TextView, on: Boolean) {
    tv.setTextColor(if (on) Color.WHITE else Color.BLACK)
    tv.background = GradientDrawable().apply {
        setColor(if (on) Color.BLACK else Color.WHITE); setStroke(dp(1), if (on) Color.BLACK else 0xFF888888.toInt()); cornerRadius = dp(8).toFloat()
    }
    tv.setPadding(dp(11), dp(7), dp(11), dp(7))
}

/** 작은 글자 버튼. on 이면 검게 칠한다 */
fun Context.chip(text: String, on: Boolean = false, onClick: (TextView) -> Unit) = TextView(this).apply {
    this.text = text; textSize = 13.5f; gravity = Gravity.CENTER
    styleChip(this, on)
    layoutParams = lp(WRAP).apply { marginEnd = dp(6) }
    setOnClickListener { onClick(this) }
}

fun Context.row(gravityV: Int = Gravity.CENTER_VERTICAL) = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = gravityV
    layoutParams = lp()
}

fun Context.column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; layoutParams = lp() }

/** 테두리 카드 */
fun Context.card(fill: Int = Color.WHITE) = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL
    background = GradientDrawable().apply { setColor(fill); setStroke(dp(1), 0xFFCCCCCC.toInt()); cornerRadius = dp(12).toFloat() }
    setPadding(dp(14), dp(12), dp(14), dp(12))
    layoutParams = lp().apply { topMargin = dp(6); bottomMargin = dp(6) }
}

fun Context.divider() = View(this).apply {
    setBackgroundColor(0xFFE6E6E6.toInt())
    layoutParams = lp(h = dp(1)).apply { topMargin = dp(8); bottomMargin = dp(8) }
}

fun Context.edit(hint: String, value: String, multiline: Boolean = false) = EditText(this).apply {
    this.hint = hint; setText(value); textSize = 15f; setTextColor(Color.BLACK)
    if (multiline) {
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        minLines = 2; gravity = Gravity.TOP or Gravity.START
    } else {
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        setSingleLine(true)
    }
    background = GradientDrawable().apply { setColor(Color.WHITE); setStroke(dp(1), 0xFF999999.toInt()); cornerRadius = dp(8).toFloat() }
    setPadding(dp(12), dp(10), dp(12), dp(10))
    layoutParams = lp().apply { topMargin = dp(4); bottomMargin = dp(4) }
}

fun EditText.onText(f: (String) -> Unit) = addTextChangedListener(object : TextWatcher {
    override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
    override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
    override fun afterTextChanged(s: Editable?) = f(s?.toString() ?: "")
})

/** 제목 + 설명, 누르면 다음 화면으로 */
fun Context.linkRow(title: String, desc: String?, onClick: () -> Unit) = row().apply {
    setPadding(0, dp(11), 0, dp(11))
    addView(column().apply {
        layoutParams = lp(0, weight = 1f)
        addView(TextView(this@linkRow).apply { text = title; textSize = 15.5f; setTextColor(Color.BLACK) })
        if (desc != null) addView(small(desc))
    })
    addView(TextView(this@linkRow).apply { text = "›"; textSize = 22f; setTextColor(GRAY) })
    setOnClickListener { onClick() }
}

/** 여백 있는 세로 스크롤 화면 */
fun Context.page(fill: LinearLayout.() -> Unit): ScrollView = ScrollView(this).apply {
    isFillViewport = true
    addView(column().apply {
        setPadding(dp(18), dp(6), dp(18), dp(28))
        fill()
    })
}

/** 목록 한 줄: 아이콘 · 두 줄 글자 · 오른쪽 꼬리 */
class RowView(c: Context) : LinearLayout(c) {
    val icon = ImageView(c)
    val title = TextView(c)
    val sub = TextView(c)
    val tail = TextView(c)

    init {
        orientation = HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
        setPadding(c.dp(18), c.dp(9), c.dp(18), c.dp(9))
        minimumHeight = c.dp(52)
        addView(icon, LayoutParams(c.dp(36), c.dp(36)).apply { marginEnd = c.dp(12) })
        val col = LinearLayout(c).apply { orientation = VERTICAL }
        title.apply { textSize = 15f; setTextColor(Color.BLACK); maxLines = 2; ellipsize = TextUtils.TruncateAt.MIDDLE }
        sub.apply { textSize = 12.5f; setTextColor(GRAY); maxLines = 2; ellipsize = TextUtils.TruncateAt.END }
        col.addView(title); col.addView(sub)
        addView(col, LayoutParams(0, WRAP, 1f))
        tail.apply { textSize = 12.5f; setTextColor(GRAY); setPadding(c.dp(8), 0, 0, 0) }
        addView(tail)
    }

    fun set(t: CharSequence, s: CharSequence? = null, tl: CharSequence? = null, ic: Drawable? = null, header: Boolean = false, tailColor: Int = GRAY) {
        title.text = t
        title.typeface = if (header) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
        title.textSize = if (header) 17f else 15f
        sub.text = s ?: ""; sub.visibility = if (s.isNullOrEmpty()) View.GONE else View.VISIBLE
        tail.text = tl ?: ""; tail.visibility = if (tl.isNullOrEmpty()) View.GONE else View.VISIBLE
        tail.setTextColor(tailColor)
        icon.setImageDrawable(ic); icon.visibility = if (ic == null) View.GONE else View.VISIBLE
    }
}

class Rows<T>(private val bind: (T, RowView) -> Unit) : BaseAdapter() {
    var items: List<T> = emptyList()
        set(v) { field = v; notifyDataSetChanged() }

    override fun getCount() = items.size
    override fun getItem(position: Int): Any? = items[position]
    override fun getItemId(position: Int) = position.toLong()
    override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
        val v = convertView as? RowView ?: RowView(parent.context)
        bind(items[position], v)
        return v
    }
}

fun <T> Context.rowList(rows: Rows<T>, onClick: (T) -> Unit, onLong: ((T) -> Unit)? = null) = ListView(this).apply {
    adapter = rows
    dividerHeight = 0
    setOnItemClickListener { p, _, pos, _ -> @Suppress("UNCHECKED_CAST") (p.getItemAtPosition(pos) as? T)?.let(onClick) }
    if (onLong != null) setOnItemLongClickListener { p, _, pos, _ ->
        @Suppress("UNCHECKED_CAST") (p.getItemAtPosition(pos) as? T)?.let(onLong); true
    }
}

fun sizeText(n: Long): String = when {
    n >= 1 shl 20 -> "%.1f MB".format(n / 1048576.0)
    n >= 1024 -> "%.1f KB".format(n / 1024.0)
    else -> "$n B"
}
