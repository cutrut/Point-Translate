import hashlib
import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
import numpy as np
import point_and_translate as app
from cjk_words import WordDictionary, detect_language, ocr_text_source
ROOT=Path(__file__).resolve().parent.parent


def rect(x1,y1,x2,y2):
    return dict(x1=x1,y1=y1,x2=x2,y2=y1,x3=x2,y3=y2,x4=x1,y4=y2)


class DictionaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.book=WordDictionary()
    @classmethod
    def tearDownClass(cls): cls.book.close()

    def test_cursor_bypasses_greedy_left_match(self):
        text='と言い残した男を追った';span=self.book.scan(text,1,'ja')
        self.assertEqual(text[span.start:span.end],'言い残した')
        self.assertIn('言い残す',self.book.describe(span.entry_id))

    def test_deep_inflections(self):
        for text in ['食べさせられたくなかった','食べさせられませんでした','持って来なかった','聞いてねえ','逃げやがった']:
            with self.subTest(text=text):
                span=self.book.scan(text,0,'ja');self.assertEqual(span.end,len(text));self.assertTrue(span.entry_id)

    def test_halfwidth_source_length(self):
        text='ﾀﾍﾞﾏｼﾀ';span=self.book.scan(text,0,'ja')
        self.assertEqual(span.end,len(text));self.assertIn('食べる',self.book.describe(span.entry_id))

    def test_korean_conjugations_use_english_dictionary(self):
        span=self.book.scan('밥을 먹었습니다',3,'ko');self.assertEqual(span.end,8)
        info=self.book.describe(span.entry_id)
        self.assertIn('먹다',info);self.assertIn('KRDICT EN',info)
        self.assertIn('eat; have; consume; take',self.book.details('먹었습니다','ko'))

    def test_korean_definitions_are_english_in_preview_and_full_results(self):
        for word, meaning in [('학교','school'),('사랑','love'),('안녕','hello')]:
            with self.subTest(word=word):
                span=self.book.scan(word,0,'ko')
                self.assertEqual(span.end,len(word))
                preview=self.book.describe(span.entry_id)
                self.assertIn('KRDICT EN',preview)
                self.assertIn(meaning,self.book.details(word,'ko'))
                if word=='학교':self.assertIn('school',preview)

    def test_bundled_inventory_and_data_exclude_retired_dictionary(self):
        bundled=[item for item in self.book.inventory() if not item.get('custom')]
        self.assertEqual({item['title'] for item in bundled},{'Jitendex','KRDICT EN','CC-CEDICT'})
        self.assertEqual(self.book._db().execute("SELECT COUNT(*) FROM terms WHERE dictionary IN ('KRDICT VI','STDICT')").fetchone()[0],0)
        self.assertEqual(self.book._db().execute('SELECT COUNT(*) FROM dictionaries').fetchone()[0],3)

    def test_chinese_scripts(self):
        for text in ['中华人民共和国','中華人民共和國']:
            self.assertEqual(self.book.scan(text,0,'zh').end,len(text))

    def test_separate_languages(self):
        for entry in self.book.lookup('食べる','zh')['entries']:
            self.assertEqual(self.book._db().execute('SELECT language FROM terms WHERE id=?',(entry['id'],)).fetchone()[0],'zh')
        self.assertTrue(self.book.lookup('食べる','ja')['entries'])

    def test_ambiguous_readings_keep_original_order_and_alternatives(self):
        result=self.book.lookup('今日は図書館で','ja')
        self.assertEqual(result['originalTextLength'],3)
        self.assertEqual(result['entries'][0]['headwords'][0]['reading'],'こんにちは')
        ids=tuple(e['id'] for e in result['entries'][:5])
        self.assertIn('今日 [きょう]',self.book.describe(ids[0],surface='今日は',language='ja',candidate_ids=ids))

    def test_local_cache_does_not_translate(self):
        with mock.patch.object(self.book.bridge,'request',wraps=self.book.bridge.request) as call:
            self.book.lookup('非同期検証用の文章','ja');self.book.lookup('非同期検証用の文章','ja')
        self.assertEqual(call.call_count,1);self.assertEqual(call.call_args.args[0],'lookup')

    def test_hover_does_not_wait(self):
        started=threading.Event();release=threading.Event();old=self.book.bridge.request
        def slow(*args,**kwargs):
            if kwargs.get('text')=='非同期表示試験':started.set();release.wait(2)
            return old(*args,**kwargs)
        with mock.patch.object(self.book.bridge,'request',side_effect=slow):
            before=time.perf_counter();self.assertIsNone(self.book.resolve('非同期表示試験','ja'))
            self.assertLess(time.perf_counter()-before,.05);self.assertTrue(started.wait(2))
            self.assertIsNone(self.book.resolve('非同期表示試験','ja'));release.set();self.book._queue.join()
        self.assertIsNotNone(self.book.resolve('非同期表示試験','ja'))

    def test_worker_recovers_after_crash(self):
        self.book.bridge._process.kill();self.book.bridge._process.wait(timeout=3)
        self.assertTrue(self.book.lookup('復旧後の照合試験','ja')['entries'])

    def test_language_detection(self):
        self.assertEqual(detect_language('設定','ja'),'ja');self.assertEqual(detect_language('設定','zh'),'zh')
        self.assertEqual(detect_language('設定',context='はじめる'),'ja');self.assertEqual(detect_language('시작','zh'),'ko')

    def test_upstream_files_unmodified(self):
        metadata=json.loads((ROOT/'vendor/dictionary_engine/SOURCE.json').read_text());self.assertTrue(metadata['copied_without_modification'])
        for name,digest in metadata['files'].items():
            self.assertEqual(hashlib.sha256((ROOT/'vendor/dictionary_engine'/name).read_bytes()).hexdigest(),digest,name)


class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.book=WordDictionary()
    @classmethod
    def tearDownClass(cls): cls.book.close()

    def hit(self,line,point,lang='ja'):
        engine=mock.Mock();engine.recognize_pil.return_value={'lines':[line]}
        with mock.patch.object(app,'_get_ocr',return_value=engine),mock.patch.object(app,'_word_dictionary',self.book),mock.patch.object(app,'_reading_language',lang):
            return app._hit_token(app._run_ocr(np.zeros((120,500,3),dtype=np.uint8)),point)

    def test_native_character_anchors_merge(self):
        text='食べました';line={'text':text,'bounding_rect':rect(10,40,110,60),'words':[
            {'text':c,'confidence':1,'bounding_rect':rect(10+i*20,40,30+i*20,60)} for i,c in enumerate(text)]}
        t=self.hit(line,(15,50));self.assertEqual((t.word,t.x1,t.y1,t.x2,t.y2),(text,10,40,110,60))

    def test_overlapping_match_starts_at_pointer(self):
        t=self.hit({'text':'と言い残した','bounding_rect':rect(0,0,120,20)},(25,10))
        self.assertEqual((t.word,t.x1,t.x2),('言い残した',20,120))

    def test_glyph_edge_belongs_to_next_glyph(self):
        t=self.hit({'text':'我们今天','bounding_rect':rect(0,0,80,20)},(40,10),'zh')
        self.assertEqual(t.word,'今天')

    def test_vertical_axis(self):
        t=self.hit({'text':'我们今天','bounding_rect':rect(50,20,70,100)},(60,65),'zh')
        self.assertEqual((t.word,t.y1,t.y2),('今天',60,100))

    def test_join_ocr_spaces_by_native_boxes(self):
        line={'text':'食 べ ま し た','bounding_rect':rect(0,0,100,20),'words':[
            {'text':c,'bounding_rect':rect(i*20,0,(i+1)*20,20)} for i,c in enumerate('食べました')]}
        t=self.hit(line,(10,10));self.assertEqual((t.word,t.x1,t.x2),('食べました',0,100))

    def test_large_menu_gap_remains_separate(self):
        line={'text':'我们 今天','bounding_rect':rect(0,0,240,20),'words':[
            {'text':'我们','bounding_rect':rect(0,0,40,20)},{'text':'今天','bounding_rect':rect(200,0,240,20)}]}
        t=self.hit(line,(10,10),'zh');self.assertEqual((t.word,t.x1,t.x2),('我们',0,40))

    def test_low_confidence_not_reintroduced(self):
        line={'text':'我们今天','bounding_rect':rect(0,0,80,20),'words':[
            {'text':'我们','confidence':.99,'bounding_rect':rect(0,0,40,20)},
            {'text':'今天','confidence':.01,'bounding_rect':rect(40,0,80,20)}]}
        self.assertIsNone(self.hit(line,(50,10),'zh'))

    def test_latin_digits_not_split_in_mixed_line(self):
        t=self.hit({'text':'32GB環境','bounding_rect':rect(0,0,120,20)},(10,10))
        self.assertEqual(t.word,'32GB');self.assertIsNone(t.source)

    def test_latin_uses_original_path(self):
        self.assertIsNone(ocr_text_source({'text':'hello world'}))

    def test_source_match_survives_pixel_change(self):
        hit=self.hit({'text':'食べました','bounding_rect':rect(0,0,100,20)},(10,10))
        t=app.Token('食',0,0,20,20,language='ja',source=hit.source,source_offset=0)
        self.assertTrue(app._matches_source_word(hit,t))
        t.source=ocr_text_source({'text':'読みました','bounding_rect':rect(0,0,100,20)},'ja')
        self.assertFalse(app._matches_source_word(hit,t))


if __name__=='__main__':unittest.main()
