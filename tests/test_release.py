import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import get_exiftool as fetch
import exif_gui as gui


class DownloadTests(unittest.TestCase):
    def test_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'bad.zip'; path.write_bytes(b'wrong')
            with self.assertRaises(ValueError):
                fetch.verify(path, '0'*64)

    def test_cache_is_checked_without_network(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'fixture.zip'; path.write_bytes(b'fixture')
            lock={'filename':path.name,'url':'https://example.invalid/file.zip',
                  'sha256':hashlib.sha256(b'fixture').hexdigest()}
            with patch.object(fetch.urllib.request,'urlopen',side_effect=AssertionError('Network not expected')):
                self.assertEqual(fetch.download(lock,folder),path)
                path.write_bytes(b'corrupt')
                with self.assertRaises(ValueError):fetch.download(lock,folder)

    def fixture(self, folder, entries):
        archive=Path(folder)/'fixture.zip'
        with zipfile.ZipFile(archive,'w') as z:
            for name,content in entries.items():z.writestr(name,content)
        lock={'version':'13.59','sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}
        return archive,lock

    def test_zip_traversal_refused_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            archive,lock=self.fixture(folder,{'../outside.txt':'bad'})
            with self.assertRaises(ValueError):fetch.extract(archive,Path(folder)/'unpacked',lock)
            self.assertFalse((Path(folder)/'outside.txt').exists())

    def test_valid_layout_and_launcher_rename(self):
        with tempfile.TemporaryDirectory() as folder:
            archive,lock=self.fixture(folder,{'exiftool-13.59_64/exiftool(-k).exe':'fixture',
                                             'exiftool-13.59_64/exiftool_files/perl.exe':'fixture'})
            vendor=fetch.extract(archive,Path(folder)/'unpacked',lock)
            self.assertTrue((vendor/'exiftool.exe').is_file())
            self.assertFalse((vendor/'exiftool(-k).exe').exists())

    def test_nonempty_destination_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            archive,lock=self.fixture(folder,{'anything':'fixture'})
            target=Path(folder)/'unpacked';target.mkdir();existing=target/'keep.txt';existing.write_text('keep')
            with self.assertRaises(ValueError):fetch.extract(archive,target,lock)
            self.assertEqual(existing.read_text(),'keep')


class MetadataTests(unittest.TestCase):
    def test_serialization_preserves_values(self):
        data={'imagem.jpg':{'XMP:Title':'ação; "exemplo"\nsegunda linha'}}
        self.assertEqual(json.loads(gui.serialize(data,'json')),data)
        self.assertIn(data['imagem.jpg']['XMP:Title'],gui.serialize(data,'txt'))
        import csv
        rows=list(csv.reader(io.StringIO(gui.serialize(data,'csv')),delimiter=';'))
        self.assertEqual(rows[1][2],data['imagem.jpg']['XMP:Title'])

    def test_decoders_removed(self):
        for name in ('cbor_load','inspect_c2patool','inspector_viewer','hexdump'):
            self.assertFalse(hasattr(gui,name))

    def test_main_actions_present(self):
        for name in ('cmd_add_files','cmd_add_folder','cmd_save','cmd_reload','cmd_clone',
                     'cmd_shift_dates','cmd_clean','cmd_verify','cmd_rename_batch','cmd_script_run'):
            self.assertTrue(callable(getattr(gui.App,name)))

    def test_metadata_removal_args_unchanged_across_languages(self):
        for lang in ('en', 'pt-BR'):
            gui.set_language(lang)
            self.assertEqual(
                gui.build_clean_args(True, True, True),
                ['-jumbf:all=', '-XMP-iptcExt:DigitalSourceType='] + [f'-PNG:{k}=' for k in gui.AI_PNG_KEYS],
            )
            self.assertEqual(
                gui.build_deep_args(True, True, True, False),
                ['-all=', '-jumbf:all=', '-TagsFromFile', '@', '-Orientation', '-ICC_Profile', '-ExifIFD:ColorSpace'],
            )
        gui.set_language('en')

    @unittest.skipUnless(sys.platform=='win32','Windows GUI smoke test')
    def test_headers_icon_and_wrap(self):
        class ET:
            path='test'
            def version(self):return 'test'
            def run(self,*args,**kwargs):raise AssertionError('No binary extraction allowed')
        with tempfile.TemporaryDirectory() as folder:
            cfg=dict(gui.DEFAULT_CFG, language='en')
            app=gui.App(ET(),cfg,str(Path(folder)/'config.json'))
            try:
                app.root.withdraw();app.root.update()
                self.assertEqual(app._app_icon.width(),256)
                self.assertEqual(len(app.nb.tabs()),3)
                app.current=['fixture.jpg']
                app.meta[gui.pkey('fixture.jpg')]={'all':{'XMP:Title':'Example','CBOR:Item':'(Binary data 32 bytes)'}}
                app.refresh_tags_table();app.ttree.selection_set(app.ttree.get_children())
                app.view_headers();app.root.update()
                dialog=next(w for w in app.root.winfo_children() if isinstance(w,gui.tk.Toplevel) and w.title()==app.tr('headers.title'))
                def walk(w):
                    for child in w.winfo_children():
                        yield child
                        yield from walk(child)
                widgets=list(walk(dialog))
                text=next(w for w in widgets if isinstance(w,gui.tk.Text))
                self.assertIn('=== XMP:Title ===\nExample',text.get('1.0','end'))
                self.assertIn('(Binary data 32 bytes)',text.get('1.0','end'))
                horizontal=next(w for w in widgets if isinstance(w,gui.ttk.Scrollbar) and str(w.cget('orient'))=='horizontal')
                toggle=next(w for w in widgets if isinstance(w,gui.ttk.Checkbutton))
                toggle.invoke();app.root.update()
                self.assertEqual(str(text.cget('wrap')),'word');self.assertEqual(horizontal.winfo_manager(),'')
                toggle.invoke();app.root.update()
                self.assertEqual(str(text.cget('wrap')),'none');self.assertEqual(horizontal.winfo_manager(),'grid')
            finally:
                for callback in app.root.tk.call('after','info'):app.root.after_cancel(callback)
                app.root.destroy()


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        gui.reload_locales()
        gui.set_language('en')

    def tearDown(self):
        gui.reload_locales()
        gui.set_language('en')

    def test_locale_catalogs_parity_and_keys(self):
        en = json.loads((ROOT / 'locales' / 'en.json').read_text(encoding='utf-8'))
        pt = json.loads((ROOT / 'locales' / 'pt-BR.json').read_text(encoding='utf-8'))
        en_keys = {k for k in en if k != '_meta'}
        pt_keys = {k for k in pt if k != '_meta'}
        self.assertEqual(en_keys, pt_keys)
        src = (ROOT / 'exif_gui.py').read_text(encoding='utf-8')
        used = set(re.findall(r'\btr\(\s*[\'"]([a-z0-9_.]+)[\'"]', src))
        self.assertEqual(used - en_keys, set())
        self.assertEqual(used - pt_keys, set())

    def test_english_base_fallback_for_missing_keys_and_unknown_locales(self):
        gui._LOCALE_CACHE['pt-BR'].pop('menu.help.about', None)
        self.assertEqual(gui.tr('menu.help.about', lang='pt-BR'), 'About')
        self.assertEqual(gui.tr('menu.help.about', lang='fr-FR'), 'About')
        self.assertEqual(gui.resolve_language({'language': 'fr-FR'}), 'en')

    def test_windows_ui_detection_in_system_mode(self):
        self.assertEqual(gui.DEFAULT_CFG.get('language'), 'system')
        with patch.object(gui, 'detect_system_ui_languages', return_value=['pt-BR', 'en-US']):
            self.assertEqual(gui.resolve_language({'language': 'system'}), 'pt-BR')
        with patch.object(gui, 'detect_system_ui_languages', return_value=['en-US', 'pt-BR']):
            self.assertEqual(gui.resolve_language({'language': 'system'}), 'en')
        with patch.object(gui, 'detect_system_ui_languages', return_value=['es-ES', 'pt-BR']):
            self.assertEqual(gui.resolve_language({'language': 'system'}), 'pt-BR')
        with patch.object(gui, 'detect_system_ui_languages', return_value=['es-ES', 'fr-FR']):
            self.assertEqual(gui.resolve_language({'language': 'system'}), 'en')
        with patch.object(gui, 'detect_system_ui_languages', return_value=[]):
            self.assertEqual(gui.resolve_language({'language': 'system'}), 'en')

    def test_explicit_override_beats_system_detection(self):
        with patch.object(gui, 'detect_system_ui_languages', return_value=['pt-BR']):
            self.assertEqual(gui.resolve_language({'language': 'en'}), 'en')
        with patch.object(gui, 'detect_system_ui_languages', return_value=['en-US']):
            self.assertEqual(gui.resolve_language({'language': 'pt-BR'}), 'pt-BR')

    @unittest.skipUnless(sys.platform=='win32','Windows UI API test')
    def test_windows_display_ui_api_returns_tags(self):
        langs = gui.detect_windows_ui_languages()
        self.assertTrue(isinstance(langs, list) and len(langs) >= 1)
        self.assertTrue(all(isinstance(x, str) and len(x) >= 2 for x in langs))

    def test_build_script_packages_locales(self):
        build_src = (ROOT / 'scripts' / 'build.py').read_text(encoding='utf-8')
        self.assertIn('locales', build_src)

    @unittest.skipUnless(sys.platform=='win32','Windows GUI localization integration test')
    def test_app_system_detection_live_switch_and_persisted_override(self):
        class ET:
            path='test'
            def version(self):return 'test'
            def run(self,*args,**kwargs):raise AssertionError('No binary extraction allowed')

        with tempfile.TemporaryDirectory() as folder:
            cfg_path = str(Path(folder) / 'config.json')
            with patch.object(gui, 'detect_system_ui_languages', return_value=['en-US']):
                app = gui.App(ET(), dict(gui.DEFAULT_CFG), cfg_path)
                try:
                    app.root.withdraw(); app.root.update()
                    self.assertEqual(app.lang, 'en')
                    self.assertEqual(app.nb.tab(app.tab_main, 'text').strip(), 'Main')

                    # Load two files into tree with differing titles (MULTI sentinel) + unsaved edit, then live-switch to pt-BR
                    app.items = {'f1': 'a.jpg', 'f2': 'b.jpg'}
                    app.key2iid = {gui.pkey('a.jpg'): 'f1', gui.pkey('b.jpg'): 'f2'}
                    app.tree.insert('', 'end', iid='f1', values=('a.jpg', '1 KB'))
                    app.tree.insert('', 'end', iid='f2', values=('b.jpg', '1 KB'))
                    app.meta[gui.pkey('a.jpg')] = {'all': {'XMP-dc:Title': 'Title A', 'XMP-dc:Creator': 'Same'}}
                    app.meta[gui.pkey('b.jpg')] = {'all': {'XMP-dc:Title': 'Title B', 'XMP-dc:Creator': 'Same'}}
                    app._suppress = True
                    app.tree.selection_set(['f1', 'f2'])
                    app._suppress = False
                    app._load_selection(['a.jpg', 'b.jpg'])
                    self.assertEqual(app.acc['title'].get(), '‹multiple values›')
                    app.acc['author'].set('Edited Author')

                    app.var_language.set('pt-BR')
                    app._language_changed()
                    app.root.update()

                    self.assertEqual(app.lang, 'pt-BR')
                    self.assertEqual(app.nb.tab(app.tab_main, 'text').strip(), 'Principais')
                    self.assertEqual(app.acc['title'].get(), '‹vários valores›')
                    self.assertEqual(app.orig['title'], '‹vários valores›')
                    self.assertEqual(app.acc['author'].get(), 'Edited Author')
                    self.assertTrue(app.is_dirty())
                    # Verify MULTI sentinel is still ignored when building write args
                    args, _xp, _err, _fd = gui.build_field_args(app.get_values(), app.orig)
                    self.assertFalse(any('Title=' in a for a in args))
                finally:
                    for callback in app.root.tk.call('after', 'info'):
                        app.root.after_cancel(callback)
                    app.root.destroy()

            # Persisted explicit override must win over System mode on next launch
            saved = json.loads(Path(cfg_path).read_text(encoding='utf-8'))
            self.assertEqual(saved.get('language'), 'pt-BR')
            cfg2 = dict(gui.DEFAULT_CFG)
            cfg2.update(saved)
            with patch.object(gui, 'detect_system_ui_languages', return_value=['en-US']):
                app2 = gui.App(ET(), cfg2, cfg_path)
                try:
                    app2.root.withdraw(); app2.root.update()
                    self.assertEqual(app2.lang, 'pt-BR')
                    self.assertEqual(app2.nb.tab(app2.tab_main, 'text').strip(), 'Principais')
                finally:
                    for callback in app2.root.tk.call('after', 'info'):
                        app2.root.after_cancel(callback)
                    app2.root.destroy()


if __name__=='__main__':unittest.main()
