"""12h public version check; optionally sync an explicitly approved normalized JSON feed.
No undocumented scraping or automatic conversion of tooltip text to coaching rules.
"""
import datetime as dt, json, os, re, urllib.request
from pathlib import Path
root=Path(__file__).resolve().parents[1]
current=root/'data/skills.json'
status=root/'data/status.json'
db=json.loads(current.read_text())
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
result={'checkedAt':now,'observedVersion':None,'state':'error','message':'버전 확인 실패 · 기존 데이터 보존'}
try:
    html=read('https://cobodex.eu/kr')
    versions=re.findall(r'L\.\d{6}\.\d+_\d+',html)
    if not versions:raise ValueError('version marker not found')
    # CoboDex homepage first version label is the selected KR server version
    observed=versions[0];result['observedVersion']=observed
    if observed==db['version']:
        result.update(state='current',message='버전 변경 없음')
    else:
        result.update(state='review',message='새 버전 감지 · 승인된 스킬 데이터 피드 연결 및 검증 대기')
        feed=os.environ.get('COBODEX_APPROVED_JSON_URL','').strip()
        if feed:
            candidate=json.loads(read(feed))
            if not valid(candidate,observed):raise ValueError('feed version or schema mismatch')
            history=root/'data/history';history.mkdir(exist_ok=True)
            save_json(history/(db['version']+'.json'),db)
            save_json(current,candidate)
            result.update(state='synced',message='승인된 데이터 피드 동기화 완료 · 패치별 코칭 규칙은 검토 필요')
except Exception as e:
    result.update(message='동기화 실패 · 기존 데이터 유지: '+str(e),state='error')
save_json(status,result)
print(result)
