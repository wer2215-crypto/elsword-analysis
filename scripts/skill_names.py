"""Collect only visible Korean skill names from public CoboDex character pages.
No undocumented API, auth, image download, or tooltip text replication.
"""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser
import datetime as dt
import json, re, time

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://cobodex.eu'
ROOT_URL = BASE + '/kr'
AGENT = 'ElswordRaidLogSkillNames/1.0'
VERSION_RE = re.compile(r'L\.\d{6}\.\d+_\d+')
VOID = set('area base br col embed hr img input link meta param source track wbr'.split())
COLOR_RE = re.compile(r'#C[0-9a-fA-F]{6}|#CX',re.I)

def read_json(path, default):
    return json.loads(path.read_text()) if path.exists() else default

def save_json(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(path)

def clean_name(text):
    text = ' '.join(COLOR_RE.sub('',text).split())
    variant = re.match(r'^\[(진|체인지)\]\s*',text)
    name = text[variant.end():].strip() if variant else text
    if not name or len(name)>120 or name.lower()=='mod':return None
    return {'name':name,'variant':variant.group(1) if variant else None}

class SkillPage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]; self.heading=[]; self.names=[]; self.text=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag not in VOID:
            self.stack.append((tag,a))
        if tag=='img' and any(x.get('role')=='tabpanel' and x.get('aria-labelledby','').endswith('-trigger-skills') for _,x in self.stack):
            src=urlparse(a.get('src',''))
            if src.netloc not in ('','cobodex.eu') or not src.path.startswith('/skill_icons/'):return
            name=clean_name(a.get('alt',''))
            if name and name not in self.names:self.names.append(name)
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_data(self, data):
        if any(t in ('script','style') for t,_ in self.stack):return
        self.text.append(data)
        if any(t=='h1' for t,_ in self.stack):self.heading.append(data)

def parse_page(html, title, version):
    p=SkillPage();p.feed(html)
    actual=' '.join(' '.join(p.heading).split())
    if actual.casefold()!=title.casefold():
        raise ValueError('Unexpected class heading: '+actual)
    versions=VERSION_RE.findall(' '.join(p.text))
    if version not in versions or (versions and versions[0]!=version):
        raise ValueError('Character page patch does not match current KR version')
    if len(p.names)<15:raise ValueError('Skill tree unavailable or changed')
    if not any(re.search('[가-힣]',v['name']) for v in p.names):raise ValueError('Not Korean skill tree')
    return p.names

class PublicReader:
    def __init__(self):
        self.last=0; self.delay=2.5; self.rules=None
    def get(self,url,check=True):
        parsed=urlparse(url)
        if parsed.scheme!='https' or parsed.netloc!='cobodex.eu':raise ValueError('Unexpected source')
        if check and (not self.rules or not self.rules.can_fetch(AGENT,url)):raise PermissionError('robots.txt disallows '+parsed.path)
        time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
        self.last=time.monotonic()
        req=Request(url,headers={'User-Agent':AGENT,'Accept':'text/html,text/plain;q=0.9'})
        with urlopen(req,timeout=25) as resp:
            if urlparse(resp.geturl()).netloc!='cobodex.eu':raise ValueError('Unexpected redirect')
            data=resp.read(7_000_001)
            if len(data)>7_000_000:raise ValueError('Unexpected response size')
            return data.decode('utf-8')
    def robots(self):
        rules=RobotFileParser(BASE+'/robots.txt')
        try:
            data=self.get(BASE+'/robots.txt',check=False)
        except HTTPError as e:
            if e.code not in (404,410):raise
            data=''
        if data.lstrip().lower().startswith(('<!doctype','<html')):raise ValueError('robots.txt response is HTML, not rules')
        # The site currently permits search/reference use, not AI training. This
        # extractor stores factual names and source links only.
        signal_lines=[line.lower() for line in data.splitlines() if line.lower().startswith('content-signal:')]
        if any(re.search(r'\bsearch\s*=\s*no\b|\buse\s*=\s*none\b',line) for line in signal_lines):
            raise PermissionError('Published content signals restrict reference indexing')
        rules.parse(data.splitlines())
        self.rules=rules
        self.delay=max(2.5,rules.crawl_delay(AGENT) or rules.crawl_delay('*') or 0)
        rate=rules.request_rate(AGENT) or rules.request_rate('*')
        if rate and rate.requests:self.delay=max(self.delay,rate.seconds/rate.requests)
        if self.delay>60:raise PermissionError('Crawl delay exceeds safe scheduled runtime')

def collect(version, reader=None):
    path=ROOT/'data/skill-names.json'
    data=read_json(path,{'jobs':{}})
    roster=read_json(ROOT/'data/roster.json',[])
    classes=[p for c in roster for p in c['paths']]
    original=data
    old=data.get('jobs',{})
    data={'observedVersion':version,'jobs':{p['id']:old[p['id']] for p in classes if p['id'] in old}}
    reader=reader or PublicReader()
    remaining=[p for p in classes if data['jobs'].get(p['id'],{}).get('version')!=version]
    if not remaining:
        if data != original:save_json(path,data)
        return data
    reader.robots()
    for p in remaining:
        slug=p['sourceSlug']; url=ROOT_URL+'/character/'+slug
        if not re.fullmatch(r'[a-z0-9-]+',slug):raise ValueError('Invalid class source')
        html=reader.get(url)
        names=parse_page(html,p['sourceTitle'],version)
        data['jobs'][p['id']]={'version':version,'source':url,'names':names,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
        # Checkpoint individual verified classes. A network or layout error stops the sweep.
        save_json(path,data)
        print('Verified skill names:',p['name'],len(names),flush=True)
    return data
