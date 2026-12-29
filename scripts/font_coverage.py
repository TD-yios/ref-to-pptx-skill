"""Explain which characters narrow a local comparison. No downloads or font choices."""
import argparse
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import unicodedata


def index_module():
    path=Path(__file__).resolve().parents[1]/'skills'/'font-index'/'scripts'/'font_index.py'
    spec=importlib.util.spec_from_file_location('local_font_index',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def atomic_mark(c):
    """Never offer break or deletion suggestions for shaping controls or marks."""
    return unicodedata.category(c) in ('Cf','Mn','Me','Mc','Cc') or 0x1f3fb<=ord(c)<=0x1f3ff


def compare(query,reference,runs):
    """A diagnostic only. Actual coverage requires a fresh real-file shaping check."""
    if not runs or not all(isinstance(x,str) and x.strip() for x in runs):
        raise ValueError('Provide the exact nonempty new text of each separately authored role')
    combined=reference+''.join(runs)
    hits,dropped=query(combined)
    def count(t):
        return len(query(t)[0])
    marks=sorted({c for c in combined if not c.isspace() and atomic_mark(c)})
    gaps={}
    for item in dropped:
        codes=set(item['missing'])
        for char in codes:
            if char.isspace() or atomic_mark(char):
                continue
            current=gaps.setdefault(char,dict(character=char,code=f'U+{ord(char):04X}',missing_faces=0,only_gap=0))
            current['missing_faces']+=1
            if len(codes)==1:
                current['only_gap']+=1
    result=dict(all_families=count(''),same_face=len(hits),sample_face_gaps=len(dropped),
                per_run=[dict(run=n,new_text=count(run),with_reference=count(reference+run))
                         for n,run in enumerate(runs,1)],
                gaps=sorted(gaps.values(),key=lambda x:(-x['only_gap'],-x['missing_faces'],x['code'])),
                shaping_marks=[f'U+{ord(c):04X}' for c in marks])
    if reference.strip():
        result['reference_alone']=count(reference)
    result['note']='Counts describe family coverage in the sample index, not quality, authorization or actual shaping. Keep all wording. Separate only roles that are genuinely independent. Never split a grapheme or a formula to raise the count.'
    return result


def explain(index,args):
    data,maps=index.load()
    def query(sample):
        spec=SimpleNamespace(lang=args.lang,category=args.category,supply='',name='',weight=args.weight,
              italic=None,reference_text='',text=sample,min_ink=0,max_ink=100,min_width=0,max_width=20,
              include_missing=False,seed='coverage',direction='',include_pack=args.include_pack)
        hits,rejected,_=index.query(data,maps,spec)
        return hits,rejected
    result=compare(query,args.reference_text,args.text)
    result.update(scope='expanded' if args.include_pack else 'single',language=args.lang)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--text',action='append',required=True,help='Exact role text. Repeat for a genuinely separate numeral or caption.')
    p.add_argument('--reference-text',default='')
    p.add_argument('--lang',default='zh',choices=['zh','sc','tc','en','jp','all'])
    p.add_argument('--category',default='')
    p.add_argument('--weight',default=400,type=int)
    p.add_argument('--include-pack',action='store_true',help='Only after the user deliberately selects the expanded index')
    args=p.parse_args()
    try:
        print(json.dumps(explain(index_module(),args),ensure_ascii=False,indent=2))
    except (FileNotFoundError,ValueError,KeyError) as exc:
        p.error(str(exc))


if __name__=='__main__':
    main()
