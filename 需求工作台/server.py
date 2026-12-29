"""Local trial server. The browser sends values to the two fixed examples only."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, mimetypes, zipfile, io, threading, webbrowser, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as xml
from cad import build,HERE

PORT=18746
URL=f"http://127.0.0.1:{PORT}"
busy=threading.Lock()
STATIC=['index.html','ui.css','engine.js','cursor-orbit.js','app.js','scene.js','vendor/three.min.js','vendor/OrbitControls.js','logo.svg']

def extract(data, kind):
    if kind=='pdf':
        try:
            from pypdf import PdfReader
        except ImportError:
            sys.path.append(str(Path(sys.base_prefix)/'Lib/site-packages'))
            from pypdf import PdfReader
        doc=PdfReader(io.BytesIO(data))
        if len(doc.pages)>25:raise ValueError('试用版支持最多 25 页的文字 PDF。请选用相关页。')
        txt='\n'.join('第 '+str(i+1)+' 页\n'+(p.extract_text() or '') for i,p in enumerate(doc.pages))
        if not any(p.extract_text().strip() for p in doc.pages):
            raise ValueError('没有读到文字。扫描件请粘贴关键尺寸。')
    elif kind=='docx':
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo('word/document.xml').file_size>10_000_000:raise ValueError('文档过大，建议截取相关段落。')
            root=xml.fromstring(z.read('word/document.xml'))
            txt='\n'.join(''.join(x.text or '' for x in p.iter() if x.tag.endswith('}t')) for p in root.iter() if p.tag.endswith('}p'))
    else: raise ValueError('不支持该格式')
    if len(txt)>60000:raise ValueError('超过 6 万字符。请只导入需要核对的部分。')
    return txt

class Local(BaseHTTPRequestHandler):
    def answer(self,payload,ctype='application/json',status=200,check=None):
        if not isinstance(payload, bytes):
            payload=json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',ctype)
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        if check:self.send_header('X-Measured',json.dumps(check,separators=(',',':')))
        self.end_headers()
        self.wfile.write(payload)
    def do_GET(self):
        name=urllib.parse.urlsplit(self.path).path.lstrip('/') or 'index.html'
        if name=='api/status':
            self.answer({'app':'sca-alignment','mode':'local'});return
        if name not in STATIC:
            self.answer({},status=404);return
        self.answer((HERE/name).read_bytes(),mimetypes.guess_type(name)[0] or 'application/octet-stream')
    def do_POST(self):
        if self.headers.get('Origin')!=URL or self.headers.get('X-Workspace')!='sca' or self.headers.get('Host')!=URL.split('//')[-1]:
            self.answer({},status=403);return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=12*1024**2:raise ValueError('请选择 12 MB 以内的非空文件。')
            data=self.rfile.read(size)
            if self.path in ('/read/docx','/read/pdf'):
                self.answer({'text':extract(data,self.path.split('/')[-1])});return
            if self.path!='/build':
                self.answer({},status=404);return
            if not busy.acquire(blocking=False):
                self.answer({'error':'正在处理其他建模任务，稍后再试。'},status=409);return
            try:
                out,report=build(json.loads(data))
                self.answer(out,'application/octet-stream',check=report['measured'])
            finally:busy.release()
        except Exception as ex:
            self.answer({'error':str(ex)[:500]},status=422)

if __name__=='__main__':
    show='--open' in sys.argv
    try:
        server=ThreadingHTTPServer(('127.0.0.1',PORT),Local)
    except OSError:
        if json.load(urllib.request.urlopen(URL+'/api/status',timeout=2)).get('app')=='sca-alignment':
            if show:webbrowser.open(URL)
            sys.exit()
        raise
    if show: threading.Timer(.35,webbrowser.open,args=(URL,)).start()
    print('SCA',URL,flush=True)
    server.serve_forever()
