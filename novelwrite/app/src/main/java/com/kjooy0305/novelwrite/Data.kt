package com.kjooy0305.novelwrite

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

class Episode(var n: Int, var title: String, var kw: MutableList<String>, var body: String)

class Novel(
    val id: Long, var title: String, var genre: String, var color: Int, var goal: Int,
    val eps: MutableList<Episode> = mutableListOf()
) {
    fun total() = eps.sumOf { countChars(it.body) }
    fun underCount() = eps.count { countChars(it.body) < goal }
}

class Settings(
    var goal: Int = 3000, var showBorder: Boolean = true,
    var under: Int = 0xFFE5484D.toInt(), var done: Int = 0xFF2F9E6B.toInt()
)

/** 공백·줄바꿈을 뺀 글자 수. */
fun countChars(s: String): Int = s.count { !it.isWhitespace() }

object Store {
    val novels = mutableListOf<Novel>()
    var settings = Settings()
    private var file: File? = null

    fun init(ctx: Context) {
        if (file != null) return
        file = File(ctx.applicationContext.filesDir, "novelwrite.json")
        load()
    }

    fun novel(id: Long) = novels.firstOrNull { it.id == id }

    private fun load() {
        val f = file ?: return
        if (!f.exists()) return
        try {
            val o = JSONObject(f.readText())
            o.optJSONObject("settings")?.let {
                settings = Settings(
                    it.optInt("goal", 3000), it.optBoolean("showBorder", true),
                    it.optInt("under", settings.under), it.optInt("done", settings.done)
                )
            }
            novels.clear()
            val arr = o.optJSONArray("novels") ?: JSONArray()
            for (i in 0 until arr.length()) {
                val n = arr.getJSONObject(i)
                val novel = Novel(n.getLong("id"), n.getString("title"), n.optString("genre", "판타지"),
                    n.optInt("color", Pal.COVERS[0]), n.optInt("goal", 3000))
                val es = n.optJSONArray("eps") ?: JSONArray()
                for (j in 0 until es.length()) {
                    val e = es.getJSONObject(j)
                    val kw = mutableListOf<String>()
                    e.optJSONArray("kw")?.let { for (k in 0 until it.length()) kw.add(it.getString(k)) }
                    novel.eps.add(Episode(e.getInt("n"), e.optString("title"), kw, e.optString("body")))
                }
                novels.add(novel)
            }
        } catch (_: Exception) {
            // 깨진 파일은 백업해 두고 빈 상태로 시작한다.
            try { f.copyTo(File(f.parentFile, "novelwrite.broken.json"), true) } catch (_: Exception) {}
        }
    }

    fun save() {
        val f = file ?: return
        val o = JSONObject()
        o.put("settings", JSONObject().put("goal", settings.goal).put("showBorder", settings.showBorder)
            .put("under", settings.under).put("done", settings.done))
        val arr = JSONArray()
        for (n in novels) {
            val eps = JSONArray()
            for (e in n.eps) eps.put(JSONObject().put("n", e.n).put("title", e.title)
                .put("kw", JSONArray(e.kw)).put("body", e.body))
            arr.put(JSONObject().put("id", n.id).put("title", n.title).put("genre", n.genre)
                .put("color", n.color).put("goal", n.goal).put("eps", eps))
        }
        o.put("novels", arr)
        val tmp = File(f.parentFile, "novelwrite.json.tmp")
        tmp.writeText(o.toString())
        if (!tmp.renameTo(f)) { f.writeText(o.toString()); tmp.delete() }
    }
}
