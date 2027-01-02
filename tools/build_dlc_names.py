"""Produce public ID/name-only metadata; never export keys or other fields."""
import argparse,collections,gzip,hashlib,json,re,shutil,subprocess,urllib.request
import os,time,urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
SOURCE='borntohonk/titledb'
POLICY='ko-en-ja-v1'
WIRE_LIMIT=1024*1024
RAW_LIMIT=4*1024*1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args):
  return None

def get_revision(repo,branch):
 """Share validated refs across builders in one job. Raw downloads never get credentials."""
 if (repo,branch) not in {(SOURCE,'master'),('Langegen/switch-game-collection','main'),
                          ('Langegen/switch-games','main')}:
  raise ValueError('Unexpected public source')
 cache=os.getenv('FEED_REF_CACHE')
 path=Path(cache)/(repo.replace('/','-')+'-'+branch) if cache else None
 if path and path.is_file():
  value=path.read_text('ascii')
  if re.fullmatch('[0-9a-f]{40}',value):return value
 headers={'User-Agent':'Metadata-Builder/2','Accept':'application/vnd.github+json'}
 token=os.getenv('FEED_API_TOKEN')
 if token:headers['Authorization']='Bearer '+token
 url=f'https://api.github.com/repos/{repo}/git/ref/heads/{branch}'
 opener=urllib.request.build_opener(NoRedirect())
 cooldown=Path(cache)/'retry-after' if cache else None
 for attempt in range(2):
  if cooldown and cooldown.exists() and int(cooldown.read_text('ascii'))>time.time():
   raise RuntimeError('GitHub API cooldown active, waiting for next check')
  try:
   with opener.open(urllib.request.Request(url,headers=headers),timeout=30) as response:
    value=json.loads(response.read(65536))['object']['sha']
   if not re.fullmatch('[0-9a-f]{40}',value):raise ValueError('Invalid upstream revision')
   if path:
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(value,'ascii')
   return value
  except urllib.error.HTTPError as error:
   if error.code not in (403,429):raise
   now=int(time.time())
   delay=error.headers.get('Retry-After','')
   reset=error.headers.get('X-RateLimit-Reset','')
   wait=int(delay)+1 if delay.isdecimal() else max(1,int(reset)-now+1) if reset.isdecimal() else 61
   if cooldown:
    cooldown.parent.mkdir(parents=True,exist_ok=True)
    cooldown.write_text(str(now+wait),'ascii')
   if attempt or wait>65:raise
   time.sleep(wait)

def request(url,limit):
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'TeraBox-NX-name-index/1'}),timeout=45) as response:
  data=response.read(limit+1)
 if len(data)>limit:raise ValueError('Source exceeds size bound')
 return data
class MissingSource(RuntimeError):
 """A pinned revision is incomplete. Another attempt at the same ref cannot help."""

def unpack(data,limit):
 import tempfile,threading
 if not data.startswith(b'\x28\xb5\x2f\xfd'):raise ValueError("Invalid Zstandard frame")
 decoder=shutil.which("zstd")
 if not decoder:raise RuntimeError("Missing zstd decoder")
 # Bound the decoder window and stdout before allocating the entire expansion.
 with tempfile.TemporaryFile() as src:
  src.write(data);src.seek(0)
  with subprocess.Popen([decoder,"-d","-q","-c","-M256MB"],stdin=src,stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,env={k:v for k,v in os.environ.items()
                        if k.upper() not in {"FEED_API_TOKEN","GITHUB_TOKEN","GH_TOKEN","IGDB_CLIENT_SECRET"}}) as proc:
   timer=threading.Timer(60,proc.kill);timer.start()
   try:
    result=proc.stdout.read(limit+1)
    if len(result)>limit:
     proc.kill()
     raise ValueError("Expanded source exceeds size bound")
    if proc.wait(timeout=5)!=0 or not result:raise ValueError("Bad compressed source")
    return result
   finally:
    timer.cancel()
    if proc.poll() is None:proc.kill()

class TitleSources:
 """Resolve each file independently at a single immutable public revision."""
 def __init__(self,revision,*,tree=None,fetch=None):
  if not re.fullmatch('[0-9a-f]{40}',revision):raise ValueError("Invalid source revision")
  self.fetch=fetch or request
  self.base=f"https://raw.githubusercontent.com/{SOURCE}/{revision}/"
  if tree is None:
   url=f'https://api.github.com/repos/{SOURCE}/git/trees/{revision}'
   headers={'User-Agent':'Metadata-Builder/3','Accept':'application/vnd.github+json'}
   token=os.getenv('FEED_API_TOKEN')
   if token:headers['Authorization']='Bearer '+token
   with urllib.request.build_opener(NoRedirect()).open(urllib.request.Request(url,headers=headers),timeout=30) as response:
    raw=response.read(2*1024*1024+1)
   if len(raw)>2*1024*1024:raise ValueError("Source listing too large")
   tree=json.loads(raw)
  if tree.get("truncated"):raise ValueError("Incomplete source tree")
  self.files={r["path"]:r for r in tree["tree"] if r["type"]=="blob" and r.get("mode","100644")=="100644"}

 def read(self,name,limit):
  if not re.fullmatch(r"(?:[A-Z]{2}\.[a-z]{2}\.json|titles\.json|versions\.(?:txt|json))",name):
   raise ValueError("Invalid source name")
  for key in (name+".zst",name):
   info=self.files.get(key)
   if not info:continue
   compressed=key.endswith(".zst")
   bound=min(limit,32<<20) if compressed else limit
   if not 0<info["size"]<=bound:raise ValueError("Source exceeds size bound")
   try:data=self.fetch(self.base+key,bound)
   except urllib.error.HTTPError as exc:
    if exc.code!=404:raise
    continue
   if len(data)!=info["size"] or hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()!=info["sha"]:
    raise ValueError("Incomplete or mismatched source blob")
   return unpack(data,limit) if compressed else data
  raise MissingSource(f"Missing locale or source at pinned revision: {name}")

def run_builder(fn):
 try:fn()
 except MissingSource as exc:
  print(exc)
  raise SystemExit(44) from exc

def dlc_id(value):
 value=str(value or '')
 if re.fullmatch(r'[0-9A-Fa-f]{16}',value) and int(value,16)&0x1fff>=0x1000:return value.upper()
def clean_name(value):
 if not isinstance(value,str):return None
 value=' '.join(value.split())
 if value and len(value.encode('utf8'))<=1024 and not any(ord(c)<32 or ord(c)==127 for c in value):return value
def language_rank(name):
 if re.search('[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]',name):return 0
 if re.search('[\u3040-\u30ff\u3400-\u9fff]',name):return 2
 if re.search('[A-Za-z]',name):return 1
 return 3

def extract(default,korean,english=None,japanese=None):
 links=collections.defaultdict(set);chosen={}
 for key,row in default.items():
  if isinstance(row,dict):
   title=dlc_id(row.get('id',key))
   if title and row.get('nsuId'):links[str(row['nsuId'])].add(title)
 for source_rank,rows in [(3,default),(2,japanese or {}),(1,english or {}),(0,korean)]:
  for key,row in rows.items():
   if not isinstance(row,dict):continue
   name=clean_name(row.get('name'))
   if not name:continue
   title=dlc_id(row.get('id',key) if source_rank==3 else row.get('id'))
   titles=[title] if title else links.get(str(row.get('nsuId') or key),()) if not row.get('id') else ()
   for title in titles:
    candidate=(language_rank(name),source_rank,name)
    # Preserve the source's record order for aliases of the same ID/language.
    # Alphabetical name order is not evidence of the correct product/edition.
    if title not in chosen or candidate[:2]<=chosen[title][:2]:chosen[title]=candidate
 names={title:item[2] for title,item in chosen.items()};preferred=sum(item[0]==0 for item in chosen.values())
 if len(names)<1000 or preferred<100:raise ValueError('Incomplete source; retain the previously published index')
 if len(names)>100000:raise ValueError('Too many names')
 return dict(sorted(names.items())),preferred

def encode(names,revision):
 document={'schema':1,'source':SOURCE,'revision':revision,'language':'ko-first','names':names}
 raw=json.dumps(document,ensure_ascii=False,separators=(',',':')).encode('utf8')
 if len(raw)>RAW_LIMIT:raise ValueError('Uncompressed index exceeds bound')
 wire=gzip.compress(raw,compresslevel=9,mtime=0)
 if len(wire)>WIRE_LIMIT:raise ValueError('Compressed index exceeds bound')
 assert set(json.loads(gzip.decompress(wire)))=={'schema','source','revision','language','names'}
 return wire
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--force',action='store_true');args=parser.parse_args()
 revision=get_revision(SOURCE,'master')
 if not re.fullmatch('[0-9a-f]{40}',revision):raise ValueError('Invalid upstream revision')
 if args.output.exists() and not args.force and args.output.with_name('refresh-status.json').exists() and json.loads(args.output.with_name('refresh-status.json').read_text()).get('language_priority')==POLICY:
  wire=args.output.read_bytes()
  if len(wire)<=WIRE_LIMIT:
   old=json.loads(gzip.decompress(wire))
   if old.get('schema')==1 and old.get('source')==SOURCE and old.get('revision')==revision and old.get('language')=='ko-first' and len(old.get('names',{}))>=1000:
    print(json.dumps({'changed':False,'revision':revision,'names':len(old['names'])}));return
 files=TitleSources(revision)
 with ThreadPoolExecutor(max_workers=4) as pool:
  jobs=[pool.submit(files.read,name,limit) for name,limit in [('titles.json',256<<20),('KR.ko.json',128<<20),('US.en.json',128<<20),('JP.ja.json',128<<20)]]
  decoded,korean,english,japanese=[job.result() for job in jobs]
 names,preferred=extract(json.loads(decoded),json.loads(korean),json.loads(english),json.loads(japanese));wire=encode(names,revision)
 args.output.parent.mkdir(parents=True,exist_ok=True);temp=args.output.with_suffix(args.output.suffix+'.tmp');temp.write_bytes(wire);temp.replace(args.output)
 print(json.dumps({'changed':True,'revision':revision,'names':len(names),'Korean_region_names':preferred,'language_priority':POLICY,'gzip_bytes':len(wire),'sha256':hashlib.sha256(wire).hexdigest()}))
if __name__=='__main__':run_builder(main)
