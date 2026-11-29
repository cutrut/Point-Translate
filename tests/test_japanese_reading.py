import unittest
from unittest import mock

import point_and_translate as app
from cjk_words import WordDictionary
from japanese_reading import pronunciation, surface_hiragana, to_hiragana, to_romaji


class ReadingTests(unittest.TestCase):
    def test_romaji_for_common_reading_features(self):
        cases = {'がっこう': 'gakkou', 'にほんご': 'nihongo', 'しんよう': "shin'you",
                 'しんいち': "shin'ichi", 'まっちゃ': 'matcha', 'まっしろ': 'masshiro',
                 'とうきょう': 'toukyou', 'コーヒー': 'koohii', 'カフェ': 'kafe',
                 'ティッシュ': 'tisshu', 'ちぢむ': 'chijimu', 'ヴァイオリン': 'vaiorin'}
        for kana, expected in cases.items():
            with self.subTest(kana=kana):
                self.assertEqual(to_romaji(kana), expected)

    def test_halfwidth_and_combining_characters(self):
        self.assertEqual(to_hiragana('ﾀﾍﾞﾏｼﾀ'), 'たべました')
        self.assertEqual(to_hiragana('カ\u3099ッコウ'), 'がっこう')

    def test_surface_conjugation_is_preserved(self):
        cases = [('食べました', '食べる', 'たべる', 'たべました'),
                 ('読みませんでした', '読む', 'よむ', 'よみませんでした'),
                 ('高かった', '高い', 'たかい', 'たかかった'),
                 ('行った', '行く', 'いく', 'いった'),
                 ('勉強しました', '勉強する', 'べんきょうする', 'べんきょうしました')]
        for surface, lemma, reading, expected in cases:
            with self.subTest(surface=surface):
                self.assertEqual(surface_hiragana(surface, lemma, reading), expected)

    def test_kuru_reading_changes_with_conjugation(self):
        cases = {'来ました': 'きました', '来た': 'きた', '来て': 'きて',
                 '来ない': 'こない', '来なかった': 'こなかった', '来よう': 'こよう',
                 '来させる': 'こさせる', '来られる': 'こられる', '来い': 'こい'}
        for surface, expected in cases.items():
            with self.subTest(surface=surface):
                self.assertEqual(surface_hiragana(surface, '来る', 'くる'), expected)
        self.assertEqual(surface_hiragana('出来ました', '出来る', 'できる'), 'できました')
        self.assertEqual(surface_hiragana('持って来ました', '持って来る', 'もってくる'), 'もってきました')

    def test_unknown_kanji_is_not_assigned_an_invented_reading(self):
        self.assertIsNone(pronunciation('𠮷'))
        self.assertIsNone(surface_hiragana('東京', '大阪', 'おおさか'))
        self.assertEqual(pronunciation('リデル').hiragana, 'りでる')


class DictionaryReadingIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = WordDictionary()

    @classmethod
    def tearDownClass(cls):
        cls.book.close()

    def token(self, word, x=0):
        span = self.book.scan(word, 0, 'ja')
        self.assertEqual(span.end, len(word))
        return app.Token(word, x, 0, x+100, 20, span.entry_id, 'ja')

    def test_dictionary_reading_for_noun_and_inflected_verb(self):
        for surface, hiragana, romaji in [('学校', 'がっこう', 'gakkou'),
                                          ('食べました', 'たべました', 'tabemashita')]:
            token = self.token(surface)
            result = self.book.pronounce(surface, token.entry_id)
            self.assertEqual((result.hiragana, result.romaji), (hiragana, romaji))

    def test_lookup_shows_reading_before_deepl_and_keeps_it_afterwards(self):
        token = self.token('食べました')
        with mock.patch.object(app, '_word_dictionary', self.book), mock.patch.object(app, '_request_id', 500):
            app._set_lookup_result(token, 500, snapshot=[token])
            def translate(text, request_id):
                self.assertIn('ひらがな: たべました', app._hover.meaning)
                self.assertIn('Romaji: tabemashita', app._hover.meaning)
                return 'đã ăn'
            with mock.patch.object(app, 'translate', side_effect=translate):
                app._translate_hit(token, 500)
            self.assertIn('ひらがな: たべました', app._hover.meaning)
            self.assertIn('Romaji: tabemashita', app._hover.meaning)
            self.assertIn('DeepL: đã ăn', app._hover.meaning)

    def test_phrase_selection_also_shows_readings(self):
        tokens = [self.token('日本語'), self.token('食べました', x=100)]
        with mock.patch.object(app, '_word_dictionary', self.book), \
             mock.patch.object(app, '_request_id', 501), \
             mock.patch.object(app, 'translate', return_value='fresh'):
            app._flush_ctrl_buffer(tokens, 501)
            self.assertIn('ひらがな: にほんごたべました', app._hover.meaning)
            self.assertIn('Romaji: nihongo tabemashita', app._hover.meaning)

    def test_missing_reading_does_not_block_translation(self):
        token = app.Token('𠮷', 0, 0, 20, 20, language='ja')
        with mock.patch.object(app, '_word_dictionary', self.book), \
             mock.patch.object(app, '_request_id', 502), \
             mock.patch.object(app, 'translate', return_value='fresh'):
            app._set_lookup_result(token, 502, snapshot=[token])
            app._translate_hit(token, 502)
            self.assertIn('Reading unavailable', app._hover.meaning)
            self.assertIn('DeepL: fresh', app._hover.meaning)

    def test_chinese_reading_stays_pinyin(self):
        span = self.book.scan('中文', 0, 'zh')
        info = self.book.describe(span.entry_id, surface='中文', language='zh')
        self.assertNotIn('ひらがな:', info)
        self.assertNotIn('Romaji:', info)
        self.assertIn('CC-CEDICT', info)


if __name__ == '__main__':
    unittest.main()
