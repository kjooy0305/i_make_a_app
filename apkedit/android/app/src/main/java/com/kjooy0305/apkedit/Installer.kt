package com.kjooy0305.apkedit

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.os.Build
import java.io.File
import java.security.MessageDigest

object Installer {
    /** 설치 결과를 화면에 알리는 곳 (MainActivity 가 걸어 둔다) */
    var onResult: ((ok: Boolean, msg: String) -> Unit)? = null

    /** APK 들(본체 + 분할)을 한 번에 설치 요청한다. 시스템 확인 창이 뜬다. */
    fun install(c: Context, files: List<File>) {
        val pi = c.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        val id = pi.createSession(params)
        pi.openSession(id).use { s ->
            for (f in files) {
                s.openWrite(f.name, 0, f.length()).use { o ->
                    f.inputStream().use { it.copyTo(o, 1 shl 16) }
                    s.fsync(o)
                }
            }
            val intent = Intent(c, InstallReceiver::class.java).setAction("com.kjooy0305.apkedit.INSTALL")
            val flags = PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
            s.commit(PendingIntent.getBroadcast(c, id, intent, flags).intentSender)
        }
    }

    /** 설치돼 있는 앱의 서명 인증서 SHA-256 (없으면 null) */
    fun installedFingerprint(c: Context, pkg: String): String? = try {
        val pm = c.packageManager
        val bytes = if (Build.VERSION.SDK_INT >= 28) {
            val info: PackageInfo = pm.getPackageInfo(pkg, PackageManager.GET_SIGNING_CERTIFICATES)
            info.signingInfo?.apkContentsSigners?.firstOrNull()?.toByteArray()
        } else {
            @Suppress("DEPRECATION") pm.getPackageInfo(pkg, PackageManager.GET_SIGNATURES).signatures?.firstOrNull()?.toByteArray()
        }
        bytes?.let { MessageDigest.getInstance("SHA-256").digest(it).joinToString(":") { b -> "%02X".format(b) } }
    } catch (_: Exception) {
        null
    }

    fun isInstalled(c: Context, pkg: String): Boolean = try { c.packageManager.getPackageInfo(pkg, 0); true } catch (_: Exception) { false }
}

class InstallReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        when (val status = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION") val confirm = i.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                if (confirm != null) try {
                    c.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                } catch (e: Exception) {
                    Installer.onResult?.invoke(false, "설치 확인 창을 열지 못했습니다: ${e.message}")
                }
            }
            PackageInstaller.STATUS_SUCCESS -> Installer.onResult?.invoke(true, "설치했습니다") ?: c.toast("설치했습니다")
            else -> {
                val raw = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: ""
                val why = when {
                    status == PackageInstaller.STATUS_FAILURE_ABORTED -> "설치를 취소했습니다"
                    raw.contains("UPDATE_INCOMPATIBLE") || raw.contains("signatures do not match") || status == PackageInstaller.STATUS_FAILURE_CONFLICT ->
                        "같은 앱이 다른 서명으로 설치돼 있습니다. 원본 앱을 먼저 삭제한 뒤 다시 설치하세요.\n\n$raw"
                    status == PackageInstaller.STATUS_FAILURE_STORAGE -> "저장 공간이 부족합니다"
                    else -> "설치하지 못했습니다\n\n$raw"
                }
                Installer.onResult?.invoke(false, why) ?: c.toast(why.lineSequence().first())
            }
        }
    }
}
