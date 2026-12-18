package com.kjooy0305.apkedit.core

import com.android.apksig.ApkSigner
import com.android.apksig.ApkVerifier
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.math.BigInteger
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.PublicKey
import java.security.SecureRandom
import java.security.Signature
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.security.spec.PKCS8EncodedKeySpec
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/** 이 앱 전용 서명 키를 만들어 두고 APK 에 서명한다 (v1+v2+v3). */
class Signer private constructor(val key: PrivateKey, val cert: X509Certificate) {

    fun sign(input: File, output: File, minSdk: Int? = null) {
        val cfg = ApkSigner.SignerConfig.Builder("APKEDIT", key, listOf(cert)).build()
        val b = ApkSigner.Builder(listOf(cfg))
            .setInputApk(input)
            .setOutputApk(output)
            .setV1SigningEnabled(true)
            .setV2SigningEnabled(true)
            .setV3SigningEnabled(true)
            .setLibraryPageAlignmentBytes(16384)
            .setCreatedBy("apkedit")
        if (minSdk != null) b.setMinSdkVersion(minSdk)
        b.build().sign()
    }

    /** 인증서 SHA-256 지문 */
    fun fingerprint(): String = fingerprint(cert)

    companion object {
        fun fingerprint(c: X509Certificate): String =
            MessageDigest.getInstance("SHA-256").digest(c.encoded).joinToString(":") { "%02X".format(it) }

        /** dir 에 키가 있으면 읽고 없으면 새로 만든다. */
        fun loadOrCreate(dir: File): Signer {
            dir.mkdirs()
            val kf = File(dir, "sign.pk8")
            val cf = File(dir, "sign.cer")
            if (kf.exists() && cf.exists()) {
                try {
                    val key = KeyFactory.getInstance("RSA").generatePrivate(PKCS8EncodedKeySpec(kf.readBytes()))
                    return Signer(key, parse(cf.readBytes()))
                } catch (_: Exception) {
                    // 깨졌으면 새로 만든다
                }
            }
            val kp = KeyPairGenerator.getInstance("RSA").apply { initialize(2048) }.generateKeyPair()
            val der = selfSigned(kp.private, kp.public, "APK Edit")
            kf.writeBytes(kp.private.encoded)
            cf.writeBytes(der)
            return Signer(kp.private, parse(der))
        }

        private fun parse(der: ByteArray) =
            CertificateFactory.getInstance("X.509").generateCertificate(ByteArrayInputStream(der)) as X509Certificate

        /** 서명이 맞는지 확인한다. 맞으면 서명한 인증서 지문, 틀리면 예외. */
        fun verify(apk: File, minSdk: Int? = null): String {
            val vb = ApkVerifier.Builder(apk)
            if (minSdk != null) vb.setMinCheckedPlatformVersion(minSdk)
            val r = vb.build().verify()
            if (!r.isVerified) throw IllegalStateException("서명 확인 실패: " + r.errors.joinToString("; "))
            return fingerprint(r.signerCertificates.first())
        }

        // ── 자체 서명 X.509 인증서를 DER 로 직접 만든다 (외부 라이브러리 없이) ──

        private fun der(tag: Int, vararg parts: ByteArray): ByteArray {
            val body = ByteArrayOutputStream()
            for (p in parts) body.write(p)
            val len = body.size()
            val out = ByteArrayOutputStream()
            out.write(tag)
            when {
                len < 0x80 -> out.write(len)
                len < 0x100 -> { out.write(0x81); out.write(len) }
                len < 0x10000 -> { out.write(0x82); out.write(len shr 8); out.write(len and 0xFF) }
                else -> { out.write(0x83); out.write(len shr 16); out.write((len shr 8) and 0xFF); out.write(len and 0xFF) }
            }
            out.write(body.toByteArray())
            return out.toByteArray()
        }

        private fun bytes(vararg v: Int) = ByteArray(v.size) { v[it].toByte() }

        private fun time(d: Date): ByteArray {
            val year = SimpleDateFormat("yyyy", Locale.US).apply { timeZone = TimeZone.getTimeZone("UTC") }.format(d).toInt()
            val general = year >= 2050
            val f = SimpleDateFormat(if (general) "yyyyMMddHHmmss'Z'" else "yyMMddHHmmss'Z'", Locale.US)
            f.timeZone = TimeZone.getTimeZone("UTC")
            return der(if (general) 0x18 else 0x17, f.format(d).toByteArray(Charsets.US_ASCII))
        }

        fun selfSigned(priv: PrivateKey, pub: PublicKey, cn: String): ByteArray {
            val sigAlg = der(0x30, bytes(0x06, 0x09, 0x2A, 0x86, 0x48, 0x86, 0xF7, 0x0D, 0x01, 0x01, 0x0B), bytes(0x05, 0x00))
            val name = der(0x30, der(0x31, der(0x30, bytes(0x06, 0x03, 0x55, 0x04, 0x03), der(0x0C, cn.toByteArray(Charsets.UTF_8)))))
            val now = System.currentTimeMillis()
            val validity = der(0x30, time(Date(now - 86_400_000L)), time(Date(now + 30L * 365 * 86_400_000L)))
            val serial = der(0x02, BigInteger(63, SecureRandom()).add(BigInteger.ONE).toByteArray())
            val version = der(0xA0, der(0x02, bytes(0x02)))
            val tbs = der(0x30, version, serial, sigAlg, name, validity, name, pub.encoded)
            val sig = Signature.getInstance("SHA256withRSA").apply { initSign(priv); update(tbs) }.sign()
            return der(0x30, tbs, sigAlg, der(0x03, bytes(0x00), sig))
        }
    }
}
