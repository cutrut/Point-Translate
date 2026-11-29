import os
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path

from portable_ocr import tsv_lines, vision_rectangle
from portable_platform import key_code


class OcrAdapters(unittest.TestCase):
    def test_tsv_groups_boxes_and_keeps_japanese_native_line_spacing(self):
        tsv = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
        tsv += '5\t1\t1\t1\t1\t1\t10\t20\t20\t25\t95\t日本\n'
        tsv += '5\t1\t1\t1\t1\t2\t30\t20\t15\t25\t90\t語\n'
        result = tsv_lines(tsv, '日本語\n')
        self.assertEqual(result['text'], '日本語')
        self.assertEqual(result['lines'][0]['bounding_rect']['x3'],45)
        self.assertEqual(result['lines'][0]['words'][0]['confidence'], .95)

    def test_vision_flips_origin_and_scales_to_screen_coordinates(self):
        rect = types.SimpleNamespace(origin=types.SimpleNamespace(x=.1,y=.2),size=types.SimpleNamespace(width=.3,height=.1))
        result = vision_rectangle(rect,1000,500)
        self.assertEqual((result['x1'],result['y1'],result['x3'],result['y3']), (100,350,400,400))

    @unittest.skipUnless(sys.platform.startswith('linux'),'Bundled Linux OCR')
    def test_real_bundled_ocr_reads_a_rendered_image(self):
        from portable_ocr import TesseractEngine
        from PIL import Image, ImageDraw, ImageFont
        image=Image.new('RGB',(750,180),'white')
        font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',48)
        ImageDraw.Draw(image).text((24,55),'Point Translate 123',font=font,fill='black')
        result=TesseractEngine(lambda:'en').recognize_pil(image)
        self.assertIn('Point Translate 123',result['text'])
        self.assertTrue(all(w['bounding_rect']['x3']>w['bounding_rect']['x1'] for line in result['lines'] for w in line['words']))


class KeyboardAdapters(unittest.TestCase):
    def test_platform_vk_does_not_override_character(self):
        # macOS virtual keycode 8 is C, whereas Windows code 8 is Backspace.
        self.assertEqual(key_code(types.SimpleNamespace(vk=8,char='c')),ord('C'))
        self.assertEqual(key_code(types.SimpleNamespace(vk=54,char='\x03')),ord('C'))
        self.assertEqual(key_code(types.SimpleNamespace(name='alt_l')),0xa4)
        self.assertEqual(key_code(types.SimpleNamespace(name='f9')),0x78)


@unittest.skipUnless(sys.platform.startswith('linux'),'Real POSIX process suspension')
class PauseIntegration(unittest.TestCase):
    def test_independent_guardian_resumes_after_control_pipe_closes(self):
        import psutil
        from process_pause import GuardianSession
        target=subprocess.Popen([sys.executable,'-c','import time; time.sleep(15)'])
        session=None
        try:
            session=GuardianSession(target.pid)
            process=psutil.Process(target.pid)
            self.assertEqual(process.status(),psutil.STATUS_STOPPED)
            session._release_pipe()
            session.process.wait(timeout=3)
            session.process.stdout.close()
            limit=time.monotonic()+3
            while process.status()==psutil.STATUS_STOPPED and time.monotonic()<limit: time.sleep(.02)
            self.assertNotEqual(process.status(),psutil.STATUS_STOPPED)
        finally:
            if session is not None and session.alive(): session.resume()
            target.terminate();target.wait(timeout=3)


if __name__=='__main__':unittest.main()
