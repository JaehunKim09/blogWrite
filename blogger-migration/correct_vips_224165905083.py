#!/usr/bin/env python3
import json, html, pathlib, requests, importlib.util
from datetime import datetime

SCRIPT=pathlib.Path('/mnt/c/workspace/blogger-migration/migrate_one.py')
spec=importlib.util.spec_from_file_location('migrate_one', SCRIPT)
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
LOG='224165905083'
POST_ID='7725520974842845'
STATE=pathlib.Path('/mnt/c/workspace/blogger-migration-state.json')
PHOTO=pathlib.Path('/mnt/c/Users/kknuh/OneDrive/Desktop/블로그사진/260130빕스')

post=m.parse_post(LOG)
saved=m.download_images(post['images'], PHOTO)
saved=m.prioritize_real_photos(saved)
place=m.primary_place(post)
blogger_title='VIPS Garden Five Songpa Review: Strawberry Festival Dinner Buffet, Prices, Discounts and Parking'
search_desc='English review of VIPS Songpa Hyundai Garden Five (빕스 송파 현대 가든파이브점), based on a January 2026 dinner visit with prices, strawberry festival desserts, discounts, free parking, address and map.'
labels=['Songpa Restaurants','Seoul Restaurants','Buffet in Korea','Family Restaurant','VIPS','Garden Five','빕스']
alts=[
 'VIPS Songpa Hyundai Garden Five entrance or restaurant sign',
 'VIPS Garden Five dinner buffet table setting or first plate',
 'VIPS buffet food selection with crab meat and grilled items',
 'Salad and buffet dishes at VIPS Garden Five',
 'Strawberry dessert area during the VIPS strawberry festival',
 'Wine or beverage area at the VIPS dinner buffet',
 'Instant noodle or hot dish station at VIPS Garden Five',
 'Tortilla or make-your-own dish from the VIPS buffet',
 'Strawberry fountain at the VIPS berry festival',
 'Dessert plate after dinner at VIPS Songpa',
 'Sweet brownie-style dessert from the VIPS strawberry festival',
 'Fresh strawberries served at VIPS Garden Five'
]
img_html=m.make_img_html(saved, alts)
location_html=m.location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul><li><strong>Restaurant:</strong> VIPS Songpa Hyundai Garden Five (빕스 송파 현대 가든파이브점)</li><li><strong>Area:</strong> Garden Five / Songpa, Seoul.</li></ul>'''
content=f'''
<p>VIPS Songpa Hyundai Garden Five (빕스 송파 현대 가든파이브점) is a family-style buffet restaurant in Garden Five, Songpa, Seoul. This English migration is based on a January 2026 dinner visit with the writer's wife, covering the dinner/weekend price, the strawberry festival desserts, discount notes, and the source's four-hour free-parking detail.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Visit Context: A Payday Dinner With My Wife</h2>
<p>The original Naver post starts with a simple after-work dinner plan. The writer and his wife had the same payday, so they decided to eat out and chose VIPS because it felt like a good place for a slightly special dinner.</p>
<p>At the time of this visit, VIPS was running a strawberry festival. The post does not claim that the promotion is always available, so this Blogger version treats it as a visit-time event from January 2026.</p>
<h2>Price, Parking and Discount Notes From the Source</h2>
<ul>
<li><strong>Weekday lunch:</strong> 39,700 won, as shown in the source post.</li>
<li><strong>Dinner / weekend:</strong> 49,700 won, as shown in the source post.</li>
<li><strong>Parking:</strong> 4 hours free parking was stated in the source.</li>
<li><strong>Discounts used or checked:</strong> a Gmarket 15,000 won VIPS coupon, a KT telecom discount of 12,660 won, and a reminder to check affiliate/card discounts.</li>
</ul>
<p>The writer honestly felt the base price was not cheap, so he searched for discounts before going. He found a Gmarket deal where a 1,500 won coupon purchase gave a 15,000 won discount, then also noted a KT discount and possible partner-card discounts.</p>
{''.join(img_html[3:7])}
<h2>Buffet Selection: Crab, Meat, Salad and Drinks</h2>
<p>The buffet included crab, meat, salads, and enough items for a satisfying meal. The writer's honest impression was balanced: VIPS tasted good, but the overall number of items felt a little limited compared with what he personally expected from the price.</p>
<p>Because this was a dinner visit, wine and draft beer were available for guests who wanted drinks. The writer did not drink because he drove to the restaurant, which makes the free-parking note especially relevant for this visit.</p>
<h2>Hot Food Stations and a Robot Moment</h2>
<p>The source mentions freshly prepared hot foods such as rice noodles and udon. One fun detail was that a robot handled part of the process. The writer says the robot hand came off in a moment not captured in the video, so a staff member served the broth instead.</p>
<p>There was also a tortilla option that guests could assemble themselves. The writer found it tastier than expected and joked that maybe he simply made it well.</p>
{''.join(img_html[7:])}
<h2>Strawberry Festival Desserts</h2>
<p>The strawberry festival was the most memorable dessert part of the visit. The post mentions a strawberry fountain, dessert plates after dinner, a brownie-like version inspired by the trendy chewy Dubai dessert, and plenty of strawberries.</p>
<p>The brownie-style dessert was sweet, slightly chewy, and tasty, but the writer says it was too sweet for his personal taste. Fresh strawberries were popular enough that people lined up when a new batch came out.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Check current VIPS prices and events separately, because this review preserves January 2026 source-visit details.</li>
<li>The source visit price shown was 49,700 won for dinner/weekend and 39,700 won for weekday lunch.</li>
<li>The source says parking was free for 4 hours at this Garden Five location.</li>
<li>If you have telecom, Gmarket, affiliate-card, or partner-card discounts, check them before paying.</li>
<li>This visit worked well for a couple dinner, especially if you want buffet variety and seasonal desserts.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Songpa and Jamsil dining options, see <a href="https://hunystyload.blogspot.com/2026/06/biwa-byeol-dakgalbi-jamsil-review-rich.html">Biwa Byeol Dakgalbi Jamsil Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/pizza-never-sleeps-songridan-gil-jamsil.html">Pizza Never Sleeps Songridan-gil Jamsil Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/donkkaseuui-jip-jamsil-review-old.html">Donkkaseuui Jip Jamsil Review</a>.</p>
<h2>Final Thoughts</h2>
<p>VIPS Songpa Hyundai Garden Five was a satisfying dinner buffet visit for the writer and his wife, especially because the strawberry festival desserts added something seasonal and fun. The strongest practical points from the source are the 49,700 won dinner/weekend price, 4 hours of free parking, the need to check discounts, and the mix of buffet food, drinks, hot stations, and strawberry desserts.</p>
<p>#KoreaFood #SeoulFood #SongpaRestaurants #GardenFive #VIPS #BuffetInKorea #KoreanBuffet #SeoulBuffet #StrawberryDessert #FamilyRestaurant #FoodInKorea #KoreaTravelFood</p>
'''.strip()
article={'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'verifyPhrase':'49,700 won'}
env=m.load_env()
tok=m.get_token(env)
url=f'https://www.googleapis.com/blogger/v3/blogs/{m.BLOG_ID}/posts/{POST_ID}'
payload={'kind':'blogger#post','blog':{'id':m.BLOG_ID},'id':POST_ID,'title':article['title'],'content':article['content'],'labels':article['labels'],'customMetaData':article['searchDescription']}
r=requests.put(url,headers={'Authorization':'Bearer '+tok,'Content-Type':'application/json'},json=payload,timeout=40)
if r.status_code not in (200,201):
    raise SystemExit('Blogger correction failed: HTTP '+str(r.status_code)+' '+r.text[:300])
pub=r.json(); public_url=pub.get('url')
ver=m.verify(public_url, article['title'], len(saved), article['verifyPhrase'])
# Verify stale Sanchez phrase removed too
page=requests.get(public_url,headers=m.HEAD,timeout=40).text
ver['staleSanchezAbsent']='Sanchez Coffee Songpa Review' not in page and 'Dubai Chewy Cookies' not in page
if not (ver['ok'] and ver['hasTitle'] and ver['hasImages'] and ver['containsPhrase'] and ver['staleSanchezAbsent']):
    raise SystemExit('verification failed: '+json.dumps(ver,ensure_ascii=False)+' url='+str(public_url))
state=json.loads(STATE.read_text(encoding='utf-8'))
for rec in state.get('migrated',[]):
    if str(rec.get('naverLogNo'))==LOG:
        rec.update({'bloggerTitle':article['title'],'bloggerUrl':public_url,'bloggerPostId':POST_ID,'photoFolder':str(PHOTO),'imageCount':len(saved),'verified':ver,'correctedAt':datetime.now(m.KST).isoformat(timespec='seconds'),'correctionNote':'Corrected stale Sanchez Coffee template/folder after initial publish; VIPS Garden Five source-grounded article applied.'})
        break
else:
    raise SystemExit('state record not found')
tmp=STATE.with_suffix('.json.tmp')
tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
tmp.replace(STATE)
print(json.dumps({'record':rec,'htmlPath':post['htmlPath']},ensure_ascii=False,indent=2))
