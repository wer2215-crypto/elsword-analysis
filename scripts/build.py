from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]
def js(name):
    return json.dumps(json.loads((root/'data'/name).read_text()),ensure_ascii=False).replace('</','<\\/')
text=(root/'index.template.html').read_text().replace('__DB__',js('skills.json')).replace('__ROSTER__',js('roster.json')).replace('__SKILL_NAMES__',js('skill-names.json'))
(root/'index.html').write_text(text)
