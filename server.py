import argparse, base64, json, os, secrets, subprocess, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import core
class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,addr,db_path):
        super().__init__(addr,Handler);self.db_path=db_path;self.token=secrets.token_urlsafe(32);self.scan=None;self.lock=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,value,mime='application/json; charset=utf-8',vault=False):
        b=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src "+("'none'" if vault else "'self'")+"; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers();self.wfile.write(b)
    def host(self):return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def auth(self):
        return self.host() and self.headers.get('Origin',f'http://127.0.0.1:{self.server.server_port}')==f'http://127.0.0.1:{self.server.server_port}' and secrets.compare_digest(self.headers.get('X-Nexus-Token',''),self.server.token)
    def do_GET(self):
        if not self.host():return self.send(403,{'error':'Host rechazado'})
        p=urlsplit(self.path).path
        assets={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
        if p not in assets:return self.send(404,{'error':'Ruta inexistente'})
        f,m=assets[p];b=(HERE/f).read_text('utf-8').replace('TOKEN_PLACEHOLDER',self.server.token).encode()
        self.send(200,b,m+'; charset=utf-8',vault=p=='/vault')
    def do_POST(self):
        if not self.auth():return self.send(403,{'error':'Acceso rechazado'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=15*1024*1024:raise ValueError('Solicitud demasiado grande')
            d=json.loads(self.rfile.read(n));p=urlsplit(self.path).path
            if p not in ('/api/cases', '/api/save', '/api/action', '/api/actions', '/api/index', '/api/search', '/api/backup', '/api/clear-index', '/api/export', '/api/close'):return self.send(404,{'error':'Ruta inexistente'})
            if p=='/api/close':
                self.send(200,{'ok':True});threading.Thread(target=self.server.shutdown,daemon=True).start();return
            c=core.db(self.server.db_path)
            try:
                if p=='/api/cases':out=core.rows(c,'SELECT * FROM cases ORDER BY CASE WHEN due="" THEN 1 ELSE 0 END,due,id DESC')
                elif p=='/api/save':out={'id':core.case_save(c,d)}
                elif p=='/api/action':core.action_add(c,d);out={'ok':True}
                elif p=='/api/actions':out=core.rows(c,'SELECT * FROM actions WHERE case_id=? ORDER BY day DESC,id DESC',(int(d['id']),))
                elif p=='/api/index':
                    # One index at a time prevents excessive CPU/disk contention.
                    if not self.server.lock.acquire(blocking=False):raise ValueError('Otra operación está en curso.')
                    try:out=core.index_folder(c,d['folder'],int(d['case_id']) if d.get('case_id') else None)
                    finally:self.server.lock.release()
                elif p=='/api/clear-index':
                    if not self.server.lock.acquire(blocking=False):raise ValueError('Hay una operación en curso.')
                    try:
                        c.execute('PRAGMA secure_delete=ON')
                        c.execute('DELETE FROM files')
                        c.commit()
                        out={'ok':True}
                    finally:self.server.lock.release()
                elif p in ('/api/backup','/api/export'):
                    binary=self.headers.get('Accept')=='application/octet-stream'
                    if p=='/api/export':
                        data=core.export_cases(c)
                        if binary:return self.send(200,data,'text/csv; charset=utf-8')
                        name='Nexus-Legal-Expedientes.csv'
                    else:
                        import tempfile,sqlite3,shutil
                        with tempfile.TemporaryDirectory() as folder:
                            path=Path(folder)/'copy.sqlite3'
                            backup=sqlite3.connect(path)
                            try:c.backup(backup)
                            finally:backup.close()
                            if binary:
                                with path.open('rb') as src:
                                    self.send_response(200)
                                    self.send_header('Content-Type','application/octet-stream')
                                    self.send_header('Content-Length',str(path.stat().st_size))
                                    self.send_header('Cache-Control','no-store')
                                    self.send_header('X-Content-Type-Options','nosniff')
                                    self.end_headers()
                                    shutil.copyfileobj(src,self.wfile,256*1024)
                                    return
                            if path.stat().st_size>16*1024*1024:raise ValueError('Usa la descarga binaria para copias grandes.')
                            data=path.read_bytes()
                            name='Nexus-Legal-Backup.sqlite3'
                    out={'data':base64.b64encode(data).decode(),'file':name}
                elif p=='/api/search':out=core.file_search(c,d.get('q',''),int(d['case_id']) if d.get('case_id') else None)
                else:return self.send(404,{'error':'Ruta inexistente'})
                self.send(200,out)
            finally:c.close()
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:self.send(400,{'error':str(e)[:400]})
def main():
    a=argparse.ArgumentParser();a.add_argument('--no-browser',action='store_true');a.add_argument('--port',type=int,default=0);a.add_argument('--data-dir');args=a.parse_args()
    root=Path(args.data_dir or Path(os.environ.get('LOCALAPPDATA',Path.home()/'.local/share'))/'NexusWorkSuite');root.mkdir(parents=True,exist_ok=True)
    s=Server(('127.0.0.1',args.port),root/'legal.sqlite3');url=f'http://127.0.0.1:{s.server_port}/'
    print(url,flush=True)
    if not args.no_browser:webbrowser.open(url)
    try:s.serve_forever(poll_interval=.3)
    except KeyboardInterrupt:pass
    finally:s.server_close()
if __name__=='__main__':main()
