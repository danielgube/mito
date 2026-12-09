import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from mito.engine import Engine
from mito.profile_transfer import export_profile, import_profile, read_export
from mito.storage import YitoError, write_json


class ProfileTransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.engine = Engine(self.root/'instance')
        self.engine.initialize()
        self.manifest = {'version':'1','url':'https://example.org/app.zip','hash':'0'*64,'bin':'app.exe'}
        self.bucket({'tool':self.manifest})
        self.file = self.root/'shared.json'
        write_json(self.file, {'apps':['main/tool']})

    def bucket(self, apps):
        write_json(self.engine.root/'core/buckets/main.json', {'apps':apps})

    def fetch(self, url, path, expected, **kwargs):
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('app.exe', b'fixture')

    def test_export_has_only_active_catalog_names(self):
        self.engine.create_profile('private-name', 'private-workspace')
        self.bucket({'tool':dict(self.manifest, notes='SECRET_TOKEN',env_set={'APP_SECRET':'SECRET_TOKEN'})})
        with patch('mito.engine.download', self.fetch):
            self.engine.install('main/tool', 'private-name', log=lambda _:None)
        profile = self.engine.profile('private-name')
        profile['env'] = {'TOKEN':'SECRET_TOKEN'}
        self.engine.save_profile('private-name',profile)
        path = export_profile(self.engine,'private-name',self.root/'export.json',log=lambda _:None)
        # Las variables viajan; las de nombre de credencial, como XXX.
        self.assertEqual(json.loads(path.read_text()), {'apps':['main/tool'],'env':{'TOKEN':'XXX'}})
        self.assertNotIn('SECRET',path.read_text())
        with self.assertRaises(FileExistsError):
            export_profile(self.engine,'private-name',path)

    def test_import_review_reuse_and_empty_environment(self):
        self.bucket({'tool':dict(self.manifest,version='2')})
        with patch('mito.engine.download', self.fetch):
            existing = self.engine.install('main/tool', log=lambda _:None)
        seen = []
        def review(records):
            seen.append(records)
            return True
        with patch('mito.engine.download') as fetch:
            name = import_profile(self.engine,self.file,'new',review,log=lambda _:None)
            fetch.assert_not_called()
        profile = self.engine.profile(name)
        self.assertEqual(profile, {'workspace':'new','apps':list(existing),'env':{}})
        self.assertEqual(next(iter(seen[0].values()))['version'],'2')

    def test_cancel_review_and_unsigned_dependency_leave_no_profile(self):
        dep = dict(self.manifest); dep.pop('hash')
        self.bucket({'tool':dict(self.manifest,depends='dep'),'dep':dep})
        with patch('mito.engine.download') as fetch:
            with self.assertRaises(YitoError):
                import_profile(self.engine,self.file,'new',lambda _:False,log=lambda _:None)
            with self.assertRaises(YitoError):
                import_profile(self.engine,self.file,'new',lambda _:True,lambda _:False,log=lambda _:None)
            fetch.assert_not_called()
        self.assertNotIn('new',self.engine.profiles())
        with patch('mito.engine.download',self.fetch):
            import_profile(self.engine,self.file,'new',lambda _:True,lambda _:True,log=lambda _:None)
        self.assertEqual(len(self.engine.profile('new')['apps']),2)

    def test_failure_and_existing_name_do_not_replace_profiles(self):
        with patch('mito.engine.download',side_effect=OSError('download failed')):
            with self.assertRaises(OSError):
                import_profile(self.engine,self.file,'new',lambda _:True,log=lambda _:None)
        self.assertNotIn('new',self.engine.profiles())
        self.engine.create_profile('existing')
        before = self.engine.profile('existing')
        with patch('mito.engine.download') as fetch, self.assertRaises(YitoError):
            import_profile(self.engine,self.file,'existing',lambda _:True)
        fetch.assert_not_called()
        self.assertEqual(self.engine.profile('existing'),before)

    def test_pinned_version_is_exported_and_reproduced_as_pinned(self):
        self.engine.create_profile('source')
        old = dict(self.manifest, version='0.9')
        pin = {'version':'0.9','source':'git','commit':'a'*40}
        with patch('mito.engine.download', self.fetch):
            self.engine.install('main/tool', 'source', log=lambda _:None, manifests={'main/tool':old}, pins={'main/tool':pin})
        # Las integraciones con el host son estado de la instancia, nunca del archivo.
        write_json(self.engine.root/'core/state/host-exposed-links.json', {'main/tool':{'data':[{'relative':'Tool','backup':None}]}})
        write_json(self.engine.root/'core/state/host-applications.json', {'0123456789abcdef':'C:\\Host\\app.exe'})
        path = export_profile(self.engine,'source',self.root/'pinned.json')
        self.assertEqual(json.loads(path.read_text()), {'apps':['main/tool'],'pinned':{'main/tool':'0.9'}})
        self.assertNotIn('Host', path.read_text())
        self.assertEqual(read_export(path), {'apps':['main/tool'],'inactive':[],'pinned':{'main/tool':'0.9'},'env':{},'trust':[],'setup':[]})
        # Otra instancia: el catálogo va por la 1, pero se instala y retiene la 0.9.
        other = Engine(self.root/'other')
        other.initialize()
        write_json(other.root/'core/buckets/main.json', {'apps':{'tool':self.manifest}})
        seen = []
        def resolve(root, catalog, key, version, log=print):
            seen.append((key, version))
            return old, pin
        with patch('mito.versions.resolve', resolve), patch('mito.engine.download', self.fetch):
            import_profile(other, path, 'copy', lambda records: seen.append(dict(records)) or True, log=lambda _:None)
        self.assertEqual(seen[0], ('main/tool','0.9'))
        record = other.installed()['main/tool']
        self.assertEqual((record['version'], record['pinned']), ('0.9', pin))
        self.assertEqual(seen[1]['main/tool']['pinned'], pin)

    def test_env_travels_portable_with_secrets_masked_and_reviewed(self):
        self.engine.create_profile('source')
        with patch('mito.engine.download', self.fetch):
            self.engine.install('main/tool', 'source', log=lambda _:None)
        profile = self.engine.profile('source')
        root = str(self.engine.root)
        profile['env'] = {'JAVA_TOOL_OPTIONS': '-Djavax.net.ssl.trustStoreType=Windows-ROOT',
                          'KAFKA_HOME': root + '\\core\\apps\\main\\kafka',
                          'TRUSTSTORE': '-Dx=' + root.upper() + '\\home\\ca.p12',
                          'NEXUS_PASSWORD': 'hunter2', 'GITLAB_TOKEN': '%MY_TOKEN%',
                          'EXTERNAL': r'D:\tools\bin'}
        self.engine.save_profile('source', profile)
        logs = []
        path = export_profile(self.engine, 'source', self.root/'env.mito.json', log=logs.append)
        shared = json.loads(path.read_text())['env']
        self.assertNotIn(root.casefold(), path.read_text().casefold())
        self.assertEqual(shared['KAFKA_HOME'], '%MITO_ROOT%\\core\\apps\\main\\kafka')
        self.assertEqual(shared['TRUSTSTORE'], '-Dx=%MITO_ROOT%\\home\\ca.p12')
        self.assertEqual(shared['NEXUS_PASSWORD'], 'XXX')
        self.assertEqual(shared['GITLAB_TOKEN'], '%MY_TOKEN%')  # Una referencia no es un secreto.
        self.assertTrue(any('NEXUS_PASSWORD' in line for line in logs))
        other = self.other_instance()
        seen = []
        def review(records, items=(), env=(), trust=(), inactive=()):
            seen.append(env)
            return True
        with patch('mito.engine.download', self.fetch):
            import_profile(other, path, 'copy', review, log=lambda _:None)
        states = {key: state for key, _, state in seen[0]}
        self.assertEqual(states['NEXUS_PASSWORD'], 'secret')
        self.assertEqual(states['EXTERNAL'], 'local')
        self.assertEqual(states['KAFKA_HOME'], '')
        self.assertEqual(other.profile('copy')['env'], shared)
        # El motor expande sólo las variables de MITO en cada entorno.
        env = other.environment('copy')
        self.assertEqual(env['KAFKA_HOME'], str(other.root) + '\\core\\apps\\main\\kafka')
        self.assertEqual(env['GITLAB_TOKEN'], '%MY_TOKEN%')

    def test_inactive_components_travel_and_install_without_activation(self):
        self.bucket({'tool': self.manifest, 'extra': dict(self.manifest, url='https://example.org/extra.zip')})
        self.engine.create_profile('source')
        with patch('mito.engine.download', self.fetch):
            self.engine.install('main/tool', 'source', log=lambda _:None)
            self.engine.install('main/extra', log=lambda _:None)
        installed = {record['key']: installation for installation, record in self.engine.installed().items()}
        path = export_profile(self.engine, 'source', self.root/'mixed.mito.json', log=lambda _:None,
                              include=[installed['main/extra'], 'main/tool'])
        # Un activo incluido de nuevo no se duplica en inactive.
        self.assertEqual(json.loads(path.read_text()), {'apps': ['main/tool'], 'inactive': ['main/extra']})
        with self.assertRaises(YitoError):
            export_profile(self.engine, 'source', self.root/'missing.mito.json', include=['main/absent'])
        other = self.other_instance()
        write_json(other.root/'core/buckets/main.json', {'apps': {'tool': self.manifest,
            'extra': dict(self.manifest, url='https://example.org/extra.zip')}})
        seen = []

        def review(records, items=(), env=(), trust=(), inactive=()):
            seen.append(list(inactive))
            return True
        with patch('mito.engine.download', self.fetch), patch('mito.terminal.prepare'):
            import_profile(other, path, 'copy', review, log=lambda _:None)
        self.assertEqual(seen, [['main/extra']])
        keys = {record['key'] for record in other.installed().values()}
        self.assertEqual(keys, {'main/tool', 'main/extra'})
        active = {other.installed()[i]['key'] for i in other.profile('copy')['apps']}
        self.assertEqual(active, {'main/tool'})

    def test_import_downloads_missing_catalogs_only(self):
        from mito.profile_transfer import ensure_catalogs
        (self.engine.root/'config.properties').write_text(
            'bucket.main=https://github.com/example/main\nbucket.extras=https://github.com/example/extras\n'
            'bucket.java=https://github.com/example/java\n', encoding='utf-8')
        # main ya existe (setUp); extras y java faltan.
        imported = []
        with patch.object(self.engine.catalog, 'import_bucket', side_effect=lambda name, source: imported.append(name) or 1):
            # Si lo que necesita el profile ya está, no se descarga nada.
            self.assertEqual(ensure_catalogs(self.engine, ['main/tool'], log=lambda _:None), [])
            self.assertEqual(imported, [])
            # Si falta alguno necesario, se descargan todos los que faltan (dependencias) y nunca main.
            self.assertEqual(ensure_catalogs(self.engine, ['main/tool', 'java/jdk'], log=lambda _:None), ['extras', 'java'])
        self.assertEqual(imported, ['extras', 'java'])

    def test_export_overwrites_only_when_asked_and_never_instance_files(self):
        self.engine.create_profile('source')
        path = self.root/'out.mito.json'
        path.write_text('old', encoding='utf-8')
        with self.assertRaises(FileExistsError):
            export_profile(self.engine, 'source', path, log=lambda _:None)
        self.assertEqual(path.read_text(encoding='utf-8'), 'old')
        export_profile(self.engine, 'source', path, log=lambda _:None, overwrite=True)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'apps': []})
        self.assertFalse(path.with_name(path.name + '.mito-tmp').exists())
        # Los archivos de la instancia nunca se sustituyen, aunque se pida.
        for protected in (self.engine.root/'profiles/source.json', self.engine.root/'core/state/x.mito.json'):
            with self.subTest(protected=protected), self.assertRaises(YitoError):
                export_profile(self.engine, 'source', protected, log=lambda _:None, overwrite=True)
        self.assertEqual(self.engine.profile('source')['workspace'], 'source')
        # Un fallo a mitad conserva el archivo anterior y no deja temporales.
        with patch('mito.profile_transfer.json.dump', side_effect=OSError('disk')), self.assertRaises(OSError):
            export_profile(self.engine, 'source', path, log=lambda _:None, overwrite=True)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'apps': []})
        self.assertFalse(path.with_name(path.name + '.mito-tmp').exists())

    def test_import_without_env_keeps_previous_review_signature(self):
        with patch('mito.engine.download', self.fetch):
            name = import_profile(self.engine, self.file, 'plain', lambda records: True, log=lambda _:None)
        self.assertEqual(self.engine.profile(name)['env'], {})

    def other_instance(self, name='other'):
        other = Engine(self.root/name)
        other.initialize()
        write_json(other.root/'core/buckets/main.json', {'apps':{'tool':self.manifest}})
        return other

    def write(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def test_files_table_accepts_only_relative_paths_in_declared_roots(self):
        from mito.profile_files import entries
        valid = [{'root':'home','path':'.m2/settings.xml'}, {'root':'workspace','path':'.vscode'},
                 {'root':'persist','app':'Main/Tool','path':'data/User'}]
        self.assertEqual(entries(valid)[2], {'root':'persist','app':'main/tool','path':'data/User'})
        for value in ([{'root':'home','path':'../outside'}], [{'root':'home','path':'C:/x'}],
                      [{'root':'home','path':'a\\b'}], [{'root':'home','path':'/abs'}],
                      [{'root':'home','path':'tmp/x'}], [{'root':'home','path':'Profiles/p/persist'}],
                      [{'root':'host','path':'x'}], [{'root':'persist','path':'x'}],
                      [{'root':'persist','app':None,'path':'x'}], [{'root':'home','app':'tool','path':'x'}],
                      [{'root':'home','path':'a:b'}],
                      [{'root':'home','path':'.npmrc'},{'root':'home','path':'.NPMRC'}],
                      [{'root':'home','path':'.m2'},{'root':'home','path':'.m2/settings.xml'}],
                      [{'root':'home','path':'x','extra':1}], {'root':'home','path':'x'}):
            with self.subTest(value=value), self.assertRaises(YitoError):
                entries(value)

    def test_files_can_be_associated_with_a_component_and_travel(self):
        from mito.profile_files import component, entries, owner, provider
        # En home y workspace `app` sólo asocia; no cambia la ruta ni permite duplicarla.
        table = entries([{'root':'home','path':'.m2/settings.xml','app':'Main/Maven'},
                         {'root':'persist','app':'main/tool','path':'conf'}])
        self.assertEqual(table[0], {'root':'home','app':'main/maven','path':'.m2/settings.xml'})
        self.assertEqual((owner(table[0]), component(table[0])), (None, 'main/maven'))
        self.assertEqual((owner(table[1]), component(table[1])), ('main/tool', 'main/tool'))
        with self.assertRaises(YitoError):
            entries([{'root':'home','path':'.npmrc'}, {'root':'home','path':'.npmrc','app':'main/node'}])
        # El comando de una herramienta propone el componente activo que lo aporta.
        self.bucket({'tool': dict(self.manifest, env_add_path='bin')})
        self.engine.create_profile('source')
        with patch('mito.engine.download', self.fetch):
            self.engine.install('main/tool', 'source', log=lambda _:None)
        (self.engine.root/'core/apps/main/tool/bin').mkdir(parents=True, exist_ok=True)
        (self.engine.root/'core/apps/main/tool/bin/tool.cmd').write_text('@echo off', encoding='utf-8')
        self.assertEqual(provider(self.engine, 'source', 'tool'), 'main/tool')
        self.assertEqual(provider(self.engine, 'source', 'app'), 'main/tool')  # alias de bin
        self.assertIsNone(provider(self.engine, 'source', 'absent'))
        # La asociación viaja en el export y se conserva al importar.
        self.write(self.engine.root/'home/.toolrc', b'x=1')
        data = self.engine.profile('source')
        data['files'] = [{'root':'home','path':'.toolrc','app':'main/tool'}]
        self.engine.save_profile('source', data)
        # Info del componente lo muestra en «Gestionado por el profile».
        from mito.ui import ComponentInfoDialog
        lock = next(lock for lock in self.engine.installed().values() if lock['key'] == 'main/tool')
        managed = ComponentInfoDialog.managed_files(self.engine.root, lock, 'source')
        self.assertEqual([(label, path.name, sanitize) for label, path, sanitize in managed], [('home · .toolrc', '.toolrc', False)])
        path = export_profile(self.engine, 'source', self.root/'assoc.mito.zip', log=lambda _:None)
        other = self.other_instance()
        with patch('mito.engine.download', self.fetch), patch('mito.terminal.prepare'):
            import_profile(other, path, 'copy', lambda records, items=(), *rest: True, log=lambda _:None)
        self.assertEqual(other.profile('copy')['files'], [{'root':'home','app':'main/tool','path':'.toolrc'}])

    def test_translate_maps_real_paths_to_roots(self):
        from mito.profile_files import translate
        self.engine.create_profile('source')
        home = self.engine.root/'home'
        self.assertEqual(translate(self.engine,'source',home/'.m2'/'settings.xml'), {'root':'home','path':'.m2/settings.xml'})
        self.assertEqual(translate(self.engine,'source',self.engine.root/'workspaces'/'source'/'.vscode'),
                         {'root':'workspace','path':'.vscode'})
        for path in (self.root/'outside.txt', home, home/'tmp'/'x', home/'profiles'/'source'/'persist'/'x'):
            with self.subTest(path=path), self.assertRaises(YitoError):
                translate(self.engine,'source',path)

    def test_export_without_files_keeps_legacy_json(self):
        self.engine.create_profile('source')
        path = export_profile(self.engine,'source',self.root/'legacy.json',log=lambda _:None)
        self.assertEqual(json.loads(path.read_text()), {'apps':[]})

    def test_files_roundtrip_without_overwriting_shared_files_by_default(self):
        from mito.profile_files import save
        self.engine.create_profile('source')
        home, workspace = self.engine.root/'home', self.engine.root/'workspaces'/'source'
        self.write(home/'.m2'/'settings.xml', b'<settings/>')
        self.write(home/'.npmrc', b'registry=source')
        self.write(workspace/'.vscode'/'settings.json', b'{}')
        self.write(workspace/'.vscode'/'sub'/'launch.json', b'[]')
        save(self.engine,'source',[{'root':'home','path':'.m2/settings.xml'},{'root':'home','path':'.npmrc'},
                                   {'root':'workspace','path':'.vscode'},{'root':'home','path':'missing.cfg'}])
        self.assertEqual(self.engine.profile('source')['env'], {})
        logs = []
        path = export_profile(self.engine,'source',self.root/'source.mito.zip',log=logs.append)
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(sorted(archive.namelist()), ['files/home/.m2/settings.xml','files/home/.npmrc',
                'files/workspace/.vscode/settings.json','files/workspace/.vscode/sub/launch.json','mito-profile.json'])
            manifest = json.loads(archive.read('mito-profile.json'))
        self.assertEqual(manifest['format'], 1)
        self.assertNotIn('env', manifest)
        self.assertNotIn({'root':'home','path':'missing.cfg'}, manifest['files'])
        self.assertTrue(any('missing.cfg' in line for line in logs))
        with self.assertRaises(FileExistsError):
            export_profile(self.engine,'source',path,log=lambda _:None)
        # Destino: .npmrc ya existe con otro contenido y es compartido por sus profiles.
        other = self.other_instance()
        self.write(other.root/'home'/'.npmrc', b'registry=local')
        seen = []
        def review(records, items=None):
            seen.append(items)
            return True
        import_profile(other, path, 'copy', review, log=lambda _:None)
        states = {item['path']: (item['state'], item['own']) for item in seen[0]}
        self.assertEqual(states['.npmrc'], ('different', False))
        self.assertEqual(states['.vscode/settings.json'], ('new', True))
        self.assertEqual((other.root/'home'/'.npmrc').read_bytes(), b'registry=local')
        self.assertEqual((other.root/'home'/'.m2'/'settings.xml').read_bytes(), b'<settings/>')
        self.assertEqual((other.root/'workspaces'/'copy'/'.vscode'/'sub'/'launch.json').read_bytes(), b'[]')
        self.assertEqual(other.profile('copy')['files'], manifest['files'])
        self.assertEqual(other.profile('copy')['env'], {})
        # Sobrescribir sólo lo marcado, archivo a archivo.
        target = str(other.root/'home'/'.npmrc')
        import_profile(other, path, 'second', lambda records, items=None: [target], log=lambda _:None)
        self.assertEqual((other.root/'home'/'.npmrc').read_bytes(), b'registry=source')

    def test_cancelled_file_review_creates_nothing(self):
        from mito.profile_files import save
        self.engine.create_profile('source')
        self.write(self.engine.root/'home'/'.gitconfig', b'[user]')
        save(self.engine,'source',[{'root':'home','path':'.gitconfig'}])
        path = export_profile(self.engine,'source',self.root/'source.zip',log=lambda _:None)
        other = self.other_instance()
        with self.assertRaises(YitoError):
            import_profile(other, path, 'copy', lambda records, items=None: False, log=lambda _:None)
        self.assertFalse((other.root/'home'/'.gitconfig').exists())
        self.assertNotIn('copy', other.profiles())

    def test_export_limit_rejects_heavy_content_without_leaving_files(self):
        from mito.profile_files import save, MAX_BYTES
        self.engine.create_profile('source')
        self.write(self.engine.root/'home'/'.m2'/'repository'/'lib.jar', b'0' * (MAX_BYTES + 1))
        save(self.engine,'source',[{'root':'home','path':'.m2'}])
        destination = self.root/'heavy.zip'
        with self.assertRaises(YitoError):
            export_profile(self.engine,'source',destination,log=lambda _:None)
        self.assertFalse(destination.exists())

    def test_export_never_follows_junctions(self):
        import subprocess
        from mito.profile_files import save
        self.engine.create_profile('source')
        outside = self.root/'host-data'
        self.write(outside/'secret.txt', b'host')
        config = self.engine.root/'home'/'.config'
        self.write(config/'app.json', b'{}')
        link = config/'host'
        result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], capture_output=True)
        if result.returncode:
            self.skipTest('No se pudo crear una junction')
        import os
        # rmdir quita sólo el punto de reanálisis, nunca el contenido del destino.
        self.addCleanup(lambda: link.exists() and os.rmdir(link))
        save(self.engine,'source',[{'root':'home','path':'.config'}])
        logs = []
        path = export_profile(self.engine,'source',self.root/'links.zip',log=logs.append)
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(sorted(archive.namelist()), ['files/home/.config/app.json','mito-profile.json'])
        self.assertTrue(any('.config/host' in line for line in logs))
        save(self.engine,'source',[{'root':'home','path':'.config/host/secret.txt'}])
        with self.assertRaises(YitoError):
            export_profile(self.engine,'source',self.root/'through.zip',log=lambda _:None)

    def test_import_rejects_unsafe_archives(self):
        manifest = {'format':1,'apps':[],'files':[{'root':'home','path':'.npmrc'}]}
        cases = {
            'undeclared': [('files/home/other.cfg', b'x')],
            'traversal': [('files/home/../escape', b'x')],
            'outside files': [('readme.txt', b'x')],
            'unknown root': [('files/host/.npmrc', b'x')],
            'duplicate case': [('files/home/.npmrc', b'x'), ('files/home/.NPMRC', b'x')],
        }
        for case, members in cases.items():
            path = self.root/f'{case}.zip'
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr('mito-profile.json', json.dumps(manifest))
                for name, content in members:
                    archive.writestr(name, content)
            with self.subTest(case=case), self.assertRaises(YitoError):
                read_export(path)
        # env es válido desde que viaja en el export; se rechazan las reservadas y los campos desconocidos.
        for bad in ({'format':2,'apps':[]}, {'format':1,'apps':[],'env':{'PATH':'b'}}, {'format':1,'apps':[],'extra':{}},
                    {'format':1,'apps':[],'files':[{'root':'persist','app':'main/tool','path':'x'}]}):
            path = self.root/'manifest.zip'
            path.unlink(missing_ok=True)
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr('mito-profile.json', json.dumps(bad))
            with self.subTest(manifest=bad), self.assertRaises(YitoError):
                read_export(path)

    def test_persist_destinations_follow_generic_isolation(self):
        from mito.profile_files import plan
        other = self.other_instance()
        isolated = {'key':'main/tool','manifest':dict(self.manifest, persist='data', shortcuts=[['app.exe','Tool']])}
        shared = {'key':'main/lib','manifest':dict(self.manifest, persist='data')}
        self.write(other.root/'home'/'persist'/'main'/'lib'/'data'/'conf.txt', b'local')
        items = plan(other, 'copy', {'main/tool':isolated, 'main/lib':shared},
                     {('persist','main/tool','data/conf.txt'): b'remote', ('persist','main/lib','data/conf.txt'): b'remote'})
        by_app = {item['app']: item for item in items}
        self.assertEqual(by_app['main/tool']['target'], other.root/'home/profiles/copy/persist/main/tool/data/conf.txt')
        self.assertTrue(by_app['main/tool']['own'])
        self.assertEqual((by_app['main/lib']['state'], by_app['main/lib']['own']), ('different', False))

    def test_failed_write_rolls_back_created_and_overwritten_files(self):
        import os
        from mito import profile_files
        other = self.other_instance()
        home = other.root/'home'
        self.write(home/'keep.cfg', b'local')
        contents = {('home', None, 'keep.cfg'): b'remote', ('home', None, 'new/a.cfg'): b'a',
                    ('home', None, 'new/b.cfg'): b'b'}
        items = profile_files.plan(other, 'copy', {}, contents)
        real, calls = os.replace, []
        def failing(source, target):
            calls.append(target)
            if len(calls) == 2:
                raise OSError('disk full')
            return real(source, target)
        with patch('mito.profile_files.os.replace', failing), self.assertRaises(OSError):
            profile_files.write(other, 'copy', {}, items, {str(home/'keep.cfg')}, lambda _:None)
        self.assertEqual((home/'keep.cfg').read_bytes(), b'local')
        self.assertFalse((home/'new').exists())

    def test_import_rejects_profiles_with_extra_data_and_invalid_identifiers(self):
        for data in ({'apps':[], 'env':{'PATH':'x'}}, {'apps':[], 'env':{'MITO_ROOT':'x'}}, {'apps':[], 'env':[]},
                     {'apps':[], 'inactive':'main/tool'}, {'apps':[], 'inactive':['../x']},
                     {'apps':[], 'extra':{}}, {'apps':['../app']}, {'apps':['https://example.org']}, {'apps':{}},
                     {'apps':['main/tool'],'pinned':{'main/other':'1'}}, {'apps':['main/tool'],'pinned':{'main/tool':'../1'}},
                     {'apps':['main/tool'],'pinned':{'main/tool':1}}, {'pinned':{}}):
            write_json(self.file,data)
            with self.subTest(data=data), self.assertRaises(YitoError):
                read_export(self.file)

    def test_sanitize_masks_credentials_generically_and_keeps_references(self):
        from mito.profile_files import sanitize
        cases = {
            b'<server><id>r</id><username>me</username><password>{enc}</password></server>':
                b'<server><id>r</id><username>XXX</username><password>XXX</password></server>',
            b'<password>${env.PASS}</password>': b'<password>${env.PASS}</password>',
            b'registry=https://r/\n//r/:_authToken=npm_1\nalways-auth=true\n':
                b'registry=https://r/\n//r/:_authToken=XXX\nalways-auth=true\n',
            b'proxy=http://u:p4ss@proxy:8080': b'proxy=http://XXX:XXX@proxy:8080',
            b'{"auths": {"x": {"auth": "ZGE="}}, "credsStore": "desktop"}':
                b'{"auths": {"x": {"auth": "XXX"}}, "credsStore": "desktop"}',
            b'npmAuthToken: "abc"\nregion: eu\n': b'npmAuthToken: "XXX"\nregion: eu\n',
            b'<add key="ClearTextPassword" value="s3" />': b'<add key="ClearTextPassword" value="XXX" />',
            b'\xef\xbb\xbftoken = abc\n': b'\xef\xbb\xbftoken = XXX\n',
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(sanitize(source)[0], expected)
        self.assertEqual(sanitize(b'\x00binary password=x'), (b'\x00binary password=x', 0))
        self.assertEqual(sanitize(b'\xff\xfe'), (b'\xff\xfe', 0))

    def test_detected_files_export_sanitized_copy_and_keep_originals(self):
        from mito.profile_files import detect, save
        self.engine.create_profile('source')
        home, workspace = self.engine.root/'home', self.engine.root/'workspaces'/'source'
        settings = b'<settings><servers><server><password>secret</password></server></servers></settings>'
        self.write(home/'.m2'/'settings.xml', settings)
        self.write(workspace/'.npmrc', b'registry=https://r/\n')
        found = {(entry['root'], entry['path']): (entry.get('sanitize'), count) for _, entry, _, count in detect(self.engine, 'source')}
        self.assertEqual(found, {('home', '.m2/settings.xml'): (True, 1), ('workspace', '.npmrc'): (None, 0)})
        save(self.engine, 'source', [{'root':'home','path':'.m2/settings.xml','sanitize':True}])
        self.assertEqual(self.engine.profile('source')['files'], [{'root':'home','path':'.m2/settings.xml','sanitize':True}])
        path = export_profile(self.engine, 'source', self.root/'clean.mito.zip', log=lambda _:None)
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.read('files/home/.m2/settings.xml'),
                             b'<settings><servers><server><password>XXX</password></server></servers></settings>')
        self.assertEqual((home/'.m2'/'settings.xml').read_bytes(), settings)
        with self.assertRaises(YitoError):
            save(self.engine, 'source', [{'root':'home','path':'x','sanitize':'yes'}])
