"""Portable delivery inventory regressions. Standard library only."""
import hashlib,io,json
from pathlib import Path
import sys,unittest,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
from design_kit import delivery


def fixture():
    files={'model.py':b'source','unit0.py':b'child','model.step':b'step','model.scadpkg':b'package','verification.json':b'{}'}
    saved=dict(build='build-a',hashes={n:hashlib.sha256(d).hexdigest() for n,d in files.items()},
               software=dict(simplecadapi='2.3.0.post1',python='3.13.7'),report=dict(pair={'ok':True},criteria={'required':{'state':'pass'}}))
    token=dict(model_id='project',revision='revision',build='build-a',step_sha256=saved['hashes']['model.step'])
    files.update({'design.json':json.dumps(saved).encode(),'model-reference.json':json.dumps(token).encode(),'装配重建.md':b'instructions'})
    return pack(files),saved,token


def pack(files):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as archive:
        for name,data in files.items():archive.writestr(name,data)
    return buffer.getvalue()


def rewrite(package,change):
    with zipfile.ZipFile(io.BytesIO(package)) as archive:files={n:archive.read(n) for n in archive.namelist()}
    change(files)
    return pack(files)


class DeliveryTests(unittest.TestCase):
    def test_inventory_binds_all_files_saved_reference_and_runtime(self):
        raw,saved,token=fixture();package=delivery.add_manifest(raw,saved,token)
        manifest=delivery.verify(package,token)
        self.assertEqual(manifest['source_files'],['model.py','unit0.py'])
        self.assertEqual(manifest['runtime']['simplecadapi'],'2.3.0.post1')
        self.assertNotIn(delivery.MANIFEST,manifest['files'])
        self.assertEqual(manifest['verification']['required']['state'],'pass')

    def test_modified_source_and_missing_child_are_rejected(self):
        raw,saved,token=fixture();package=delivery.add_manifest(raw,saved,token)
        for change in [lambda f:f.update({'model.py':b'changed'}),lambda f:f.pop('unit0.py')]:
            with self.subTest(change=change):
                with self.assertRaises(ValueError):delivery.verify(rewrite(package,change))

    def test_saved_hash_mismatch_rejected_even_when_inventory_is_new(self):
        raw,saved,token=fixture()
        with self.assertRaises(ValueError):delivery.add_manifest(rewrite(raw,lambda f:f.update({'unit0.py':b'changed'})),saved,token)

    def test_cross_model_reference_rejected(self):
        raw,saved,token=fixture();package=delivery.add_manifest(raw,saved,token)
        with self.assertRaises(ValueError):delivery.verify(package,dict(token,model_id='other'))

    def test_unknown_file_and_unsafe_names_rejected(self):
        raw,saved,token=fixture();package=delivery.add_manifest(raw,saved,token)
        with self.assertRaises(ValueError):delivery.verify(rewrite(package,lambda f:f.update({'unexpected.txt':b'unknown'})))
        with self.assertRaises(ValueError):delivery.add_manifest(rewrite(raw,lambda f:f.update({'../outside.py':b'bad'})),saved,token)

    def test_missing_or_invalid_runtime_rejected(self):
        raw,saved,token=fixture()
        for sdk in ('','version\nother-package'):
            saved['software']['simplecadapi']=sdk
            with self.subTest(sdk=sdk):
                with self.assertRaises(ValueError):delivery.add_manifest(raw,saved,token)


if __name__=='__main__':unittest.main()
