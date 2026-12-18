package com.kjooy0305.apkedit.core

import java.io.BufferedOutputStream
import java.io.ByteArrayInputStream
import java.io.File
import java.io.InputStream
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipOutputStream

/** APK(zip)를 내용만 바꿔 다시 묶는다. 압축 방식은 원본 그대로 둔다. */
object Repack {
    interface Src { fun open(): InputStream }
    class Bytes(val data: ByteArray) : Src { override fun open(): InputStream = ByteArrayInputStream(data) }
    class FromFile(val file: File) : Src { override fun open(): InputStream = file.inputStream() }

    private val SIG = Regex("META-INF/([^/]+\\.(SF|RSA|DSA|EC)|MANIFEST\\.MF)", RegexOption.IGNORE_CASE)

    fun isSignatureFile(name: String) = SIG.matches(name)

    fun repack(src: File, dst: File, replace: Map<String, Src>, progress: (done: Int, total: Int) -> Unit = { _, _ -> }) {
        ZipFile(src).use { zf ->
            ZipOutputStream(BufferedOutputStream(dst.outputStream(), 1 shl 16)).use { zo ->
                val seen = HashSet<String>()
                val total = zf.size()
                var done = 0
                val buf = ByteArray(1 shl 16)
                for (e in zf.entries()) {
                    done++
                    if (done % 50 == 0) progress(done, total)
                    val name = e.name
                    if (e.isDirectory || isSignatureFile(name) || !seen.add(name)) continue
                    val rep = replace[name]
                    val ne = ZipEntry(name)
                    if (e.time >= 0) ne.time = e.time
                    if (e.method == ZipEntry.STORED) {
                        ne.method = ZipEntry.STORED
                        if (rep == null) {
                            ne.size = e.size; ne.compressedSize = e.size; ne.crc = e.crc
                        } else {
                            val (size, crc) = measure(rep, buf)
                            ne.size = size; ne.compressedSize = size; ne.crc = crc
                        }
                    } else {
                        ne.method = ZipEntry.DEFLATED
                    }
                    zo.putNextEntry(ne)
                    (rep?.open() ?: zf.getInputStream(e)).use { copy(it, zo, buf) }
                    zo.closeEntry()
                }
                for ((name, rep) in replace) {
                    if (!seen.add(name)) continue
                    zo.putNextEntry(ZipEntry(name).apply { method = ZipEntry.DEFLATED })
                    rep.open().use { copy(it, zo, buf) }
                    zo.closeEntry()
                }
                progress(total, total)
            }
        }
    }

    private fun measure(src: Src, buf: ByteArray): Pair<Long, Long> {
        val crc = CRC32()
        var size = 0L
        src.open().use {
            while (true) {
                val n = it.read(buf)
                if (n < 0) break
                crc.update(buf, 0, n); size += n
            }
        }
        return size to crc.value
    }

    private fun copy(i: InputStream, o: java.io.OutputStream, buf: ByteArray) {
        while (true) {
            val n = i.read(buf)
            if (n < 0) break
            o.write(buf, 0, n)
        }
    }
}
