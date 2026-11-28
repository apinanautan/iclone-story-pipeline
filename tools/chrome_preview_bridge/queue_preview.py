"""Queue exactly one fresh, successful camera contact sheet for the authorized chat.

2026-11-28 (user: images sometimes never arrive, it stops by itself, no error shown):
- the relay is started here when it is not running, and a dead relay is reported, never "queued"
- a delivery stuck > STALE seconds no longer blocks every later image: the fresh image replaces it
- status_line() is the one-line send state the Preview window shows
"""
from pathlib import Path
import sys,json,uuid,os,re,time,subprocess,urllib.request,urllib.error,hashlib,socket
from urllib.parse import urlsplit
from bridge_binding import current,binding,handoff_pending,handoff_to_observe,bridge_lock
ROOT=Path(__file__).resolve().parent
STATE=ROOT.parent/'preview_bridge_local'
PORT=18764
STALE=600   # a claimed/needs_review job older than this is stuck, not "in progress"

def log_bridge(stage,detail):
    try:
        STATE.mkdir(exist_ok=True)
        with (STATE/'relay.log').open('a',encoding='utf-8') as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {stage} {detail}\n")
    except OSError as e:
        print(f"Preview diagnostic unavailable: {e}",file=sys.stderr)

def relay_up(timeout=0.5):
    try:
        key=(ROOT/'relay.key').read_text().strip()
        req=urllib.request.Request(f'http://127.0.0.1:{PORT}/goal/status',headers={'X-Preview-Key':key})
        with urllib.request.urlopen(req,timeout=timeout) as r:return r.status==200
    except Exception:return False

def relay_code():
    """relay.py version the running relay was started with ('' = old relay without it, None = not running)."""
    try:
        key=(ROOT/'relay.key').read_text().strip()
        req=urllib.request.Request(f'http://127.0.0.1:{PORT}/ext/version',headers={'X-Preview-Key':key})
        with urllib.request.urlopen(req,timeout=0.5) as r:return json.loads(r.read()).get('code','')
    except urllib.error.HTTPError:return ''
    except Exception:return None

def restart_if_old():
    """user 2026-11-28: plugin updates itself. After Ai-iclone update the running relay still has old code:
    stop it (only when no image is mid-delivery) so ensure_relay starts the new one."""
    import hashlib
    run=relay_code()
    if run is None or run==hashlib.sha256((ROOT/'relay.py').read_bytes()).hexdigest()[:16] or not relay_up():return False
    if read_job().get('state') in ('claimed',):return False
    ns=subprocess.run(['netstat','-ano','-p','TCP'],capture_output=True,text=True,timeout=10).stdout
    pids={l.split()[-1] for l in ns.splitlines() if f'127.0.0.1:{PORT} ' in l and 'LISTENING' in l}
    killed=False
    for pid in pids:
        img=subprocess.run(['tasklist','/FI',f'PID eq {pid}','/FO','CSV','/NH'],capture_output=True,text=True,timeout=10).stdout.lower()
        if 'python' in img:subprocess.run(['taskkill','/PID',pid,'/F'],capture_output=True,timeout=10);killed=True
    if not killed:return False
    for _ in range(10):
        if not relay_up():return True
        time.sleep(0.3)
    return True

def ensure_relay(wait=8):
    """True when the relay answers. Starts it (hidden, detached, outlives this script) if needed;
    restarts it when it runs an older relay.py."""
    try:restart_if_old()
    except Exception as e:log_bridge("relay-restart",e)
    if relay_up():return True
    try:
        connection=socket.create_connection(('127.0.0.1',PORT),timeout=0.3)
    except OSError:
        pass
    else:
        connection.close()
        log_bridge("relay-start","Loopback port is occupied by a listener that did not authenticate")
        return False
    exe=Path(sys.executable);w=exe.with_name('pythonw.exe')
    STATE.mkdir(exist_ok=True)
    flags=getattr(subprocess,'DETACHED_PROCESS',0)|getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)
    try:
        with (STATE/'relay.log').open('a',encoding='utf-8') as log:
            subprocess.Popen([str(w if w.exists() else exe),'-B',str(ROOT/'relay.py')],cwd=str(ROOT),stdout=log,stderr=log,stdin=subprocess.DEVNULL,creationflags=flags,close_fds=True)
    except OSError as e:
        log_bridge("relay-start",e)
        return False
    end=time.time()+wait
    while time.time()<end:
        time.sleep(0.5)
        if relay_up():return True
    log_bridge("relay-start","Timed out waiting for authenticated health check")
    return False

def read_job():
    try:return json.loads((STATE/'job.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}

def stuck(old,now=None):
    """Why an unresolved job may be replaced by a fresh image, or None while it is really in flight."""
    st=old.get('state')
    if st not in ('pending','claimed','needs_review'):return None
    age=(now or time.time())-float(old.get('created',0) or 0)
    if st=='pending':return 'never picked up (%d s)'%age   # nothing attached yet: a newer image is always better
    if age>STALE:return '%s/%s for %d s'%(st,old.get('phase'),age)
    return None

def _put(image,url,j,replaced=None):
    """Write one delivery job for the plugin: image + target chat."""
    if not url.startswith('https://'):url='https://'+url
    u=urlsplit(url)
    if u.scheme!='https' or u.netloc!='chatgpt.com' or not re.search(r'/c/[a-zA-Z0-9-]+$',u.path):raise ValueError('invalid bound chat')
    b=Path(image).read_bytes()
    if not b.startswith(bytes((0xff,0xd8))) or len(b)>8_000_000:raise ValueError('invalid preview')
    j=dict(j,id=uuid.uuid4().hex,url='https://chatgpt.com'+u.path,state='pending',created=time.time(),image_sha256=hashlib.sha256(b).hexdigest())
    if replaced:j['replaced']=replaced
    STATE.mkdir(exist_ok=True)
    tmp=STATE/'preview.tmp';tmp.write_bytes(b);tmp.replace(STATE/'preview.jpg')
    tmp=STATE/'job.tmp';tmp.write_text(json.dumps(j,ensure_ascii=False),encoding='utf-8');tmp.replace(STATE/'job.json')
    log_bridge("queue",j['id'][:8]+" pending "+j.get('kind','review'))
    return 'queued one preview'+(' (replaced stuck delivery: %s)'%replaced['why'] if replaced else '')

def _free(old):
    """None when a new job may go out; else why not. A stuck old job is replaced."""
    if old.get('state') in ('pending','claimed','needs_review'):
        why=stuck(old)
        if not why:return 'skipped: previous delivery still in progress (%s/%s)'%(old.get('state'),old.get('phase')),None
        return None,{'id':old.get('id'),'state':old.get('state'),'phase':old.get('phase'),'diagnostic':old.get('diagnostic'),'result':old.get('result'),'why':why}
    return None,None

def queue_snap(image):
    """Whatever iClone shows now -> the bound chat. No story/part condition (user 2026-11-28: building a scene
    or testing must not hit story rules). Marked as a snapshot, never story QA evidence."""
    from bridge_binding import chat_code
    code=chat_code()
    with bridge_lock(STATE):
        url=binding().get('url','')
        busy,replaced=_free(read_job())
        if busy:return busy
        if not url:
            if not code:return 'skipped: Sleep is active; snap waits until Sleep stops'
            id=code.removeprefix('[iClone Handoff ').removesuffix(']')
            if handoff_to_observe().get('id')!=id:return 'skipped: handoff changed during capture; retry snap'
            message=_hold(image,id,code,replaced)
        else:
            message=_put(image,url,{'kind':'snap','sleep':False},replaced)
    return relay_result(message)

def _hold(image,id,code,replaced=None):
    """No chat bound yet (user 2026-11-28: the plugin must send it, no second snap): keep the image as
    'waiting_chat'. When GPT writes the chat code, handoff_bind() turns it into a pending job for that chat."""
    b=Path(image).read_bytes()
    if not b.startswith(bytes((0xff,0xd8))) or len(b)>8_000_000:raise ValueError('invalid preview')
    j={'kind':'snap','sleep':False,'id':uuid.uuid4().hex,'url':'','state':'waiting_chat','created':time.time(),
       'handoff':id,'image_sha256':hashlib.sha256(b).hexdigest()}
    if replaced:j['replaced']=replaced
    STATE.mkdir(exist_ok=True)
    tmp=STATE/'preview.tmp';tmp.write_bytes(b);tmp.replace(STATE/'preview.jpg')
    tmp=STATE/'job.tmp';tmp.write_text(json.dumps(j,ensure_ascii=False),encoding='utf-8');tmp.replace(STATE/'job.json')
    log_bridge("queue",j['id'][:8]+" waiting_chat snap")
    return 'waiting: write this line in your reply once, the plugin then sends the image to this chat by itself: '+code

def queue_import_review(image, expected_url, import_id):
    """Review a successful import in its already-confirmed chat. Never replaces unresolved work."""
    from bridge_binding import conversation_url
    if not re.fullmatch(r"[a-zA-Z0-9_-]{8,80}", str(import_id)):
        raise ValueError("invalid import receipt id")
    target = conversation_url(expected_url)
    with bridge_lock(STATE):
        if binding().get("url") != target:
            return "skipped: requested import review chat is not bound"
        d = STATE / "import_review"
        receipt = d / (str(import_id) + ".json")
        if receipt.exists():
            return "already queued for this import"
        old = read_job()
        if old.get("import_id") == import_id and old.get("url") == target:
            return "already queued for this import"
        if old.get("state") in ("waiting_chat", "pending", "claimed", "needs_review"):
            return "skipped: previous preview is unresolved; kept original image"
        result = _put(image, target, {"kind":"screen_review","sleep":False,"import_id":import_id})
        d.mkdir(exist_ok=True)
        tmp = receipt.with_suffix(".tmp")
        tmp.write_text(json.dumps({"job_id":read_job().get("id")}), encoding="utf-8")
        tmp.replace(receipt)
    return relay_result(result)

def queue(image,story,part,kind="review"):
    with bridge_lock(STATE):
        message=_queue_story(image,story,part,kind)
    return relay_result(message)

def relay_result(message):
    if message.startswith(('queued','waiting')) and not ensure_relay():
        message+='\nWARNING relay not running; see preview_bridge_local/relay.log'
    return message

def _queue_story(image,story,part,kind):
    n=current();auth=binding();h=handoff_pending()
    if h and (h.get('mode')=='generic' or (h.get('story'),h.get('part'))==(story,str(part))):return 'skipped: waiting for new handoff chat to bind; queue fresh image after binding'
    if auth.get('part') and auth['part']!=str(part):return 'skipped: bound chat belongs to a different part'
    if story!=n.get('story') or str(part)!=str(n.get('part')) or story!=auth.get('story'):return 'skipped: bind current story/chat and verify active part'
    old=read_job();replaced=None
    if old.get('state') in ('pending','claimed','needs_review'):
        why=stuck(old)
        if not why:return 'skipped: previous delivery still in progress (%s/%s)'%(old.get('state'),old.get('phase'))
        replaced={'id':old.get('id'),'state':old.get('state'),'phase':old.get('phase'),'diagnostic':old.get('diagnostic'),'result':old.get('result'),'why':why}
    session_path=Path(__file__).resolve().parents[2]/'progress'/'sleep_session.json'
    session=json.loads(session_path.read_text(encoding='utf-8')) if session_path.exists() else {}
    return _put(image,auth.get('url',''),{'sleep':bool(session.get('enabled') and session.get('phase')=='work' and session.get('story')==story and session.get('part')==str(part)),'kind':kind},replaced)

WAIT_TH={'mouse or keyboard active':'รอให้หยุดใช้เมาส์/คีย์บอร์ด 15 วินาที','bound chat not unique':'เปิดแชตที่ผูกไว้ใน Chrome ให้มีแท็บเดียว',
         'user active':'รอให้หยุดใช้เมาส์/คีย์บอร์ด','user_draft':'ช่องพิมพ์มีข้อความค้าง','other_attachment':'มีไฟล์อื่นแนบค้างในช่องพิมพ์',
         'busy':'รอ GPT ตอบจบ','composer_missing':'หาช่องพิมพ์ไม่เจอ','wrong_chat':'แท็บไม่ได้อยู่ที่แชตที่ผูกไว้'}

def status_line():
    """One Thai line for the Preview window: is the image on its way, and if not, what it waits for."""
    j=read_job()
    if not j.get('id'):return ''
    st=j.get('state');age=time.time()-float(j.get('created',0) or 0)
    if st=='sent':return 'ส่งรูป: ✓ ถึงแชตแล้ว' if age<3600 else ''
    up=relay_up(0.3)
    if not up:return 'ส่งรูป: ⚠ relay ไม่ทำงาน — เปิด start-relay.cmd'
    if st=='waiting_chat':return 'ส่งรูป: รอพบรหัส Handoff ในข้อความที่โพสต์ใน Chrome'
    d=str(j.get('diagnostic') or j.get('result') or '').replace('waiting: ','')
    why=next((v for k,v in WAIT_TH.items() if k in d),d[:40])
    if st=='needs_review':return 'ส่งรูป: ⚠ ไม่แน่ใจว่าส่งถึง (%s) — ตรวจแชต'%why
    tail=' · ค้าง %d นาที'%(age//60) if age>120 else ''
    return 'ส่งรูป: %s%s%s'%('รอส่ง' if st=='pending' else 'กำลังส่ง',(' — '+why) if why else '',tail)

if __name__=='__main__':print(queue(*sys.argv[1:5]))
