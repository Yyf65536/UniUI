"""Freeze source-only label anchors and a visible action check for each page.

These are explicitly selected control spot checks, not exhaustive UI labels or
hit-box annotations. Full OCR coverage is reported alongside these anchors.
"""
from collections import Counter
from viewport_v4.common import read, save, sha, now
from viewport_v4.live import ocr_evidence
from .source_layout import norm
from .replay import OUT

ACTION_OCR = {'159':('g02',3),'169':('g08',35),'373':('g02',1),'380':('g01',0),
    '327':('g02',7),'377':('g02',3),'129':('g03',5),'2':('g17',50),
    '223':('g04',9),'369':('g02',1),'267':('g06',27),'272':('g03',8),
    '354':('g02',2),'258':('g03',5),'11':('g03',2),'273':('g03',5),
    '101':('g11',21),'182':('g06',13),'21':('g02',6),'177':('g08',11)}


def prepare():
    sources=read(OUT/'SOURCES.revision2.json');pages={}
    for page,entry in sources.items():
        ev=ocr_evidence(entry);rows=[dict(r,group=g) for g,items in ev.items() for r in items]
        counts=Counter((r['group'],norm(r['text'])) for r in rows)
        candidates=[r for r in rows if norm(r['text']) and any(c.isalpha() for c in r['text'])
                    and counts[(r['group'],norm(r['text']))]==1]
        gid,oid=ACTION_OCR[page];action=next(r for r in rows if r['group']==gid and r['source_ocr_id']==oid)
        selected=[action]
        for fraction in (.05,.35,.65,.95):
            remaining=[r for r in candidates if (r['group'],r['source_ocr_id']) not in
                       {(s['group'],s['source_ocr_id']) for s in selected}]
            if not remaining:break
            target=entry['preflight']['canvas'][1]*fraction
            selected.append(min(remaining,key=lambda r:(abs((r['canonical_box'][1]+r['canonical_box'][3])/2-target),
                                                        r['canonical_box'][0],r['source_ocr_id'])))
        pages[page]={'reference':entry['receipt']['reference'],'reference_sha256':entry['receipt']['reference_sha256'],
                     'ocr_path':entry['review']['ocr_path'],'ocr_sha256':sha(entry['review']['ocr_path']),
                     'labels':selected,'controls':[{'kind':'Pressable','group':gid,'source_ocr_id':oid,
                        'source_label':action['text'],'position_measurement':'descendant label ink, not inferred tap hit-box',
                        'requirement':'a uniquely bound label inside an actual Pressable with handler; root wrappers do not count'}]}
        if page=='177':
            pages[page]['controls'].append({'kind':'TextInput','group':'g06','selector':'unique_input_in_group',
                'source_box':next(g['box'] for g in entry['preflight']['groups'] if g['id']=='g06'),
                'requirement':'real editable note body input, extends under reviewed foreground notice'})
    save(OUT/'SOURCE_GOLD.v1.json',{'created':now(),'source_revision_sha256':sha(OUT/'SOURCES.revision2.json'),
        'source_images_viewed':list(pages),'annotation_context':'historical development images; source review after known repair work, not blind/unseen annotations',
        'selection':'one explicit visible action label per page plus up to four unique within-group OCR labels near fixed source vertical fractions .05/.35/.65/.95; no generated position or score used',
        'thresholds':{'center_distance_px':8,'max_edge_error_px':12,'required_label_fraction':.8},
        'controls_scope':'one visible action spot check per page plus note-body input on177; NOT exhaustive functional-control recall',
        'full_OCR_evaluation_still_required':True,'major_visual_defect_review_still_required':True,
        'icon_identity_exempt_but_function_and_footprint_not_exempt':True,'pages':pages})
    print('source pages',len(pages),'label anchors',sum(len(p['labels']) for p in pages.values()),
          'control checks',sum(len(p['controls']) for p in pages.values()))


if __name__=='__main__':prepare()
