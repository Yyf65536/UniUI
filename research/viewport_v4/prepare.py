from .common import *
from .topology import adapt

def main():
    rows=read(P0/'run-3/PREFLIGHT.json');mapping=read(OLD/'INPUT_MAPPING.json')
    reviews={
      '159':{'core_corrections':[{'id':'g05','old_native_core':[86,533,1045,617],'new_native_core':[86,560,1045,617],
              'evidence':'Source OCR: tabs end y546; all filter labels begin y566 or567. y560 is in the source blank gap; no filter content removed.'}]},
      '129':{'layers':[{'id':'g07','targets':['g06'],'relation':'occluding',
               'evidence':'Source floating engagement toolbar covers the body paragraph; keep both complete groups, explicit foreground group wrapper only.'}]},
      '2':{'evidence':'Alphabet index is a right sidebar spanning multiple main-column rows; recursive interval partition separates its x core from main content.'},
      '177':{'layers':[{'id':'g02','targets':['g03'],'relation':'non_occluding',
               'evidence':'Folder label x474..629,y127..162; greeting x31..185,y146..215; AI entry x768..975,y172..205. Bounding boxes intersect but source ink is horizontally separate.'}]}}
    results=[];sources={}
    for row in rows:
        p=row['page'];key,m=next((k,v) for k,v in mapping.items() if v['page']==p)
        r=m['receipt'];ocr=OLD/f'length-continuation-4/guigroup/detection/ocr/{key}.json'
        review=dict(reviews.get(p,{}),page=p,reference_sha256=r['reference_sha256'],native_content_sha256=r['native_content_sha256'],
                    source_only=True,score_consulted=False,model_output_consulted=False,
                    ocr_path=str(ocr),ocr_sha256=sha(ocr))
        if p in reviews:
            pre=adapt(row,review);sources[p]={'preflight':pre,'receipt':r,'review':review}
            save(OUT/f'sources/{p}/REVIEW.json',review);save(OUT/f'sources/{p}/PREFLIGHT.json',pre)
        else:pre=row
        results.append({'page':p,'original_valid':row['valid'],'valid':pre['valid'],'groups':len(pre['groups']),
                        'source_review_required':p in ('159','129','177'),'automatically_generalized_sidebar':p=='2'})
    save(OUT/'SOURCES.json',sources);save(OUT/'PREFLIGHT_20.json',results)
    assert len(results)==20 and all(x['valid'] for x in results)
    print('20/20 source contracts; 3 explicitly reviewed, 1 recursive sidebar; no groups deleted')
if __name__=='__main__':main()
