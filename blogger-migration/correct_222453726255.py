#!/usr/bin/env python3
import json, pathlib, html, requests, importlib.util, urllib.parse
from datetime import datetime, timezone, timedelta

MIGRATE='/mnt/c/workspace/blogger-migration/migrate_one.py'
spec=importlib.util.spec_from_file_location('migrate_one', MIGRATE)
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
KST=timezone(__import__('datetime').timedelta(hours=9))
STATE=pathlib.Path('/mnt/c/workspace/blogger-migration-state.json')
PHOTO_ROOT=pathlib.Path('/mnt/c/Users/kknuh/OneDrive/Desktop/블로그사진')
BLOG_ID='1998720908140516209'
LOGNO='222453726255'

post=m.parse_post(LOGNO)
folder=PHOTO_ROOT/'210802황산냉면'
saved=m.download_images(post['images'], folder)
place=(post.get('places') or [None])[0]
location_html=m.location_section_from_place(place, 'Hwangsan Naengmyeon Bangi-dong Review: Eobokjaengban, Bibim Milmyeon and Market Location')
alts=[
 'Hwangsan Naengmyeon exterior or sign near Bangi Market in Songpa',
 'Small eobokjaengban hot pot at Hwangsan Naengmyeon',
 'Beef and vegetables in eobokjaengban at Hwangsan Naengmyeon',
 'Bibim milmyeon served after eobokjaengban at Hwangsan Naengmyeon',
 'Split bowl of bibim milmyeon from the Bangi-dong meal',
 'History illustration or sign for Hwangsan Naengmyeon from the original post'
]
img_html=m.make_img_html(saved, alts)
title='Hwangsan Naengmyeon Bangi-dong Review: Eobokjaengban, Bibim Milmyeon and Market Location'
content=f'''
<p>Hwangsan Naengmyeon (황산냉면) is a long-running cold noodle restaurant near Bangi Market in Songpa, Seoul. This migrated review comes from a hot summer 2021 visit where the writer went with his girlfriend for something cool and ended up strongly recommending the restaurant for eobokjaengban and bibim milmyeon.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Why We Chose Hwangsan Naengmyeon on a Hot Day</h2>
<p>The original Naver post starts with the weather: it was so hot that the writer wanted a refreshing cold noodle meal. While looking for a naengmyeon place to visit with his girlfriend, he found Hwangsan Naengmyeon near Bangi Market.</p>
<p>The visit turned out better than expected. The writer says he had gone almost by chance, but later realized it was a seriously good restaurant. The source also says the place had been operating for three generations, shown through a history illustration inside the restaurant.</p>
<h2>Location Near Bangi Market</h2>
<p>The Naver map block identifies Hwangsan Naengmyeon (황산냉면) at 257, Garak-ro, Songpa-gu, Seoul, with the phone number 02-3431-2262. The source text says it is close to Bangi Market. It does not verify current business hours, parking, nearest subway exit, or updated prices, so those details are not invented here.</p>
{''.join(img_html[2:3])}
<h2>What We Ordered</h2>
<p>The order was a small eobokjaengban (어복쟁반 소) and one bowl of bibim milmyeon (비빔밀면). The source says the prices felt reasonably affordable, especially compared with the writer's previous eobokjaengban experience at Pyeonggaok, although this was a somewhat different style.</p>
<p>A useful ordering tip from the original post: when ordering milmyeon or naengmyeon together with eobokjaengban, ask the staff to bring the noodles later. The writer says it is much better when the milmyeon arrives around the time the eobokjaengban is nearly finished.</p>
{''.join(img_html[3:5])}
<h2>Bibim Milmyeon and the Helpful Split Serving</h2>
<p>The table ordered only one bowl of milmyeon, but the restaurant split it into two portions. That small service detail stood out positively in the source review because it made sharing easier after the hot-pot dish.</p>
<p>The writer personally preferred Hwangsan Naengmyeon's style over the previous eobokjaengban place he had tried. The post does not give a detailed ingredient-by-ingredient breakdown, but the overall recommendation is very strong.</p>
{''.join(img_html[5:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a 2021 source review of Hwangsan Naengmyeon (황산냉면) in Bangi-dong, Songpa.</li>
<li>The reviewed dishes were small eobokjaengban and bibim milmyeon.</li>
<li>If ordering noodles with eobokjaengban, the source recommends asking for the noodles to be served later.</li>
<li>The restaurant is described as close to Bangi Market and as a three-generation old restaurant.</li>
<li>Current prices, hours, parking, and exact subway access were not confirmed from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Hwangsan Naengmyeon comes across as a strong Bangi-dong choice for a summer meal built around cold noodles and eobokjaengban. The most practical takeaway is to pace the meal: enjoy the eobokjaengban first, then have the bibim milmyeon served later for a cooler finish.</p>
<p><strong>Related reading:</strong> If you are comparing Seoul and Songpa restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/yukhoe-e-kkochida-songridan-gil-review.html">Yukhoe-e Kkochida Songridan-gil Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/mokkodie-songpa-review-instant.html">Mokkodie Songpa Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/pyeonggaok-pangyo-review-eobokjaengban.html">Pyeonggaok Pangyo Review</a>.</p>
<p>#KoreaFood #SeoulFood #SongpaRestaurants #BangiDong #HwangsanNaengmyeon #Naengmyeon #Milmyeon #Eobokjaengban #KoreanNoodles #FoodInKorea #KoreaTravelFood</p>
'''.strip()
labels=['Songpa Restaurants','Bangi-dong Restaurants','Korean Naengmyeon','Milmyeon','Eobokjaengban','Seoul Restaurants','황산냉면']
search_desc='English review of Hwangsan Naengmyeon (황산냉면) near Bangi Market in Songpa, covering eobokjaengban, bibim milmyeon, source-map location, and ordering tips from a 2021 visit.'
state=json.loads(STATE.read_text(encoding='utf-8'))
rec=next(x for x in state['migrated'] if str(x.get('naverLogNo'))==LOGNO)
post_id=rec['bloggerPostId']
env=m.load_env()
tok=m.get_token(env)
payload={'kind':'blogger#post','id':post_id,'blog':{'id':BLOG_ID},'title':title,'content':content,'labels':labels,'customMetaData':search_desc}
r=requests.put(f'https://www.googleapis.com/blogger/v3/blogs/{BLOG_ID}/posts/{post_id}/',headers={'Authorization':'Bearer '+tok,'Content-Type':'application/json'},json=payload,timeout=40)
if r.status_code not in (200,201):
    raise RuntimeError('Blogger update failed HTTP '+str(r.status_code)+' '+r.text[:300])
pub=r.json(); url=pub.get('url')
ver=m.verify(url,title,len(saved),'Bibim Milmyeon')
# Also ensure corrected content and map phrase are visible.
rr=requests.get(url,headers=m.HEAD,timeout=40)
text=rr.text
ver['containsCorrectedRestaurant']='Hwangsan Naengmyeon' in text and '황산냉면' in text
ver['containsMap']='google.com/maps/search/?api=1' in text
if not (ver['ok'] and ver['hasTitle'] and ver['hasImages'] and ver['containsPhrase'] and ver['containsCorrectedRestaurant']):
    raise RuntimeError('verification failed after correction: '+json.dumps(ver,ensure_ascii=False)+' url='+str(url))
rec.update({'naverTitle':post['title'],'naverDate':post['date'],'bloggerTitle':title,'bloggerUrl':url,'photoFolder':str(folder),'imageCount':len(saved),'migratedAt':datetime.now(KST).isoformat(timespec='seconds'),'verified':ver,'correctedAfterInitialStaleTemplate':True})
tmp=STATE.with_suffix('.json.tmp')
tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
tmp.replace(STATE)
print(json.dumps({'record':rec,'htmlPath':post['htmlPath']},ensure_ascii=False,indent=2))
