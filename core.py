"""Nexus Work Suite: local tools, no network integrations."""
import unicodedata, csv, io, json, hashlib, os, re, shutil, sqlite3, subprocess, sys, time, zipfile
from pathlib import Path
from datetime import date, datetime
from xml.etree import ElementTree as ET

def db(path):
    c=sqlite3.connect(path,timeout=10)
    c.row_factory=sqlite3.Row
    c.create_function('fold',1,lambda s: ''.join(ch for ch in unicodedata.normalize('NFD',str(s).casefold()) if not unicodedata.combining(ch)),deterministic=True)
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY, title TEXT NOT NULL, client TEXT NOT NULL, radicado TEXT, court TEXT, status TEXT, notes TEXT, due TEXT);
    CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, case_id INTEGER REFERENCES cases(id), day TEXT, note TEXT);
    CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, name TEXT, size INTEGER, modified REAL, digest TEXT, content TEXT, case_id INTEGER REFERENCES cases(id));
    CREATE INDEX IF NOT EXISTS file_digest ON files(digest);
    CREATE INDEX IF NOT EXISTS timeline ON actions(case_id,day,id);
    """)
    return c
def valid_date(s):
    return date.fromisoformat(s).isoformat() if s else ""
def checked(value,limit):
    text=str(value).strip()
    if len(text)>limit:raise ValueError(f'El campo excede el límite de {limit} caracteres. No se guardaron cambios.')
    return text

def case_save(c,d):
    vals=[checked(d.get(k,""),limit) for k,limit in [('title',200),('client',200),('radicado',100),('court',200),('status',50),('notes',8000)]]
    if not vals[0] or not vals[1]: raise ValueError("Escribe asunto y cliente.")
    if vals[4] not in ['Activo','En espera','Cerrado']:raise ValueError("Estado inválido")
    vals.append(valid_date(d.get('due','')))
    if d.get('id'):
        if not c.execute('UPDATE cases SET title=?,client=?,radicado=?,court=?,status=?,notes=?,due=? WHERE id=?',(*vals,int(d['id']))).rowcount:raise ValueError("Expediente inexistente")
        cid=int(d['id'])
    else:cid=c.execute('INSERT INTO cases(title,client,radicado,court,status,notes,due) VALUES(?,?,?,?,?,?,?)',vals).lastrowid
    c.commit();return cid
def action_add(c,d):
    note=checked(d.get('note',''),8000)
    if not note:raise ValueError("Escribe la actuación.")
    day=valid_date(d.get('day','')) or date.today().isoformat()
    c.execute('INSERT INTO actions(case_id,day,note) VALUES(?,?,?)',(int(d['case_id']),day,note));c.commit()
def rows(c,sql,args=()):return [dict(r) for r in c.execute(sql,args)]
def text_extract(p):
    if p.stat().st_size>25*1024*1024:return ''
    ext=p.suffix.lower()
    try:
        if ext in ('.txt','.csv','.md'): 
            with p.open('rb') as f:return f.read(250000).decode('utf-8-sig','replace')
        if ext=='.pdf':
            from pypdf import PdfReader
            reader=PdfReader(p)
            if reader.is_encrypted:return ''
            return '\n'.join((page.extract_text() or '')[:20000] for page in reader.pages[:20])[:250000]
        if ext=='.docx':
            with zipfile.ZipFile(p) as z:
                i=z.getinfo('word/document.xml')
                if i.file_size>2_000_000:return ''
                root=ET.fromstring(z.read(i));return ' '.join(n.text or '' for n in root.iter() if n.tag.endswith('}t'))[:250000]
    except Exception:return ''
    return ''
def index_folder(c,folder,case_id=None,limit=600):
    root=Path(folder).expanduser()
    if not root.is_absolute() or not root.is_dir():raise ValueError("Indica ruta absoluta de una carpeta existente.")
    root=root.resolve(); indexed=skipped=0; truncated=False
    for base,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=[d for d in dirs if not d.startswith('.') and not (Path(base)/d).is_symlink() and not getattr(Path(base)/d,'is_junction',lambda:False)()]
        for f in files:
            p=Path(base)/f
            if p.suffix.lower() not in ('.pdf','.docx','.txt','.csv','.md','.xlsx','.jpg','.jpeg','.png','.tiff','.webp'):continue
            if indexed+skipped>=limit:truncated=True;break
            try:
                if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root):continue
                st=p.stat()
                prev=c.execute('SELECT size,modified,digest,content,case_id FROM files WHERE path=?',(str(p),)).fetchone()
                if prev and prev['size']==st.st_size and prev['modified']==st.st_mtime:
                    digest,content=prev['digest'],prev['content']
                else:
                    digest=''
                    if st.st_size<=100*1024*1024:
                        h=hashlib.sha256()
                        with p.open('rb') as inp:
                            for chunk in iter(lambda:inp.read(1024*1024),b''):h.update(chunk)
                        digest=h.hexdigest()
                    content=text_extract(p)
                cid=case_id or (prev['case_id'] if prev else None)
                c.execute('INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?)',(str(p),p.name,st.st_size,st.st_mtime,digest,content,cid));indexed+=1
            except (OSError,ValueError):skipped+=1
        if truncated:break
    c.commit();return {'indexed':indexed,'skipped':skipped,'truncated':truncated}
def file_search(c,q='',case_id=None):
    # instr avoids wildcard surprises and SQL interpolation.
    q=q.strip()[:200]
    return rows(c,'''SELECT f.path,f.name,f.size,f.case_id,substr(f.content,1,180) AS preview,
    (SELECT count(*) FROM files x WHERE x.digest=f.digest AND f.digest!='') AS copies
    FROM files f WHERE (? IS NULL OR case_id=?) AND (instr(fold(name),fold(?))>0 OR instr(fold(content),fold(?))>0 OR instr(fold(path),fold(?))>0) ORDER BY name LIMIT 300''',(case_id,case_id,q,q,q))
def csv_safe(s):
    # Protect spreadsheet programs from formula injection.
    return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r')) else s

def export_cases(c):
    out=io.StringIO();w=csv.writer(out,delimiter=';');cols=['id','title','client','radicado','court','status','notes','due'];w.writerow(cols)
    for r in c.execute('SELECT * FROM cases ORDER BY id'):w.writerow([csv_safe(str(r[k] or '')) for k in cols])
    return out.getvalue().encode('utf-8-sig')
