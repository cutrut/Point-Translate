"""Native Vision OCR on macOS and bundled Tesseract on Linux.

Both adapt their results to the original OCR line/word contract; dictionary
segmentation and lookup remain in the original application/JS engine.
"""
from __future__ import annotations
import csv
import io
import sys
from pathlib import Path


def quad(left, top, right, bottom):
    return dict(x1=left, y1=top, x2=right, y2=top, x3=right, y3=bottom, x4=left, y4=bottom)


def tsv_lines(tsv, native_text=''):
    groups = {}
    fields = 'level page_num block_num par_num line_num word_num left top width height conf text'.split()
    # The native Tesseract API omits the CLI TSV header.
    rows = csv.DictReader(io.StringIO(tsv), delimiter='\t', fieldnames=None if tsv.startswith('level\t') else fields)
    for word in rows:
        text = (word.get('text') or '').strip()
        if word.get('level') != '5' or not text:
            continue
        key = tuple(word[name] for name in ('page_num', 'block_num', 'par_num', 'line_num'))
        left, top, width, height = (int(word[name]) for name in ('left', 'top', 'width', 'height'))
        group = groups.setdefault(key, [])
        group.append(dict(text=text, bounding_rect=quad(left, top, left+width, top+height),
                          confidence=max(0., float(word.get('conf', 0)) / 100)))
    native_lines = [line.strip() for line in native_text.splitlines() if line.strip()]
    lines = []
    for index, words in enumerate(groups.values()):
        boxes = [w['bounding_rect'] for w in words]
        text = native_lines[index] if len(native_lines) == len(groups) else ' '.join(w['text'] for w in words)
        lines.append(dict(text=text, words=words, bounding_rect=quad(
            min(b['x1'] for b in boxes), min(b['y1'] for b in boxes),
            max(b['x3'] for b in boxes), max(b['y3'] for b in boxes))))
    return dict(text='\n'.join(line['text'] for line in lines), text_angle=0, lines=lines)


class TesseractEngine:
    def __init__(self, preferred=lambda: 'auto'):
        from app_paths import BUNDLE_ROOT
        import tesserocr
        self.preferred = preferred
        self.library = tesserocr
        self.data = BUNDLE_ROOT / 'runtime/tessdata'
        if not (self.data / 'eng.traineddata').is_file():
            raise RuntimeError('Bundled OCR language data is missing.')
        self.api = None
        self.language = None

    def recognize_pil(self, image):
        choice = self.preferred()
        language = {'ja': 'jpn+eng', 'ko': 'kor+eng', 'zh': 'chi_sim+chi_tra+eng',
                    'en': 'eng'}.get(choice, 'jpn+kor+chi_sim+chi_tra+eng')
        if self.language != language:
            if self.api is not None:
                self.api.End()
            self.api = self.library.PyTessBaseAPI(path=str(self.data), lang=language,
                                                psm=self.library.PSM.AUTO)
            self.language = language
        self.api.SetImage(image.convert('RGB'))
        self.api.Recognize()
        return tsv_lines(self.api.GetTSVText(0), self.api.GetUTF8Text())


def vision_rectangle(rect, width, height):
    return quad(round(rect.origin.x * width), round((1-rect.origin.y-rect.size.height) * height),
                round((rect.origin.x+rect.size.width)*width), round((1-rect.origin.y)*height))


class VisionEngine:
    def __init__(self, preferred=lambda: 'auto'):
        import Vision
        import Foundation
        self.vision, self.foundation, self.preferred = Vision, Foundation, preferred

    def recognize_pil(self, image):
        Vision, Foundation = self.vision, self.foundation
        encoded = io.BytesIO()
        image.convert('RGB').save(encoded, format='PNG')
        data = encoded.getvalue()
        nsdata = Foundation.NSData.dataWithBytes_length_(data, len(data))
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setUsesLanguageCorrection_(False)
        supported, error = request.supportedRecognitionLanguagesAndReturnError_(None)
        if error:
            raise RuntimeError(str(error))
        desired = {'ja': ['ja-JP', 'en-US'], 'ko': ['ko-KR', 'en-US'],
                   'zh': ['zh-Hans', 'zh-Hant', 'en-US'], 'en': ['en-US']}.get(
                       self.preferred(), ['ja-JP', 'ko-KR', 'zh-Hans', 'zh-Hant', 'en-US'])
        languages = [language for language in desired if language in supported]
        if not languages:
            raise RuntimeError('This macOS version does not provide the requested OCR language.')
        request.setRecognitionLanguages_(languages)
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(nsdata, {})
        success, error = handler.performRequests_error_([request], None)
        if not success:
            raise RuntimeError(str(error))
        lines = []
        for observation in request.results() or []:
            candidates = observation.topCandidates_(1)
            if not candidates:
                continue
            candidate = candidates[0]
            text = str(candidate.string())
            words, offset = [], 0
            # Character ranges use UTF-16 offsets, including supplementary glyphs.
            for char in text:
                length = len(char.encode('utf-16-le')) // 2
                if not char.isspace():
                    box, error = candidate.boundingBoxForRange_error_((offset, length), None)
                    if box is not None:
                        words.append(dict(text=char, confidence=float(candidate.confidence()),
                                          bounding_rect=vision_rectangle(box.boundingBox(), *image.size)))
                offset += length
            # Latin strings need whole word boxes; CJK gets native per-glyph boxes.
            if not any('\u3000' <= c <= '\u9fff' or '\uac00' <= c <= '\ud7af' for c in text):
                import re
                words = []
                for match in re.finditer(r'\S+', text):
                    start = len(text[:match.start()].encode('utf-16-le')) // 2
                    count = len(match.group().encode('utf-16-le')) // 2
                    box, error = candidate.boundingBoxForRange_error_((start, count), None)
                    if box is not None:
                        words.append(dict(text=match.group(), confidence=float(candidate.confidence()),
                                          bounding_rect=vision_rectangle(box.boundingBox(), *image.size)))
            lines.append(dict(text=text, words=words,
                              bounding_rect=vision_rectangle(observation.boundingBox(), *image.size)))
        return dict(text='\n'.join(line['text'] for line in lines), text_angle=0, lines=lines)


def create_engine(preferred=lambda: 'auto'):
    if sys.platform == 'darwin':
        return VisionEngine(preferred)
    if sys.platform.startswith('linux'):
        return TesseractEngine(preferred)
    raise RuntimeError('The portable OCR backend supports macOS and Linux.')
