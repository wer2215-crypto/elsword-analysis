from pathlib import Path
import json
import re
root = Path(__file__).resolve().parents[1]
def js(name):
    return json.dumps(json.loads((root / 'data' / name).read_text()), ensure_ascii=False).replace('</', '<\\/')
text = (root / 'index.template.html').read_text()
for token, filename in [('__DB__', 'skills.json'), ('__ROSTER__', 'roster.json'), ('__SKILL_NAMES__', 'skill-names.json')]:
    if text.count(token) != 1:
        raise ValueError(f'Missing or duplicate template token: {token}')
    text = text.replace(token, js(filename))
# Keep a working snapshot even if an older workflow or missing optional data file is used.
pattern = r'/\* ELBOOK_SNAPSHOT_START \*/.*?/\* ELBOOK_SNAPSHOT_END \*/'
if (root / 'data' / 'elbook.json').exists():
    text, count = re.subn(pattern, lambda _: '/* ELBOOK_SNAPSHOT_START */' + js('elbook.json') + '/* ELBOOK_SNAPSHOT_END */', text, flags=re.S)
    if count != 1:
        raise ValueError('Missing or duplicate Elbook snapshot')
if re.search(r'__(?:DB|ROSTER|SKILL_NAMES|ELBOOK)__', text):
    raise ValueError('Unresolved template data')
(root / 'index.html').write_text(text)
