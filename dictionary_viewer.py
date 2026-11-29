"""Scrollable offline dictionary results, separate from game overlays."""
from __future__ import annotations

import queue
import threading
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from dictionary_importer import ImportCancelled
from ui_i18n import UiBindings, tr


class DictionaryViewer(tk.Toplevel):
    def __init__(self, owner, book, text='', language='ja', on_import=None):
        super().__init__(owner)
        self.i18n = UiBindings(self)
        self.i18n.add(lambda: self.title(tr('dict_title')))
        self.geometry('1020x720')
        self.minsize(900, 600)
        self.book = book
        self.on_import = on_import
        self.importing = False
        self.import_cancel = threading.Event()
        self.import_result = None
        self.generation = 0
        self.messages = queue.SimpleQueue()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='dictionary-details')
        self.pending = None
        self.poll_id = None
        self.alive = True
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<Destroy>', self._on_destroy, add='+')
        tabs = ttk.Notebook(self)
        tabs.pack(fill='both', expand=True, padx=10, pady=10)
        search_page = ttk.Frame(tabs, padding=10)
        tabs.add(search_page)
        self.i18n.add(lambda: tabs.tab(search_page, text=tr('search_tab')))
        bar = ttk.Frame(search_page)
        bar.pack(fill='x')
        self.query = tk.StringVar(self, value=text)
        field = ttk.Entry(bar, textvariable=self.query)
        field.pack(side='left', fill='x', expand=True)
        field.bind('<Return>', lambda event: self.search())
        self.language = tk.StringVar(self, value=language if language in ('ja', 'ko', 'zh') else 'ja')
        ttk.Combobox(bar, state='readonly', textvariable=self.language,
                     values=('ja', 'ko', 'zh'), width=5).pack(side='left', padx=8)
        self.i18n.text(ttk.Button(bar, command=self.search), 'search_button').pack(side='left')
        self.status = self.i18n.variable('search_hint')
        ttk.Label(search_page, textvariable=self.status, wraplength=950).pack(anchor='w', pady=8)
        self.output = ScrolledText(search_page, wrap='word', font=('Segoe UI', 12),
                                   state='disabled', padx=10, pady=10)
        self.output.pack(fill='both', expand=True)
        packs_page = ttk.Frame(tabs, padding=10)
        tabs.add(packs_page)
        self.i18n.add(lambda: tabs.tab(packs_page, text=tr('installed_tab')))
        toolbar = ttk.Frame(packs_page)
        toolbar.pack(fill='x', pady=(0, 8))
        self.i18n.text(ttk.Label(toolbar), 'import_language').pack(side='left')
        self.import_code = self.language.get()
        self.import_language = tk.StringVar(self)
        self.import_selector = ttk.Combobox(toolbar, state='readonly', textvariable=self.import_language, width=14)
        self.import_selector.pack(side='left', padx=8)
        self.import_selector.bind('<<ComboboxSelected>>', self._import_language_selected)
        self.i18n.add(self._refresh_import_languages)
        self.import_button = self.i18n.text(ttk.Button(toolbar, command=self.add_dictionary), 'import_button')
        self.import_button.pack(side='left')
        self.import_priority = tk.BooleanVar(self, value=False)
        self.priority_button = self.i18n.text(ttk.Checkbutton(
            toolbar, variable=self.import_priority), 'import_priority')
        self.priority_button.pack(side='left', padx=10)
        self.i18n.text(ttk.Label(packs_page, wraplength=950), 'import_help').pack(anchor='w', pady=(0, 8))
        progress_row = ttk.Frame(packs_page)
        progress_row.pack(side='bottom', fill='x', pady=(8, 0))
        self.import_progress = ttk.Progressbar(progress_row, maximum=100, mode='determinate')
        self.import_progress.pack(side='left', fill='x', expand=True)
        self.cancel_button = self.i18n.text(ttk.Button(
            progress_row, state='disabled', command=self.import_cancel.set), 'cancel_import')
        self.cancel_button.pack(side='right', padx=(8, 0))
        self.import_status = self.i18n.variable('custom_hint')
        self.i18n.add(self._render_import_result)
        ttk.Label(packs_page, textvariable=self.import_status, wraplength=950).pack(
            side='bottom', anchor='w', pady=(8, 0))
        listing = ttk.Frame(packs_page)
        listing.pack(fill='both', expand=True)
        tree = self.tree = ttk.Treeview(listing, columns=('language', 'terms', 'meta', 'kanji', 'kind'), height=16)
        self.i18n.add(lambda: tree.heading('#0', text=tr('column_dictionary')))
        tree.column('#0', width=280)
        for column, key in (('language', 'column_language'), ('terms', 'column_terms'),
                            ('meta', 'column_meta'), ('kanji', 'column_kanji'), ('kind', 'column_source')):
            self.i18n.add(lambda column=column, key=key: tree.heading(column, text=tr(key)))
            tree.column(column, width=130, anchor='e' if column != 'kind' else 'center')
        scrollbar = ttk.Scrollbar(listing, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)
        self.i18n.add(self.refresh_inventory)
        self.poll_id = self.after(50, self.poll)
        if text:
            self.search()
        field.focus_set()

    def _refresh_import_languages(self):
        self.import_codes = ('ja', 'zh', 'ko')
        self.import_labels = tuple(tr(key) for key in ('japanese', 'chinese', 'korean'))
        self.import_selector.configure(values=self.import_labels)
        self.import_language.set(self.import_labels[self.import_codes.index(self.import_code)])

    def _import_language_selected(self, event=None):
        self.import_code = self.import_codes[self.import_labels.index(self.import_language.get())]

    def search(self):
        text, language = self.query.get().strip(), self.language.get()
        if not text:
            return
        self.generation += 1
        generation = self.generation
        self.status.message('searching')
        if self.pending:
            self.pending.cancel()
        def work():
            if not self.alive or generation != self.generation:
                return
            try:
                content = self.book.details(text, language)
            except Exception as error:
                content = tr('search_failed', error=str(error))
            self.messages.put(('search', generation, content))
        self.pending = self.executor.submit(work)

    def refresh_inventory(self):
        selected = {self.tree.item(node, 'text') for node in self.tree.selection()}
        items = self.book.inventory()
        for node in self.tree.get_children():
            self.tree.delete(node)
        for item in items:
            node = self.tree.insert('', 'end', text=item['title'], values=(item['language'],
                f"{item.get('terms', 0):,}", f"{item.get('term_meta', 0):,}", f"{item.get('kanji', 0):,}",
                tr('custom' if item.get('custom') else 'bundled')))
            if item['title'] in selected:
                self.tree.selection_add(node)

    def add_dictionary(self):
        if self.importing:
            return
        path = filedialog.askopenfilename(parent=self, title=tr('import_dialog'),
            filetypes=[(tr('zip_filter'), '*.zip')])
        if not path:
            return
        language, priority = self.import_code, self.import_priority.get()
        self.importing = True
        self.import_result = None
        self.import_cancel.clear()
        self.import_button.configure(state='disabled')
        self.import_selector.configure(state='disabled')
        self.priority_button.configure(state='disabled')
        self.cancel_button.configure(state='normal')
        self.import_progress['value'] = 0
        self.import_status.message('import_start')

        def progress(percent, message):
            self.messages.put(('import-progress', percent, message))

        def work():
            try:
                result = self.book.import_dictionary(path, language, priority=priority,
                    progress=progress, cancel=self.import_cancel)
                self.messages.put(('import-done', result))
            except ImportCancelled:
                self.messages.put(('import-cancelled', ''))
            except Exception as error:
                self.messages.put(('import-error', str(error)))
        threading.Thread(target=work, daemon=True, name='dictionary-import').start()

    def _finish_import(self):
        self.importing = False
        self.import_button.configure(state='normal')
        self.import_selector.configure(state='readonly')
        self.priority_button.configure(state='normal')
        self.cancel_button.configure(state='disabled')

    def _render_import_result(self):
        result = self.import_result
        if result is None:
            return
        summary = tr('import_done', title=result['title'], terms=result['terms'],
                     meta=result['term_meta'], kanji=result['kanji'])
        applied = tr('import_restart' if result.get('restart_required') else 'import_applied')
        media = tr('import_media') if result.get('has_media') else ''
        self.import_status.set(' '.join(s for s in (summary, applied, media) if s))

    def poll(self):
        while not self.messages.empty():
            message = self.messages.get()
            kind = message[0]
            if kind == 'import-progress':
                self.import_progress['value'] = message[1]
                self.import_status.set(message[2])
                if message[1] >= 98:
                    self.cancel_button.configure(state='disabled')
                continue
            if kind.startswith('import-'):
                self._finish_import()
                if kind == 'import-done':
                    self.import_result = message[1]
                    self.import_progress['value'] = 100
                    self.refresh_inventory()
                    self._render_import_result()
                    if self.on_import:
                        self.on_import()
                    if self.query.get().strip():
                        self.search()
                else:
                    self.import_progress['value'] = 0
                    if kind == 'import-cancelled':
                        self.import_status.message('import_cancelled')
                    else:
                        self.import_status.set(message[1])
                        messagebox.showerror(tr('import_failed'), message[1], parent=self)
                continue
            _, generation, content = message
            if generation != self.generation:
                continue
            self.output.configure(state='normal')
            self.output.delete('1.0', 'end')
            self.output.insert('1.0', content)
            self.output.configure(state='disabled')
            self.status.message('search_done')
        self.poll_id = self.after(50, self.poll)

    def close(self):
        self._cleanup()
        self.destroy()

    def _on_destroy(self, event):
        if event.widget is self:
            self._cleanup()

    def _cleanup(self):
        if not self.alive:
            return
        self.alive = False
        self.import_cancel.set()
        self.generation += 1
        if self.poll_id is not None:
            self.after_cancel(self.poll_id)
        self.executor.shutdown(wait=False, cancel_futures=True)
