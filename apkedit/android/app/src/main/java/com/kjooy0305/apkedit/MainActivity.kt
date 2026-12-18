package com.kjooy0305.apkedit

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import com.kjooy0305.apkedit.core.SmaliError
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/** 화면 하나짜리 액티비티. 화면은 위로 쌓이고 ‹ 로 돌아간다. */
class MainActivity : Activity() {
    private class Page(val title: String, val view: View, val onShow: (() -> Unit)?, val onResume: Boolean)

    private val stack = ArrayList<Page>()
    private val io = Executors.newSingleThreadExecutor()
    val main = Handler(Looper.getMainLooper())
    private lateinit var header: TextView
    private lateinit var back: TextView
    private lateinit var content: FrameLayout
    private var onPicked: ((Uri) -> Unit)? = null

    /** 뒤에서 돌고 있는 일의 수 (테스트가 기다릴 때 본다) */
    val busy = java.util.concurrent.atomic.AtomicInteger()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Session.root = File(filesDir, "projects").apply { mkdirs() }
        Session.keyDir = File(filesDir, "keys")

        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.WHITE); fitsSystemWindows = true }
        val top = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(10), dp(18), dp(6))
        }
        back = TextView(this).apply {
            text = "‹"; textSize = 30f; setTextColor(Color.BLACK); gravity = Gravity.CENTER
            setPadding(dp(10), 0, dp(12), dp(4))
            setOnClickListener { pop() }
        }
        header = TextView(this).apply {
            textSize = 21f; typeface = Typeface.DEFAULT_BOLD; setTextColor(Color.BLACK)
            maxLines = 1; ellipsize = TextUtils.TruncateAt.START
        }
        top.addView(back)
        top.addView(header, lp(0, weight = 1f))
        content = FrameLayout(this)
        root.addView(top)
        root.addView(content, lp(h = 0, weight = 1f))
        setContentView(root)

        Installer.onResult = { ok, msg -> main.post { if (ok) { toast(msg); stack.lastOrNull()?.onShow?.invoke() } else alert("설치", msg) } }
        homeScreen()
    }

    override fun onDestroy() {
        Installer.onResult = null
        super.onDestroy()
    }

    override fun onResume() {
        super.onResume()
        stack.lastOrNull()?.takeIf { it.onResume }?.onShow?.invoke()
    }

    // ── 화면 쌓기 ──

    fun push(title: String, view: View, onResume: Boolean = false, onShow: (() -> Unit)? = null) {
        stack.add(Page(title, view, onShow, onResume))
        show()
    }

    /** 보일 때마다 내용을 새로 그리는 화면. onResume 이면 다른 앱에 갔다 돌아올 때도 다시 그린다. */
    fun pushDynamic(title: String, onResume: Boolean = false, render: () -> View) {
        val box = FrameLayout(this)
        push(title, box, onResume) { box.removeAllViews(); box.addView(render()) }
    }

    fun pop() {
        if (stack.size <= 1) { finish(); return }
        hideKeyboard()
        stack.removeAt(stack.size - 1)
        show()
    }

    /** 맨 위 화면을 n 장 걷어 낸다 */
    fun popTo(keep: Int) {
        while (stack.size > keep.coerceAtLeast(1)) stack.removeAt(stack.size - 1)
        show()
    }

    val depth: Int get() = stack.size

    fun refresh() { stack.lastOrNull()?.onShow?.invoke() }

    fun setTitleText(t: String) { header.text = t }

    private fun show() {
        val p = stack.last()
        header.text = p.title
        back.visibility = if (stack.size > 1) View.VISIBLE else View.GONE
        header.setPadding(if (stack.size > 1) 0 else dp(10), 0, 0, 0)
        content.removeAllViews()
        (p.view.parent as? FrameLayout)?.removeView(p.view)
        content.addView(p.view)
        p.onShow?.invoke()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() = pop()

    fun hideKeyboard() {
        val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager
        imm.hideSoftInputFromWindow(content.windowToken, 0)
    }

    // ── 뒤에서 하는 일 ──

    /** job 을 뒤에서 돌리고 끝나면 done 을 화면 쪽에서 부른다. 실패하면 알림 창. */
    fun <T> work(msg: String, cancel: AtomicBoolean? = null, job: (say: (String) -> Unit) -> T, done: (T) -> Unit) {
        val tv = TextView(this).apply { text = msg; textSize = 15f; setTextColor(Color.BLACK); setPadding(dp(24), dp(22), dp(24), dp(18)) }
        val b = AlertDialog.Builder(this).setView(tv).setCancelable(false)
        if (cancel != null) b.setNegativeButton("그만") { _, _ -> cancel.set(true) }
        val dlg = b.show()
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        fun end() {
            window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            try { dlg.dismiss() } catch (_: Exception) {}
        }
        busy.incrementAndGet()
        io.execute {
            try {
                val r = job { s -> main.post { tv.text = s } }
                main.post { end(); try { done(r) } finally { busy.decrementAndGet() } }
            } catch (t: Throwable) {
                main.post { end(); try { fail(t) } finally { busy.decrementAndGet() } }
            }
        }
    }

    fun fail(t: Throwable) {
        val msg = when (t) {
            is SmaliError -> t.messages.joinToString("\n")
            is OutOfMemoryError -> "메모리가 부족합니다. 앱이 너무 커서 이 기기에서는 처리하지 못했습니다."
            else -> t.message ?: t.javaClass.simpleName
        }
        alert("하지 못했습니다", msg)
    }

    fun alert(title: String, msg: CharSequence) {
        AlertDialog.Builder(this).setTitle(title).setMessage(msg).setPositiveButton("확인", null).show()
    }

    fun confirm(title: String, msg: CharSequence, ok: String = "확인", action: () -> Unit) {
        AlertDialog.Builder(this).setTitle(title).setMessage(msg)
            .setPositiveButton(ok) { _, _ -> action() }.setNegativeButton("취소", null).show()
    }

    // ── 파일 고르기 / 저장 위치 고르기 ──

    fun openDoc(mimes: Array<String>, cb: (Uri) -> Unit) {
        onPicked = cb
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
        if (mimes.isNotEmpty() && mimes[0] != "*/*") i.putExtra(Intent.EXTRA_MIME_TYPES, mimes)
        try { startActivityForResult(i, 1) } catch (e: Exception) { alert("파일 고르기", "파일 고르는 앱을 열지 못했습니다") }
    }

    fun createDoc(name: String, cb: (Uri) -> Unit) {
        onPicked = cb
        val i = Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("application/octet-stream").putExtra(Intent.EXTRA_TITLE, name)
        try { startActivityForResult(i, 2) } catch (e: Exception) { alert("저장", "저장 위치를 고르는 앱을 열지 못했습니다") }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        val cb = onPicked
        onPicked = null
        val uri = data?.data
        if (resultCode == RESULT_OK && uri != null && cb != null) cb(uri)
    }

    fun displayName(uri: Uri): String {
        try {
            contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) return c.getString(0) ?: "파일"
            }
        } catch (_: Exception) {}
        return uri.lastPathSegment ?: "파일"
    }
}
