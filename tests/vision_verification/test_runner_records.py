"""Diagnostic response records can be finalized with no turns and no network."""
from copy import deepcopy
import hashlib,json
from pathlib import Path
import tempfile,types,unittest
from run_vis01_real import finalize_records


class RunnerRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.out=Path(self.temp.name);(self.out/'evidence').mkdir();(self.out/'review').mkdir()
        self.checker=types.SimpleNamespace(digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest())
        self.document=dict(configuration={},inputs=[dict(sha256='a'*64,role='sketch')],artifacts={},
                           observations={k:{} for k in ('input.current_bytes','input.actual_response','input.provenance')})
        self.stage=dict(input=dict(text='只描述图片，不建模',images=[dict(upload_name='reference.png')]))
        self.state=dict(id='project',turns=[],inspection={'summary':'实际诊断回答'})
        audit=dict(id='request',status='response_received',image_count=1,
                   images=[dict(slot=1,name='reference.png',role='sketch',sha256='a'*64,source_revision=1,source_id='source')],
                   model_binding={'model_id':'project'},attempts=[dict(http=200,submitted=True)])
        self.requests=[dict(answer={'summary':'实际诊断回答','questions':[]},metrics=dict(model='model',visual_input=audit))]
        self.write(self.out/'evidence/requests.json',self.requests)

    def write(self,path,value):path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')

    def finish(self):
        return finalize_records(self.document,self.stage,self.state,self.requests,self.out,self.write,self.checker)

    def test_empty_turns_use_actual_receipt_without_modifying_response(self):
        before=deepcopy(self.requests);last,audit=self.finish()
        self.assertEqual(last['answer']['summary'],'实际诊断回答')
        manifest=json.loads((self.out/'evidence/visual-evidence.json').read_text(encoding='utf-8'))['manifest']
        self.assertEqual(manifest['images'],audit['images'])
        self.assertEqual(self.state['turns'],[]);self.assertEqual(self.requests,before)
        self.assertTrue(all(r['value'] for r in self.document['observations'].values()))

    def test_wrong_image_digest_rejected(self):
        self.requests[0]['metrics']['visual_input']['images'][0]['sha256']='b'*64
        with self.assertRaises(AssertionError):self.finish()

    def test_another_project_receipt_rejected(self):
        self.requests[0]['metrics']['visual_input']['model_binding']['model_id']='other'
        with self.assertRaises(AssertionError):self.finish()

    def test_no_submitted_http_response_cannot_pass_transport(self):
        self.requests[0]['metrics']['visual_input']['attempts'][0]['submitted']=False
        with self.assertRaises(AssertionError):self.finish()


if __name__=='__main__':unittest.main()
