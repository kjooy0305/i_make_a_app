package com.kjooy0305.novelwrite

import org.junit.Assert.*
import org.junit.Test

class TextIOTest {
    private fun novel() = Novel(1, "내 소설", "판타지", 0, 3000, mutableListOf(
        Episode(1, "시작", mutableListOf(), "가나다\n\n나나"), Episode(2, "둘째", mutableListOf(), "라마")))

    @Test fun countIgnoresWhitespace() = assertEquals(5, countChars("가 나\n다\t라 마"))

    @Test fun exportThenParseRestores() {
        val p = TextIO.parse("﻿" + TextIO.export(novel()), "x.txt")
        assertEquals("내 소설", p.title)
        assertEquals(listOf(1, 2), p.eps.map { it.n })
        assertEquals(listOf("시작", "둘째"), p.eps.map { it.title })
        assertEquals("가나다\n\n나나", p.eps[0].body)
    }

    @Test fun parseHeaderLines() {
        val p = TextIO.parse("제목줄\n\n1화 하나\n\n본문1\n\n2화 둘\n\n본문2", "b.txt")
        assertEquals("제목줄", p.title); assertEquals(2, p.eps.size); assertEquals("본문2", p.eps[1].body)
    }

    @Test fun parseNoHeadersIsOneEpisode() {
        val p = TextIO.parse("그냥 글", "c.txt")
        assertEquals("c", p.title); assertEquals(1, p.eps.size); assertEquals("1화", p.eps[0].title)
    }

    @Test fun queries() {
        val e = Episode(12, "t", mutableListOf("탑"), "본문 검은 탑")
        assertTrue(TextIO.matches(e, TextIO.query("12화")))
        assertTrue(TextIO.matches(e, TextIO.query("10~20")))
        assertFalse(TextIO.matches(e, TextIO.query("13")))
        assertTrue(TextIO.matches(e, TextIO.query("탑")))
    }
}
