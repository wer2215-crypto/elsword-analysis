"""12h public version check; optionally sync an explicitly approved normalized JSON feed.
No undocumented scraping or automatic conversion of tooltip text to coaching rules.
"""
import datetime as dt, json, os, re, urllib.request
from pathlib import Path
from skill_names import collect, read_json
root=Path(__file__).resolve().parents[1]
current=root/'data/skills.json'
status=root/'data/status.json'
db=json.loads(current.read_text())
roster=json.loads((root/'data/roster.json').read_text())
allowed_paths=[(c,p) for c in roster for p in c['paths']]
def norm(n):return re.sub(r'[^가-힣a-z0-9]','',str(n).lower())
def allowed(j):
    return any(j.get('id')==p['id'] or (j.get('character')==c['name'] and norm(j.get('name'))==norm(p['name'])) for c,p in allowed_paths)
now=dt.datetime.now(dt.timezone.utc).isoformat()
def read(url):
    if not url.startswith('https://'):
        raise ValueError('HTTPS source required')
    req=urllib.request.Request(url,headers={'User-Agent':'RaidLog-VersionCheck/1.0 (fan tool; version metadata only)'})
    with urllib.request.urlopen(req,timeout=25) as f:
        payload=f.read(5_000_001)
        if len(payload)>5_000_000: raise ValueError('feed exceeds 5 MB')
        return payload.decode('utf-8')
def valid(d, observed):
    if not isinstance(d,dict) or d.get('version')!=observed or not isinstance(d.get('jobs'),list) or not d['jobs']: return False
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(d.get('effectiveDate',''))):return False
    for j in d['jobs']:
        if not isinstance(j,dict) or not isinstance(j.get('name'),str) or not isinstance(j.get('id'),str) or not isinstance(j.get('skills'),list) or not isinstance(j.get('passives'),list):return False
        for s in j['skills']:
            if not isinstance(s,dict) or not isinstance(s.get('name'),str) or not isinstance(s.get('id'),str):return False
            for key in ['mp','cd','duration']:
                if key in s and s[key] is not None and (not isinstance(s[key],(int,float)) or s[key]<0):return False
    return True
def save_json(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
previous=read_json(status,{})
result={'checkedAt':now,'observedVersion':None,'state':'error','message':'버전 확인 실패 · 기존 데이터 보존'}
try:
    html=read('https://cobodex.eu/kr')
    versions=re.findall(r'L\.\d{6}\.\d+_\d+',html)
    if not versions:raise ValueError('version marker not found')
    # CoboDex homepage first version label is the selected KR server version
    observed=versions[0];result['observedVersion']=observed
    # Skill names and full tooltip metadata are separate data sources.
    previous_block=previous.get('nameState')=='blocked' and previous.get('observedVersion')==observed
    manual=os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
    try:
        if previous_block and not manual:
            result.update(nameState='blocked',nameMessage='접근 제한으로 자동 재시도를 중지했습니다. 제한 해소 후 수동 실행하세요.')
        else:
            collect(observed)
            result.update(nameState='current',nameMessage='공개 스킬트리 이름 사전 확인 완료')
    except Exception as e:
        from urllib.error import HTTPError
        blocked=isinstance(e,PermissionError) or (isinstance(e,HTTPError) and e.code in (401,403,429))
        result.update(nameState='blocked' if blocked else 'error',nameMessage='스킬명 수집 중단 · 기존 데이터 유지: '+str(e))
    dictionary=read_json(root/'data/skill-names.json',{'jobs':{}})
    supported_ids={p['id'] for _,p in allowed_paths}
    result['nameClasses']=sum(key in supported_ids and j.get('version')==observed for key,j in dictionary.get('jobs',{}).items())
    result['supportedClasses']=len(allowed_paths)
    feed=os.environ.get('COBODEX_APPROVED_JSON_URL','').strip()
    if not feed:
        result.update(state='version-only',message='CoboDex 버전 확인 성공 · 전체 상세 툴팁 피드 미연결')
    else:
        candidate=json.loads(read(feed))
        if not valid(candidate,observed):raise ValueError('feed version or schema mismatch')
        candidate['jobs']=[j for j in candidate['jobs'] if allowed(j)]
        if not any(j['skills'] for j in candidate['jobs']):raise ValueError('feed has no supported class skill records')
        result['registeredClasses']=len({j['id'] for j in candidate['jobs'] if j['skills']})
        result['supportedClasses']=len(allowed_paths)
        if candidate!=db:
            history=root/'data/history';history.mkdir(exist_ok=True)
            save_json(history/(db['version']+'.json'),db)
            save_json(current,candidate)
        result.update(state='synced',message=f"승인된 피드 확인 · {result['registeredClasses']}/{result['supportedClasses']}개 전직 데이터 등록 · 툴팁 및 코칭 규칙 별도 검증 필요")
except Exception as e:
    result.update(message='동기화 실패 · 기존 데이터 유지: '+str(e),state='error')
save_json(status,result)
print(result)
