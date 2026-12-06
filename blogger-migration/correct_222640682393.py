#!/usr/bin/env python3
import importlib.util, json, pathlib, requests, html
from datetime import datetime, timezone, timedelta

SCRIPT='/mnt/d/workspace/blogger-migration/migrate_one.py'
spec=importlib.util.spec_from_file_location('mig', SCRIPT)
mig=importlib.util.module_from_spec(spec); spec.loader.exec_module(mig)
KST=timezone(timedelta(hours=9))
STATE=pathlib.Path('/mnt/d/workspace/blogger-migration-state.json')
logno='222640682393'
post_id='5697098026695477341'
post=mig.parse_post(logno)
folder=mig.PHOTO_ROOT/('220207'+mig.sanitize('카페정순',20))
saved=mig.download_images(post['images'], folder)
article=mig.make_article(post, saved)
env=mig.load_env()
tok=mig.get_token(env)
url=f'https://www.googleapis.com/blogger/v3/blogs/{mig.BLOG_ID}/posts/{post_id}'
payload={'kind':'blogger#post','blog':{'id':mig.BLOG_ID},'id':post_id,'title':article['title'],'content':article['content'],'labels':article['labels'],'customMetaData':article['searchDescription']}
r=requests.put(url,headers={'Authorization':'Bearer '+tok,'Content-Type':'application/json'},json=payload,timeout=40)
if r.status_code not in (200,201):
    raise SystemExit('Blogger correction failed: HTTP '+str(r.status_code)+' '+r.text[:300])
pub=r.json()
public_url=pub.get('url')
ver=mig.verify(public_url, article['title'], len(saved), article.get('verifyPhrase'))
# strengthen verification against old stale content
page=requests.get(public_url,headers=mig.HEAD,timeout=40).text
ver['hasCafePhrase']='Cafe Jeongsun' in page and 'pumpkin rice gateau' in page
ver['staleMilguksuArticleAbsent']='Cheongyang chili' not in page
ver['ok']=ver['ok'] and ver['hasTitle'] and ver['hasImages'] and ver.get('containsPhrase') and ver['hasCafePhrase'] and ver['staleMilguksuArticleAbsent']
if not ver['ok']:
    raise SystemExit('verification failed after correction: '+json.dumps(ver,ensure_ascii=False))
state=json.loads(STATE.read_text(encoding='utf-8'))
for rec in state.get('migrated',[]):
    if str(rec.get('naverLogNo'))==logno:
        rec.update({
            'naverTitle':post['title'],
            'naverDate':post['date'],
            'bloggerTitle':article['title'],
            'bloggerUrl':public_url,
            'bloggerPostId':post_id,
            'photoFolder':str(folder),
            'imageCount':len(saved),
            'migratedAt':rec.get('migratedAt') or datetime.now(KST).isoformat(timespec='seconds'),
            'correctedAt':datetime.now(KST).isoformat(timespec='seconds'),
            'verified':ver,
            'correctionNote':'Initial automatic run reused a stale Milguksu template; post was corrected to source-grounded Cafe Jeongsun article before final report.'
        })
        break
else:
    raise SystemExit('state record not found')
tmp=STATE.with_suffix('.json.tmp')
tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
tmp.replace(STATE)
print(json.dumps({'record':rec,'htmlPath':post['htmlPath']},ensure_ascii=False,indent=2))
