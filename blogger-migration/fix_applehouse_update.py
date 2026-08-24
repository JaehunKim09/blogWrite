#!/usr/bin/env python3
import importlib.util, json, pathlib, requests, html
from datetime import datetime, timezone, timedelta

MIGRATE='/mnt/c/workspace/blogger-migration/migrate_one.py'
STATE=pathlib.Path('/mnt/c/workspace/blogger-migration-state.json')
LOGNO='222405615820'
POST_ID='1637992108050474300'
BLOG_ID='1998720908140516209'
KST=timezone(timedelta(hours=9))

spec=importlib.util.spec_from_file_location('m', MIGRATE)
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
post=m.parse_post(LOGNO)
folder=m.PHOTO_ROOT/('210622'+m.sanitize('애플하우스',20))
saved=m.download_images(post['images'], folder)
article=m.make_article(post, saved)
env=m.load_env()
tok=m.get_token(env)
url=f'https://www.googleapis.com/blogger/v3/blogs/{BLOG_ID}/posts/{POST_ID}'
payload={'kind':'blogger#post','id':POST_ID,'blog':{'id':BLOG_ID},'title':article['title'],'content':article['content'],'labels':article['labels'],'customMetaData':article['searchDescription']}
r=requests.put(url,headers={'Authorization':'Bearer '+tok,'Content-Type':'application/json'},json=payload,timeout=40)
if r.status_code not in (200,201):
    raise SystemExit('Blogger update failed: HTTP '+str(r.status_code)+' '+r.text[:500])
pub=r.json()
public_url=pub.get('url')
ver=m.verify(public_url, article['title'], len(saved), article.get('verifyPhrase'))
if not (ver['ok'] and ver['hasTitle'] and ver['hasImages'] and ver['containsPhrase']):
    raise SystemExit('verification failed: '+json.dumps(ver,ensure_ascii=False)+' url='+str(public_url))
state=json.loads(STATE.read_text(encoding='utf-8'))
for rec in state.get('migrated',[]):
    if str(rec.get('naverLogNo'))==LOGNO:
        rec.update({'naverTitle':post['title'],'naverDate':post['date'],'bloggerTitle':article['title'],'bloggerUrl':public_url,'bloggerPostId':POST_ID,'photoFolder':str(folder),'imageCount':len(saved),'migratedAt':datetime.now(KST).isoformat(timespec='seconds'),'verified':ver})
        break
else:
    state.setdefault('migrated',[]).append({'naverLogNo':LOGNO,'naverTitle':post['title'],'naverDate':post['date'],'bloggerTitle':article['title'],'bloggerUrl':public_url,'bloggerPostId':POST_ID,'photoFolder':str(folder),'imageCount':len(saved),'migratedAt':datetime.now(KST).isoformat(timespec='seconds'),'verified':ver})
tmp=STATE.with_suffix('.json.tmp')
tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
tmp.replace(STATE)
print(json.dumps({'record':[x for x in state['migrated'] if str(x.get('naverLogNo'))==LOGNO][-1],'htmlPath':post['htmlPath']},ensure_ascii=False,indent=2))
