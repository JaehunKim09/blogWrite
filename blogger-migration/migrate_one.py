#!/usr/bin/env python3
import os, re, json, html, pathlib, mimetypes, unicodedata, urllib.parse
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse, quote, urlencode, parse_qs
import requests

BLOG_ID='1998720908140516209'
BLOG_URL='https://hunystyload.blogspot.com/'
STATE=pathlib.Path('/mnt/c/workspace/blogger-migration-state.json')
WORK=pathlib.Path('/mnt/c/workspace/blogger-migration')
PHOTO_ROOT=pathlib.Path('/mnt/c/Users/kknuh/OneDrive/Desktop/블로그사진')
KST=timezone(timedelta(hours=9))
BLOGID='kknuhet'
CAT=1
HEAD={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36','Referer':'https://m.blog.naver.com/'}


def load_env(path='/mnt/c/workspace/.env'):
    env={}
    if os.path.exists(path):
        for line in open(path,encoding='utf-8'):
            line=line.strip()
            if not line or line.startswith('#') or '=' not in line: continue
            k,v=line.split('=',1); v=v.strip().strip('"').strip("'")
            env[k.strip()]=v
    return env


def sanitize(s, maxlen=40):
    s=re.sub(r'[\\/:*?"<>|\s]+','',s)
    s=re.sub(r'[^0-9A-Za-z가-힣._-]+','',s)
    return s[:maxlen] or 'post'


def text_from_html(x):
    x=re.sub(r'<br\s*/?>','\n',x,flags=re.I)
    x=re.sub(r'<[^>]+>','',x)
    return html.unescape(x).replace('\xa0',' ').strip()


def fetch_candidates():
    items=[]
    for page in range(1,20):
        url=f'https://m.blog.naver.com/api/blogs/{BLOGID}/category/{CAT}/post?itemCount=30&page={page}'
        r=requests.get(url,headers=HEAD,timeout=25); r.raise_for_status()
        data=r.json(); batch=data.get('result',{}).get('items',[])
        if not batch: break
        items.extend(batch)
    return sorted(items, key=lambda it: int(it.get('addDate') or 0))


def parse_naver_places(source_html):
    places=[]
    for m in re.finditer(r'data-linkdata=([\'\"])(.*?)\1', source_html, re.S):
        raw=html.unescape(m.group(2))
        if 'latitude' not in raw or 'longitude' not in raw or 'address' not in raw:
            continue
        def pick(key):
            mm=re.search(r'"'+re.escape(key)+r'"\s*:\s*(null|"(?:\\\\.|[^"])*")', raw)
            if not mm:
                return ''
            value=mm.group(1)
            if value=='null':
                return ''
            try:
                return json.loads(value)
            except Exception:
                return value.strip('"')
        name=pick('name')
        address=pick('address')
        lat=pick('latitude')
        lon=pick('longitude')
        tel=pick('tel')
        if name and address and lat and lon:
            place={'name':name,'address':address,'latitude':float(lat),'longitude':float(lon),'tel':tel}
            if place not in places:
                places.append(place)
    return places


def parse_post(logno):
    url=f'https://m.blog.naver.com/PostView.naver?blogId={BLOGID}&logNo={logno}&navType=by'
    r=requests.get(url,headers=HEAD,timeout=30); r.raise_for_status()
    s=r.text
    (WORK/'html').mkdir(parents=True, exist_ok=True)
    (WORK/'html'/f'{logno}.html').write_text(s,encoding='utf-8')
    title=''
    m=re.search(r'<meta\s+property="og:title"\s+content="([^"]*)"',s)
    if m: title=html.unescape(m.group(1)).strip()
    if not title:
        m=re.search(r'<title[^>]*>(.*?)</title>',s,re.S); title=text_from_html(m.group(1)) if m else f'Naver post {logno}'
    date=''
    m=re.search(r'(\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.\s*\d{1,2}:\d{2})',s)
    if m: date=m.group(1)
    paras=[]
    for m in re.finditer(r'<p[^>]+se-text-paragraph[^>]*>(.*?)</p>',s,re.S):
        t=text_from_html(m.group(1))
        if t and t!='\u200b' and t not in paras:
            paras.append(t)
    if paras and paras[0].strip()==title.strip():
        paras=paras[1:]
    imgs=[]
    # Prefer lazy src in source order
    for m in re.finditer(r'data-linkdata=([\'\"])(.*?)\1',s,re.S):
        raw=html.unescape(m.group(2))
        mm=re.search(r'"src"\s*:\s*"([^"]+)"',raw)
        if mm:
            u=mm.group(1).replace('\\/','/')
            if u not in imgs: imgs.append(u)
    for m in re.finditer(r'data-lazy-src="([^"]+)"',s):
        u=html.unescape(m.group(1)).split('?')[0]
        if 'phinf.pstatic.net' in u and u not in imgs: imgs.append(u)
    return {'logNo':str(logno),'url':url,'htmlPath':str(WORK/'html'/f'{logno}.html'),'title':title,'date':date,'paras':paras,'images':imgs,'places':parse_naver_places(s)}


def encode_url_path(u):
    p=urlparse(u)
    return p._replace(path=quote(p.path, safe='/%')).geturl()


def download_images(images, folder):
    folder.mkdir(parents=True, exist_ok=True)
    saved=[]
    for idx,u in enumerate(images,1):
        basename=os.path.basename(urlparse(u).path) or f'image{idx}.jpg'
        ext=os.path.splitext(basename)[1].lower() or '.jpg'
        fname=f'{idx:02d}_{sanitize(os.path.splitext(basename)[0],60)}{ext}'
        dest=folder/fname
        attempts=[]
        base=encode_url_path(u).split('?')[0]
        # Older Naver images often 404 at w1200 while w800 works reliably.
        # Prefer w800 for Blogger body images to avoid broken thumbnails/body photos.
        for typ in ['w800','w966','w2','w1200']:
            attempts.append(base+f'?type={typ}')
        attempts.append(base)
        last=None
        for au in attempts:
            try:
                rr=requests.get(au,headers=HEAD,timeout=30)
                if rr.status_code==200 and len(rr.content)>1000:
                    dest.write_bytes(rr.content)
                    saved.append({'source':au,'local':str(dest),'name':fname})
                    break
                last=f'HTTP {rr.status_code} bytes {len(rr.content)}'
            except Exception as e:
                last=str(e)
        else:
            raise RuntimeError(f'image download failed #{idx}: {u} ({last})')
    return saved


def infer_store(title, paras):
    body='\n'.join(paras)
    if '그랜드워커힐' in title or '워커힐' in title or '더뷔페' in title or '더 뷔페' in title or '워커힐' in body or '더 뷔페' in body: return '워커힐더뷔페','Grand Walkerhill The Buffet'
    if '채선당' in title or '채선당' in body or '송파하비오점' in body or '자연한가득' in body: return '채선당송파하비오점','Chaeseondang Songpa Habaio'
    if '푸라닭' in title or '푸라닭' in body or '마요피뇨' in title or '마요피뇨' in body: return '푸라닭문정점','Puradak Munjeong'
    if '스미비부타동' in title or '스미비부타동' in body: return '스미비부타동','Sumibi Butadon'
    if '대진도원참치' in title or '대진 도원참치' in title or '대진도원참치' in body or '대진 도원참치' in body: return '대진도원참치','Daejin Dowon Tuna'
    if '처갓집양념치킨' in title or '처갓집 양념치킨' in title or '처갓집양념치킨' in body or '처갓집 양념치킨' in body or '처갓집슈프림' in body: return '처갓집양념치킨세곡점','Cheogajip Yangnyeom Chicken Segok'
    if '옹기족발' in title or '옹기 족발' in title or '옹기족발' in body or '옹기 족발' in body: return '옹기족발','Onggi Jokbal'
    if '빕스' in title or 'VIPS' in title or '빕스 송파 현대 가든파이브점' in body or '가든파이브빕스' in body: return '빕스','VIPS Garden Five'
    if '함지가든' in title or '함지가든' in body or '오삼불고기' in title or '오삼불고기' in body: return '함지가든','Hamji Garden'
    if '초밥에진심' in title or '초밥에 진심' in title or '초밥에진심' in body or '초밥에 진심' in body: return '초밥에진심','Chobape Jinsim'
    if '요아정' in title or '요아정' in body or '요거트아이스크림의정석' in body: return '요아정석촌호수점','Yoajung Seokchon Lake'
    if '성민양꼬치' in title or '성민 양꼬치' in title or '성민양꼬치' in body or '성민 양꼬치' in body: return '성민양꼬치','Seongmin Lamb Skewers'
    if '버터떡' in title or '버터떡' in body or '타르트89' in title or '타르트89' in body: return '타르트89송파점','Tart 89 Songpa'
    if '산체스커피' in title or '산체스 커피' in title or '산체스커피' in body or '산체스 커피' in body or '두쫀쿠' in title or '두쫀쿠' in body: return '산체스커피','Sanchez Coffee'
    if '우모크' in title or '우모크' in body: return '우모크','Umok'
    if '툇마루집된장예술' in title or '툇마루집 된장예술' in title or '툇마루집된장예술' in body or '툇마루집 된장예술' in body: return '툇마루집된장예술','Toetmarujip Doenjang Yesul'
    if '남산 원조 돈까스' in title or '남산돈가스' in title or '남산돈까스' in title or '남산돈가스전문점' in body or '남산돈까스전문점' in body or '돈가스소파로23' in body: return '남산돈가스전문점','Namsan Donkatsu Sopa-ro 23'
    if '카페 마뫼' in title or '카페마뫼' in title or '마뫼' in title or '카페 마뫼' in body or '카페마뫼' in body or '마뫼' in body: return '마뫼','Mamoe Cafe'
    if '칭하이' in title or '칭하이' in body: return '칭하이','Qinghai'
    if '어글리스토브' in title or '어글리 스토브' in title or '어글리스토브' in body or '어글리 스토브' in body: return '어글리스토브','Ugly Stove'
    if '스타벅스 판교역로점' in title or '스타벅스 판교역로점' in body or '판교스벅' in title or '판교스벅' in body or '스벅' in title or '스벅' in body: return '스타벅스판교역로점','Starbucks Pangyo Station-ro'
    if '도쿄스테이크' in title or '도쿄 스테이크' in title or '도쿄스테이크' in body or '도쿄 스테이크' in body: return '도쿄스테이크','Tokyo Steak'
    if '강민주의들밥' in title or '강민주의 들밥' in title or '강민주의들밥' in body or '강민주의 들밥' in body: return '강민주의들밥','Kang Min-ju-ui Deulbap'
    if '카페정순' in title or '카페 정순' in title or '카페정순' in body or '카페 정순' in body: return '카페정순','Cafe Jeongsun'
    if '문래동돈까스' in title or '문래동 돈까스' in title or '문래동돈까스' in body or '문래동 돈까스' in body: return '문래동돈까스','Mullae-dong Donkatsu'
    if '압구정면옥' in title or '압구정 면옥' in title or '압구정면옥' in body or '압구정 면옥' in body: return '압구정면옥','Apgujeong Myeonok'
    if '돈까스의집' in title or '돈까스의 집' in title or '돈까스의집' in body or '돈까스의 집' in body: return '돈까스의집','Donkkaseuui Jip'
    if '투쿡' in title or '투쿡' in body or '투쿡 정자점' in body: return '투쿡','Two Cook'
    if '맥켄치킨' in title or '맥켄 치킨' in title or '맥켄치킨' in body or '맥켄 치킨' in body: return '맥켄치킨','Macken Chicken'
    if '소이연남' in title or '소이 연남' in title or '소이연남' in body or '소이 연남' in body: return '소이연남','Soi Yeonnam'
    if '봉미당' in title or '봉미당' in body: return '봉미당','Bomidang'
    if '국가공인진갈비' in title or '국가공인 진갈비' in title or '국가공인진갈비' in body or '천상현 쉐프님 고기집' in body: return '국가공인진갈비','Gukga Gongin Jingalbi'
    if '을지면옥' in title or '을지 면옥' in title or '을지면옥' in body or '을지 면옥' in body: return '을지면옥','Eulji Myeonok'
    if '폴바셋' in title or '폴 바셋' in title or '폴바셋' in body or '폴 바셋' in body: return '폴바셋','Paul Bassett'
    if '롯데월드몰 푸드코트' in title or '롯데마트 안에있는 푸드코트' in body or '가마솥국밥보쌈' in body: return '가마솥국밥보쌈','Gamasot Gukbap Bossam'
    if '국밥 칼럼니스트' in title or '번개맨 박종윤' in title or '이스타 TV' in title: return '국밥맛집리스트','Korean Gukbap Restaurant List'
    if '파리바게트' in title or '파리바게트' in body or '팔도비빔빵' in title or '팔도비빔빵' in body: return '팔도비빔빵','Paris Baguette Paldo Bibim Bread'
    if '버거앤프라이즈' in title or '버거앤프라이즈' in body or '버거 앤 프라이즈' in title or '버거 앤 프라이즈' in body: return '버거앤프라이즈','Burger & Fries'
    if '황산냉면' in title or '황산 냉면' in title or '황산냉면' in body or '황산 냉면' in body: return '황산냉면','Hwangsan Naengmyeon'
    if '서호돈가스' in title or '서호 돈가스' in title or '서호돈가스' in body or '서호 돈가스' in body: return '서호돈가스','Seoho Donkatsu'
    if '매콤돈가스칡냉면' in title or '매콤돈가스칡냉면' in body or '매콤 돈가스 칡냉면' in body or '짱가네 돈까스' in body or '짱가네돈까스' in body: return '매콤돈가스칡냉면','Maekom Donkatsu Chik Naengmyeon'
    if '연안식당' in title or '연안 식당' in title or '연안식당' in body or '연안 식당' in body: return '연안식당','Yeonan Sikdang'
    if '호랑이분식' in title or '호랑이 분식' in title or '호랑이떡볶이' in title or '호랑이분식' in body or '호랑이 분식' in body or '호랑이떡볶이' in body: return '호랑이분식','Horangi Bunsik'
    if '애플하우스' in title or '애플 하우스' in title or '애플하우스' in body or '애플 하우스' in body: return '애플하우스','Apple House'
    if '서현 실비' in title or '서현실비' in title or '서현 실비' in body or '서현실비' in body: return '서현실비','Seohyeon Silbi'
    if '육회에 꼬치다' in title or '육회에꼬치다' in title or '육회에 꼬치다' in body or '육회에꼬치다' in body: return '육회에꼬치다','Yukhoe-e Kkochida'
    if '모꼬지에' in title or '모꼬지에' in body: return '모꼬지에','Mokkodie'
    if '평가옥' in title or '평가옥' in body: return '평가옥','Pyeonggaok'
    if '반천 송어' in title or '반천송어' in title or '반천 송어' in body or '반천송어' in body: return '반천송어횟집','Bancheon Trout Sashimi Restaurant'
    if '불독 돈까스' in title or '불독돈까스' in title or '불도그 돈가스' in title or '불독 돈까스' in body or '불독돈까스' in body or '불도그 돈가스' in body: return '불독돈까스','Bulldog Donkatsu'
    if '마시내탕수육' in title or '마시내 탕수육' in title or '마시내탕수육' in body or '마시내 탕수육' in body: return '마시내탕수육','Masinai Tangsuyuk'
    if '매드포갈릭' in title or '매드 포 갈릭' in title or '매드포갈릭' in body or '매드 포 갈릭' in body: return '매드포갈릭','Mad for Garlic'
    if '신전떡볶이' in title or '신전 떡볶이' in title or '신전떡볶이' in body or '신전 떡볶이' in body: return '신전떡볶이','Shinjeon Tteokbokki'
    if '모란 닭 한 마리' in title or '모란닭한마리' in title or '모란 닭 한 마리' in body or '모란닭한마리' in body: return '모란닭한마리','Moran Dak Hanmari'
    if '더 피크닉' in title or '더피크닉' in title or '더 피크닉' in body or '더피크닉' in body: return '더피크닉','The Picnic'
    if '치마오' in title or '치마오' in body: return '치마오','Chimao'
    if '바른 스시' in title or '바른스시' in title or '바른 스시' in body or '바른스시' in body: return '바른스시','Barun Sushi'
    if '피자 네버 슬립스' in title or '피자네버슬립스' in title or '피자 네버 슬립스' in body or '피자네버슬립스' in body: return '피자네버슬립스','Pizza Never Sleeps'
    if '에그 홀릭' in title or '에그홀릭' in title or '에그 홀릭' in body or '에그홀릭' in body: return '에그홀릭','Egg Holic'
    if '호호식당' in title or '호호식당' in body: return '호호식당','Hoho Sikdang'
    if '비와 별' in title or '비와별' in title or '비와 별' in body or '비와별' in body: return '비와별닭갈비','Biwa Byeol Dakgalbi'
    if '롯데리아' in title or '롯데리아' in body: return '롯데리아','Lotteria'
    if '청년 다방' in title or '청년다방' in title or '청년 다방' in body or '청년다방' in body: return '청년다방','Cheongnyeon Dabang'
    if '윤 식당' in title or '윤식당' in title or '육개장 집 윤 식당' in body or '육개장 집 윤식당' in body: return '윤식당','Yoon Sikdang'
    if '밀국수' in title or '밀국수' in body: return '밀국수','Milguksu'
    if '장독대' in title or any('장독대' in p for p in paras): return '장독대김치찌개','Jangdokdae Kimchi Jjigae'
    if '카파노' in title or any('카파노' in p for p in paras): return '카파노','Kapano'
    if '맛있는돈까스' in title or '맛있는 돈까스' in title or '맛있는돈까스' in body or '맛있는 돈까스' in body: return '맛있는돈까스','Matinneun Donkatsu'
    if '연가츠' in title or any('연가츠' in p for p in paras): return '연가츠','Yeongatsu'
    t=re.sub(r'\[[^\]]+\]','',title)
    toks=re.findall(r'[가-힣A-Za-z0-9]+',t)
    stop={'후기','맛집','직접','방문','리뷰'}
    toks=[x for x in toks if x not in stop]
    return (toks[-1] if toks else '식당'), (toks[-1] if toks else 'Restaurant')


def is_decorative_image_url(url):
    value = (url or '').lower()
    return 'storep-phinf.pstatic.net' in value or value.endswith('.gif') or ('/original_' in value and '.gif' in value)


def prioritize_real_photos(saved):
    """Keep all archived images, but put real restaurant photos before Naver stickers/GIFs.

    Blogger often uses the first image in the post as the card thumbnail. Naver
    decorative stickers can appear before food/place photos in source order, so
    publishing them first makes the Blogger thumbnail an emoticon. We still keep
    the decorative images, but move them after real photos.
    """
    real = [item for item in saved if not is_decorative_image_url(item.get('source', ''))]
    decorative = [item for item in saved if is_decorative_image_url(item.get('source', ''))]
    return real + decorative


def make_img_html(saved, alts):
    img_html=[]
    publishable=[it for it in saved if not is_decorative_image_url(it.get('source', ''))]
    for i,it in enumerate(publishable):
        alt=alts[i] if i < len(alts) else f'Restaurant visit photo {i+1}'
        img_html.append(f'<figure><img src="{html.escape(it["source"])}" alt="{html.escape(alt)}" loading="lazy" style="max-width:100%;height:auto;"/><figcaption>{html.escape(alt)}</figcaption></figure>')
    return img_html


def coords_from_google_maps_url(map_url):
    query = urllib.parse.parse_qs(urllib.parse.urlparse(map_url).query).get('query', [''])[0]
    match = re.match(r'^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$', query)
    if not match:
        return None
    return float(match.group(1)), float(match.group(2))


def static_map_card(map_url, title):
    """Blogger-safe map link card without fragile external map images.

    API-key-free static map image hosts can disappear or block hotlinking. To
    avoid broken thumbnails/body images, keep a styled location card with Google
    Maps and OpenStreetMap links rather than embedding a map image.
    """
    coords = coords_from_google_maps_url(map_url)
    osm_url = ''
    if coords:
        lat, lon = coords
        osm_url = f'https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=16/{lat:.6f}/{lon:.6f}'
    osm_link = f' <span>·</span> <a href="{html.escape(osm_url)}" target="_blank" rel="noopener">Open in OpenStreetMap</a>' if osm_url else ''
    return f'''\n<div class="static-map-card" style="border:1px solid #ddd;margin:18px 0;padding:14px;border-radius:12px;background:#fafafa;">
  <strong>Location Map</strong><br />
  <a href="{html.escape(map_url)}" target="_blank" rel="noopener">Open in Google Maps</a>{osm_link}
</div>\n'''


def place_map_url(place):
    return 'https://www.google.com/maps/search/?api=1&query=' + urllib.parse.quote(f'{place["latitude"]},{place["longitude"]}')


def location_section_from_place(place, fallback_title='Restaurant'):
    if not place:
        return ''
    map_url = place_map_url(place)
    tel = f'<li><strong>Phone from the Naver map block:</strong> {html.escape(place.get("tel", ""))}</li>' if place.get('tel') else ''
    return f'''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> {html.escape(place.get('name') or fallback_title)}</li>
<li><strong>Address from the Naver map block:</strong> {html.escape(place.get('address') or '')}</li>
<li><strong>Map:</strong> <a href="{html.escape(map_url)}" target="_blank" rel="noopener">Open {html.escape(place.get('name') or fallback_title)} in Google Maps</a></li>
{tel}
</ul>
{static_map_card(map_url, fallback_title)}'''


def primary_place(post):
    places = post.get('places') or []
    return places[0] if places else None


def make_article(post, saved):
    saved = prioritize_real_photos(saved)
    paras=post['paras']; title_ko=post['title']
    place=primary_place(post)
    store_ko, store_en=infer_store(title_ko,paras)
    body='\n'.join(paras)
    if store_ko == '스미비부타동':
        blogger_title='Sumibi Butadon Hapjeong Review: Butadon, Mazesoba, Prices and Date-Dining Tips'
        search_desc='English review of Sumibi Butadon Hapjeong (스미비부타동 합정점), based on a February 2026 Naver date visit with butadon, mazesoba, visit-time prices, kiosk ordering and a map.'
        labels=['Hapjeong Restaurants','Mapo Restaurants','Seoul Restaurants','Butadon','Mazesoba','Japanese Rice Bowl','스미비부타동']
        alts=[
            'Sumibi Butadon Hapjeong restaurant exterior or sign',
            'Sumibi Butadon Hapjeong interior with counter seating',
            'Butadon and mazesoba orders from the Hapjeong visit',
            'Sumibi butadon topped with pork and green onions',
            'Mazesoba bowl at Sumibi Butadon Hapjeong',
            'Close-up of the pork topping on the butadon',
            'Counter seating at the compact Hapjeong restaurant',
            'Kiosk ordering area at Sumibi Butadon',
            'Butadon served with its cover during the source visit',
            'Mazesoba mixed before eating',
            'Condiment and seasoning tip at Sumibi Butadon',
            'Additional food photo from the Sumibi Butadon visit'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul><li><strong>Restaurant:</strong> Sumibi Butadon Hapjeong (스미비부타동 합정점)</li><li><strong>Area:</strong> Hapjeong, Mapo-gu, Seoul.</li><li><strong>Nearest subway station:</strong> The source says Hapjeong Station is about a 10-minute walk.</li><li><strong>Parking:</strong> Not mentioned in the source post.</li></ul>'''
        content=f"""
<p>Sumibi Butadon Hapjeong (스미비부타동 합정점) is a compact restaurant near Hapjeong Station serving butadon and mazesoba. This English migration is based on a February 2026 date visit with the writer's wife, and preserves the source details that are most useful for planning: the two dishes, visit-time prices, kiosk ordering, and the seasoning tip for each bowl.</p>
{location_html}
{''.join(img_html[:2])}
<h2>A Casual Hapjeong Date-Dinner Find</h2>
<p>The couple happened to find Sumibi Butadon while looking for dinner during a date. The writer describes the restaurant as a satisfying discovery with good value, rather than a place they had planned far in advance.</p>
<p>From Hapjeong Station, the source estimates roughly a 10-minute walk. The restaurant itself is small, with mostly counter seats and about two four-person tables. The writer thought it would work well for solo dining as well as a casual date.</p>
<h2>Menu and Visit-Time Prices</h2>
<ul><li><strong>Mazesoba:</strong> 11,000 won</li><li><strong>Sumibi butadon:</strong> 10,000 won</li></ul>
<p>These are prices recorded in the February 2026 source visit, not a guarantee of the current menu. Ordering was done through a kiosk.</p>
{''.join(img_html[2:5])}
<h2>What the Butadon Was Like</h2>
<p>The butadon arrived covered. The source explains that the diner should lift out the pork and green onions from the covered plate and eat them with the rice. The writer found the meat appealing both visually and in taste.</p>
<p>Because the pork can feel slightly rich as the meal continues, the restaurant's wall tip was useful: add the chili-oil sauce to the butadon. The writer tried it at exactly that point and found the flavor much more enjoyable.</p>
<h2>How to Eat the Mazesoba</h2>
<p>The mazesoba should simply be mixed before eating. The wall instructions also recommended adding kelp vinegar to the mazesoba, while the chili-oil sauce was paired with the butadon.</p>
{''.join(img_html[5:])}
<h2>Practical Tips</h2>
<ul><li>Expect a small, counter-focused restaurant with a couple of four-person tables.</li><li>The source estimates about a 10-minute walk from Hapjeong Station.</li><li>Use the kiosk to order.</li><li>Try chili oil with the butadon and kelp vinegar with the mazesoba, following the restaurant's wall tip.</li><li>Current hours, parking, reservations, and current prices were not confirmed in the source post.</li></ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are exploring Korean restaurant stops around Seoul, compare this with <a href="https://hunystyload.blogspot.com/2026/06/udon-caden-hapjeong-review-kitsune-udon.html">Udon Caden Hapjeong Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/mullae-dong-donkatsu-yeongdeungpo.html">Mullae-dong Donkatsu Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/qinghai-moran-station-review-injeolmi.html">Qinghai Moran Station Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on this source visit, Sumibi Butadon Hapjeong is a practical choice for a casual date or solo meal when you want butadon or mazesoba at moderate visit-time prices. The strongest details are the compact counter-style setting, kiosk ordering, and the simple sauce pairing that helps balance the butadon's richness.</p>
<p>#KoreaFood #SeoulFood #HapjeongRestaurants #MapoFood #Butadon #Mazesoba #JapaneseFoodInSeoul #SeoulDateFood #SoloDiningSeoul #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'11,000 won'}
    if store_ko == '옹기족발':
        blogger_title='Onggi Jokbal Ilwon-dong Review: Half Jokbal and Bossam Set, Price and Family Dining'
        search_desc='English review of Onggi Jokbal Ilwon Main Branch (옹기족발 일원본점) in Seoul, based on a 2026 Naver family dinner with a 51,000 won half jokbal and bossam set, gabrib-sal bossam, address and map.'
        labels=['Ilwon-dong Restaurants','Gangnam Restaurants','Seoul Restaurants','Jokbal','Bossam','Korean Family Dining','옹기족발']
        alts=[
            'Onggi Jokbal Ilwon Main Branch restaurant or food photo from the source visit',
            'Onggi Jokbal dining table and restaurant interior',
            'Half jokbal and half bossam set at Onggi Jokbal',
            'Korean side dishes served with the jokbal and bossam meal',
            'Vegetable side dish next to the Korean jokbal meal',
            'Bossam made with gabrib-sal at Onggi Jokbal',
            'Close-up of the jokbal and bossam family dinner set'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Onggi Jokbal Ilwon Main Branch (옹기족발 일원본점)</li>
<li><strong>Area:</strong> Ilwon-dong, Gangnam, Seoul, based on the Naver map block.</li>
<li><strong>Nearest subway station:</strong> Not confirmed in the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Onggi Jokbal Ilwon Main Branch (옹기족발 일원본점) is a jokbal and bossam restaurant in Ilwon-dong, Gangnam, Seoul. This English migration is based on a February 2026 Naver family dinner for four, where the group ordered a half jokbal and half bossam set for 51,000 won. The source is especially useful for the gabrib-sal bossam detail and the busy, spacious group-dining atmosphere.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: A Family Birthday Dinner</h2>
<p>The writer’s birthday was approaching, so he visited with his father-in-law, his older brother, and his brother’s wife. After considering what to eat, the group chose jokbal because the writer had visited Onggi Jokbal before and remembered the food positively.</p>
<p>They arrived around dinner time after work, when the restaurant was busy. The group waited briefly before getting a table. Ordering was done through the kiosk placed on the table.</p>
<h2>What We Ordered and the Visit-Time Price</h2>
<ul>
<li><strong>Half jokbal and half bossam:</strong> 51,000 won during the February 2026 source visit.</li>
</ul>
<p>The price above is preserved as a visit-time fact from the Naver post, not a guarantee of the current menu. The source does not provide current opening hours, parking details, or confirmed subway access.</p>
{''.join(img_html[2:4])}
<h2>Bossam Made With Gabrib-sal</h2>
<p>The source highlights the bossam as the strongest reason to remember this restaurant. While many restaurants use pork foreleg and more expensive places may use pork belly, Onggi Jokbal makes its bossam with gabrib-sal. The writer says the bossam was particularly delicious.</p>
<p>The basic side-dish setting was simple, and the writer personally liked the vegetables served next to the radish greens. These small details are kept as personal impressions from the original visit rather than general claims about every current serving.</p>
{''.join(img_html[4:])}
<h2>Atmosphere and Group-Dining Notes</h2>
<p>The source describes Onggi Jokbal as a long-running-looking restaurant in the Ilwon-dong area, with many customers and a relatively spacious dining room. The visit included people dining as groups and friends, so it appears in the source as a natural choice for a casual family meal or gathering.</p>
<ul>
<li><strong>Source-backed order:</strong> half jokbal and half bossam.</li>
<li><strong>Source-backed price:</strong> 51,000 won at the time of the visit.</li>
<li><strong>Ordering:</strong> table kiosk.</li>
<li><strong>Not confirmed:</strong> current prices, hours, parking, reservations, and nearest subway exit.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean comfort-food and group-dining spots, see <a href="https://hunystyload.blogspot.com/2026/08/gukga-gongin-jingalbi-seongnam-review.html">Gukga Gongin Jingalbi Seongnam Korean BBQ Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/seongmin-lamb-skewers-sadang-station.html">Seongmin Lamb Skewers Sadang Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on this source visit, Onggi Jokbal (옹기족발) is a practical Ilwon-dong option for a family or group meal when you want jokbal and bossam together. The most distinctive detail is the gabrib-sal bossam, while the useful planning facts are the 51,000 won half-and-half set from the visit, table-kiosk ordering, and the busy but spacious dinner setting.</p>
<p>#KoreaFood #SeoulFood #GangnamRestaurants #IlwonDongFood #Jokbal #Bossam #KoreanPork #SeoulDinner #KoreanFamilyDining #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'51,000 won'}
    if store_ko == '성민양꼬치':
        blogger_title='Seongmin Lamb Skewers Sadang Station Review: Lamb Skewers, Prices and 회식 Tips'
        search_desc='English review of Seongmin Lamb Skewers (성민양꼬치) near Sadang Station Exit 14, based on a 2026 Naver dinner gathering with lamb skewers, lamb rib skewers, onmyeon prices, address, phone and map.'
        labels=['Sadang Restaurants','Seoul Restaurants','Lamb Skewers','Korean Chinese Restaurant','Dinner Gathering','성민양꼬치']
        alts=[
            'Seongmin Lamb Skewers exterior or sign near Sadang Station',
            'Dining table setup at Seongmin Lamb Skewers in Sadang',
            'Lamb skewers grilling over charcoal at Seongmin Lamb Skewers',
            'Lamb rib skewers cooking on the skewer grill in Sadang',
            'Onmyeon noodle soup served at Seongmin Lamb Skewers',
            'Close-up of chewy corn-style noodles in onmyeon soup'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Seongmin Lamb Skewers (성민양꼬치)</li>
<li><strong>Area:</strong> Sadang Station, Seoul, based on the source title and hashtags.</li>
<li><strong>Nearest subway station:</strong> The source mentions the food alley around Sadang Station Exit 14.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Seongmin Lamb Skewers (성민양꼬치) is a lamb skewer restaurant near Sadang Station that worked well for an after-work dinner gathering in the source post. This English migration focuses on the visit-time prices, charcoal-grilled lamb skewers, stronger spice profile, and onmyeon noodle soup from the 2026 Naver review.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: After-Work Dinner Near Sadang Station</h2>
<p>The writer visited Seongmin Lamb Skewers for a company-style evening dinner after work. Expectations were not especially high at first, but the meal turned out better than expected.</p>
<p>The source describes the area around <strong>Sadang Station Exit 14</strong> as a busy food-and-drink alley, with many restaurants and bars. The writer does not claim to know Sadang well, so this Blogger version keeps the access note limited to what was written in the source.</p>
<h2>Menu and Prices From the Source Visit</h2>
<ul>
<li><strong>Lamb skewers (양꼬치):</strong> 10 pieces for 15,000 won</li>
<li><strong>Lamb rib meat skewers (양갈비살꼬치):</strong> 10 pieces for 15,000 won</li>
<li><strong>Onmyeon (온면):</strong> 7,000 won</li>
</ul>
<p>These are visit-time prices from the Naver post, not a guarantee of the current menu. The source does not mention current business hours, holidays, parking, or reservation details.</p>
{''.join(img_html[2:4])}
<h2>Lamb Skewer Taste: More Spice Than the Usual Korean-Style Skewer Spot</h2>
<p>The source review says the flavor felt closer to a more traditional lamb skewer style, while still being a Korean restaurant experience. Compared with the lamb skewers the writer usually ate, these seemed to use more spices.</p>
<p>That was a positive point for him because he does not mind spice or lamb-skewer seasoning. The charcoal also seemed good, because the skewers cooked quickly and were easy to keep eating without long waits.</p>
<h2>Onmyeon Noodle Soup</h2>
<p>The onmyeon photo was taken after the writer had already served himself some noodles. He describes the noodles as chewy, possibly corn-style noodles, and the broth as having a kimchi-soup-like feeling.</p>
<p>The overall comment was very approachable: it tasted like something most people could enjoy, especially as a warm noodle dish alongside lamb skewers and drinks.</p>
{''.join(img_html[4:])}
<h2>Room, Atmosphere and Group Suitability</h2>
<p>The restaurant was larger than the writer expected. Because the source visit was an evening gathering and the area has many restaurants and bars, this post is most useful for readers looking for lamb skewers around Sadang Station after work or for a casual group dinner.</p>
<ul>
<li>Good for: after-work drinks, 회식-style group meals, lamb skewer cravings near Sadang Station.</li>
<li>Best source-backed order: lamb skewers, lamb rib meat skewers, and onmyeon.</li>
<li>Not confirmed in the source: parking, current hours, exact wait time, and current reservation policy.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing casual Korean dinner spots for drinks and grilled food, see <a href="https://hunystyload.blogspot.com/2026/08/gukga-gongin-jingalbi-seongnam-review.html">Gukga Gongin Jingalbi Seongnam Korean BBQ Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/macken-chicken-moran-station-review.html">Macken Chicken Moran Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/qinghai-moran-station-review-injeolmi.html">Qinghai Moran Station Chinese Restaurant Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on the original Naver visit, Seongmin Lamb Skewers (성민양꼬치) is a practical Sadang Station lamb skewer option for people who like charcoal-grilled skewers with a slightly stronger spice profile. The key source-backed reasons to visit are the 10-piece skewer portions, the quick charcoal grilling, the 7,000 won onmyeon, and the easy after-work dinner setting near Exit 14.</p>
<p>#KoreaFood #SeoulFood #SadangRestaurants #LambSkewers #KoreanChineseFood #SeoulDinner #WhereToEatInSeoul #FoodInKorea #KoreaTravelFood #SadangStation</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'10 pieces for 15,000 won'}
    if store_ko == '푸라닭문정점':
        blogger_title='Puradak Munjeong Review: Mayo Pinyon Chicken Delivery with Jalapeno and Devil Sauce'
        search_desc='English review of Puradak Munjeong (푸라닭 문정점) delivery, based on a February 2026 Naver post about Mayo Pinyon chicken, jalapeno, packaging, discount, and sauce pairing.'
        labels=['Munjeong Restaurants','Songpa Food','Korean Fried Chicken','Chicken Delivery','Puradak','Mayo Pinyon','푸라닭']
        alts=[
            'Puradak Munjeong delivery package from the source visit',
            'Puradak Mayo Pinyon chicken covered with jalapeno and mayonnaise sauce',
            'Mayo Pinyon chicken pieces with croutons and jalapeno',
            'Puradak chicken, pickled radish and Devil sauce delivery set',
            'Close-up of Mayo Pinyon chicken with jalapeno',
            'Mayo Pinyon chicken portion from the February 2026 delivery',
            'Puradak delivery packaging and chicken side items'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Branch:</strong> Puradak Munjeong (푸라닭 문정점)</li>
<li><strong>Address from the Naver map block:</strong> 10, Munjeong-ro 4-gil, Songpa-gu, Seoul.</li>
<li><strong>Phone:</strong> 02-404-9206.</li>
<li><strong>Dining format:</strong> Home delivery; this post does not review dine-in seating.</li>
</ul>'''
        content=f"""
<p>Puradak Munjeong (푸라닭 문정점) was the delivery branch used for a February 2026 home dinner featuring Puradak's Mayo Pinyon chicken. This short English migration keeps the useful source details: the Munjeong branch map information, a 6,000-won discount, the distinctive jalapeno-and-mayonnaise topping, the included Devil sauce, and the writer's honest taste reaction.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Why the Order Came From Munjeong</h2>
<p>The writer says a Puradak store had once been near home, but it had disappeared by the time of this order. Because delivery distance matters to him, he expected to order from the Munjeong branch instead. The post describes this as a home-delivery meal rather than an in-person restaurant visit.</p>
<p>A Coupang discount and other promotions reduced the total by 6,000 won during the source order. The original post does not provide the full menu price, delivery fee, or receipt total, so those figures are not added here.</p>
<h2>What Arrived</h2>
<ul>
<li><strong>Main dish:</strong> Puradak Mayo Pinyon chicken (마요피뇨).</li>
<li><strong>Included items:</strong> chicken, pickled radish, and Devil sauce.</li>
<li><strong>Source branch:</strong> Puradak Munjeong, identified by the Naver place map block.</li>
</ul>
<p>The writer liked Puradak's packaging and described it as feeling more premium than ordinary delivery packaging. The reusable delivery bag also stood out, although he noted that it would be even better if it were used more practically.</p>
{''.join(img_html[2:4])}
<h2>What Mayo Pinyon Tastes Like</h2>
<p>Mayo Pinyon arrives with a generous amount of jalapeno over the chicken, along with mayonnaise sauce and crouton-like pieces. The writer normally avoids jalapeno because of its heat, but found that the jalapeno in this dish did not taste hot to him.</p>
<p>The source describes the sauce as mayonnaise-based with basil sauce and sour cream. In the writer's view, the jalapeno helped cut through what could otherwise feel like a slightly rich or creamy flavor. He found the chicken portion larger than it looked and ultimately described the dish as very tasty.</p>
{''.join(img_html[4:])}
<h2>Best Sauce Pairing From the Source</h2>
<p>The Devil sauce sounded hot from its name, but the writer found it milder than expected. His preferred bite was to dip the chicken generously into the Mayo Pinyon sauce, add a little Devil sauce, and then eat a jalapeno piece with it.</p>
<p>The only uncertain element for him was the crouton. He did not dislike it, but he was not sure what role it played in the dish. That small observation is kept as a personal reaction rather than a general criticism.</p>
<h2>Practical Tips</h2>
<ul>
<li>This source post is about delivery and home dining, not a dine-in review.</li>
<li>The Naver map block identifies Puradak Munjeong at 10, Munjeong-ro 4-gil, Songpa-gu, Seoul, with phone 02-404-9206.</li>
<li>The source recorded a 6,000-won discount, but not the complete order total or current delivery fee.</li>
<li>If you like creamy chicken sauces but worry about jalapeno heat, the writer found the jalapeno surprisingly mild in this order.</li>
<li>Current menu, prices, delivery coverage, hours, and promotions should be checked before ordering.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean delivery and casual chicken options, see <a href="https://hunystyload.blogspot.com/2026/09/cheogajip-yangnyeom-chicken-segok.html">Cheogajip Yangnyeom Chicken Segok Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/macken-chicken-moran-station-review.html">Macken Chicken Moran Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on this source delivery visit, Puradak Mayo Pinyon is a creamy chicken option balanced by jalapeno rather than dominated by heat. The most useful details are the Munjeong branch, the 6,000-won promotion, the generous-looking portion, and the writer's sauce combination of Mayo Pinyon, Devil sauce, and jalapeno.</p>
<p>#KoreaFood #SeoulFood #SongpaFood #MunjeongFood #KoreanFriedChicken #ChickenDelivery #Puradak #MayoPinyon #KoreanDeliveryFood #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'6,000-won discount'}
    if store_ko == '툇마루집된장예술':
        blogger_title='Toetmarujip Doenjang Yesul Insadong Review: Doenjang Bibimbap, Buchujeon and Map'
        search_desc='English review of Toetmarujip Doenjang Yesul (툇마루집된장예술) in Insadong, Seoul, based on a 2022 Naver date visit with doenjang bibimbap, buchujeon, side dishes, address, phone and map.'
        labels=['Insadong Restaurants','Jongno Restaurants','Seoul Restaurants','Korean Restaurant','Doenjang Bibimbap','Korean Pancake','툇마루집된장예술']
        alts=[
            'Toetmarujip Doenjang Yesul exterior or sign in an Insadong alley',
            'Menu board at Toetmarujip Doenjang Yesul in Insadong',
            'Basic Korean side dishes before doenjang bibimbap',
            'Doenjang bibimbap table with barley rice and vegetables',
            'Buchujeon Korean chive pancake from the Insadong visit',
            'Close-up of the crispy buchujeon pancake at Toetmarujip Doenjang Yesul'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Toetmarujip Doenjang Yesul (툇마루집된장예술)</li>
<li><strong>Area:</strong> Insadong / Jongno, Seoul, based on the source title and hashtags.</li>
<li><strong>Nearest subway station:</strong> The source hashtags mention Anguk Station, but the source does not confirm an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Toetmarujip Doenjang Yesul (툇마루집된장예술) is an Insadong Korean restaurant remembered in the source post as an accidental “real find.” This English migration is based on a 2022 date visit where the writer and his girlfriend were in Insadong, searched Naver for a Korean meal, and ended up ordering doenjang bibimbap and buchujeon.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: A Korean Meal Found by Chance in Insadong</h2>
<p>The writer says he had paused blogging for a while, then visited Insadong on a date with his girlfriend. They were simply browsing Naver for restaurants, felt like eating Korean food, and chose this place almost by chance.</p>
<p>The first impression was stronger than expected. The restaurant was tucked a little into an alley, and the source says it used the second and third floors, so the practical advice was to follow the map even though the sign itself was large.</p>
{''.join(img_html[2:3])}
<h2>Location and Access Notes</h2>
<p>The Naver map block identifies the restaurant as Toetmarujip Doenjang Yesul (툇마루집된장예술) at 5-26, Insadong 4-gil, Jongno-gu, Seoul, with phone number 02-739-5683. The source hashtags include Anguk Station restaurants, but the original text does not provide a verified station exit, walking time, current hours, or parking information.</p>
<h2>What We Ordered</h2>
<ul>
<li><strong>Doenjang bibimbap (된장 비빔밥):</strong> two orders, chosen because the source menu wording made it sound like the signature item.</li>
<li><strong>Buchujeon (부추전):</strong> a Korean chive pancake that was not visible in the menu photo but was available during the visit.</li>
</ul>
<p>The writer photographed only the menu board because the restaurant was busy and there were many customers. He noted that the prices looked good at the time, but the extracted source text does not include exact price figures, so this version does not invent them.</p>
{''.join(img_html[3:])}
<h2>Side Dishes and Doenjang Bibimbap</h2>
<p>The basic side dishes felt handmade, neat, and tasty to the writer. He also noted a strong salted-seafood flavor, which could be polarizing, but for him it was clearly a positive point.</p>
<p>The main appeal was mixing gangdoenjang with barley rice, chives, and chicory. The source describes that combination as something many Korean diners would naturally enjoy, especially if they like savory doenjang-based rice bowls.</p>
<h2>Buchujeon: Crispy Outside, Soft Inside</h2>
<p>The buchujeon was described as properly crispy on the outside and soft inside. The writer watched it being cooked and noticed the owner flipping it frequently, which made him expect a crisp pancake even before it arrived.</p>
<p>He also says he personally liked the kimchi-jeon even more, calling it an “insaeng kimchi-jeon” level dish in the source note. Because the extracted order details specifically mention buchujeon, this review keeps the kimchi-jeon line as a personal comparison rather than expanding it into an unverified separate order.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Use the map: the restaurant is in an Insadong alley and the source says it is on the second and third floors.</li>
<li>The source visit ordered two doenjang bibimbap and buchujeon.</li>
<li>The side dishes had a salted-seafood flavor that the writer liked, but it may not fit every palate.</li>
<li>The source does not verify current prices, business hours, parking, or exact subway-exit access.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Seoul and Gyeonggi-do Korean comfort-food restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/milguksu-moran-market-review-fresh.html">Yoon Sikdang Moran Market Yukgaejang Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/kang-min-ju-ui-deulbap-gwangju-review.html">Kang Min-ju-ui Deulbap Gwangju Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Toetmarujip Doenjang Yesul (툇마루집된장예술) comes across as a satisfying Insadong Korean restaurant for people craving doenjang bibimbap, barley rice, handmade-feeling side dishes, and a crisp Korean pancake. Based on the source visit, the key reasons to go are the savory gangdoenjang rice mix, the alley restaurant atmosphere, and the buchujeon cooked with care.</p>
<p>#KoreaFood #SeoulFood #InsadongRestaurants #JongnoRestaurants #KoreanRestaurant #DoenjangBibimbap #KoreanPancake #Buchujeon #AngukStationFood #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'gangdoenjang with barley rice'}
    if store_ko == '남산돈가스전문점':
        blogger_title='Namsan Donkatsu Sopa-ro 23 Review: Original Pork Cutlet, Price and Stew Tips'
        search_desc='English review of Namsan Donkatsu Sopa-ro 23 (남산돈까스전문점) in Seoul, based on a 2022 Naver visit covering original donkatsu, 9,500 won price, soft tofu stew, side dishes, address, phone and map.'
        labels=['Namsan Restaurants','Seoul Restaurants','Korean Donkatsu','Pork Cutlet','Korea Food','남산돈가스','돈까스']
        alts=[
            'Namsan Donkatsu Sopa-ro 23 exterior or restaurant sign in Seoul',
            'Menu or price board at Namsan Donkatsu Sopa-ro 23',
            'Basic side dishes and soup at the Namsan donkatsu restaurant',
            'Table condiments including crunchy chili peppers for donkatsu',
            'Original Namsan donkatsu with plenty of sauce from the 2022 visit',
            'Soft tofu stew served with the Namsan donkatsu meal'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Namsan Donkatsu Sopa-ro 23 (남산돈가스)</li>
<li><strong>Area:</strong> Namsan / Sopa-ro, Seoul, based on the source title and hashtags.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Namsan Donkatsu Sopa-ro 23 (남산돈까스전문점) is an old-school pork cutlet restaurant on Sopa-ro in Seoul’s Namsan area. This English migration is based on a 2022 Naver visit after the restaurant had been discussed on Big Face’s YouTube channel, focusing on the original donkatsu, the 9,500 won visit-time price, side dishes, and a soft tofu stew order.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: Why This Namsan Donkatsu Spot Was on the List</h2>
<p>The writer visited after seeing coverage from the YouTuber Big Face (빅페이스). The source says the debate around the “original” Namsan donkatsu story made the place feel interesting enough to try, but this Blogger version keeps that only as the visit context rather than making any legal or current ranking claim.</p>
<p>The restaurant gave the writer a strong driver’s-restaurant feeling, and he notes that it seemed to be operating in that practical style. There was a line, so he wondered whether the crowd came from YouTube attention or from the restaurant’s own reputation.</p>
<h2>Price and Menu Notes From the Source Visit</h2>
<p>The key order was the <strong>Namsan original donkatsu (남산 오리지날돈가스)</strong>, which the source states was <strong>9,500 won</strong> at the time of the 2022 visit. The writer felt the price was honestly a little high for a classic Korean-style pork cutlet, but the portion turned out larger than expected.</p>
<p>Before ordering, the writer asked what “Joseon gukbap” meant and was told it was a type of ugeoji haejangguk, a cabbage-leaf hangover soup. He suggests it could be worth trying if you like ugeoji, but he did not present it as his main order in this post.</p>
{''.join(img_html[2:4])}
<h2>Side Dishes, Soup and Table Details</h2>
<p>The basic side dishes were served, but the writer barely touched most of them. The soup was too cold for his taste, so it did not leave a strong positive impression.</p>
<p>One table detail did stand out: crunchy chili peppers were available at each table. The writer personally likes eating donkatsu with fresh crunchy peppers, so this was a very welcome point and partly why he did not need many other side dishes.</p>
<h2>Original Namsan Donkatsu Taste Review</h2>
<p>The 9,500 won original donkatsu looked bigger than expected, which gave a good first impression. The sauce was poured generously, and the frying level was also fine, so the writer marked those as clear positives.</p>
<p>The honest conclusion was moderate rather than exaggerated. He did not describe it as unbelievably delicious; instead, it was tasty enough to eat from time to time. In other words, this was a satisfying, familiar Korean-style donkatsu, not a source post claiming it is the best pork cutlet in Seoul.</p>
{''.join(img_html[4:])}
<h2>Soft Tofu Stew Was the Surprise</h2>
<p>The source also includes a soft tofu stew (순두부찌개). The writer says he usually does not love soft tofu stew, but this one tasted good to him. His practical comment was that a stew dish often fits well at a driver’s-restaurant-style place.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>The Naver map block identifies the restaurant as Namsan Donkatsu Specialty Restaurant (남산돈까스전문점) at 23, Sopa-ro, Jung-gu, Seoul.</li>
<li>The original donkatsu was 9,500 won during this 2022 source visit.</li>
<li>The source liked the large portion, generous sauce, decent frying, table chili peppers, and soft tofu stew.</li>
<li>The source does not verify current prices, opening hours, parking, or exact subway-exit walking details.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are planning Seoul comfort-food stops, compare this with <a href="https://hunystyload.blogspot.com/2026/08/mullae-dong-donkatsu-yeongdeungpo.html">Mullae-dong Donkatsu Yeongdeungpo Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/mamoe-cafe-namsan-review-einspanner.html">Mamoe Cafe Namsan Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/seoho-donkatsu-pangyo-review-stone-pot.html">Seoho Donkatsu Pangyo Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Namsan Donkatsu Sopa-ro 23 (남산돈까스전문점) comes across as a straightforward Namsan-area donkatsu stop with a driver’s-restaurant mood. Based on this source visit, the most helpful details are the 9,500 won original donkatsu price at the time, the larger-than-expected portion, the generous sauce, the table chili peppers, and the surprisingly enjoyable soft tofu stew.</p>
<p>#KoreaFood #SeoulFood #NamsanFood #NamsanDonkatsu #KoreanDonkatsu #PorkCutlet #SeoulRestaurants #WhereToEatInSeoul #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'9,500 won original donkatsu'}
    if store_ko == '마뫼':
        blogger_title='Mamoe Cafe Namsan Review: Einspanner, Iced Americano and Photo-Friendly Sopa-ro Cafe'
        search_desc='English cafe review of Mamoe Cafe (카페 마뫼) near Namsan on Sopa-ro, based on a 2022 Naver date visit with Einspanner, iced Americano, large windows, address, phone and map.'
        labels=['Namsan Cafes','Seoul Cafes','Korea Cafes','Coffee in Korea','Date Cafe','Mamoe Cafe','남산카페']
        alts=[
            'Mamoe Cafe window seat or interior view near Namsan in Seoul',
            'Large-window interior at Mamoe Cafe on Sopa-ro',
            'Einspanner and iced Americano order at Mamoe Cafe',
            'Photo-friendly cafe scene from Mamoe Cafe near Namsan'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Cafe:</strong> Mamoe Cafe (카페 마뫼)</li>
<li><strong>Area:</strong> Namsan / Sopa-ro, Seoul, based on the source title and hashtags.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Mamoe Cafe (카페 마뫼) is a clean, pretty cafe on Sopa-ro near Namsan in Seoul. This English migration is based on a short 2022 Naver date visit: the writer noticed the cafe while walking toward the famous Namsan donkatsu area, came back after eating, and ordered an Einspanner with an iced Americano.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: A Namsan Date Cafe Found by Chance</h2>
<p>The writer visited Namsan with his girlfriend and originally seemed to be heading toward a Namsan-style pork cutlet restaurant. While passing by, they noticed a place that looked pretty from the outside and saw the clear coffee sign, so they decided to return after the meal.</p>
<p>The source post does not give a long route guide or current business details. What it does preserve well is the first impression: Mamoe looked attractive from the street, with a stone-accented exterior that the writer wished he had photographed more fully.</p>
<h2>Atmosphere and Interior</h2>
<p>The writer sat inside and took photos from the seat. Because it was his first time around Namsan, he says he did not know the area very well, so this review keeps the location facts to the extracted Naver map address instead of guessing a walking route.</p>
<p>The interior detail that stood out was the large window design. According to the source, the big windows made the cafe feel both open and refreshing, giving a wider feeling than the actual space might suggest.</p>
{''.join(img_html[2:3])}
<h2>What We Ordered</h2>
<ul>
<li><strong>Einspanner (아인슈페너):</strong> the writer says it was good, with a strong coffee aroma and cream that also worked well.</li>
<li><strong>Iced Americano (아아):</strong> the simple default coffee order from the visit.</li>
</ul>
<p>No exact drink prices were typed in the extracted source text, so this Blogger version does not add price figures. Current hours, parking, and subway-exit access were also not verified from the source.</p>
{''.join(img_html[3:])}
<h2>Photo-Friendly Cafe Notes</h2>
<p>The original review repeatedly frames Mamoe as a pretty cafe and a good photo spot. The writer says the sunlight was nice that day, and because he took many personal photos, there were not many cafe photos left in the post.</p>
<p>That makes the practical takeaway simple: Mamoe Cafe worked well as a Namsan date cafe for coffee, bright window light, and photos, rather than as a source post focused on a long menu breakdown.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>The Naver map block identifies the cafe as Mamoe (마뫼) at 41, Sopa-ro, Jung-gu, Seoul.</li>
<li>The source order was Einspanner and iced Americano.</li>
<li>The cafe had large windows and a clean, open-feeling interior during the 2022 visit.</li>
<li>The source does not confirm current prices, business hours, parking, or nearest-station walking details.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Seoul cafe and date stops, see <a href="https://hunystyload.blogspot.com/2026/08/cafe-jeongsun-moran-review-coffee-rice.html">Cafe Jeongsun Moran Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/starbucks-pangyo-station-ro-review.html">Starbucks Pangyo Station-ro Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/paul-bassett-lotte-world-mall-jamsil.html">Paul Bassett Lotte World Mall Jamsil Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Mamoe Cafe (카페 마뫼) comes across as a pleasant Namsan-area cafe for a date, photos, and coffee after a meal. Based on the source visit, the most useful details are the Sopa-ro location, the large-window interior, the photo-friendly sunlight, and the Einspanner with a solid coffee aroma and cream.</p>
<p>#KoreaCafe #SeoulCafe #NamsanCafe #MamoeCafe #CoffeeInKorea #Einspanner #SeoulDateCafe #PhotoSpotCafe #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'large-window interior'}
    if store_ko == '스타벅스판교역로점':
        blogger_title='Starbucks Pangyo Station-ro Review: Tiramisu Tart, Americano and Study Cafe Tips'
        search_desc='English cafe review of Starbucks Pangyo Station-ro (스타벅스 판교역로점) in Bundang, Seongnam, based on a 2022 Naver visit with a birthday coupon, tiramisu tart, Americano, two-floor seating, address and map.'
        labels=['Pangyo Cafes','Bundang Cafes','Seongnam Cafes','Korea Cafes','Starbucks Korea','Dessert Cafe','판교카페']
        alts=[
            'Starbucks Pangyo Station-ro drink and dessert from the 2022 visit',
            'Tiramisu tart and coffee at Starbucks Pangyo Station-ro in Pangyo'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Cafe:</strong> Starbucks Pangyo Station-ro (스타벅스 판교역로점)</li>
<li><strong>Area:</strong> Pangyo Station / Bundang, Seongnam, based on the source hashtags.</li>
<li><strong>Nearest subway station:</strong> The source identifies Pangyo Station but does not confirm an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Starbucks Pangyo Station-ro (스타벅스 판교역로점) is a Pangyo Station-area cafe in Bundang, Seongnam. This short English migration is based on a 2022 after-work visit where the writer used a birthday coupon, changed the dessert choice to a tiramisu tart, and noted that the two-floor store worked well for quiet coffee or studying.</p>
{location_html}
{''.join(img_html[:1])}
<h2>Visit Context: After Work With a Birthday Coupon</h2>
<p>The writer had recently been going to Hollys often, so this Starbucks visit felt like a return after a while. After work and dinner, he went to Starbucks using a birthday coupon received from a coworker.</p>
<p>The original plan was to get blueberry cookie cheesecake, which the writer personally liked, but it was not available during the visit. Instead, he changed to a tiramisu tart and paid a small additional charge.</p>
<h2>What We Ordered</h2>
<ul>
<li><strong>Tiramisu tart:</strong> chosen because the blueberry cookie cheesecake was sold out.</li>
<li><strong>Americano / coffee:</strong> the source hashtags mention Americano, but the post does not give a detailed coffee tasting note.</li>
<li><strong>Birthday coupon use:</strong> the visit was partly prompted by a coworker’s birthday coupon gift.</li>
</ul>
{''.join(img_html[1:])}
<h2>Seating and Atmosphere</h2>
<p>The source describes the store as a two-floor building. The practical tip is simple: if there are no seats on the first floor, check the second floor.</p>
<p>The writer thought it was a good place to drink coffee quietly and also suitable for studying. Current crowd levels, operating hours, outlets, and Wi-Fi details were not verified from the source post, so this Blogger version does not add those details.</p>
<h2>Honest Taste Notes</h2>
<p>The writer was not strongly opinionated about Starbucks coffee itself, but gave a clear positive note about Starbucks cake and desserts. In this visit, the useful dessert detail is the switch from the unavailable blueberry cookie cheesecake to the tiramisu tart.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>The source location is Starbucks Pangyo Station-ro in Bundang, Seongnam, with a Naver map block address.</li>
<li>Check the second floor if first-floor seating is full.</li>
<li>This visit suggests the cafe can work for quiet coffee or studying near Pangyo Station.</li>
<li>The source does not confirm parking, current opening hours, exact subway-exit walking time, or current dessert availability.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Pangyo and Seongnam cafe or date stops, see <a href="https://hunystyload.blogspot.com/2026/08/cafe-jeongsun-moran-review-coffee-rice.html">Cafe Jeongsun Moran Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/the-picnic-pangyo-review-brown-rice.html">The Picnic Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/barun-sushi-pangyo-review-baekhyeon.html">Barun Sushi Pangyo Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Starbucks Pangyo Station-ro (스타벅스 판교역로점) comes across as a practical Pangyo cafe for coffee, dessert, and quiet seating. Based on the source visit, the most helpful notes are the two-floor seating setup, the study-friendly mood, and the tiramisu tart order after the preferred blueberry cookie cheesecake was unavailable.</p>
<p>#KoreaCafe #PangyoCafe #BundangCafe #SeongnamCafe #StarbucksKorea #TiramisuTart #CoffeeInKorea #KoreanCafe #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'tiramisu tart'}
    if store_ko == '카페정순':
        blogger_title='Cafe Jeongsun Moran Review: Coffee, Rice Cake Dessert and Date Cafe Tips'
        search_desc='English cafe review of Cafe Jeongsun (카페 정순) in Moran, Seongnam, based on a 2022 Naver date visit covering vanilla latte, iced Americano, pumpkin rice gateau, dacquoise, address, and source-limited tips.'
        labels=['Moran Cafes','Seongnam Cafes','Korea Cafes','Dessert Cafe','Coffee in Korea','카페정순','모란카페']
        alts=[
            'Cafe Jeongsun exterior in Moran, Seongnam from the original visit',
            'Cafe Jeongsun entrance or storefront photo in Moran',
            'Interior seating and clean small-cafe design at Cafe Jeongsun',
            'Cafe Jeongsun counter or refrigerator area from the source post',
            'Self-service bar and interior detail at Cafe Jeongsun',
            'Vanilla latte, iced Americano and pumpkin rice gateau at Cafe Jeongsun',
            'Pumpkin rice cake dessert served at Cafe Jeongsun in Moran',
            'Additional dessert or cafe interior photo from Cafe Jeongsun'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Cafe:</strong> Cafe Jeongsun (카페 정순)</li>
<li><strong>Area:</strong> Moran, Seongnam, based on the source title and hashtags.</li>
<li><strong>Nearest subway station:</strong> The source identifies Moran / Moran Station, but it does not confirm an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Cafe Jeongsun (카페 정순) is a small, pretty cafe in Moran, Seongnam, discovered during a date while the writer was waiting around the area. This source-limited English review covers the visit context, the cafe atmosphere, and the order from the original 2022 Naver post: decaf vanilla latte, iced Americano, and a pumpkin rice gateau dessert.</p>
{location_html}
{''.join(img_html[:3])}
<h2>How We Found Cafe Jeongsun in Moran</h2>
<p>The writer went to Moran with his girlfriend because they planned to eat at Milguksu, but the timing overlapped with the restaurant’s break time. While looking for a cafe nearby, they found Cafe Jeongsun for the first time and decided to go in.</p>
<p>The source post does not describe Cafe Jeongsun as a huge destination cafe. Instead, the useful point is that it worked well as a comfortable Moran cafe stop when the couple needed somewhere pleasant to wait and talk.</p>
<h2>Atmosphere and Interior</h2>
<p>The cafe was not very large, but it also did not feel too small to the writer. He describes it as a just-right size, with a clean interior and a restrained small-cafe style: not overloaded with decoration, but not empty either.</p>
<p>One memorable source detail is the self-service bar and the drawing that the writer guessed might represent Jeongsun. He also photographed the refrigerator area and noticed a delivery motorcycle outside, which felt oddly fitting with the cafe’s mood.</p>
{''.join(img_html[3:5])}
<h2>What We Ordered</h2>
<ul>
<li><strong>Vanilla latte:</strong> ordered as decaf in the source visit.</li>
<li><strong>Iced Americano:</strong> the simple coffee order paired with dessert.</li>
<li><strong>Pumpkin rice gateau (단호박쌀갸또):</strong> a rice-based cake dessert.</li>
</ul>
<p>The dessert selection was described as simple but varied enough: sliced cakes, dacquoise, several cake and dacquoise flavors, and whole cakes were also available according to the source post. Exact prices were not typed in the extracted text, so this migration does not add price figures.</p>
{''.join(img_html[5:])}
<h2>Taste Notes From the Source</h2>
<p>The pumpkin rice cake was satisfying, and because it was a rice-based cake, it felt a little lighter or less burdensome to the writer. The coffee was also described as appropriately tasty rather than overly dramatic.</p>
<p>The final impression was clearly positive: if the writer goes to a cafe in Moran again, he says he would likely revisit Cafe Jeongsun.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a useful Moran / Moran Station cafe option for coffee and dessert during a date or waiting time.</li>
<li>The source order was decaf vanilla latte, iced Americano, and pumpkin rice gateau.</li>
<li>The cafe sold sliced cakes, dacquoise, and whole cakes at the time of the 2022 visit.</li>
<li>Current prices, business hours, parking, and exact subway-exit walking details were not verified from the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are planning food and cafe stops around Seongnam, compare this with <a href="https://hunystyload.blogspot.com/2026/08/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html">Moran Dak Hanmari Seongnam Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Cafe Jeongsun (카페 정순) comes across as a pleasant small cafe in Moran for coffee, rice cake dessert, and a relaxed date break. The strongest source facts are the clean interior, dessert-focused menu, decaf vanilla latte option, pumpkin rice gateau, and the writer’s intention to revisit.</p>
<p>#KoreaFood #KoreaCafe #SeongnamCafe #MoranCafe #CafeJeongsun #CoffeeInKorea #KoreanDessert #RiceCakeDessert #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'pumpkin rice gateau'}
    if store_ko == '문래동돈까스':
        blogger_title='Mullae-dong Donkatsu Yeongdeungpo Review: Pork Cutlet, Jjolmyeon Donkatsu and Date Spot Tips'
        search_desc='Source-limited English review of Mullae-dong Donkatsu (문래동돈까스) in Yeongdeungpo, based on a 2022 Naver date visit covering pork cutlet, jjolmyeon donkatsu, kiosk ordering, side dishes, address and map.'
        labels=['Mullae Restaurants','Yeongdeungpo Restaurants','Seoul Restaurants','Korean Donkatsu','Pork Cutlet','문래동돈까스','돈까스']
        alts=[
            'Mullae-dong Donkatsu entrance or gate in Yeongdeungpo, Seoul',
            'Table setting and side dishes at Mullae-dong Donkatsu',
            'Mullae-dong Donkatsu pork cutlet order from the 2022 visit',
            'Jjolmyeon donkatsu served at Mullae-dong Donkatsu in Mullae-dong'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Mullae-dong Donkatsu (문래동돈까스)</li>
<li><strong>Area:</strong> Mullae-dong / Yeongdeungpo, Seoul, based on the source title and hashtags.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Mullae-dong Donkatsu (문래동돈까스) is a pork cutlet restaurant in Mullae-dong, Yeongdeungpo, Seoul. This source-limited English migration is based on a short 2022 Naver date visit: the writer went to Mullae-dong with his girlfriend, searched for a donkatsu place, ordered the basic Mullae-dong donkatsu and jjolmyeon donkatsu, and left satisfied enough to say he would visit again.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: A Mullae-dong Date Meal</h2>
<p>The original post says this was the writer’s first time visiting Mullae-dong. Because he was there on a date with his girlfriend, he looked carefully for a place to eat and chose this donkatsu restaurant.</p>
<p>The restaurant was described as being behind a gate-like entrance: after passing the front gate and walking a little farther in, the donkatsu shop appeared. The source does not provide current hours, parking information, or a station-exit walking route, so this Blogger version does not invent those details.</p>
<h2>Location and Map Details</h2>
<p>The Naver map block identifies the restaurant as Mullae-dong Donkatsu (문래동돈까스) at 2, Dorim-ro 147-gil, Yeongdeungpo-gu, Seoul. The extracted phone number was 0507-1390-1007. The source hashtags mention Mullae-dong and Yeongdeungpo, but no nearest subway station or exit number was confirmed in the extracted text.</p>
{''.join(img_html[2:])}
<h2>Ordering and Side Dishes</h2>
<p>According to the source, ordering was done at a kiosk right after entering. At the time, the post also mentions QR check-in before ordering, which reflects the 2022 visit context.</p>
<p>The basic side dishes were simple: crunchy green pepper, pickles, danmuji, and salt. The writer especially liked that salt was provided, because more donkatsu restaurants had started serving pork cutlet with salt for dipping.</p>
<h2>What We Ordered</h2>
<ul>
<li><strong>Mullae-dong donkatsu (문래동돈까스):</strong> the basic pork cutlet order mentioned in the source.</li>
<li><strong>Jjolmyeon donkatsu (쫄면돈까스):</strong> pork cutlet paired with spicy chewy noodles.</li>
</ul>
<p>The original review does not type exact prices, so this migration does not add price figures. The taste note is short but positive: both orders were satisfying, and the writer says he would visit again if he returned to Mullae-dong.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is useful as a casual donkatsu option around Mullae-dong and Yeongdeungpo.</li>
<li>The source confirms kiosk ordering during the 2022 visit.</li>
<li>If you like dipping donkatsu in salt, the source specifically mentions salt among the basic sides.</li>
<li>Current prices, opening hours, parking, and nearest-station walking details were not verified from the original post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing pork cutlet and casual Seoul meals, see <a href="https://hunystyload.blogspot.com/2026/07/bulldog-donkatsu-munjeong-station.html">Bulldog Donkatsu Munjeong Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/seoho-donkatsu-pangyo-review-cordon.html">Seoho Donkatsu Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/yeongatsu-seongnam-city-hall-review.html">Yeongatsu Seongnam City Hall Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Mullae-dong Donkatsu (문래동돈까스) comes across as a straightforward, satisfying date-meal stop rather than a heavily detailed destination review. The strongest source facts are the Mullae-dong location, the kiosk-ordering setup, the simple side dishes with salt, and the two orders: basic donkatsu and jjolmyeon donkatsu.</p>
<p>#KoreaFood #SeoulFood #MullaeRestaurants #YeongdeungpoFood #Donkatsu #KoreanPorkCutlet #JjolmyeonDonkatsu #FoodInKorea #SeoulRestaurants #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Jjolmyeon donkatsu'}
    if store_ko == '압구정면옥':
        blogger_title='Apgujeong Myeonok Review: Pyongyang Naengmyeon, Mandu Prices and Station Access'
        search_desc='English review of Apgujeong Myeonok (압구정면옥) in Gangnam, Seoul, based on a 2023 Naver visit with Pyongyang naengmyeon, half-plate mandu, prices, hours, address and subway access notes.'
        labels=['Apgujeong Restaurants','Gangnam Restaurants','Seoul Restaurants','Pyongyang Naengmyeon','Korean Noodles','Mandu','압구정면옥']
        alts=[
            'Apgujeong Myeonok exterior or sign in Gangnam Seoul',
            'Operating hours or restaurant information at Apgujeong Myeonok',
            'Pyongyang naengmyeon and table setting at Apgujeong Myeonok',
            'Half plate of mandu dumplings at Apgujeong Myeonok',
            'Pyongyang naengmyeon bowl at Apgujeong Myeonok',
            'Additional original Naver source photo from the Apgujeong Myeonok visit'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Apgujeong Myeonok (압구정면옥)</li>
<li><strong>Area:</strong> Apgujeong, Gangnam, Seoul, based on the source title and body.</li>
<li><strong>Transit access from the source:</strong> The writer says it was about a slow 3-minute walk from Apgujeong Station Exit 2 or Exit 3.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Apgujeong Myeonok (압구정면옥) is a Pyongyang naengmyeon restaurant in Apgujeong, Gangnam. This English migration is based on a 2023 summer visit when the writer wanted a cool bowl of pyeongnaeng after not having it for a while, and chose Apgujeong Myeonok after his usual Eulji Myeonok was no longer an option.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: Looking for Pyongyang Naengmyeon on a Hot Day</h2>
<p>The source starts with a simple summer craving: the weather was hot, so the writer wanted something cold. He had been craving Pyongyang naengmyeon for a while, and because the Eulji Myeonok he used to visit had closed, he searched for another option and found Apgujeong Myeonok.</p>
<p>This was his first visit, but the route felt easier than expected. The source says that from Apgujeong Station Exit 2 or Exit 3, it took roughly three minutes even at a slow walking pace, and the restaurant was right there.</p>
<h2>Hours, Address and Map</h2>
<p>The Naver source text lists the operating hours as <strong>11:00–21:00</strong>. The Naver map block identifies Apgujeong Myeonok at <strong>16, Apgujeong-ro 30-gil, Gangnam-gu, Seoul</strong>, with phone number <strong>02-516-3016</strong>. Current holidays, break time, parking, and updated prices were not independently verified here, so this post preserves only the source facts.</p>
{''.join(img_html[2:4])}
<h2>What We Ordered and Visit-Time Prices</h2>
<ul>
<li><strong>Pyongyang naengmyeon (평양냉면):</strong> two bowls for 26,000 won in total during the source visit.</li>
<li><strong>Half plate of mandu (만두 반접시):</strong> 6,000 won during the source visit.</li>
</ul>
<p>The writer notes that the naengmyeon had regular and premium options, and he chose the regular version. He was not fully sure about the difference, guessing that premium might simply be a larger portion, but the regular bowl did not feel too small to him.</p>
{''.join(img_html[4:])}
<h2>Mandu and Pyongyang Naengmyeon Taste Notes</h2>
<p>The half plate of mandu came with three dumplings, while a full plate would have six according to the source. The dumplings were filled well, and the writer’s reaction was clearly positive.</p>
<p>For the naengmyeon, the first impression was that the broth felt even milder than some other places. However, after eating a little and drinking the broth with a spoon, the meat aroma came through much more strongly and the bowl tasted better to him.</p>
<h2>Eating Tip From the Source</h2>
<p>The writer usually eats naengmyeon without adding anything, including Pyongyang naengmyeon. His practical tip for first-time pyeongnaeng eaters, or anyone who wants the flavor to feel a little stronger, is to spoon up the broth rather than only sipping around the noodles. In his experience, that made the meat aroma and depth easier to notice.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Use Apgujeong Station Exit 2 or Exit 3 as the source-stated access cue.</li>
<li>The source order was two regular Pyongyang naengmyeon bowls and a half plate of mandu.</li>
<li>Visit-time prices were 26,000 won for two naengmyeon bowls and 6,000 won for the half mandu plate.</li>
<li>The source lists hours as 11:00–21:00, but current hours should be checked separately before visiting.</li>
<li>Parking and current holiday details were not mentioned in the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean cold-noodle restaurants, see <a href=\"https://hunystyload.blogspot.com/2026/07/eulji-myeonok-euljiro-review-pyongyang.html\">Eulji Myeonok Euljiro Review</a>, <a href=\"https://hunystyload.blogspot.com/2026/07/pyeonggaok-pangyo-review-eobokjaengban.html\">Pyeonggaok Pangyo Review</a>, and <a href=\"https://hunystyload.blogspot.com/2026/07/pyeonggaok-pangyo-review-eobokjaengban_01906149673.html\">Hwangsan Naengmyeon Bangi-dong Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Apgujeong Myeonok (압구정면옥) comes across as an easy-access Apgujeong option for Pyongyang naengmyeon and mandu. Based on the source visit, the strongest practical details are the short walk from Apgujeong Station, the regular naengmyeon portion that did not feel too small, the filled mandu, and the broth that became more satisfying when eaten with a spoon.</p>
<p>#KoreaFood #SeoulFood #ApgujeongRestaurants #GangnamRestaurants #PyongyangNaengmyeon #Naengmyeon #KoreanColdNoodles #Mandu #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Apgujeong Station Exit 2'}
    if store_ko == '을지면옥':
        blogger_title='Eulji Myeonok Euljiro Review: Pyongyang Naengmyeon Near Euljiro 3-ga Station'
        search_desc='Source-limited English review of Eulji Myeonok (을지면옥) in Euljiro, based on a 2022 Naver post about Pyongyang naengmyeon near Euljiro 3-ga Station Exit 5.'
        labels=['Euljiro Restaurants','Seoul Restaurants','Pyongyang Naengmyeon','Korean Noodles','Cold Noodles','을지면옥','평양냉면']
        alts=[
            'Eulji Myeonok exterior or sign near Euljiro 3-ga Station',
            'Pyongyang naengmyeon at Eulji Myeonok in Euljiro',
            'Radish kimchi served with Pyongyang naengmyeon',
            'Additional original Naver source photo from the Eulji Myeonok post'
        ]
        img_html=make_img_html(saved, alts)
        location_html='''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Eulji Myeonok (을지면옥)</li>
<li><strong>Area:</strong> Euljiro, Jung-gu, Seoul, based on the source title and hashtags.</li>
<li><strong>Transit access from the source:</strong> The writer says to come out of Euljiro 3-ga Station (을지로3가역) Exit 5 and look immediately to the right.</li>
<li><strong>Map limitation:</strong> The extracted Naver map block points to Euljiro 3-ga Station Exit 5, not an exact restaurant-place record, so this post uses the station exit as the verified access landmark.</li>
<li><strong>Parking / current hours / current status:</strong> Not confirmed from the source post.</li>
</ul>'''
        if place:
            station_map=place_map_url(place)
            location_html += static_map_card(station_map, 'Euljiro 3-ga Station Exit 5 landmark')
        content=f"""
<p>Eulji Myeonok (을지면옥) was the writer’s favorite Pyongyang naengmyeon (평양냉면) stop in this short 2022 Euljiro review. The source post is brief, but it gives a clear access tip: use Euljiro 3-ga Station Exit 5, then look immediately to the right.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Why This Pyongyang Naengmyeon Stood Out</h2>
<p>The writer says he had recently become hooked on Pyongyang-style cold noodles and had visited this place several times. Among the Pyongyang naengmyeon he had tried, this one felt like the best to him at the time of writing.</p>
<p>The post also notes that his girlfriend, who did not necessarily praise every Pyongyang naengmyeon, liked the noodles here as well. That makes this review useful for readers who are curious but still unsure about the subtle broth style.</p>
{''.join(img_html[2:3])}
<h2>What Pyongyang Naengmyeon Tastes Like Here</h2>
<p>The source describes the classic Pyongyang naengmyeon experience: at first, the flavor may feel ambiguous, but it strangely keeps coming back to mind. The writer says that slow pull is the charm of pyeongnaeng.</p>
<p>One practical eating tip from the original review is to eat the noodles together with the radish kimchi served on the table. The writer felt that combination made the bowl taste better.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Use Euljiro 3-ga Station Exit 5 as the access landmark from the source post.</li>
<li>The source does not provide a typed menu price, current hours, parking details, or a full address.</li>
<li>This is a source-limited migration of a 2022 personal note, so current operating details should be checked separately before visiting.</li>
<li>If you are new to Pyongyang naengmyeon, expect a subtle flavor that may grow on you gradually rather than a strong first bite.</li>
</ul>
<h2>Final Thoughts</h2>
<p>If you are in Euljiro and want Pyongyang naengmyeon, the original recommendation is direct: go to Eulji Myeonok. The strongest point of the source review is not a long menu breakdown, but the writer’s repeated visits and the simple claim that this was the Pyongyang naengmyeon he liked most among the ones he had tried.</p>
<p><strong>Related reading:</strong> For more Korean noodle and cold-noodle posts, see <a href="https://hunystyload.blogspot.com/2026/07/pyeonggaok-pangyo-review-eobokjaengban_01906149673.html">Hwangsan Naengmyeon Bangi-dong Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/pyeonggaok-pangyo-review-eobokjaengban.html">Pyeonggaok Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a>.</p>
{''.join(img_html[3:])}
<p>#KoreaFood #SeoulFood #EuljiroRestaurants #PyongyangNaengmyeon #Naengmyeon #KoreanColdNoodles #KoreanNoodles #FoodInKorea #SeoulRestaurants #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Euljiro 3-ga Station Exit 5'}
    if store_ko == '폴바셋':
        blogger_title='Paul Bassett Lotte World Mall Jamsil Review: Smart Order, Americano and Dark Hazelnut Cake'
        search_desc='Short English cafe review of Paul Bassett Lotte World Mall in Jamsil, based on a 2022 Naver post about using smart order before a movie and trying Americano with dark hazelnut cake.'
        labels=['Jamsil Cafes','Lotte World Mall','Seoul Cafes','Paul Bassett','Coffee in Korea','잠실카페','폴바셋']
        alts=[
            'Americano and dark hazelnut cake from Paul Bassett Lotte World Mall in Jamsil',
            'Paul Bassett cafe order or dessert photo at Lotte World Mall'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Cafe:</strong> Paul Bassett (폴바셋), Lotte World Mall area in Jamsil.</li>
<li><strong>Exact address / floor:</strong> The source says it was on the 5th floor of World Tower / Lotte World Mall, but no extracted map block was available.</li>
<li><strong>Nearest subway station:</strong> The source hashtags mention Jamsil Station (잠실역), but no exit number or walking time was provided.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Paul Bassett Lotte World Mall (폴바셋 롯데월드몰점) is a convenient coffee stop in Jamsil before or after a movie. This is a short, source-limited migration of a 2022 Naver cafe note: the writer stopped by the 5th-floor Paul Bassett before going to the cinema, used the app smart order because the line was often long, and tried coffee with a dark hazelnut cake.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: Coffee Before a Movie</h2>
<p>The original post is brief, but the context is useful for visitors to Lotte World Tower and Lotte World Mall. The writer went to Paul Bassett before watching a movie and noted that the branch often has a long line. Instead of waiting in person, he ordered through the app.</p>
<p>For travelers, that small detail may be more practical than a long taste review: if the branch is crowded, check whether mobile ordering is available before joining the queue.</p>
<h2>What the Writer Ordered</h2>
<ul>
<li><strong>Drink:</strong> Americano, preserved from the original hashtag context.</li>
<li><strong>Dessert:</strong> Dark hazelnut cake (다크 해이즐넛 케이크).</li>
<li><strong>Ordering method:</strong> Paul Bassett app smart order, used because the line was usually long.</li>
</ul>
<h2>Taste Notes From the Source</h2>
<p>The dark hazelnut cake was less sweet than the writer expected, which was a little disappointing for his taste. Even so, the overall impression was not negative: Paul Bassett still felt like a dependable, average-to-good cafe choice.</p>
<p>The source did not include exact prices, current hours, parking details, or a detailed menu list, so this Blogger version does not invent them. The Naver map block identifies the branch as Paul Bassett Lotte World Mall on the 5th floor at 300 Olympic-ro, Songpa-gu, Seoul.</p>
<h2>Practical Tips for English Visitors</h2>
<ul>
<li>Useful for a quick coffee stop around Lotte World Tower, Lotte World Mall, and Jamsil Station.</li>
<li>If the line is long, the original writer’s tip is to use the Paul Bassett app smart order.</li>
<li>The review is based on a short 2022 cafe note, so check current menu availability and prices before visiting.</li>
<li>The source does not mention parking validation or exact cinema route details.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are planning simple food and cafe stops around Jamsil, compare this with <a href="https://hunystyload.blogspot.com/2026/07/lotte-world-mall-food-court-jamsil.html">Lotte World Mall Food Court Jamsil Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/chimao-jamsil-jangmi-shopping-center.html">Chimao Jamsil Jangmi Shopping Center Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/pizza-never-sleeps-songridan-gil-jamsil.html">Pizza Never Sleeps Songridan-gil Jamsil Review</a>.</p>
<h2>Final Thoughts</h2>
<p>For an English reader around Lotte World Mall, this migrated note is best used as a quick cafe tip rather than a full dessert review. Paul Bassett worked as a reliable pre-movie coffee stop, and smart ordering helped avoid the usual line.</p>
<p>#KoreaFood #SeoulCafe #JamsilCafe #LotteWorldMall #LotteWorldTower #PaulBassett #CoffeeInKorea #KoreaTravelFood #SeoulFood #FoodInKorea</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'smart order'}
    if store_ko == '가마솥국밥보쌈':
        blogger_title='Lotte World Mall Food Court Jamsil Review: Gukbap at Gamasot Gukbap Bossam'
        search_desc='Short English review of the Lotte World Mall basement food court in Jamsil, based on a 2022 Naver post about eating gukbap at the Lotte Mart food court and finding the price and taste reasonable for the World Tower area.'
        labels=['Jamsil Restaurants','Lotte World Mall','Seoul Food Court','Gukbap','Korean Soup','Seoul Restaurants','가마솥국밥보쌈']
        alts=['Gukbap meal at the Lotte World Mall basement food court in Jamsil']
        img_html=make_img_html(saved, alts)
        map_card=''
        if place:
            map_url=place_map_url(place)
            map_card=f'<li><strong>Map from source:</strong> <a href="{html.escape(map_url)}" target="_blank" rel="noopener">Open the Lotte World Tower / Lotte World Mall area in Google Maps</a></li>{static_map_card(map_url, blogger_title)}'
        content=f"""
<p>This is a short, source-limited review of the Lotte World Mall (롯데월드몰) food court in Jamsil, Seoul. The original 2022 Naver post says the writer ate a bowl of gukbap at the food court inside Lotte Mart on basement level 2, and the main takeaway was simple: the taste was average-to-decent and the price felt reasonable for the generally expensive World Tower area.</p>
<h2>Location</h2>
<ul>
<li><strong>Place:</strong> Lotte World Mall / Lotte World Tower area (롯데월드몰 / 롯데월드타워), Jamsil, Seoul.</li>
<li><strong>Food court detail from the source:</strong> basement level 2, inside Lotte Mart. The writer had originally thought the mall only had a food court on basement level 1, then found this B2 option.</li>
<li><strong>Naver map block address:</strong> {html.escape(place.get('address','')) if place else 'The exact source map address was not extracted.'}</li>
<li><strong>Nearest subway station:</strong> The source hashtags identify Jamsil Station (잠실역), but no exit number or walking time was provided.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
{map_card}
</ul>
{''.join(img_html[:1])}
<h2>What the Writer Ate</h2>
<p>The source post is very brief: the writer says he had one bowl of gukbap (국밥) at the food court. The hashtag <strong>#가마솥국밥보쌈</strong> appears in the original post, so this migration preserves it as the likely food-court stall or menu-related name, but it does not invent a separate exact shop address beyond the Lotte World Mall / Lotte Mart food-court context.</p>
<h2>Honest Taste and Price Notes</h2>
<p>The review is not a detailed restaurant breakdown. The writer’s note is that both the taste and price were “appropriate” or reasonably average. Since the Lotte World Tower and Lotte World Mall area can feel expensive overall, the B2 food court felt like a decent-value option for a simple meal.</p>
<p>No exact menu price was typed in the extracted source text, so this Blogger version does not add one. Current menus, stall names, and operating details may also have changed since the 2022 visit.</p>
<h2>Practical Tips for Visitors</h2>
<ul>
<li>Use this as a quick-meal tip for Jamsil / Lotte World Mall rather than a full destination restaurant review.</li>
<li>Check basement level 2 near/inside Lotte Mart if you are looking for a lower-key food-court meal.</li>
<li>The reviewed food was gukbap, a Korean soup-and-rice meal.</li>
<li>The source impression was moderate but positive: not a standout meal, but acceptable taste and value for the area.</li>
<li>Current prices, operating hours, exact stall details, and parking validation were not confirmed in the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing casual meals around Jamsil and Songpa, see <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/chimao-jamsil-jangmi-shopping-center.html">Chimao Jamsil Jangmi Shopping Center Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/korean-gukbap-restaurant-list-from-lee.html">Korean Gukbap Restaurant List from Lee Star TV</a>.</p>
<h2>Final Thoughts</h2>
<p>For English readers visiting Lotte World Mall, this migrated note is useful as a simple food-court pointer: the basement-level Lotte Mart food court offered a straightforward gukbap meal that the writer found reasonably priced and okay in taste for the Jamsil World Tower area.</p>
<p>#KoreaFood #SeoulFood #JamsilFood #LotteWorldMall #LotteWorldTower #Gukbap #KoreanSoup #SeoulFoodCourt #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'basement level 2'}
    if store_ko == '국밥맛집리스트':
        blogger_title='Korean Gukbap Restaurant List from Lee Star TV: Seoul, Naju and Bucheon Soup Spots'
        search_desc='English summary of a 2021 Naver post organizing Lee Star TV gukbap columnist Park Jong-yoon recommendations, including Korean soup restaurants in Seoul, Naju, and Bucheon with source map links.'
        labels=['Korea Food','Gukbap','Seoul Restaurants','Korean Soup','Restaurant List','Lee Star TV','국밥']
        place_rows=[]
        place_by_name={p.get('name',''):p for p in post.get('places') or []}
        restaurant_notes=[
            ('Cheongjinok (청진옥)','청진옥','Jongno, Seoul','Seonji haejangguk with a napa-cabbage doenjang base; the source says you can ask for it less hot if you want to eat right away.'),
            ('Hadongkwan Myeongdong Main Branch (하동관 명동본점)','하동관명동본점','Myeongdong, Seoul','A famous gomtang name; the source notes the Suhadong/Hadongkwan split and says the soup may sometimes arrive less hot when the restaurant is extremely busy.'),
            ('Choma (초마)','초마','Mapo, Seoul','Mentioned as a jjamppong-bap restaurant often discussed as one of Seoul’s three major jjamppong spots.'),
            ('Naju Gomtang Hayanjip (나주곰탕하얀집)','나주곰탕하얀집','Naju, Jeollanam-do','Described as a very strong gomtang restaurant and noted as having appeared in Huh Young-man’s Sikgaek.'),
            ('Munbaedong Yukcal (문배동 육칼)','문배동 육칼','Yongsan, Seoul','Listed for yukcal, a spicy beef-soup-and-noodle style the source highlights more than ordinary yukgaejang.'),
            ('Okdongsik (옥동식)','옥동식','Mapo, Seoul','A clear pork gomtang rather than a typical pork gukbap, described in the source as very tasty.'),
            ('Daesungjip (대성집)','대성집','Jongno, Seoul','Recommended for doganitang / ox-knee cartilage soup with a very enthusiastic taste note in the source.'),
            ('Gomtangban (곰탕반)','곰탕반','Mapo, Seoul','Described briefly as one of the newer good choices.'),
            ('Eonjuok (언주옥)','언주옥','Yeongdeungpo, Seoul','Listed as a gomtang restaurant; the source says the writer could not locate the older Eonju Station reference and added the available map instead.'),
            ('Mapook (마포옥)','마포옥','Mapo, Seoul','A chadol-gukbap restaurant; the source mentions a 25,000 won bowl at the time and says the recommendation was very strong.'),
            ('Inha Chapssal Sundae (인하찹쌀순대)','인하찹쌀순대','Bucheon, Gyeonggi-do','A nearby favorite frequently mentioned by Park Jong-yoon, described as an old local spot worth trying if you live nearby.'),
        ]
        for en_name, key, area, note in restaurant_notes:
            place=place_by_name.get(key)
            map_html=''
            address_html=''
            if place:
                map_url=place_map_url(place)
                address_html=f'<br /><strong>Address from Naver map:</strong> {html.escape(place.get("address",""))}'
                map_html=f'<br /><a href="{html.escape(map_url)}" target="_blank" rel="noopener">Open in Google Maps</a> · <a href="https://www.openstreetmap.org/?mlat={place["latitude"]:.6f}&mlon={place["longitude"]:.6f}#map=16/{place["latitude"]:.6f}/{place["longitude"]:.6f}" target="_blank" rel="noopener">Open in OpenStreetMap</a>'
            place_rows.append(f'<li><strong>{html.escape(en_name)}</strong> — {html.escape(area)}. {html.escape(note)}{address_html}{map_html}</li>')
        content=f"""
<p>This is a source-limited English migration of a 2021 Naver post that organized gukbap and Korean soup restaurant recommendations from Lee Star TV (이스타 TV). The original writer did not personally visit these restaurants in this post; he summarized recommendations by “gukbap columnist” Park Jong-yoon (박종윤, also known as 번개맨) and added Naver map blocks for easier reference.</p>
<h2>Source Context</h2>
<ul>
<li><strong>Original topic:</strong> a Korean soup / gukbap recommendation list from Lee Star TV’s gukbap World Cup video.</li>
<li><strong>Original source note:</strong> the Naver writer says the list was based on a video comment summary and that he added maps.</li>
<li><strong>Important limitation:</strong> this is not a first-hand restaurant review from the Naver writer, so current hours, parking, prices, and personal taste ratings are not invented here.</li>
<li><strong>Photos:</strong> the source post had no extracted food photos; it mainly contained text and Naver place-map blocks.</li>
</ul>
<h2>Recommended Gukbap and Korean Soup Spots</h2>
<ol>
{''.join(place_rows)}
</ol>
<h2>How to Use This List</h2>
<p>For English readers traveling in Korea, the list is useful as a starting point for traditional Korean soup meals: haejangguk, gomtang, doganitang, pork gomtang, yukcal, and sundae-guk style restaurants. Because the Naver post itself was a recommendation roundup rather than a visit report, check the latest hours and menu prices before going.</p>
<p>If you are new to gukbap, remember that many Korean soup restaurants specialize in one base rather than offering a broad menu. Cheongjinok is positioned here for seonji haejangguk, Hadongkwan and Hayanjip for gomtang, Daesungjip for doganitang, Okdongsik for clear pork gomtang, and Mapook for chadol-gukbap.</p>
<h2>Related Reading on Honesty Road</h2>
<p>If you want first-hand restaurant reviews from the same site, compare this list with <a href="https://hunystyload.blogspot.com/2026/07/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html">Moran Dak Hanmari Seongnam Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/seohyeon-silbi-bundang-review-ogyeopsal.html">Seohyeon Silbi Bundang Review</a>.</p>
<h2>Final Note</h2>
<p>This migrated post preserves the original purpose: a practical list of Korean soup restaurants to try later. Treat it as a map-backed recommendation list, not as proof that every restaurant was personally reviewed by the original Naver writer.</p>
<p>#KoreaFood #Gukbap #KoreanSoup #SeoulFood #KoreanRestaurants #FoodInKorea #KoreaTravelFood #Gomtang #Haejangguk #WhereToEatInSeoul #NajuFood #BucheonRestaurants</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'map-backed recommendation list'}
    if store_ko == '팔도비빔빵':
        blogger_title='Paris Baguette Paldo Bibim Bread Review: Korean Convenience Bakery Snack Price and Taste'
        search_desc='Short English review of Paris Baguette Paldo Bibim Bread (팔도비빔빵), a 2021 Paris Baguette and Paldo collaboration snack, covering the 2,900 won visit-time price and honest taste notes from the original Naver post.'
        labels=['Korea Food','Korean Bakery','Paris Baguette','Korean Snacks','Paldo Bibim Bread','팔도비빔빵']
        alts=[
            'Paris Baguette Paldo Bibim Bread package or product photo from the original review',
            'Close-up of Paldo Bibim Bread from Paris Baguette during the 2021 snack review'
        ]
        img_html=make_img_html(saved, alts)
        content=f"""
<p>Paris Baguette Paldo Bibim Bread (파리바게트 팔도비빔빵) was a playful 2021 collaboration snack between Paris Baguette and Paldo. This migrated review is short and source-limited: the writer tried the “Left-Hand-Mixed Triangle Bulgogi” style bread, found the name funny, and described the taste as something like a croquette with Paldo Bibim Men-style spicy sauce.</p>
<h2>Location</h2>
<ul>
<li><strong>Brand / store:</strong> Paris Baguette (파리바게트)</li>
<li><strong>Product:</strong> Paldo Bibim Bread (팔도비빔빵), a Paris Baguette × Paldo collaboration item mentioned in the source post.</li>
<li><strong>Exact branch:</strong> Not stated in the original Naver post.</li>
<li><strong>Address / nearest station / parking:</strong> Not provided in the source post, so this article does not guess them.</li>
</ul>
{''.join(img_html[:2])}
<h2>What Kind of Snack Was It?</h2>
<p>The original post says the writer saw Paldo Bibim Bread at Paris Baguette and bought it out of curiosity. The appeal was the collaboration itself: Paldo Bibim Men is one of Korea’s familiar spicy mixed-noodle flavors, so turning that idea into a bakery snack sounded unusual enough to try.</p>
<p>The specific item tried in the source was called “Left-Hand-Mixed Triangle Bulgogi” (왼손으로 비빈 삼각불고기). The writer also heard there was a right-hand version, and thought the naming was funny and well done.</p>
<h2>Price and Taste From the 2021 Review</h2>
<ul>
<li><strong>Item tried:</strong> Left-Hand-Mixed Triangle Bulgogi style Paldo Bibim Bread.</li>
<li><strong>Visit-time price:</strong> 2,900 won for this item in the source post.</li>
<li><strong>Other version:</strong> The writer remembered the right-hand version as slightly cheaper, but did not confirm the exact amount.</li>
</ul>
<p>The taste note is very direct: it felt like a croquette with bibim-noodle sauce. The writer did not describe it as a must-eat bakery item, but said it was the kind of snack that could be worth eating once in a while.</p>
<h2>Honest Takeaway</h2>
<p>This is not a full restaurant review; it is a quick Korean bakery snack note from 2021. The useful takeaway for English readers is that Paris Baguette occasionally releases playful Korea-specific collaboration products, and this Paldo Bibim Bread leaned more toward novelty and casual curiosity than a daily favorite.</p>
<p><strong>Related reading:</strong> If you are comparing quick Korean snack and casual-food posts, see <a href="https://hunystyload.blogspot.com/2026/07/shinjeon-tteokbokki-rose-tteokbokki.html">Shinjeon Tteokbokki Rose Tteokbokki Review</a>, <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/egg-holic-moran-review-bacon-cheese.html">Egg Holic Moran Review</a>.</p>
<p>#KoreaFood #KoreanBakery #ParisBaguette #PaldoBibimMen #PaldoBibimBread #KoreanSnack #FoodInKorea #KoreaTravelFood #KoreanConvenienceFood #BakeryInKorea</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'croquette with bibim-noodle sauce'}
    if store_ko == '버거앤프라이즈':
        blogger_title='Burger & Fries Garak Market Station Review: Handmade Burgers, Couple Set and Location'
        search_desc='English review of Burger & Fries (버거앤프라이즈) Garak Market Station branch in Songpa, covering the couple set, bacon double cheese burger, signature single burger, half chicken, drinks, address, and access notes from a 2021 visit.'
        labels=['Songpa Restaurants','Garak Market Restaurants','Burgers in Korea','Handmade Burgers','Seoul Restaurants','버거앤프라이즈']
        alts=[
            'Burger & Fries Garak Market Station branch exterior or burger meal photo',
            'Burger & Fries handmade burger and fries from the Garak Market visit',
            'Signature single burger at Burger & Fries Garak Market Station',
            'Bacon double cheese burger at Burger & Fries in Songpa',
            'Gold brown half chicken or additional meal photo from Burger & Fries'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Burger & Fries (버거앤프라이즈)</li>
<li><strong>Area:</strong> Garak-dong / Garak Market Station, Songpa, Seoul, based on the source title and body.</li>
<li><strong>Nearest subway station:</strong> The source says it is near Garak Market Station Exit 3.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Burger & Fries Garak Market Station branch (버거앤프라이즈 가락시장역점) is a casual handmade-burger spot in Garak-dong, Songpa. This migrated 2021 review is useful if you want a quick look at the couple set: bacon double cheese burger, signature single burger, Gold Brown half chicken, and two Cokes for 24,800 won at the time of the visit.</p>
{location_html}
<p><strong>Transit note from the source:</strong> the original post says the restaurant is close to Garak Market Station and only a short walk from Exit 3. Current walking time, parking, and business hours were not verified in the source post.</p>
{''.join(img_html[:2])}
<h2>Quick Dinner Near Garak Market Station</h2>
<p>The writer visited in the evening with his girlfriend because they wanted a simple burger dinner. The source says there were about three groups of customers when they went, so this was not described as a crowded or formal meal; it was a casual stop for burgers near the station.</p>
<p>The Naver map block identifies the branch as Burger & Fries Garak Market Station branch at 286, Songpa-daero, Songpa-gu, Seoul, on the first floor. The source also included the phone number 02-448-3162.</p>
{''.join(img_html[2:4])}
<h2>What We Ordered: Couple Set</h2>
<p>The order was the couple set, listed in the original post at <strong>24,800 won</strong> during the 2021 visit. The set included:</p>
<ul>
<li><strong>Bacon Double Cheese Burger:</strong> a richer burger with bacon and double cheese.</li>
<li><strong>Signature Single Burger:</strong> the source describes it as a typical handmade-burger style.</li>
<li><strong>Gold Brown half chicken:</strong> included in the set, but the writer did not recommend it strongly.</li>
<li><strong>Two Cokes:</strong> the drink dispenser allowed customers to choose drinks as they liked.</li>
</ul>
<h2>Honest Burger Notes</h2>
<p>The signature single burger was described as exactly the kind of flavor you expect from a handmade-burger place. The writer did not call it amazing, but said it was acceptable and not bad.</p>
<p>The bacon double cheese burger may taste a little salty because of the bacon and double cheese. The writer personally thought it was fine, but his girlfriend found it salty, so salt sensitivity is the main caution from this visit.</p>
{''.join(img_html[4:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a 2021 source review of Burger & Fries near Garak Market Station in Songpa.</li>
<li>The reviewed order was the couple set: two burgers, half chicken, and two Cokes.</li>
<li>The source-stated visit-time price was 24,800 won; current prices may be different.</li>
<li>The source says Garak Market Station Exit 3 is the access cue.</li>
<li>If you dislike salty burgers, be cautious with the bacon double cheese burger.</li>
<li>Current hours, parking, and updated menu details were not confirmed from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Burger & Fries Garak Market Station branch works best as a casual alternative when you want a handmade-style burger near Garak Market Station rather than another major fast-food chain. Based on this source review, the burgers were decent, the couple set was straightforward, and the main caution was that the bacon double cheese burger could feel salty.</p>
<p><strong>Related reading:</strong> If you are comparing quick meals and casual restaurants in Seoul, see <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/pizza-never-sleeps-songridan-gil-jamsil.html">Pizza Never Sleeps Songridan-gil Jamsil Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/chimao-jamsil-jangmi-shopping-center.html">Chimao Jamsil Jangmi Shopping Center Review</a>.</p>
<p>#KoreaFood #SeoulFood #SongpaRestaurants #GarakMarketStation #BurgersInKorea #HandmadeBurger #BurgerAndFries #FoodInKorea #SeoulRestaurants #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'bacon double cheese burger'}
    if store_ko == '황산냉면':
        blogger_title='Hwangsan Naengmyeon Bangi-dong Review: Eobokjaengban, Bibim Milmyeon and Market Location'
        search_desc='English review of Hwangsan Naengmyeon (황산냉면) near Bangi Market in Songpa, covering eobokjaengban, bibim milmyeon, source-map location, and ordering tips from a 2021 visit.'
        labels=['Songpa Restaurants','Bangi-dong Restaurants','Korean Naengmyeon','Milmyeon','Eobokjaengban','Seoul Restaurants','황산냉면']
        alts=[
            'Hwangsan Naengmyeon exterior or sign near Bangi Market in Songpa',
            'Small eobokjaengban hot pot at Hwangsan Naengmyeon',
            'Beef and vegetables in eobokjaengban at Hwangsan Naengmyeon',
            'Bibim milmyeon served after eobokjaengban at Hwangsan Naengmyeon',
            'Split bowl of bibim milmyeon from the Bangi-dong meal',
            'History illustration or sign for Hwangsan Naengmyeon from the original post'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Hwangsan Naengmyeon (황산냉면)</li>
<li><strong>Area:</strong> Bangi-dong / Songpa, based on the source title and body.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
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
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Bibim Milmyeon'}
    if store_ko == '서호돈가스':
        blogger_title='Seoho Donkatsu Pangyo Review: Cordon Bleu, Tenderloin Cutlet and Lunch Line Tips'
        search_desc='English review of Seoho Donkatsu (서호돈가스) in Pangyo H Square, covering cordon bleu, signature tenderloin donkatsu, rosu katsu, 2021 visit-time prices, and lunch line tips from the original Naver post.'
        labels=['Pangyo Restaurants','Bundang Restaurants','Korean Donkatsu','Pork Cutlet','Office Lunch','서호돈가스']
        alts=[
            'Seoho Donkatsu exterior or sign at Pangyo H Square',
            'Seoho Donkatsu menu or restaurant view from the original review',
            'Donkatsu sauce, Himalayan salt and salad sauce at Seoho Donkatsu',
            'Cordon bleu cheese pork cutlet at Seoho Donkatsu Pangyo',
            'Close-up of Seoho Donkatsu cordon bleu with melted cheese',
            'Signature Seoho Donkatsu tenderloin cutlet in Pangyo',
            'Rosu katsu pork loin cutlet at Seoho Donkatsu',
            'Additional donkatsu meal photo from the original Naver post',
            'Naver map card for Seoho Donkatsu in Pangyo'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Seoho Donkatsu (서호돈가스)</li>
<li><strong>Area:</strong> Pangyo, Bundang, Seongnam, based on the source title and body.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Seoho Donkatsu (서호돈가스) is a Pangyo donkatsu restaurant that the original Naver review visited during a company lunch break. The useful takeaway is direct: the writer had often seen people lining up at lunchtime, went with coworkers to see why, and came away strongly recommending the cordon bleu-style cheese cutlet, the signature Seoho donkatsu, and the basic rosu katsu.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why We Tried This Pangyo Lunch Spot</h2>
<p>The source review says the restaurant had a lunch line almost every day, which made the writer curious. On this visit, he went with coworkers during the company lunch hour. That makes this post especially useful for Pangyo office workers looking for a practical lunch option rather than a long destination-dining story.</p>
<p>The source does not mention current opening hours, parking, or exact subway-exit directions, so this migration keeps those details source-limited. The Naver map block identifies Seoho Donkatsu at 231, Pangyoyeok-ro, Bundang-gu, Seongnam-si, Gyeonggi-do, inside H Square S-dong.</p>
<h2>What Was on the Table</h2>
<p>The table setup included donkatsu sauce, Himalayan salt, and salad sauce. The source review does not describe every side dish in detail, but it does clearly separate the three pork cutlet orders and their 2021 visit-time prices.</p>
{''.join(img_html[3:5])}
<h2>Cordon Bleu: The Writer's Favorite Cheese Donkatsu</h2>
<p>The cordon bleu (코돈브루) was 11,000 won at the time of the 2021 visit, and it was the strongest recommendation in the original post. The writer calls it his “life cheese donkatsu,” meaning one of the most memorable cheese cutlets he had tried.</p>
<p>His key taste note is that the cheese did not seem like only one type. It tasted like two or three kinds of cheese, giving the cutlet a heavy, rich cheese flavor. At the same time, pepper inside helped keep the finish cleaner and less greasy.</p>
{''.join(img_html[5:7])}
<h2>Seoho Donkatsu and Rosu Katsu</h2>
<ul>
<li><strong>Seoho donkatsu (서호 돈가스):</strong> 12,000 won at the time of the source visit. This was described as the restaurant's signature menu, using tenderloin. The writer expected it might be dry, but found it soft and clean, possibly because the source says it was aged for 72 hours.</li>
<li><strong>Rosu katsu (로스가스 / loin cutlet):</strong> 8,000 won at the time of the visit. This was the basic Japanese-style donkatsu, with a tender but chewy loin texture.</li>
</ul>
<p>The review is short, but the food notes are positive across all three dishes. The overall conclusion was that the constant lunchtime line made sense after trying the meal.</p>
{''.join(img_html[7:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a 2021 company-lunch review of Seoho Donkatsu in Pangyo H Square.</li>
<li>The source visit tried cordon bleu, signature Seoho donkatsu, and rosu katsu.</li>
<li>Visit-time prices from the source were 11,000 won, 12,000 won, and 8,000 won respectively.</li>
<li>The writer repeatedly saw lunch lines, so office-lunch timing may require patience.</li>
<li>Current prices, hours, parking, and exact transit details were not verified from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Seoho Donkatsu (서호돈가스) comes across as one of the stronger Pangyo office-lunch donkatsu choices in this source review. The cordon bleu is the standout recommendation, while the tenderloin Seoho donkatsu and the basic rosu katsu both support the idea that the lunch line exists for a reason.</p>
<p><strong>Related reading:</strong> If you are comparing pork cutlet and Pangyo lunch spots, see <a href="https://hunystyload.blogspot.com/2026/07/maekom-donkatsu-chik-naengmyeon-pangyo.html">Maekom Donkatsu Chik Naengmyeon Pangyo Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/bulldog-donkatsu-munjeong-station.html">Bulldog Donkatsu Munjeong Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/the-picnic-pangyo-review-brown-rice.html">The Picnic Pangyo Review</a>.</p>
<p>#KoreaFood #PangyoRestaurants #BundangRestaurants #SeohoDonkatsu #Donkatsu #KoreanPorkCutlet #CordonBleu #OfficeLunch #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'cordon bleu'}
    if store_ko == '매콤돈가스칡냉면':
        blogger_title='Maekom Donkatsu Chik Naengmyeon Pangyo Review: Office Lunch Pork Cutlet and Location'
        search_desc='English review of Maekom Donkatsu Chik Naengmyeon (매콤돈가스칡냉면) in Pangyo, Seongnam, covering a quick office lunch pork cutlet, source-map address, crowd note, and source-limited tips from a 2021 visit.'
        labels=['Pangyo Restaurants','Bundang Restaurants','Korean Donkatsu','Pork Cutlet','Office Lunch','매콤돈가스칡냉면']
        alts=[
            'Pork cutlet lunch at Maekom Donkatsu Chik Naengmyeon in Pangyo',
            'Pork cutlet sauce and side dishes from the Pangyo lunch visit',
            'Close-up of the donkatsu plate at Maekom Donkatsu Chik Naengmyeon',
            'Naver map or location card for Maekom Donkatsu Chik Naengmyeon',
            'Additional original source photo from the Pangyo donkatsu review',
            'Additional pork cutlet lunch photo from the original Naver post',
            'Original Naver closing image from the donkatsu post',
            'Additional source image from the Pangyo office lunch post'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Maekom Donkatsu Chik Naengmyeon (매콤돈가스칡냉면)</li>
<li><strong>Area:</strong> Pangyo, Bundang, Seongnam, based on the source title and body.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Maekom Donkatsu Chik Naengmyeon (매콤돈가스칡냉면) is a Pangyo lunch spot reviewed from a short 2021 workday visit. The original Naver post is brief, but it gives a useful office-lunch takeaway: the writer usually brought packed lunches, went out because he was craving donkatsu, found the place busy at lunchtime, and thought the pork cutlet tasted good.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why This Was a Quick Office Lunch</h2>
<p>The writer says he normally did not buy lunch often because he carried a packed meal. On this day, he wanted pork cutlet and went out for donkatsu instead. Because it was during the lunch rush, the restaurant had many people and it felt awkward to take a lot of photos, so the source review stayed short.</p>
<p>The source also connects this Pangyo branch with Jjanggane Donkatsu (짱가네 돈까스) in Yatap. The writer says the Yatap place was known as a line-up restaurant and was one of the donkatsu places he visited when craving pork cutlet. He was not sure whether the Yatap name had changed, so this migration preserves that as a source observation rather than a confirmed business-history claim.</p>
<h2>Location and Source Map Details</h2>
<p>The Naver map block identifies the place as Maekom Donkatsu Chik Naengmyeon (매콤돈가스칡냉면) at 670, Daewangpangyo-ro, Bundang-gu, Seongnam-si, Gyeonggi-do, with the phone number 031-628-6629. The source did not verify a nearest station, parking, current hours, or current prices.</p>
{''.join(img_html[3:5])}
<h2>What the Source Review Says About the Food</h2>
<p>The review is simple: the donkatsu was tasty. The writer does not type a full menu name or price in the extracted text, so this Blogger migration does not invent one. The useful detail is that this was a workday lunch choice for pork cutlet in Pangyo.</p>
<p>The source mentions that the cold arrowroot naengmyeon (칡냉면) is also famous. The writer had not tried it on this visit, but said he wanted to try it when the weather became hotter. Treat that as a future-visit note, not a reviewed dish.</p>
{''.join(img_html[5:])}
<h2>Honest Takeaway</h2>
<p>The writer compared the portion with the Yatap location and felt a little disappointed that this Pangyo plate seemed to have two pieces, while he remembered Yatap as having three. Even so, the final recommendation was positive: the donkatsu was good enough for a casual lunch.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a short 2021 Pangyo office-lunch review, not a full menu guide.</li>
<li>The reviewed item was donkatsu / Korean-style pork cutlet.</li>
<li>The place was busy at lunchtime in the source visit, so it may be a practical weekday lunch spot for nearby office workers.</li>
<li>Naengmyeon was mentioned as famous, but it was not tried in this source post.</li>
<li>Current prices, current hours, parking, and exact transit access were not confirmed from the source.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Maekom Donkatsu Chik Naengmyeon (매콤돈가스칡냉면) comes across as a straightforward Pangyo lunch option when you want Korean-style pork cutlet. Based on this short source review, the strongest verified points are the Pangyo map address, lunchtime crowd, the writer’s positive donkatsu impression, and the note that the naengmyeon is known but still untried by the writer.</p>
<p><strong>Related reading:</strong> If you are comparing casual lunch spots around Bundang and Pangyo, see <a href="https://hunystyload.blogspot.com/2026/07/the-picnic-pangyo-review-brown-rice.html">The Picnic Pangyo Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/pyeonggaok-pangyo-review-eobokjaengban.html">Pyeonggaok Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/bulldog-donkatsu-munjeong-station.html">Bulldog Donkatsu Munjeong Station Review</a>.</p>
<p>#KoreaFood #PangyoRestaurants #BundangRestaurants #SeongnamFood #Donkatsu #KoreanPorkCutlet #OfficeLunch #FoodInKorea #KoreaTravelFood #KoreanRestaurant</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'pork cutlet'}
    if store_ko == '연안식당':
        blogger_title='Yeonan Sikdang Garden Five Jangji Review: Cockle Bibimbap, Squid Bibimbap and Location'
        search_desc='English review of Yeonan Sikdang Garden Five branch (연안식당 가든파이브점) in Jangji/Songpa, covering cockle bibimbap, squid bibimbap, side dishes, source-map address, and an honest spicy-gochujang note from a 2021 visit.'
        labels=['Songpa Restaurants','Jangji Restaurants','Seafood Bibimbap','Korean Food','Seoul Restaurants','연안식당']
        alts=[
            'Yeonan Sikdang Garden Five entrance or sign from the original Naver review',
            'Garden Five mall area before visiting Yeonan Sikdang',
            'Yeonan Sikdang menu board at the Garden Five branch',
            'Basic side dishes served at Yeonan Sikdang Garden Five',
            'Seaweed side dish from the Yeonan Sikdang meal',
            'Cockle bibimbap at Yeonan Sikdang Garden Five',
            'Squid bibimbap at Yeonan Sikdang Garden Five',
            'Bibimbap bowl with spicy gochujang sauce',
            'Additional seafood bibimbap photo from Yeonan Sikdang',
            'Naver map card for Yeonan Sikdang Garden Five branch',
            'Additional original Naver source photo from the Yeonan Sikdang review'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Yeonan Sikdang (연안식당)</li>
<li><strong>Area:</strong> Jangji / Garden Five, Songpa, Seoul, based on the source title and body.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Yeonan Sikdang Garden Five branch (연안식당 가든파이브점) is a seafood-bibimbap restaurant inside Garden Five in Jangji, Songpa. This migrated 2021 date review is useful if you want a source-limited look at the cockle bibimbap, squid bibimbap, basic side dishes, and the writer’s honest note that the gochujang sauce felt too spicy for his taste.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why We Ended Up at Yeonan Sikdang</h2>
<p>The original Naver post says the writer went to Garden Five for a date with his girlfriend. They became hungry and first considered shabu-shabu as a healthier meal, but that place was closed, so the second “healthy” choice became cockle bibimbap at Yeonan Sikdang.</p>
<p>The post is short and casual, so this Blogger version does not invent missing details such as current hours, parking, exact subway exit, or updated prices. It keeps the useful source facts: where the branch was, what they ordered, and how the meal tasted to the writer.</p>
<h2>Location in Garden Five</h2>
<p>The Naver map block identifies the restaurant as Yeonan Sikdang Garden Five branch (연안식당 가든파이브점), located at 66, Chungmin-ro, Songpa-gu, Seoul, inside Garden Five Techno Hall / Hyundai City Mall on the 5th floor. The source post did not verify nearest station details, parking, current hours, or current prices.</p>
{''.join(img_html[3:5])}
<h2>Side Dishes and Menu Impression</h2>
<p>The writer describes the menu board as clean and simple. The basic side dishes came as five small items, and the seaweed side dish stood out as especially tasty in the source review.</p>
<p>No visit-time prices were typed in the extracted text, so this migration does not add price information. If you are comparing with current menus, check the restaurant or mall listing directly before visiting.</p>
{''.join(img_html[5:7])}
<h2>What We Ordered</h2>
<ul>
<li><strong>Cockle bibimbap (꼬막 비빔밥):</strong> chosen as the main healthy-style seafood rice bowl.</li>
<li><strong>Squid bibimbap / hanchi bibimbap (한치 비빔밥):</strong> ordered together for comparison.</li>
</ul>
<p>The original post does not give a long tasting breakdown for each bowl, but it clearly says the meal centered on these two bibimbap dishes after the original shabu-shabu plan failed.</p>
{''.join(img_html[7:])}
<h2>Honest Taste Takeaway</h2>
<p>The final review is mixed rather than overly positive. The writer’s overall reaction was “not really that much,” mainly because the gochujang was too spicy for him. He describes himself as weak with spicy food, and says adding sesame oil made it a little better.</p>
<p>That makes this a useful review for visitors who are sensitive to spice: the seafood-bibimbap concept may sound light and healthy, but the sauce level can still matter. The writer also suggests his expectations may have been too high.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This 2021 visit was to Yeonan Sikdang inside Garden Five in Jangji/Songpa.</li>
<li>The source meal was cockle bibimbap and squid bibimbap.</li>
<li>The writer liked the seaweed side dish among the five basic side dishes.</li>
<li>If you are not good with spicy food, be careful with the gochujang sauce and consider adjusting with sesame oil if available.</li>
<li>Current prices, hours, parking, and exact transit directions were not verified from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Yeonan Sikdang Garden Five branch (연안식당 가든파이브점) worked as a convenient Garden Five seafood-bibimbap stop during this date, but the writer’s final impression was cautious because the sauce was spicier than expected. For this source review, the most helpful takeaways are the Garden Five 5th-floor location, the cockle and squid bibimbap order, and the spice-level warning.</p>
<p><strong>Related reading:</strong> If you are comparing casual Songpa restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/mokkodie-songpa-review-instant.html">Mokkodie Songpa Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html">Moran Dak Hanmari Seongnam Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/chimao-jamsil-jangmi-shopping-center.html">Chimao Jamsil Jangmi Shopping Center Review</a>.</p>
<p>#KoreaFood #SeoulFood #SongpaRestaurants #JangjiRestaurants #GardenFive #YeonanSikdang #CockleBibimbap #SeafoodBibimbap #KoreanRestaurant #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'cockle bibimbap'}
    if store_ko == '호랑이분식':
        blogger_title='Horangi Bunsik Seohyeon Station Review: Jjajang Tteokbokki, Mandu Beombeok and Sundae Skewer'
        search_desc='English review of Horangi Bunsik (호랑이분식) near Seohyeon Station in Bundang, covering black jjajang-style tteokbokki, mandu beombeok, sundae skewer, address, map, and source-limited dining tips.'
        labels=['Bundang Restaurants','Seohyeon Restaurants','Seongnam Restaurants','Tteokbokki','Korean Street Food','호랑이분식']
        alts=[
            'Horangi Bunsik exterior or sign near Seohyeon Station in Bundang',
            'Second-floor Horangi Bunsik dining room or interior in Seohyeon',
            'Illustration-style interior detail at Horangi Bunsik',
            'Black jjajang-style beef brisket tteokbokki at Horangi Bunsik',
            'Basic fried items served with the tteokbokki order',
            'Mandu beombeok spicy fried dumplings at Horangi Bunsik',
            'Sundae skewer ordered at Horangi Bunsik in Seohyeon',
            'Additional source photo from the Horangi Bunsik tteokbokki visit'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Horangi Bunsik (호랑이분식)</li>
<li><strong>Area:</strong> Seohyeon Station, Bundang, Seongnam, based on the source title and body.</li>
<li><strong>Nearest subway station:</strong> The source says it is a short walk from Seohyeon Station, but it does not confirm an exit number or exact walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Horangi Bunsik (호랑이분식) is a tteokbokki restaurant near Seohyeon Station in Bundang, Seongnam. This migrated English review is based on a 2022 after-work visit with the writer’s girlfriend, who had been craving tteokbokki, and focuses on the black jjajang-style tteokbokki, mandu beombeok, and sundae skewer they ordered.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Visit Context: After Work for a Tteokbokki Craving</h2>
<p>The source post says the writer’s girlfriend had wanted tteokbokki since the day before, so they went together after work. The restaurant was on the second floor and, according to the original review, easy to find after walking a little from Seohyeon Station.</p>
<p>The interior felt wider than expected, so they could sit and eat comfortably. The writer also liked the neat illustration-style design inside the restaurant.</p>
{''.join(img_html[3:4])}
<h2>What We Ordered</h2>
<ul>
<li><strong>Chadol kkaman tteokbokki (차돌까만떡볶이):</strong> a black jjajang-style tteokbokki with beef brisket.</li>
<li><strong>Mandu beombeok (만두범벅):</strong> remembered as about 3,000 won at the time of the visit.</li>
<li><strong>Sundae skewer (순대꼬치):</strong> also stated as 3,000 won in the source post.</li>
</ul>
<p>The menu naming was memorable because the restaurant divided tteokbokki into black and red versions: black meant jjajang-style, while red meant the regular spicy style. Since the writer is weak with spicy food, he chose the black version and asked for the mildest level.</p>
{''.join(img_html[4:7])}
<h2>Taste Notes: Mild Jjajang Tteokbokki and Side Orders</h2>
<p>The black tteokbokki reminded the writer of a Chapagetti-like jjajang tteokbokki, and the amount of beef brisket felt generous. This was a good fit for someone who wanted tteokbokki but needed a milder option.</p>
<p>The mandu beombeok was ordered because the writer thought of Apple House’s version. Compared with that memory, Horangi Bunsik’s mandu beombeok felt less sweet and a little spicy, so it had a different character rather than being a direct copy.</p>
<p>The sundae skewer used glass-noodle sundae. The writer’s girlfriend said it was tasty, while the source post does not add a long personal tasting note beyond that.</p>
{''.join(img_html[7:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a useful Seohyeon Station option when you want instant-style tteokbokki and Korean snack foods.</li>
<li>If you cannot handle much spice, the black jjajang-style tteokbokki was the writer’s mild choice in the source visit.</li>
<li>The source mentions mandu beombeok and sundae skewer as 3,000 won items at the time, but current prices may differ.</li>
<li>The restaurant became busier while they were eating, even though only one team was there when they arrived.</li>
<li>Current opening hours, parking, exact station exit, and updated prices were not verified from the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean tteokbokki and snack-food restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/mokkodie-songpa-review-instant.html">Mokkodie Songpa Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/apple-house-banpo-review-instant.html">Apple House Banpo Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Horangi Bunsik (호랑이분식) near Seohyeon Station worked well for a casual tteokbokki craving after work. Based on the source review, the black jjajang-style beef brisket tteokbokki is the key order for mild-spice eaters, while the mandu beombeok and sundae skewer make the meal feel more complete.</p>
<p>#KoreaFood #SeohyeonRestaurants #BundangFood #SeongnamFood #Tteokbokki #JjajangTteokbokki #KoreanStreetFood #HorangiBunsik #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'black jjajang-style tteokbokki'}
    if store_ko == '애플하우스':
        blogger_title='Apple House Banpo Review: Instant Tteokbokki, Spicy Fried Dumplings and Access Tips'
        search_desc='English review of Apple House (애플하우스) in Banpo, Seoul, covering instant tteokbokki, the must-order spicy fried dumplings, old Banpo Station access notes, address, and source-limited practical tips.'
        labels=['Banpo Restaurants','Seoul Restaurants','Tteokbokki','Korean Street Food','Korea Food','애플하우스']
        alts=[
            'Apple House Banpo building or entrance from the original Naver review',
            'Apple House entrance area in Banpo',
            'Old-style Apple House dining room or table setup',
            'Instant tteokbokki for two at Apple House Banpo',
            'Spicy seasoned fried dumplings at Apple House',
            'Close-up of the must-order seasoned dumplings',
            'Additional tteokbokki visit photo from Apple House',
            'Naver map card for Apple House in Banpo',
            'Additional original Apple House Banpo source photo'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Apple House (애플하우스)</li>
<li><strong>Area:</strong> Banpo, Seoul, based on the source title and body.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> The source says the writer got off at old Banpo Station, crossed the road, and went around to the back of the building. Exit number and walking time were not confirmed.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Apple House (애플하우스) is a famous instant tteokbokki restaurant in Banpo, Seoul. This migrated 2021 review is especially useful if you want to know what the writer actually ordered: two portions of instant tteokbokki and the spicy seasoned fried dumplings that he strongly recommends ordering from the start.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why the Writer Went to Apple House</h2>
<p>The original Naver post says the writer first heard about Apple House while talking with an acquaintance about instant tteokbokki. The name sounded unusual enough that he wondered if it was really the right place, but he quickly learned that it was a very famous Banpo tteokbokki spot.</p>
<p>The visit was with his girlfriend, and the tone of the source is casual and enthusiastic rather than a formal restaurant guide. This Blogger version keeps the useful facts while avoiding any details that were not in the original post.</p>
<h2>Access Notes from the Source</h2>
<p>The source says the writer went by bus, got off at old Banpo Station, crossed the road, and went around to the back side of the building to find the entrance. The tteokbokki restaurant was on the second floor, and the writer felt the old, worn atmosphere was almost proof that the place had long-standing local popularity.</p>
<p>The Naver map block identifies Apple House at 50, Sinbanpo-ro, Seocho-gu, Seoul, with the phone number shown in the original map data. Current hours, parking, exact subway exit, and updated transit details were not verified from the source post.</p>
{''.join(img_html[3:5])}
<h2>What We Ordered</h2>
<ul>
<li><strong>Instant tteokbokki for two:</strong> ordered as the main dish.</li>
<li><strong>Muchim mandu / spicy seasoned fried dumplings (무침 만두):</strong> the source recommendation was to order two portions from the beginning.</li>
</ul>
<p>The strongest opinion in the post is about the dumplings. The writer says they were almost absurdly good, wanted to eat them again even while writing, and actually ordered more after trying them with his girlfriend.</p>
{''.join(img_html[5:7])}
<h2>Taste Notes: Dumplings First, Tteokbokki Second</h2>
<p>The final review is very clear: the seasoned fried dumplings were the highlight. The writer jokes with Korean wordplay that the “muchim” fried dumplings tasted “crazy good.” The tteokbokki was also tasty, but he honestly felt Mokkodie’s tteokbokki was better for his taste.</p>
<p>An acquaintance also said the fried rice was good, but the writer did not try it on this visit. The source also mentions that the stir-fried sundae is known to be good, leaving both items as reasons to return later rather than facts reviewed in detail here.</p>
{''.join(img_html[7:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Order the spicy seasoned fried dumplings at the start; this is the writer’s strongest recommendation.</li>
<li>The reviewed main order was instant tteokbokki for two plus seasoned fried dumplings.</li>
<li>The source access cue is old Banpo Station, cross the road, then find the entrance around the back of the building.</li>
<li>The restaurant was described as being on the second floor with an old-school atmosphere.</li>
<li>Fried rice and stir-fried sundae were mentioned as popular or promising items, but they were not reviewed from this visit.</li>
<li>Current prices, current hours, parking, and exact station exit were not confirmed in the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Apple House (애플하우스) in Banpo comes across as a classic Seoul instant tteokbokki stop where the side order may steal the show. For this 2021 visit, the tteokbokki was good, but the must-remember item was the spicy seasoned fried dumplings.</p>
<p><strong>Related reading:</strong> If you are comparing Korean tteokbokki restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/mokkodie-songpa-review-instant.html">Mokkodie Songpa Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/shinjeon-tteokbokki-rose-tteokbokki.html">Shinjeon Tteokbokki Rose Tteokbokki Review</a>.</p>
<p>#KoreaFood #SeoulFood #BanpoRestaurants #AppleHouse #Tteokbokki #InstantTteokbokki #KoreanStreetFood #FoodInKorea #KoreaTravelFood #SeoulRestaurants</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'spicy seasoned fried dumplings'}
    if store_ko == '모꼬지에':
        blogger_title='Mokkodie Songpa Review: Instant Tteokbokki, Fried Rice, Prices and Location'
        search_desc='English review of Mokkodie (모꼬지에) in Songpa, Seoul, covering instant tteokbokki, fried dumpling and jjolmyeon add-ons, fried rice, 2021 visit-time prices, address, last-order timing, and source-limited tips.'
        labels=['Songpa Restaurants','Seoul Restaurants','Tteokbokki','Korean Street Food','Korea Food','모꼬지에']
        alts=[
            'Mokkodie restaurant exterior in Songpa from the original Naver review',
            'Mokkodie entrance or sign near Songpa Station',
            'Interior or table setup at Mokkodie Songpa',
            'Instant tteokbokki pan at Mokkodie before cooking',
            'Mixed tteokbokki with fried dumplings and jjolmyeon at Mokkodie',
            'Close-up of Mokkodie instant tteokbokki during the Songpa visit',
            'Tteokbokki pan and side dishes at Mokkodie',
            'Original Naver map card for Mokkodie in Songpa',
            'Additional source photo from the Mokkodie Songpa review',
            'Additional tteokbokki visit photo from Mokkodie',
            'Honesty Road Naver blog closing image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Mokkodie (모꼬지에)</li>
<li><strong>Area:</strong> Songpa, Seoul, based on the source title and body.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> The source says to head from Songpa Station toward Ilshin Girls’ Middle School, but it does not state an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Mokkodie (모꼬지에) is a well-known instant tteokbokki restaurant in Songpa, Seoul, reviewed here from a 2021 visit. The original post says the writer and his girlfriend visited often, ordered mixed tteokbokki with fried dumplings and jjolmyeon, and considered it a place worth returning to even though this particular visit had very few photos.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why Mokkodie Is a Familiar Songpa Tteokbokki Stop</h2>
<p>The writer opens by saying Mokkodie already has many reviews, but still wanted to write about it because it was a place they visited often with his girlfriend. The source post describes it as a tteokbokki spot strong enough to dominate the instant-tteokbokki choices around Songpa.</p>
<p>The original body also mentions that Mokkodie is known for more than tteokbokki, including sundubu and strawberry bingsu. However, the writer’s personal advice was simple: at a tteokbokki restaurant, order tteokbokki. That is the focus of this migrated review.</p>
{''.join(img_html[3:6])}
<h2>Location and Access Notes</h2>
<p>The Naver map block identifies the restaurant as Mokkodie (모꼬지에) at 5-13, Songpa-daero 36-gil, Songpa-gu, Seoul. The source text says to go from Songpa Station toward Ilshin Girls’ Middle School, then go up one alley to find it. The exact exit number, walking time, parking, and current business hours were not verified in the source.</p>
<h2>Order and 2021 Visit-Time Prices</h2>
<p>The order was mixed tteokbokki with fried dumplings and jjolmyeon added, followed by fried rice. These are the 2021 visit-time prices typed in the original post, so current prices may be different.</p>
<ul>
<li><strong>Basic two-person mixed tteokbokki:</strong> 9,000 won at the time of the visit</li>
<li><strong>Fried dumpling add-on (야끼만두):</strong> 1,500 won at the time of the visit</li>
<li><strong>Jjolmyeon add-on (쫄면):</strong> 1,500 won at the time of the visit</li>
<li><strong>Fried rice / bokkeumbap (볶음밥):</strong> 2,000 won at the time of the visit</li>
</ul>
{''.join(img_html[6:8])}
<h2>Why There Are Fewer Photos This Time</h2>
<p>The writer is very clear about the practical reason: the visit was rushed. The post says the restaurant was open until around 8:50 p.m. at the time, the writer finished work at 7 p.m., it took about an hour to get to Songpa, and last order was around 8 p.m. That left only about 50 minutes to eat.</p>
<p>Because of that timing, the writer focused on eating first instead of photographing every step. They did eat fried rice too, but regretted not getting a photo of it. This Blogger version keeps that source limitation instead of pretending the post had a full photo sequence.</p>
<h2>Honest Taste Takeaway</h2>
<p>The final source conclusion is simple and useful: the writer goes to Mokkodie often, and in their words, going often means it is tasty. The girlfriend’s influence also helped the writer become more interested in tteokbokki, which makes this review feel like a personal repeat-visit recommendation rather than a one-time discovery.</p>
{''.join(img_html[8:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a Songpa instant tteokbokki stop near the route from Songpa Station toward Ilshin Girls’ Middle School, according to the source post.</li>
<li>The mixed tteokbokki with fried dumpling and jjolmyeon add-ons was the source order.</li>
<li>Leave enough time before last order; the writer’s rushed visit was the reason the post had few photos.</li>
<li>The 2021 source also says Mokkodie is known for sundubu and strawberry bingsu, but this review only covers the tteokbokki meal.</li>
<li>Parking, exact station exit, current hours, and updated prices were not verified from the source text.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Mokkodie (모꼬지에) in Songpa is best understood here as a reliable repeat-visit tteokbokki place rather than a one-time novelty. The original review’s message is direct: the writer and his girlfriend went there often, the mixed tteokbokki with add-ons was satisfying, and the fried rice was memorable enough that missing the photo felt like a real regret.</p>
<p><strong>Related reading:</strong> If you are comparing Korean snack-food meals, see <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/shinjeon-tteokbokki-rose-tteokbokki.html">Shinjeon Tteokbokki Rose Tteokbokki Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/chimao-jamsil-jangmi-shopping-center.html">Chimao Jamsil Jangmi Shopping Center Review</a>.</p>
<p>#KoreaFood #SeoulFood #SongpaRestaurants #Tteokbokki #InstantTteokbokki #KoreanStreetFood #Mokkodie #FoodInKorea #KoreaTravelFood #SeoulRestaurants</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'mixed tteokbokki'}
    if store_ko == '평가옥':
        blogger_title='Pyeonggaok Pangyo Review: Eobokjaengban, Mung Bean Pancake and Pyeongyang Naengmyeon'
        search_desc='English review of Pyeonggaok Pangyo (평가옥 판교점), a North Korean-style restaurant in U-Space 1, covering eobokjaengban, mung bean pancake, Pyeongyang naengmyeon, 2021 prices, address, and honest taste notes.'
        labels=['Pangyo Restaurants','Bundang Restaurants','North Korean Food','Pyeongyang Naengmyeon','Korea Food','평가옥']
        alts=[
            'Pyeonggaok Pangyo restaurant entrance in U-Space 1',
            'Menu or reference image for eobokjaengban at Pyeonggaok Pangyo',
            'Pyeonggaok Pangyo dining table with basic side dishes',
            'Water kimchi and simple side dishes at Pyeonggaok Pangyo',
            'Eobokjaengban beef hot pot served at Pyeonggaok Pangyo',
            'Thin sliced beef, jeon and dumplings in eobokjaengban',
            'Wrapping beef from eobokjaengban during the Pangyo dinner',
            'Mung bean pancake ordered with eobokjaengban at Pyeonggaok',
            'Pyeongyang naengmyeon bowl at Pyeonggaok Pangyo',
            'Close-up of buckwheat noodles in Pyeongyang naengmyeon',
            'Additional original meal photo from Pyeonggaok Pangyo',
            'Naver map card for Pyeonggaok Pangyo branch',
            'Honesty Road Naver blog closing image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Pyeonggaok Pangyo (평가옥 판교점)</li>
<li><strong>Area:</strong> Pangyo / U-Space 1, Bundang, based on the source title and body.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Pyeonggaok Pangyo (평가옥 판교점) is a North Korean-style Korean restaurant in Pangyo U-Space 1. This 2021 dinner review covers the expensive but memorable eobokjaengban beef hot pot, mung bean pancake, Pyeongyang naengmyeon, visit-time prices, and why the writer found the meal surprisingly satisfying.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why This Pangyo Dinner Was Memorable</h2>
<p>The writer visited after work when a team leader suggested dinner. The restaurant name and the menu were unfamiliar at first, especially eobokjaengban (어복쟁반), which the writer initially misunderstood as a pufferfish dish before realizing it was a beef-based hot pot.</p>
<p>The source review also makes one thing clear: compared with the writer’s usual meals, this was an expensive dinner. That price context is important because the final impression was still positive.</p>
<h2>Access Notes</h2>
<p>The Naver map block identifies the restaurant as Pyeonggaok Pangyo branch (평가옥 판교점) at U-Space 1 in Bundang, Seongnam. The source post did not confirm nearest subway access, parking, or current business hours, so this migration does not guess those details.</p>
{''.join(img_html[3:5])}
<h2>What We Ordered and 2021 Visit-Time Prices</h2>
<p>The original post lists the main prices shown during the visit. These are preserved as 2021 visit-time prices only, not current price guarantees.</p>
<ul>
<li><strong>Eobokjaengban large (어복쟁반 大):</strong> 92,000 won</li>
<li><strong>Mung bean pancake (녹두지짐):</strong> 15,000 won</li>
<li><strong>Pyeongyang naengmyeon (평양냉면):</strong> 13,000 won</li>
<li><strong>Bibim naengmyeon (비빔냉면):</strong> 13,000 won</li>
</ul>
<p>The group also added suyuk, so the meal felt like a real “flex” dinner in the writer’s words.</p>
{''.join(img_html[5:8])}
<h2>Eobokjaengban: Clear Broth, Beef Aroma and a New Taste</h2>
<p>The eobokjaengban was described as something like a beef hot pot. It included thinly sliced beef, meat jeon, dumplings, and rice cakes inside the pot. The writer explains that you can wrap and eat the ingredients together, or simply dip the beef into the soy-based sauce in the center.</p>
<p>The strongest note was the beef aroma. Even though the slices of suyuk were very thin, the writer felt clearly that they were eating beef. The broth was described later as a very clear, clean mix of meat broth and vegetable broth, somewhat reminiscent of the clean broth in mille-feuille nabe.</p>
<h2>Mung Bean Pancake and Pyeongyang Naengmyeon</h2>
<p>The mung bean pancake was also good, although the writer honestly says the memory was overshadowed by the eobokjaengban. It was served with a soy sauce-style dipping sauce with red pepper powder.</p>
<p>This was the writer’s first time trying Pyeongyang naengmyeon. Many people say the first impression can be bland, but the writer liked it from the first bowl. The review still notes that Pyeongyang naengmyeon can divide opinions: the buckwheat noodles break more easily than regular chewy naengmyeon noodles, and the flavor is subtle rather than intense.</p>
{''.join(img_html[8:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a good reference if you are curious about North Korean-style dishes in Pangyo, especially eobokjaengban and Pyeongyang naengmyeon.</li>
<li>The meal was expensive by the writer’s usual standard, with the large eobokjaengban listed at 92,000 won in the 2021 source post.</li>
<li>The source post liked the water kimchi among the simple side dishes.</li>
<li>Pyeongyang naengmyeon has a mild, divisive flavor, but the writer personally enjoyed it immediately.</li>
<li>Nearest station, parking, current hours, and updated prices were not verified from the source text.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Pyeonggaok Pangyo (평가옥 판교점) left a strong first impression because eobokjaengban was both new and very much to the writer’s taste. The clear broth, rich beef aroma, thin suyuk, and mild Pyeongyang naengmyeon made this an expensive but memorable Pangyo dinner rather than just another after-work meal.</p>
<p><strong>Related reading:</strong> If you are comparing Pangyo and Bundang restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/the-picnic-pangyo-review-brown-rice.html">The Picnic Pangyo Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/barun-sushi-pangyo-review-baekhyeon.html">Barun Sushi Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
<p>#KoreaFood #PangyoRestaurants #BundangFood #Pyeonggaok #Eobokjaengban #PyeongyangNaengmyeon #NorthKoreanFood #KoreanRestaurant #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Eobokjaengban'}
    if store_ko == '반천송어횟집':
        blogger_title='Bancheon Trout Sashimi Jeongseon Review: Fresh Trout Sashimi, Maeuntang and Price'
        search_desc='English review of Bancheon Trout Sashimi Restaurant (반천송어횟집) in Jeongseon, Gangwon-do, covering fresh trout sashimi, 2021 visit-time price, how to mix the trout, maeuntang, address, and practical source-limited tips.'
        labels=['Jeongseon Restaurants','Gangwon-do Food','Korean Sashimi','Trout Sashimi','Maeuntang','반천송어횟집']
        alts=[
            'Bancheon Trout Sashimi Restaurant exterior in Jeongseon',
            'Fresh trout sashimi meal at Bancheon Trout Sashimi Restaurant',
            'Side dishes and vegetables for trout sashimi in Jeongseon',
            'Trout sashimi served at Bancheon Trout Sashimi Restaurant',
            'Vegetables and gochujang sauce prepared for mixing trout sashimi',
            'Mixed trout sashimi with vegetables and cho-gochujang',
            'Close-up of mixed trout sashimi during the Jeongseon visit',
            'Spicy fish maeuntang served after trout sashimi',
            'Maeuntang soup pot at Bancheon Trout Sashimi Restaurant',
            'Naver map or closing image for Bancheon Trout Sashimi Restaurant'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Bancheon Trout Sashimi Restaurant (반천송어횟집)</li>
<li><strong>Area:</strong> Jeongseon, Gangwon-do, based on the source title.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Bancheon Trout Sashimi Restaurant (반천송어횟집) is a Jeongseon, Gangwon-do trout sashimi spot from this 2021 family birthday trip review. The source post highlights very fresh trout sashimi, a simple 27,000 won price note from the visit, a practical way to mix trout with vegetables and cho-gochujang, and a strongly recommended spicy maeuntang finish.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Why This Jeongseon Trout Sashimi Place Was Chosen</h2>
<p>The visit happened as part of the writer’s mother’s birthday celebration. The family drove to Gangwon-do and ate trout sashimi in Jeongseon, where the writer’s mother is from. The source review describes Bancheon Trout Sashimi Restaurant as the kind of place people may know through local or family knowledge rather than casual tourist discovery.</p>
<p>The trip itself took a long time: the post says Saturday traffic made the drive to Jeongseon take about four hours. Even so, the birthday context and the writer’s craving for trout sashimi made the journey worthwhile.</p>
<h2>Fresh Trout Sashimi and the 2021 Price Note</h2>
<p>The most memorable detail is freshness. According to the source post, the restaurant raises trout, and when an order is placed, the kitchen calls the fish farm so the trout can be brought over right away. This is described as the reason the fish felt especially fresh.</p>
<p>The only typed price detail in the source is <strong>27,000 won</strong>. The writer says “everything is 27,000 won,” which made the bill easy to calculate. This is preserved as a 2021 visit-time note, not a current price guarantee.</p>
{''.join(img_html[2:4])}
<h2>Basic Side Dishes</h2>
<p>The basic setup was simple: muk, vegetables, minced garlic, and ssamjang were mentioned in the original post. The writer also notes that one photo was not taken personally and was brought from visitor reviews, so this migration keeps the wording cautious and does not over-describe details that were not clearly photographed by the writer.</p>
<h2>How the Writer Eats Trout Sashimi</h2>
<p>The practical eating tip from the original review is to mix the trout sashimi with vegetables and sauce rather than eating it only piece by piece. The process was:</p>
<ol>
<li>Put the vegetables into a bowl.</li>
<li>Add the trout sashimi.</li>
<li>Add cho-gochujang, the Korean sweet-spicy vinegar red pepper sauce.</li>
<li>Tear in lettuce by hand.</li>
<li>Mix everything together before eating.</li>
</ol>
<p>The writer’s reaction was very enthusiastic, saying that even while writing the post they wanted to eat it again.</p>
{''.join(img_html[4:7])}
<h2>Maeuntang: The Strong Finish</h2>
<p>The final spicy fish stew, maeuntang (매운탕), was the strongest recommendation in the source review. The writer calls it the real highlight and describes the soup as both deep and clean, with a heavy but refreshing fish-stew flavor.</p>
<p>The review also notes that people often think of Pyeongchang when they think of trout sashimi, but the writer recommends going a little farther north if you want especially good trout. This is a personal source opinion from the family visit, not a broad ranking claim.</p>
{''.join(img_html[7:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a Jeongseon trout sashimi restaurant with a Naver map block address in Imgye-myeon, Jeongseon-gun.</li>
<li>The 27,000 won price detail is from the 2021 source post and may have changed.</li>
<li>The source post strongly recommends finishing with maeuntang after the trout sashimi.</li>
<li>Nearest subway or public transit access was not stated in the source post, so this article does not guess it.</li>
<li>Parking and current hours were not verified from the source text.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Bancheon Trout Sashimi Restaurant (반천송어횟집) is the kind of place this review frames as worth the trip if you love fresh trout sashimi and are already heading toward Jeongseon. The source review’s core message is clear: the trout felt extremely fresh, the vegetable-and-cho-gochujang mixing method made it more enjoyable, and the maeuntang at the end was memorable enough to deserve a strong recommendation.</p>
<p><strong>Related reading:</strong> If you are comparing Korean comfort food and regional meals, see <a href="https://hunystyload.blogspot.com/2026/07/masinai-tangsuyuk-daejeon-yuseong.html">Masinai Tangsuyuk Daejeon Yuseong Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html">Moran Dak Hanmari Seongnam Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
<p>#KoreaFood #GangwonFood #JeongseonFood #TroutSashimi #KoreanSashimi #Maeuntang #KoreanSeafood #FoodInKorea #KoreaTravelFood #RegionalKoreanFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'trout sashimi'}
    if store_ko == '매드포갈릭':
        blogger_title='Mad for Garlic Jamsil World Tower Review: Garlic Steak, Lobster Pasta and Birthday Dessert'
        search_desc='English review of Mad for Garlic (매드포갈릭) Lotte Cinema World Tower branch in Jamsil, covering location, set menu, garlic steak, crab and lobster pasta, salad, birthday dessert, and 2021 visit tips.'
        labels=['Jamsil Restaurants','Seoul Restaurants','Italian Food in Korea','Lotte World Mall','Mad for Garlic','매드포갈릭']
        alts=[
            'Mad for Garlic Lotte Cinema World Tower branch entrance in Jamsil',
            'Mad for Garlic dining table or restaurant interior during the Jamsil visit',
            'Receipt or set menu details for the Mad for Garlic two-person box',
            'Orange ade and lemon ade served at Mad for Garlic',
            'Caprese basil salad at Mad for Garlic Jamsil World Tower',
            'Crab and lobster pasta at Mad for Garlic',
            'Garlic Hug Steak served with plenty of garlic',
            'Close-up of steak and garlic at Mad for Garlic',
            'Banana crepe pouch birthday dessert at Mad for Garlic',
            'Original Naver closing image from the Mad for Garlic review'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Mad for Garlic (매드포갈릭)</li>
<li><strong>Area:</strong> Jamsil / Lotte World Tower area, based on the source title.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Mad for Garlic (매드포갈릭) at Jamsil World Tower was the birthday-meal choice in this 2021 Naver review. The visit focused on a discounted two-person set with ade drinks, Caprese basil salad, crab and lobster pasta, Garlic Hug Steak, and a birthday-coupon dessert.</p>
{location_html}
<p><strong>Finding the branch:</strong> The original post says Lotte World Mall can feel confusing, and the practical tip was to look for the Lotte Cinema side of the complex, then go up to the 7th floor of that entertainment building.</p>
{''.join(img_html[:3])}
<h2>Why This Visit Happened</h2>
<p>The writer visited for his girlfriend’s birthday celebration after a busy period away from blogging. They arrived a little early because the restaurant seemed like it might be crowded, and the timing worked well: they were seated without waiting.</p>
<p>The post also notes that Mad for Garlic seemed to run many promotions compared with a typical family restaurant. This review only preserves the 2021 visit details, so current promotions should be checked through the restaurant app or official channels before visiting now.</p>
<h2>Set Menu Ordered During the 2021 Visit</h2>
<p>The source says they used a 40% discount on a set menu called the two-person “my own box” style set. The benefit structure in the post was:</p>
<ul>
<li>Choose two drinks</li>
<li>Choose one salad from four options</li>
<li>Choose one pasta or pizza</li>
<li>Choose one steak</li>
</ul>
<p>The actual choices were orange ade, lemon ade, Caprese basil salad, crab and lobster pasta, and Garlic Hug Steak. Prices beyond the set promotion were not typed in the source text, so this migration does not invent current pricing.</p>
{''.join(img_html[3:6])}
<h2>Food Review: Salad, Pasta and Garlic Steak</h2>
<p>The Caprese basil salad had a strong basil aroma. The writer personally liked basil, so it was a good match, while his girlfriend seemed less enthusiastic about that strong herbal note.</p>
<p>The standout dish was the crab and lobster pasta. The original review praises it very strongly and says it deserved applause, making it the clearest recommendation from the meal.</p>
<p>The Garlic Hug Steak was also tasty and came with a lot of garlic, which fits the restaurant concept. However, because the pasta was so memorable, the steak felt a little overshadowed rather than bad.</p>
{''.join(img_html[6:9])}
<h2>Birthday Dessert</h2>
<p>Dessert came through a birthday coupon that allowed one dessert plus coffee or another drink. The chosen dessert was the Banana Crepe Pouch. The source review’s honest summary is simple: it looked very pretty.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>If you are going to this branch, use the Lotte Cinema side of the Lotte World Mall complex as the wayfinding point, then head to the 7th floor.</li>
<li>Check current Mad for Garlic app promotions before visiting; the 40% set discount was a 2021 visit detail.</li>
<li>For this meal, the crab and lobster pasta was the strongest recommendation.</li>
<li>If you are sensitive to basil, note that the Caprese basil salad had a strong basil aroma in the source review.</li>
<li>Parking details and updated prices were not confirmed from the source text.</li>
</ul>
{''.join(img_html[9:])}
<h2>Final Thoughts</h2>
<p>Mad for Garlic Jamsil World Tower is a convenient celebratory dining option around Lotte World Mall if you want garlic-heavy Italian-style dishes in Korea. Based on this visit, the crab and lobster pasta was the highlight, the Garlic Hug Steak was good but less memorable, and the set promotion made the birthday meal feel like good value at the time.</p>
<p><strong>Related reading:</strong> For more Jamsil-area food ideas, see <a href="https://hunystyload.blogspot.com/2026/07/pizza-never-sleeps-songridan-gil-jamsil.html">Pizza Never Sleeps Songridan-gil Jamsil Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/chimao-jamsil-jangmi-shopping-center.html">Chimao Jamsil Jangmi Shopping Center Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/biwa-byeol-dakgalbi-jamsil-review-rich.html">Biwa Byeol Dakgalbi Jamsil Review</a>.</p>
<p>#KoreaFood #SeoulFood #JamsilRestaurants #LotteWorldMall #MadForGarlic #ItalianFoodKorea #GarlicSteak #LobsterPasta #SeoulRestaurants #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'crab and lobster pasta'}
    if store_ko == '신전떡볶이':
        blogger_title='Shinjeon Tteokbokki Rose Tteokbokki Review: Short 2021 Diary Note'
        search_desc='Short English migration of a 2021 Naver diary note about eating Shinjeon Tteokbokki rose tteokbokki, with source-limited details and no invented branch, price, or address information.'
        labels=['Korea Food','Tteokbokki','Korean Street Food','Rose Tteokbokki','Shinjeon Tteokbokki','신전떡볶이']
        alts=[
            'Original Naver diary image from a short Shinjeon Tteokbokki rose tteokbokki post'
        ]
        img_html=make_img_html(saved, alts)
        content=f"""
<p>This is a short migrated diary-style food note from the original Naver blog, not a full restaurant visit review. The source post says the writer ate rose tteokbokki from Shinjeon Tteokbokki (신전떡볶이) and enjoyed it, but did not take a proper food photo at the time.</p>
<h2>Location</h2>
<ul>
<li><strong>Restaurant / brand:</strong> Shinjeon Tteokbokki (신전떡볶이)</li>
<li><strong>Branch:</strong> Not specified in the source post.</li>
<li><strong>Address:</strong> Not provided in the source post.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>
{''.join(img_html[:1])}
<h2>What the Original Note Says</h2>
<p>The original Korean post is very brief. It says the writer ate Shinjeon Tteokbokki rose tteokbokki (신전 로제떡볶이), thought it was tasty, but unfortunately did not take a food photo. The writer added that they wanted to eat it again and take proper photos when returning to blogging later.</p>
<h2>Menu Mentioned</h2>
<ul>
<li><strong>Rose tteokbokki (로제떡볶이):</strong> mentioned as the item eaten.</li>
<li><strong>Price:</strong> not stated in the source post.</li>
<li><strong>Spice level / options:</strong> not stated in the source post.</li>
</ul>
<h2>Honest Takeaway</h2>
<p>Because the source post is a short “today diary” entry, this Blogger version keeps the information limited instead of inventing missing details. The useful point is simple: the writer had a positive impression of Shinjeon’s rose tteokbokki and planned to revisit it for a fuller review with photos.</p>
<p><strong>Related reading:</strong> If you are comparing casual Korean snack foods and meals, see <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/egg-holic-moran-review-bacon-cheese.html">Egg Holic Moran Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>.</p>
<p>#KoreaFood #Tteokbokki #RoseTteokbokki #ShinjeonTteokbokki #KoreanStreetFood #KoreanSnack #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'rose tteokbokki'}
    if store_ko == '모란닭한마리':
        blogger_title='Moran Dak Hanmari Seongnam Review: Whole Chicken Soup, Sauce Tips and Location'
        search_desc='English review of Moran Dak Hanmari (모란닭한마리) in Seongnam, covering the whole chicken soup, dipping sauce with buchu, broth, source-map address, and honest 2021 visit notes.'
        labels=['Seongnam Restaurants','Moran Restaurants','Korean Chicken','Dak Hanmari','Korea Food','모란닭한마리']
        alts=[
            'Moran Dak Hanmari restaurant exterior in Seongnam',
            'Moran Dak Hanmari location or entrance photo from the original visit',
            'Moran Dak Hanmari menu photo from the original Naver post',
            'Basic side dishes for dak hanmari including buchu and sauce ingredients',
            'Mixing the dak hanmari dipping sauce with soy sauce and buchu',
            'Whole chicken soup pot served at Moran Dak Hanmari',
            'Close-up of dak hanmari broth with chicken, rice cakes and potato',
            'Dak hanmari meal table during the Moran visit',
            'Naver map card or closing image for Moran Dak Hanmari'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Moran Dak Hanmari (모란닭한마리)</li>
<li><strong>Area:</strong> Moran, Seongnam, based on the source title.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Moran Dak Hanmari (모란닭한마리) is a whole-chicken soup restaurant in Moran, Seongnam. This review is based on a 2021 dinner visit when the writer and his girlfriend were looking for somewhere to eat around Moran and chose this place after seeing dak hanmari on the sign.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Dinner Around Moran</h2>
<p>The original post says the writer visited a few days before writing the review. At first, they expected something closer to dak hanmari kalguksu, but the meal turned out to be a whole chicken hot-pot style dish instead.</p>
<p>The decision was made while looking for dinner in Moran. The writer gives credit to his girlfriend for choosing well, and the tone of the review is strongly positive: this was a place they immediately wanted to revisit.</p>
<h2>What We Ordered</h2>
<p>Because the restaurant is named dak hanmari, the order was simple: one dak hanmari. The source post does not provide a typed price list, so this migrated review does not invent current prices. Treat any menu-board photo as the original 2021 visit information and check updated prices before going.</p>
{''.join(img_html[3:5])}
<h2>How to Make the Dipping Sauce</h2>
<p>The most useful detail in the source post is the dipping sauce. The basic setup included vinegar, mustard, water kimchi, buchu, danmuji, seasoning sauce, and soy sauce. At first that combination looked confusing, but the writer explains how to eat it.</p>
<ol>
<li>Put a suitable amount of the red seasoning sauce on your small plate.</li>
<li>Add soy sauce.</li>
<li>Adjust the taste with vinegar or mustard.</li>
<li>Mix in buchu, then eat the chicken with the sauce.</li>
</ol>
<p>The writer calls this sauce extremely good and says it is worth eating again and again. For first-time visitors, this is probably the most practical tip from the review: do not skip the sauce-building step.</p>
{''.join(img_html[5:8])}
<h2>Whole Chicken Soup and Broth</h2>
<p>The pot came out while the sauce was being prepared, and the writer emphasizes that it really looked like a whole chicken. They also remembered rice cakes and possibly potato in the pot, although the source phrase is not completely certain, so this article keeps that detail cautious.</p>
<p>The final taste note was very positive. The writer found it genuinely delicious and wanted to go back. His girlfriend, who is sensitive to gamey or fishy smells, felt the chicken had a slight odor, but she still said the broth was excellent. That makes the review balanced: the chicken aroma may matter for sensitive diners, but the soup itself was praised strongly.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Use the sauce ingredients actively; the original review says the sauce is a key part of the meal.</li>
<li>If you are sensitive to chicken odor, note that one diner noticed a slight smell, although both diners loved the broth.</li>
<li>The writer wanted to add kalguksu or sujebi on a future visit because the broth seemed like it would work well with noodles or dough flakes.</li>
<li>The source map block provides the address and phone number, but current hours, parking, and updated prices were not verified here.</li>
<li>Nearest subway exit access was not stated clearly in the source post, so it is not guessed in this article.</li>
</ul>
{''.join(img_html[8:])}
<h2>Final Thoughts</h2>
<p>Moran Dak Hanmari (모란닭한마리) is a strong Moran dinner option if you want Korean whole-chicken soup with a customizable buchu dipping sauce. The original review’s message is simple and enthusiastic: the broth was memorable, the sauce was addictive, and the writer wanted to return for kalguksu or sujebi next time.</p>
<p><strong>Related reading:</strong> If you are exploring Moran and Seongnam restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/egg-holic-moran-review-bacon-cheese.html">Egg Holic Moran Review</a>.</p>
<p>#KoreaFood #SeongnamFood #MoranRestaurants #MoranFood #DakHanmari #KoreanChickenSoup #ChickenHotPot #KoreanRestaurant #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Whole Chicken Soup'}
    if store_ko == '더피크닉':
        blogger_title='The Picnic Pangyo Review: Brown Rice Vegetable Omurice, Ricotta Salad and Prices'
        search_desc='English review of The Picnic (더피크닉) Pangyo branch in U-Space 1, covering brown rice vegetable omurice, ricotta cheese salad, 2021 visit-time prices, kiosk ordering, address, and honest taste notes.'
        labels=['Pangyo Restaurants','Bundang Restaurants','Casual Dining','Omurice in Korea','Korea Food','더피크닉']
        alts=[
            'The Picnic Pangyo branch storefront or entrance from the original visit',
            'The Picnic Pangyo interior or ordering area',
            'Brown rice vegetable omurice served with fries at The Picnic Pangyo',
            'Ricotta cheese salad with squid-ink baguette at The Picnic Pangyo',
            'Close-up of brown rice vegetable omurice at The Picnic',
            'Close-up of ricotta cheese salad and balsamic dressing',
            'Naver map card or original closing image for The Picnic Pangyo'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> The Picnic (더피크닉)</li>
<li><strong>Area:</strong> Pangyo, Bundang, based on the source title.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>The Picnic Pangyo (더피크닉 판교점) is a casual lunch spot in U-Space 1 in Pangyo, Bundang. This review is based on a 2021 lunch visit, with notes on kiosk ordering, brown rice vegetable omurice, ricotta cheese salad, visit-time prices, and the writer’s honest impression.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Lunch Visit in Pangyo</h2>
<p>The original visit started with a simple lunch question: what should we eat around Pangyo? The writer often ate nearby but had not tried The Picnic before, so they visited after checking that it looked like a reasonable option for lunch.</p>
<p>Finding the shop was not described as especially difficult, but the post says the area could still feel a little confusing. Ordering was done through a kiosk, and the writer noted that the kiosk response was slow and that the categories felt split up in a way that made browsing less convenient. Their practical tip was that checking Naver could be easier than relying only on the kiosk menu screen.</p>
<h2>What We Ordered and 2021 Visit-Time Prices</h2>
<p>The order was light and lunch-friendly. These prices are from the original 2021 post, so current prices may be different.</p>
<ul>
<li><strong>Brown rice vegetable omurice (현미 야채 오므라이스):</strong> 8,500 won at the time of the visit</li>
<li><strong>Ricotta cheese salad (리코타치즈샐러드):</strong> 8,300 won at the time of the visit</li>
<li><strong>Free side choice:</strong> the omurice came with a free side option, and the writer chose fries</li>
</ul>
{''.join(img_html[3:5])}
<h2>Ricotta Cheese Salad</h2>
<p>The ricotta cheese salad came with squid-ink baguette. The writer found that there was a generous amount of cheese, and the balsamic dressing was also acceptable. The overall impression was not dramatic, but it worked as a light meal option and felt suitable for someone trying to eat a little lighter.</p>
<h2>Brown Rice Vegetable Omurice</h2>
<p>The brown rice vegetable omurice used brown rice inside the omelet. The writer could clearly feel the texture and character of the brown rice while eating it. As an omurice fan, however, they felt the dish was a bit disappointing for the price rather than a standout plate.</p>
<p>The most honest summary from the source post was that the food was generally ordinary. The writer did not visit expecting an amazing meal, but still felt the taste did not fully match the price. The ricotta salad was considered better than the omurice.</p>
{''.join(img_html[5:])}
<h2>Service and Practical Notes</h2>
<ul>
<li>The source post mentions kiosk ordering, but the kiosk felt slow during the visit.</li>
<li>Menu categories on the kiosk were not especially easy to browse, so checking Naver first may help.</li>
<li>The Naver map block gives the address as U-Space 1 in Pangyo.</li>
<li>Parking and nearest subway station access were not confirmed in the source post.</li>
<li>The writer also wished the staff had spoken a little more kindly.</li>
</ul>
<h2>Final Thoughts</h2>
<p>The Picnic Pangyo (더피크닉 판교점) is best understood as a convenient casual lunch option around U-Space 1 rather than a destination restaurant. The ricotta cheese salad was decent, the brown rice vegetable omurice was a little underwhelming for an omurice lover, and the overall review is useful if you want a realistic look at a simple Pangyo lunch spot.</p>
<p><strong>Related reading:</strong> If you are comparing Bundang and Seongnam meals, see <a href="https://hunystyload.blogspot.com/2026/07/barun-sushi-pangyo-review-baekhyeon.html">Barun Sushi Pangyo Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/egg-holic-moran-review-bacon-cheese.html">Egg Holic Moran Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/yeongatsu-seongnam-city-hall-review.html">Yeongatsu Seongnam City Hall Review</a>.</p>
<p>#KoreaFood #PangyoFood #BundangRestaurants #PangyoRestaurants #KoreanLunch #Omurice #RicottaSalad #FoodInKorea #KoreaTravelFood #CasualDining</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Brown rice vegetable omurice'}
    if store_ko == '치마오':
        blogger_title='Chimao Jamsil Jangmi Shopping Center Review: Karaage Don, Salmon Don, Prices and Location'
        search_desc='English review of Chimao (치마오) in the basement of Jangmi Shopping Center B, Jamsil, covering karaage don, salmon don, 2021 visit-time prices, counter seating, address, and honest taste notes.'
        labels=['Jamsil Restaurants','Songpa Restaurants','Japanese Food','Donburi in Korea','Korea Food','치마오']
        alts=[
            'Chimao storefront in the basement of Jangmi Shopping Center B in Jamsil',
            'Small counter-only seating area at Chimao Jamsil',
            'Chimao menu board with donburi choices and prices',
            'Basic side dishes served after ordering at Chimao',
            'Karaage don served with a generous amount of fried chicken',
            'Close-up of Chimao karaage don and yellow dipping sauce',
            'Salmon don arranged like a flower at Chimao',
            'Fresh salmon slices on the salmon don at Chimao',
            'Chimao business hours photo from the original Naver post',
            'Additional original Chimao food photo from the Jamsil visit',
            'Naver map card for Chimao in Jangmi Shopping Center',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Chimao (치마오)</li>
<li><strong>Area:</strong> Jangmi Shopping Center / Jamsil, Seoul, based on the source title.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Chimao (치마오) is a very small Japanese-style donburi spot in the basement of Jangmi Shopping Center B in Jamsil. This review is based on a 2021 visit after the writer found the restaurant online and went for the strong-looking bowl photos, ordering karaage don and salmon don.</p>
{location_html}
{''.join(img_html[:4])}
<h2>Small Counter Restaurant in Jangmi Shopping Center</h2>
<p>The original post says Chimao is located on basement level 1 of Jangmi Shopping Center B. The writer had previously gotten a little lost in the same shopping center when visiting another restaurant, so they searched more carefully this time and luckily found Chimao soon after going downstairs.</p>
<p>The shop was described as extremely small, with counter-style seats only. Some visitors may find that setup less comfortable, but the writer personally did not mind counter seating. Even though the space was small, around three staff members were working inside, which made the place feel busy and focused.</p>
{''.join(img_html[4:8])}
<h2>What We Ordered and Visit-Time Prices</h2>
<p>The order was simple: one karaage don and one salmon don. These prices come from the original 2021 Naver post, so current prices may be different.</p>
<ul>
<li><strong>Bon-gyeok Karaage Don (본격가라아게동):</strong> 9,000 won at the time of the visit</li>
<li><strong>Salmon don / sake-don (사케동):</strong> 10,000 won at the time of the visit</li>
<li><strong>Side dishes:</strong> basic side dishes were served after ordering</li>
</ul>
<p>The karaage don looked especially generous. The writer called it strong value for money because there was so much fried chicken on top that it felt difficult for one person to finish alone.</p>
<h2>Karaage Don: Big Portion, Honest Cautions</h2>
<p>The karaage don was served with a yellow dipping sauce on the side. The writer liked the value and visual impact, but the review includes two honest cautions. First, they expected a soy-based sauce or seasoning inside the rice, as many rice bowls have, but the rice did not seem to have that sauce. Second, there was a slight chicken smell that the writer did not mind much, while his girlfriend noticed it immediately because she is sensitive to that flavor.</p>
<p>Those details make the review more useful: the portion and price were excellent, but the bowl may not be perfect for people who are sensitive to chicken odor or who expect sauced rice in a donburi.</p>
<h2>Salmon Don and Wasabi</h2>
<p>The salmon don looked carefully arranged, with salmon slices shaped like a flower on top of the rice. The writer thought it seemed to use fresh salmon and personally enjoyed the bowl overall.</p>
<p>The main caution was the wasabi. The writer usually likes wasabi, but the wasabi here tasted quite spicy to them. If you are sensitive to wasabi heat, add it slowly instead of mixing in too much at once.</p>
{''.join(img_html[8:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Chimao is in the basement of Jangmi Shopping Center B, so check the building section before going downstairs.</li>
<li>The restaurant is very small and counter-focused, which is better for a quick meal than a long group dinner.</li>
<li>The karaage don was the best value item in this visit, but the chicken smell and unsauced rice were small downsides.</li>
<li>The source post mentions other branches around Daecheong Station and Suseo Station, but this article only verifies the Jamsil/Jangmi Shopping Center visit.</li>
<li>Current hours, parking, and updated prices were not independently verified beyond the 2021 source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Chimao (치마오) in Jangmi Shopping Center is a compact Jamsil donburi stop that works best when you want a quick, good-value bowl. The karaage don delivered a huge portion for the visit-time price, while the salmon don was visually appealing and enjoyable, with the main cautions being spicy wasabi and a slight chicken smell in the karaage.</p>
<p><strong>Related reading:</strong> If you are exploring Jamsil-area restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/pizza-never-sleeps-songridan-gil-jamsil.html">Pizza Never Sleeps Songridan-gil Jamsil Review</a>, <a href="https://hunystyload.blogspot.com/2026/06/biwa-byeol-dakgalbi-jamsil-review-rich.html">Biwa Byeol Dakgalbi Jamsil Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>.</p>
<p>#KoreaFood #SeoulFood #JamsilRestaurants #SongpaFood #JapaneseFoodInKorea #Donburi #KaraageDon #SalmonDon #Chimao #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Karaage Don'}
    if store_ko == '바른스시':
        blogger_title='Barun Sushi Pangyo Review: Baekhyeon Village Sushi Set, Price and Honest Tips'
        search_desc='English review of Barun Sushi (바른스시) Dongpangyo branch near Baekhyeon Village/Pangyo Cafe Street, covering the two-person sushi set, 2021 visit-time price, address, atmosphere, and honest service/taste notes.'
        labels=['Pangyo Restaurants','Bundang Restaurants','Sushi in Korea','Japanese Food','Korea Food','바른스시']
        alts=[
            'Barun Sushi Dongpangyo branch interior with counter seats',
            'Barun Sushi Dongpangyo dining room and table seating',
            'Barun Sushi two-person set menu photo',
            'Self-service bar and side dishes at Barun Sushi',
            'Sushi set served at Barun Sushi Dongpangyo',
            'Assorted sushi pieces from the two-person set',
            'Barun udon included in the two-person set',
            'Shrimp tempura from the Barun Sushi set',
            'Close-up of sushi pieces from Barun Sushi',
            'Additional sushi plate photo from the original review',
            'Additional Barun Sushi meal photo from the visit',
            'Naver map card for Barun Sushi Dongpangyo branch',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Barun Sushi (바른스시)</li>
<li><strong>Area:</strong> Baekhyeon Village / Dongpangyo Cafe Street, Pangyo, based on the source post.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Barun Sushi Dongpangyo Branch (바른스시 동판교점) is a sushi restaurant around Baekhyeon Village and Pangyo Cafe Street in Bundang. This review is based on a 2021 dinner date after work, when the writer and his girlfriend wanted sushi and ordered the two-person set.</p>
{location_html}
{''.join(img_html[:4])}
<h2>Dinner Date Around Dongpangyo Cafe Street</h2>
<p>The source post says the writer had visited Barun Sushi several times before because it used to be a reliable sushi recommendation in the Bundang area. On this visit, they stopped by after work while deciding what to eat for dinner.</p>
<p>The atmosphere was described as a typical casual sushi restaurant. The photos also showed counter-style seats, so it looked usable for a quick sushi meal as well as a simple date dinner.</p>
{''.join(img_html[4:8])}
<h2>Two-Person Sushi Set and Visit-Time Price</h2>
<p>The order was the standard two-person set rather than separate à la carte sushi. The source post gives the price and components clearly.</p>
<ul>
<li><strong>Two-person set:</strong> 29,000 won at the time of the 2021 visit</li>
<li><strong>Included:</strong> 18 pieces of sushi</li>
<li><strong>Also included:</strong> Barun udon, two pieces of shrimp tempura, and a drink</li>
<li><strong>Self-service bar:</strong> available for extra side dishes</li>
</ul>
<p>Current prices may differ, so treat the amount above as a visit-time note from the original Naver review.</p>
{''.join(img_html[8:11])}
<h2>Honest Taste Notes</h2>
<p>The review is honest rather than promotional. The writer says Barun Sushi used to be one of the places they would recommend when friends asked for sushi around Bundang. They especially liked that the fresh fish sushi did not have much of a fishy water smell, while the aged sashimi-style sushi was also good.</p>
<p>However, this particular visit did not feel as impressive as earlier visits. The writer still says the food tasted good, but it no longer felt as outstanding as they remembered.</p>
<h2>Service and Practical Cautions</h2>
<p>The main negative point in the source post was service. The writer felt the staff member looked unmotivated, and that made them hesitate to keep recommending the restaurant as strongly as before.</p>
<p>For readers, the useful takeaway is that Barun Sushi may still be a reasonable casual sushi option around Pangyo Cafe Street, but this 2021 visit left mixed feelings because expectations were based on better past experiences.</p>
{''.join(img_html[11:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Barun Sushi is in the Dongpangyo Cafe Street / Baekhyeon Village area according to the original post and Naver map block.</li>
<li>The two-person set was a simple way to try sushi, udon, shrimp tempura, and a drink in one order.</li>
<li>The 29,000 won set price is from the 2021 visit and should be checked again before going.</li>
<li>The source post did not verify parking, current hours, or nearest subway access.</li>
<li>If service consistency matters to you, note that the original writer had a less positive service impression on this visit.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Barun Sushi Dongpangyo Branch (바른스시 동판교점) was once one of the writer’s favorite sushi recommendations in Bundang, and the two-person set still tasted fine during this visit. The honest conclusion is more cautious: good enough for a casual sushi meal around Pangyo, but not as memorable as the writer’s earlier visits.</p>
<p><strong>Related reading:</strong> If you are comparing nearby Seongnam and Bundang meals, see <a href="https://hunystyload.blogspot.com/2026/06/yeongatsu-seongnam-city-hall-review.html">Yeongatsu Seongnam City Hall Review</a> and <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>. For another casual date-style meal in Seoul, read <a href="https://hunystyload.blogspot.com/2026/07/pizza-never-sleeps-songridan-gil-jamsil.html">Pizza Never Sleeps Songridan-gil Jamsil Review</a>.</p>
<p>#KoreaFood #PangyoRestaurants #BundangFood #SushiInKorea #BarunSushi #JapaneseFoodInKorea #KoreaTravelFood #FoodInKorea #SeongnamFood #PangyoFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Two-Person Sushi Set'}
    if store_ko == '피자네버슬립스':
        blogger_title='Pizza Never Sleeps Songridan-gil Jamsil Review: Half-and-Half Pizza, Price and Location Tips'
        search_desc='English review of Pizza Never Sleeps (피자네버슬립스) near Songridan-gil/Jamsil in Seoul, covering half-and-half Chicken Never Sleeps and pepperoni pizza, visit-time prices, address, atmosphere, and practical tips.'
        labels=['Jamsil Restaurants','Songridan-gil Restaurants','Seoul Pizza','Pizza in Korea','Korea Food','피자네버슬립스']
        map_url=place_map_url(place) if place else 'https://www.google.com/maps/search/?api=1&query=37.5093189,127.110893'
        alts=[
            'Pizza Never Sleeps exterior or entrance around Songridan-gil',
            'Basement entrance to Pizza Never Sleeps in Jamsil',
            'Interior chandelier atmosphere at Pizza Never Sleeps',
            'Pizza Never Sleeps dining room with tables',
            'Pizza Never Sleeps menu board with pizza choices',
            'Half-and-half pizza menu information at Pizza Never Sleeps',
            'Sauces and kimchi served with pizza at Pizza Never Sleeps',
            'Self-service bar and flavored water area at Pizza Never Sleeps',
            'Half-and-half Chicken Never Sleeps and pepperoni pizza',
            'Pepperoni side of the half-and-half pizza',
            'Chicken Never Sleeps pizza side with cilantro-like greens',
            'Close-up of pizza slice from Pizza Never Sleeps',
            'Pizza table setting with Sprite and dipping sauces',
            'Additional original Pizza Never Sleeps food photo',
            'Additional original Pizza Never Sleeps interior photo',
            'Naver map card for Pizza Never Sleeps',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Pizza Never Sleeps (피자네버슬립스)</li>
<li><strong>Area:</strong> Songridan-gil / Jamsil, Seoul, based on the original title and visit context.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Pizza Never Sleeps (피자네버슬립스) is a pizza restaurant in the Songridan-gil area near Jamsil, Seoul. This review is based on a 2021 visit when the writer and his girlfriend suddenly wanted pizza and ordered a half-and-half pizza with Chicken Never Sleeps and pepperoni.</p>
{location_html}
{''.join(img_html[:5])}
<h2>Finding the Restaurant on Songridan-gil</h2>
<p>The source post says the restaurant was a little hard to find at first because there was no large sign. The writer followed the map and realized it was in the same building as Gabedo, a cafe they had visited before, with the pizza place located downstairs.</p>
<p>Inside, the store felt larger than expected, with many tables and a darker, more polished mood. The chandelier lighting made the atmosphere feel more upscale than a casual slice shop, although the writer joked that the chairs reminded them of wedding-hall buffet chairs.</p>
{''.join(img_html[5:8])}
<h2>Order and Visit-Time Prices</h2>
<p>The menu had several pizza options, and the writer felt the pricing was neither cheap nor especially expensive. For this visit, they chose a half-and-half pizza and one drink.</p>
<ul>
<li><strong>Half-and-half pizza:</strong> Chicken Never Sleeps + pepperoni, 30,000 won at the time of the visit</li>
<li><strong>Sprite:</strong> 3,000 won at the time of the visit</li>
<li><strong>Dipping sauces:</strong> three sauces were served</li>
</ul>
<p>One unusual detail from the source post is that kimchi was served instead of pickles. The writer also mentions three sauces: a white sauce that seemed like tartar sauce, a red sauce that tasted almost like watery ketchup, and a yellow cheddar-like sauce that was spicy enough to bother people who are weak with spicy food.</p>
{''.join(img_html[8:13])}
<h2>Chicken Never Sleeps and Pepperoni Pizza</h2>
<p>The pizza was split between pepperoni and Chicken Never Sleeps. The writer describes pepperoni as their favorite basic pizza style: salty in a familiar, straightforward way.</p>
<p>The Chicken Never Sleeps side had green herbs on top that tasted like cilantro to the writer. Because the writer likes cilantro but his girlfriend does not, they ended up eating most of that side themselves. If you do not like cilantro or similar herb flavors, the original review suggests choosing another flavor.</p>
<h2>Atmosphere and Honest Taste Notes</h2>
<p>The strongest positive point was the atmosphere. The room looked more stylish than expected for a pizza meal, especially with the chandelier lighting and spacious interior.</p>
<p>For taste, the conclusion was moderate rather than exaggerated. The pizza was not bad, but the writer did not call it outstanding either. The post is useful because it sets realistic expectations: Pizza Never Sleeps is more about a stylish Songridan-gil pizza stop than a life-changing pizza experience.</p>
{''.join(img_html[13:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Look carefully for the entrance because the source visit found the sign easy to miss.</li>
<li>The restaurant was in a basement space in the Gabedo building according to the original post.</li>
<li>If you dislike cilantro-like herb flavors, the Chicken Never Sleeps topping may not be the safest choice.</li>
<li>Visit-time prices above are from 2021, so current prices should be checked before going.</li>
<li>Current hours, parking, and nearest subway exit were not verified in the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Pizza Never Sleeps (피자네버슬립스) in Songridan-gil is a reasonable Jamsil-area option when you want pizza in a more atmospheric setting. The half-and-half Chicken Never Sleeps and pepperoni pizza was enjoyable enough, with the main cautions being the cilantro-like topping and the fact that the taste was described as average rather than exceptional.</p>
<p><strong>Related reading:</strong> If you are exploring nearby Jamsil restaurants, see <a href="https://hunystyload.blogspot.com/2026/06/biwa-byeol-dakgalbi-jamsil-review-rich.html">Biwa Byeol Dakgalbi Jamsil Review</a> and <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>. For another casual Seoul-area meal, read <a href="https://hunystyload.blogspot.com/2026/06/kapano-ilwon-dong-review-handmade.html">Kapano Ilwon-dong Handmade Burger Review</a>.</p>
<p>#KoreaFood #SeoulFood #JamsilRestaurants #SongridanGil #PizzaInKorea #SeoulPizza #PizzaNeverSleeps #KoreaTravelFood #FoodInKorea #SeoulRestaurants</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Chicken Never Sleeps'}
    if store_ko == '에그홀릭':
        blogger_title='Egg Holic Moran Review: Bacon Cheese Grill, Hot Dog, Prices and Takeout Tips'
        search_desc='English review of Egg Holic (에그홀릭) Moran branch in Seongnam, covering the Bacon Cheese Grill, Holic Hot Dog, visit-time prices, location, hours from the source post, and takeout-friendly tips.'
        labels=['Seongnam Restaurants','Moran Restaurants','Sandwiches in Korea','Hot Dogs','Korea Food','에그홀릭']
        map_url=place_map_url(place) if place else 'https://www.google.com/maps/search/?api=1&query=37.4327902,127.1295619'
        alts=[
            'Egg Holic Moran branch exterior or storefront',
            'Naver map card for Egg Holic Moran branch',
            'Egg Holic Moran branch interior seating area',
            'Egg Holic menu board with grilled sandwiches and hot dogs',
            'Egg Holic set menu information at Moran branch',
            'Showcase and drinks area inside Egg Holic Moran',
            'Self-service sauce bar at Egg Holic Moran',
            'Bacon Cheese Grill and Holic Hot Dog order at Egg Holic',
            'Bacon Cheese Grill sandwich from Egg Holic Moran',
            'Holic Hot Dog with egg-wrapped sausage and sauce',
            'Side view of the Holic Hot Dog filling',
            'Close-up of the hot dog sauce and egg at Egg Holic',
            'Additional original food photo from Egg Holic Moran',
            'Additional menu or shop photo from Egg Holic Moran',
            'Additional original visit photo from the Egg Holic review',
            'Decorative Naver sticker from the original post',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Egg Holic (에그홀릭)</li>
<li><strong>Area:</strong> Moran, Seongnam, based on the source title.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Egg Holic Moran Branch (에그홀릭 모란점) is a small egg sandwich and hot dog shop in Seongnam that works well for a quick meal, snack, or takeout order. This review is based on a 2021 visit where the writer ordered a Bacon Cheese Grill and a Holic Hot Dog instead of a full sit-down restaurant meal.</p>
{location_html}
{''.join(img_html[:5])}
<h2>Quick Meal or Snack Around Moran</h2>
<p>The source post describes Egg Holic as a practical stop for busy office workers who want something simple but filling. The writer felt it could work for lunch, dinner, or a short break-time snack, although it would not be early enough for a before-work breakfast based on the hours seen in the post.</p>
<ul>
<li><strong>Hours shown in the source post:</strong> 09:00–21:30</li>
<li><strong>Store size:</strong> Small, with about eight tables remembered by the writer</li>
<li><strong>Best use case from the visit:</strong> Quick casual meal or takeout</li>
</ul>
<p>These are visit-time notes from 2021, so current hours and operations should be checked before visiting.</p>
{''.join(img_html[5:8])}
<h2>Menu and Visit-Time Prices</h2>
<p>The menu looked broader than expected, with grilled egg sandwiches, hot dogs, and set menu options. The writer considered the choices briefly but did not spend long deciding because this was meant to be a fast meal.</p>
<ul>
<li><strong>Bacon Cheese Grill (베이컨 치즈 그릴):</strong> 4,400 won at the time of the visit</li>
<li><strong>Holic Hot Dog (홀릭 핫도그):</strong> 4,500 won at the time of the visit</li>
<li><strong>Drinks:</strong> Not ordered during this visit</li>
</ul>
<p>The post also mentions set menus that seemed slightly cheaper when ordered as a combo, plus a small showcase area, beer, and a self-service sauce bar.</p>
{''.join(img_html[8:12])}
<h2>Bacon Cheese Grill and Holic Hot Dog</h2>
<p>The writer did not include a bitten cross-section photo because the filling looked too messy after one bite. Instead, the review focuses on the side view of the hot dog and the generous sauce.</p>
<p>The Holic Hot Dog had a sausage wrapped with egg, and the sauce was plentiful. The overall reaction was positive and simple: it tasted good, especially as an affordable quick bite rather than a destination meal.</p>
<h2>Honest Takeaway</h2>
<p>The final impression was value-focused. The writer compared it with other egg sandwich brands such as Eggdrop, without trying to decide which brand came first. The practical conclusion was that if one brand is not nearby, choosing another similar egg sandwich shop is fine.</p>
<p>In taste terms, the review calls Egg Holic steady and moderate: not unbelievably delicious, not disappointing, but a comfortable place that the writer would revisit.</p>
{''.join(img_html[12:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a good choice when you want a quick egg sandwich or hot dog around Moran rather than a heavy restaurant meal.</li>
<li>The shop is small, so takeout may be more convenient during busy times.</li>
<li>The Bacon Cheese Grill and Holic Hot Dog were both under 5,000 won at the time of the 2021 visit, but current prices may differ.</li>
<li>Parking and current business hours were not independently verified beyond the original source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Egg Holic Moran Branch (에그홀릭 모란점) is best understood as a casual, affordable snack-and-meal stop near Moran in Seongnam. The Bacon Cheese Grill and Holic Hot Dog made a satisfying quick meal, and the original review’s strength is its realistic expectation: simple, decent, and easy to revisit when you need something fast.</p>
<p><strong>Related reading:</strong> If you are comparing casual Seongnam meals, see <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a> and <a href="https://hunystyload.blogspot.com/2026/07/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a>. For another simple fast-food comparison, read <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>.</p>
<p>#KoreaFood #SeongnamFood #MoranRestaurants #EggHolic #KoreanSandwich #HotDog #QuickMeal #FoodInKorea #KoreaTravelFood #MoranFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Bacon Cheese Grill'}
    if store_ko == '비와별닭갈비':
        blogger_title='Biwa Byeol Dakgalbi Jamsil Review: Rich Gold Dakgalbi, Makguksu and Location Tips'
        search_desc='English review of Biwa Byeol Dakgalbi (비와별닭갈비) Jamsil branch in Songpa, Seoul, covering Rich Gold dakgalbi, makguksu, address, map, prices from the visit, and practical location tips.'
        labels=['Jamsil Restaurants','Songpa Restaurants','Dakgalbi','Korean Chicken','Korea Food','비와별닭갈비']
        map_url='https://www.google.com/maps/search/?api=1&query=37.5062224,127.0974917'
        alts=[
            'Biwa Byeol Dakgalbi Jamsil Rich Gold dakgalbi on the table',
            'Biwa Byeol Dakgalbi Jamsil restaurant exterior',
            'Naver map card for Biwa Byeol Dakgalbi Jamsil branch',
            'Stairs and entrance area at Biwa Byeol Dakgalbi Jamsil',
            'Biwa Byeol Dakgalbi Jamsil menu board',
            'Biwa Byeol Dakgalbi menu details and prices',
            'Basic side dishes served with dakgalbi',
            'Self-service bar with wraps and salad at the restaurant',
            'Dakgalbi pan with chicken, cabbage, sweet potato and rice cakes before cooking',
            'Dakgalbi being cooked at the table by restaurant staff',
            'Rich Gold dakgalbi topping prepared beside the pan',
            'Rich Gold dakgalbi with mozzarella cheese and sweet potato paste',
            'Water makguksu served with sauce, vinegar and mustard',
            'Close-up of plump dakgalbi chicken pieces',
            'Cheese pull from Rich Gold dakgalbi',
            'Dakgalbi and makguksu meal at Biwa Byeol Dakgalbi Jamsil',
            'Cooked dakgalbi with melted cheese around the pan',
            'Rich Gold dakgalbi table setting at the Jamsil branch',
            'Makguksu noodles ordered with dakgalbi',
            'Dakgalbi chicken wrapped with side dishes',
            'Second-floor dining area at Biwa Byeol Dakgalbi Jamsil',
            'Biwa Byeol Dakgalbi Jamsil sign or interior detail',
            'Finished dakgalbi pan after the meal',
            'Biwa Byeol Dakgalbi Jamsil branch visit photo',
            'Decorative Naver sticker from the original post',
            'Honesty Road Naver blog closing banner image',
            'Additional original visit image from Biwa Byeol Dakgalbi Jamsil',
            'Additional original visit image from the dakgalbi review'
        ]
        img_html=make_img_html(saved, alts)
        content=f"""
<p>Biwa Byeol Dakgalbi (비와별닭갈비) Jamsil branch is a Korean spicy stir-fried chicken restaurant in Songpa, Seoul. This review is based on a visit after the writer searched for what to eat around Jamsil and became curious about a place described as one of Chuncheon’s well-known dakgalbi restaurants.</p>
<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Biwa Byeol Dakgalbi Jamsil Branch (비와별닭갈비 잠실직영점)</li>
<li><strong>Address from the Naver map block:</strong> 100, Samhaksa-ro, Songpa-gu, Seoul, Grand Building (서울특별시 송파구 삼학사로 100 그랜드빌딩)</li>
<li><strong>Map:</strong> <a href="{map_url}" target="_blank" rel="noopener">Open Biwa Byeol Dakgalbi Jamsil on Google Maps</a></li>
<li><strong>Area:</strong> Jamsil / Seokchon Lake, Songpa-gu, Seoul.</li>
<li><strong>Nearest subway station:</strong> The source post says it looked close to Jamsil Station but did not feel very close, and it was not especially close to Seokchon Station either.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>
{static_map_card(map_url, blogger_title)}
{''.join(img_html[:5])}
<h2>Why This Dakgalbi Place Was Chosen</h2>
<p>The writer loves dakgalbi and visited because the restaurant was introduced online as a famous Chuncheon-style dakgalbi place. The location felt a little awkward from the writer’s perspective, but it seemed like a good option if you are walking around Seokchon Lake and get hungry.</p>
<p>The restaurant had both a first and second floor, but during this visit only the second floor was available, possibly because of COVID-era operations or another internal reason. That detail may have changed, so it is best treated as a visit-time note rather than current operating information.</p>
<h2>Menu and Visit-Time Prices</h2>
<p>The menu did not feel especially cheap compared with other dakgalbi restaurants. The order for this visit was Rich Gold dakgalbi (리치골드 닭갈비) and water makguksu (물막국수).</p>
<ul>
<li><strong>Rich Gold dakgalbi:</strong> 17,000 won x 2 at the time of the visit</li>
<li><strong>Makguksu:</strong> 7,500 won at the time of the visit</li>
</ul>
<p>Basic side dishes were simple, and the source post mentions a self-service bar in the center of the restaurant with items such as radish wraps, salad, and other extras.</p>
{''.join(img_html[5:10])}
<h2>Rich Gold Dakgalbi: Cheese, Sweet Potato and Table Cooking</h2>
<p>The dakgalbi arrived quickly after ordering. The pan looked like a classic Chuncheon dakgalbi combination: chicken, sauce, cabbage, sweet potato, and rice cakes. Restaurant staff came by frequently to cook it, and the writer counted about seven visits to the table while it was being prepared.</p>
<p>Once the chicken was cooked, mozzarella cheese was spread around the pan and sweet potato paste was piped in a star shape. The original review gave the finished Rich Gold dakgalbi full points for its visual appeal before even discussing the taste.</p>
{''.join(img_html[10:16])}
<h2>Makguksu and Taste Impressions</h2>
<p>The makguksu order was the water-style version rather than the spicy mixed version. It came with mustard, vinegar, and sauce, but the writer added only the sauce.</p>
<p>The dakgalbi itself was described very positively. The chicken pieces were plump, and the writer’s girlfriend commented that she had not had chicken that felt this thick and full before. Even though the price felt high, the taste was good enough that the writer still considered it acceptable and said they would be willing to revisit.</p>
{''.join(img_html[16:22])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a good fit if you want Korean dakgalbi near the Jamsil and Seokchon Lake area.</li>
<li>The source post found the location a little awkward from both Jamsil Station and Seokchon Station, so check the route before going.</li>
<li>The Rich Gold dakgalbi is the visually distinctive order with mozzarella cheese and sweet potato paste.</li>
<li>Prices above are from the original visit in 2021 and should be confirmed before visiting now.</li>
<li>Current hours, parking, and floor operations were not verified in the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Biwa Byeol Dakgalbi Jamsil (비와별닭갈비 잠실직영점) left a strong impression for its Rich Gold dakgalbi, generous chicken texture, and satisfying cheese-and-sweet-potato finish. The location was not perfect for the writer, but the meal was good enough that they wanted to return and try the basic dakgalbi next time.</p>
<p><strong>Related reading:</strong> If you are comparing Korean comfort food around Seoul and Seongnam, see <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a> and <a href="https://hunystyload.blogspot.com/2026/06/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a>. For a different casual meal, you may also like <a href="https://hunystyload.blogspot.com/2026/06/kapano-ilwon-dong-review-handmade.html">Kapano Ilwon-dong Handmade Burger Review</a>.</p>
{''.join(img_html[22:])}
<p>#KoreaFood #SeoulFood #JamsilRestaurants #SongpaFood #Dakgalbi #KoreanChicken #ChuncheonDakgalbi #SeokchonLake #KoreanRestaurant #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Rich Gold dakgalbi'}
    if store_ko == '호호식당':
        blogger_title='Hoho Sikdang Hyehwa Station Review: Japanese Home-Style Meal, Salmon Don and Katsu Nabe'
        search_desc='English review of Hoho Sikdang (호호식당) near Hyehwa Station, covering the rainy-day wait, Japanese home-style meal atmosphere, salmon don, katsu nabe set, visit-time prices, and practical tips.'
        labels=['Hyehwa Restaurants','Seoul Restaurants','Japanese Food','Salmon Don','Katsu Nabe','Korea Food','호호식당']
        alts=[
            'Hoho Sikdang Hyehwa visit photo from the original Naver post',
            'Rainy-day waiting scene near Hoho Sikdang Hyehwa',
            'Small outdoor detail photographed while waiting for Hoho Sikdang',
            'Hoho Sikdang Hyehwa entrance or exterior detail',
            'Window seat and interior atmosphere at Hoho Sikdang',
            'Small Hoho Sikdang sign detail inside the restaurant',
            'Japanese home-style meal table at Hoho Sikdang Hyehwa',
            'Salmon don and katsu nabe set ordered at Hoho Sikdang',
            'Katsu nabe set with pork cutlet and shrimp tempura',
            'Salmon don rice bowl with wasabi at Hoho Sikdang',
            'Basic pickles and umeboshi-style side dishes',
            'Close-up of salmon don from the Hoho Sikdang visit',
            'Wasabi served with the salmon rice bowl',
            'Katsu nabe set from Hoho Sikdang Hyehwa',
            'Pork cutlet and shrimp tempura in the katsu nabe set',
            'Japanese-style meal setting at Hoho Sikdang',
            'Dining table detail from the Hoho Sikdang review',
            'Additional original Hoho Sikdang visit photo',
            'Additional food photo from Hoho Sikdang Hyehwa',
            'Additional restaurant atmosphere photo from Hoho Sikdang',
            'Decorative Naver sticker or original post image',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Hoho Sikdang (호호식당)</li>
<li><strong>Area:</strong> Hyehwa Station / Daehakro, Seoul, based on the source title and visit context.</li>
<li><strong>Exact address:</strong> Not included in the source post.</li>
<li><strong>Nearest subway station:</strong> Hyehwa Station is indicated by the original title, but the source post does not provide a walking time or exit number.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Hoho Sikdang (호호식당) near Hyehwa Station is a Japanese home-style restaurant reviewed after a rainy holiday lunch visit. The original Naver post focuses on the wait, the cozy seat by the window, and two ordered dishes: salmon don (사케동) and a katsu nabe set (가츠나베정식).</p>
{location_html}
{''.join(img_html[:6])}
<h2>Rainy-Day Wait Before Lunch</h2>
<p>The visit happened on a rainy holiday. The writer had searched Naver the day before for lunch ideas, found Hoho Sikdang as a Japanese home-style restaurant, and got approval from his girlfriend before going.</p>
<p>When they arrived, around five teams were already waiting. A staff member estimated about 20 minutes, but the actual wait went over 20 minutes. The post is relaxed about this: restaurant wait times are hard to predict because nobody can know exactly when seated guests will finish. The only real pressure was that the couple had booked a play after lunch.</p>
<h2>What They Ordered and Visit-Time Prices</h2>
<p>The order had already been placed while waiting, so the original post skips a full menu-board explanation and goes straight to the food. The dishes were salmon don and a katsu nabe set.</p>
<ul>
<li><strong>Katsu nabe set (가츠나베정식):</strong> 14,000 won at the time of the visit</li>
<li><strong>Salmon don / sake-don (사케동):</strong> 13,000 won at the time of the visit</li>
<li><strong>Lemon cider:</strong> 3,000 won at the time of the visit</li>
</ul>
<p>For basic side dishes, the post mentions cucumber pickles, danmuji pickled radish, and umeboshi-style plum pickle. The writer especially liked the plum pickle among the three.</p>
{''.join(img_html[6:12])}
<h2>Salmon Don and Wasabi</h2>
<p>The salmon don was served as a salmon rice bowl. The writer likes wasabi, so they added a generous amount. The post includes a small practical note: wasabi does not feel as spicy when eaten with fatty food, but it can hit hard if you chew the wasabi first before the salmon.</p>
<p>That detail came from the table experience because the writer’s girlfriend apparently got a strong wasabi kick after eating it in the wrong order.</p>
{''.join(img_html[12:16])}
<h2>Katsu Nabe Set</h2>
<p>The katsu nabe set was described as a basic version with pork cutlet and shrimp tempura. What stood out was the texture: the shrimp was plump, and the pork cutlet meat also felt thick and satisfying.</p>
<p>The review does not try to overcomplicate the dish. It reads like a straightforward, enjoyable Japanese-style lunch around Hyehwa, especially if you already like donburi and katsu nabe.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Expect a possible wait, especially around lunch; this rainy-day visit had about five teams ahead.</li>
<li>The source post recommends it strongly and says it was worth waiting for.</li>
<li>Prices above are from the 2021 source visit and should be checked again before visiting now.</li>
<li>If you have a show or theater reservation in Daehakro after the meal, leave extra time because the wait can run longer than the estimate.</li>
<li>Current address, business hours, and parking were not verified in the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Hoho Sikdang (호호식당) near Hyehwa Station left a very positive impression in the original review. The writer especially wanted to try other menu items later, and the overall conclusion was simple: if you are going to Hyehwa Station or Daehakro and want a Japanese home-style meal, this is a place worth considering.</p>
<p><strong>Related reading:</strong> If you are comparing casual Seoul meals, see <a href="https://hunystyload.blogspot.com/2026/06/kapano-ilwon-dong-review-handmade.html">Kapano Ilwon-dong Handmade Burger Review</a>. For Korean comfort food outside central Seoul, you may also like <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a> and <a href="https://hunystyload.blogspot.com/2026/06/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a>.</p>
{''.join(img_html[16:])}
<p>#KoreaFood #SeoulFood #HyehwaRestaurants #DaehakroFood #JapaneseFoodInKorea #SalmonDon #KatsuNabe #KoreanRestaurant #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'salmon don'}
    if store_ko == '롯데리아':
        blogger_title='Lotteria Jamsil Review: Awesome Burger, Double X Burger and Cheese Sticks'
        search_desc='English review of a Lotteria (롯데리아) meal in Jamsil, covering the Awesome Burger, Double X Burger set, cheese sticks, visit-time prices, and honest taste notes from the original Naver post.'
        labels=['Jamsil Restaurants','Seoul Fast Food','Burgers in Korea','Lotteria','Korea Food','롯데리아']
        alts=[
            'Lotteria Awesome Burger from the original Jamsil review',
            'Lotteria burger meal photo from the original post',
            'Double X Burger from Lotteria with patties and vegetables',
            'Lotteria cheese sticks and burger meal packaging',
            'Close-up of the Awesome Burger patty at Lotteria',
            'Double X Burger set from Lotteria',
            'Decorative Naver sticker from the original post',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Lotteria (롯데리아)</li>
<li><strong>Area:</strong> Jamsil, Seoul, based on the original title.</li>
<li><strong>Exact branch/address:</strong> Not specified in the source post.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Lotteria (롯데리아) is one of Korea’s best-known fast-food chains, and this short Jamsil-area review compares two burgers from a simple lunch order: the Awesome Burger and the Double X Burger. The source post is useful if you are curious about how the plant-based-style Awesome Burger tasted next to a meatier Double X Burger order.</p>
{location_html}
{''.join(img_html[:2])}
<h2>What Was Ordered</h2>
<p>The visit was a quick lunch at Lotteria. The writer ordered the Awesome Burger because it was introduced as a new product, and chose the Double X Burger because it looked like the heavier, meat-focused option.</p>
<ul>
<li><strong>Awesome Burger (single item):</strong> 5,600 won at the time of the visit</li>
<li><strong>Double X Burger set:</strong> 7,600 won at the time of the visit</li>
<li><strong>Cheese sticks:</strong> 2,000 won at the time of the visit</li>
</ul>
<p>These are visit-time prices from the 2021 Naver post, so current Lotteria prices may be different.</p>
{''.join(img_html[2:4])}
<h2>Awesome Burger: Plant-Based Patty Impression</h2>
<p>The Awesome Burger looked like it had a thick meat patty, but the writer noted that it was actually a meat alternative. The honest impression was that, if someone did not know it was made with alternative meat, they might simply think it was a regular burger patty.</p>
<p>That said, the review was not fully enthusiastic. The writer usually likes a smoky, fire-grilled flavor, but felt the smoke flavor in this burger was too strong. The taste reminded them a little of tteokgalbi-style grilled meat, and the conclusion was that trying it once was probably enough for their personal taste.</p>
{''.join(img_html[4:5])}
<h2>Double X Burger: The Better Pick for This Visit</h2>
<p>The Double X Burger was clearly the preferred item in this review. Unlike the Awesome Burger, the source post points out that this one uses real meat patties. The writer likes meat-heavy burgers and also enjoys eating hamburgers with ketchup, so this burger matched their taste better.</p>
<p>Even with two patties, the burger did not feel too dry because the cabbage and pickles balanced the texture. The final reaction was positive: among the two burgers, the Double X Burger was the satisfying choice.</p>
{''.join(img_html[5:])}
<h2>Practical Tips Before Ordering</h2>
<ul>
<li>If you are curious about Korean fast-food limited or new products, the Awesome Burger was interesting as a one-time comparison item in this source review.</li>
<li>If you prefer a more classic meat-heavy burger, the Double X Burger matched the writer’s taste better.</li>
<li>The smoke flavor in the Awesome Burger was described as strong, so it may not be for everyone.</li>
<li>Branch details, current prices, hours, and parking were not verified from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>This Lotteria (롯데리아) lunch review is a simple but helpful comparison: the Awesome Burger was convincing enough as an alternative-meat burger, but the smoky flavor felt too strong for the writer. The Double X Burger, with two real meat patties plus cabbage and pickles, was the item they would more comfortably recommend from this order.</p>
<p><strong>Related reading:</strong> If you are comparing casual meals in Seoul, see <a href="https://hunystyload.blogspot.com/2026/06/kapano-ilwon-dong-review-handmade.html">Kapano Ilwon-dong Handmade Burger Review</a>. For another Jamsil-area restaurant, you may also like <a href="https://hunystyload.blogspot.com/2026/06/biwa-byeol-dakgalbi-jamsil-review-rich.html">Biwa Byeol Dakgalbi Jamsil Review</a>, or for a different Seoul lunch idea, read <a href="https://hunystyload.blogspot.com/2026/06/hoho-sikdang-hyehwa-station-review.html">Hoho Sikdang Hyehwa Station Review</a>.</p>
<p>#KoreaFood #SeoulFood #JamsilFood #Lotteria #KoreanFastFood #BurgerReview #BurgersInKorea #KoreaTravelFood #FoodInKorea #SeoulFastFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Awesome Burger'}
    if store_ko == '청년다방':
        blogger_title='Cheongnyeon Dabang Moran Station Review: Instant Tteokbokki, Giant Squid and Location Tips'
        search_desc='English review of Cheongnyeon Dabang (청년다방) Moran Station branch in Seongnam, covering instant tteokbokki, Tongkeun Ojjang Tteokbokki, visit-time prices, address, map, and practical tips.'
        labels=['Seongnam Restaurants','Moran Restaurants','Tteokbokki','Korean Street Food','Korea Food','청년다방']
        map_url='https://www.google.com/maps/search/?api=1&query=37.4325764,127.1298954'
        alts=[
            'Cheongnyeon Dabang Moran Station branch exterior or entrance',
            'Naver map card for Cheongnyeon Dabang Moran Station branch',
            'Cheongnyeon Dabang menu at the Moran Station branch',
            'Instant tteokbokki table setup with induction cooker',
            'Tongkeun Ojjang Tteokbokki served in a large pan',
            'Fried squid topping on Cheongnyeon Dabang tteokbokki',
            'Tteokbokki sauce and rice cakes at Cheongnyeon Dabang',
            'Cheongnyeon Dabang tteokbokki eating tip card on the table',
            'Cider ordered with the tteokbokki meal',
            'Large portion of instant tteokbokki during the Moran visit',
            'Close-up of the tteokbokki and squid topping',
            'Cheongnyeon Dabang dining table in Moran',
            'Additional original photo from Cheongnyeon Dabang Moran',
            'Additional tteokbokki photo from the source post',
            'Additional restaurant visit photo from the source post',
            'Decorative Naver sticker from the original post',
            'Honesty Road Naver blog closing banner image',
            'Additional original Cheongnyeon Dabang visit image',
            'Additional original image from the Moran tteokbokki review'
        ]
        img_html=make_img_html(saved, alts)
        content=f"""
<p>Cheongnyeon Dabang (청년다방) Moran Station branch is an instant tteokbokki restaurant in Seongnam, very close to Moran Station Exit 2 according to the original visit. This review is based on a day when the writer suddenly wanted tteokbokki and ordered the Tongkeun Ojjang Tteokbokki (통큰오짱떡볶이), a large pan-style tteokbokki with a squid topping.</p>
<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Cheongnyeon Dabang Moran Station Branch (청년다방 모란역점)</li>
<li><strong>Address from the Naver map block:</strong> 5-1, Seongnam-daero 1148beon-gil, Jungwon-gu, Seongnam-si, Gyeonggi-do (경기도 성남시 중원구 성남대로1148번길 5-1)</li>
<li><strong>Map:</strong> <a href="{map_url}" target="_blank" rel="noopener">Open Cheongnyeon Dabang Moran Station on Google Maps</a></li>
<li><strong>Area:</strong> Moran, Seongnam.</li>
<li><strong>Nearest subway station:</strong> The source post says it is almost immediately visible from Moran Station Exit 2.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>
{static_map_card(map_url, blogger_title)}
{''.join(img_html[:4])}
<h2>What Kind of Place Is Cheongnyeon Dabang?</h2>
<p>Cheongnyeon Dabang is a familiar Korean instant tteokbokki brand. The original post explains it simply for anyone who may not know the chain: it is a place for pan-style tteokbokki cooked at the table.</p>
<p>The Moran branch felt wider than expected during this visit. The writer arrived a little before lunch, so there were no customers yet and the staff seemed to be preparing for the lunch service. Because it is an instant tteokbokki restaurant, the tables had induction cookers for heating the pan.</p>
<h2>Order and Visit-Time Prices</h2>
<p>The menu had many options, but the order for this visit was the Tongkeun Ojjang Tteokbokki and cider.</p>
<ul>
<li><strong>Tongkeun Ojjang Tteokbokki (통큰오짱떡볶이):</strong> 14,500 won at the time of the visit</li>
<li><strong>Cider:</strong> 2,000 won at the time of the visit</li>
</ul>
<p>These are prices from the 2021 source post, so current prices should be checked before visiting now.</p>
{''.join(img_html[4:9])}
<h2>Tongkeun Ojjang Tteokbokki Taste and Portion</h2>
<p>The tteokbokki looked good as soon as it arrived, and the writer’s first reaction was straightforward: it tasted good. The portion, however, felt much larger than expected. The writer thought it would be about a two-person portion, but became very full while eating.</p>
<p>The table also had Cheongnyeon Dabang eating tips. The source post recommends checking those tips before eating because they may help you enjoy the tteokbokki more.</p>
{''.join(img_html[9:14])}
<h2>Honest Review</h2>
<p>As an instant tteokbokki meal, the review was positive overall. The writer personally prefers the simpler tteokbokki from small bunsik snack shops, but still liked having instant tteokbokki once in a while.</p>
<p>The only downside mentioned was sweetness. The tteokbokki felt a little sweet, and that made it slightly tiring to keep eating after a while. Even with that point, the final recommendation was still positive.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This branch is a convenient tteokbokki option around Moran Station, especially if you are near Exit 2.</li>
<li>The Tongkeun Ojjang Tteokbokki portion may feel large, so consider your appetite before adding too many extras.</li>
<li>If you prefer less sweet tteokbokki, the sauce may feel a bit sweet based on this source review.</li>
<li>Current hours, parking, and updated prices were not verified in the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Cheongnyeon Dabang Moran Station (청년다방 모란역점) is a practical stop when you want Korean instant tteokbokki near Moran Station. The Tongkeun Ojjang Tteokbokki was tasty and generous, with the main caution being that the sauce leaned sweet and the portion was bigger than expected.</p>
<p><strong>Related reading:</strong> If you are comparing casual Seongnam-area meals, see <a href="https://hunystyload.blogspot.com/2026/06/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a> and <a href="https://hunystyload.blogspot.com/2026/06/yeongatsu-seongnam-city-hall-review.html">Yeongatsu Seongnam City Hall Review</a>. For another everyday Korean comfort-food review, read <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
{''.join(img_html[14:])}
<p>#KoreaFood #SeongnamFood #MoranRestaurants #MoranStation #Tteokbokki #KoreanStreetFood #InstantTteokbokki #CheongnyeonDabang #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Tongkeun Ojjang Tteokbokki'}
    if store_ko == '윤식당':
        blogger_title='Yoon Sikdang Moran Market Review: Yukgaejang, Price and Baek Jong-won Alley Restaurant Tips'
        search_desc='English review of Yoon Sikdang (윤식당) near Moran Market in Seongnam, covering beef yukgaejang, 6,500 won visit-time price, limited servings, break time, address, and practical waiting tips.'
        labels=['Seongnam Restaurants','Moran Restaurants','Yukgaejang','Korean Soup','Korea Food','윤식당']
        map_url=place_map_url(place) if place else 'https://www.google.com/maps/search/?api=1&query=37.4313156,127.1336574'
        alts=[
            'Yoon Sikdang restaurant exterior near Moran Market',
            'Naver map card for Yoon Sikdang in Seongnam',
            'Yoon Sikdang notice showing limited servings and break time',
            'Waiting list and entrance area at Yoon Sikdang',
            'Yukgaejang menu and 6,500 won visit-time price at Yoon Sikdang',
            'Self-service side dish and water area at Yoon Sikdang',
            'Bowl of beef yukgaejang served at Yoon Sikdang',
            'Close-up of beef yukgaejang broth and vegetables',
            'Yukgaejang meal table from the Moran visit',
            'Additional original photo from the Yoon Sikdang review',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Yoon Sikdang (윤식당)</li>
<li><strong>Area:</strong> Moran Market / Moran, Seongnam, based on the source title and visit context.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Yoon Sikdang (윤식당) is a yukgaejang restaurant near Moran Market in Seongnam, visited after the writer enjoyed another Baek Jong-won Alley Restaurant spot in the same area. The original review focuses on one main dish: beef yukgaejang priced at 6,500 won at the time of the 2021 visit.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why This Moran Restaurant Was Next on the List</h2>
<p>The writer had previously visited Milguksu, a fresh hwangtae noodle restaurant from the same Alley Restaurant area, and liked it enough to come back to Moran for a second place. This time the target was Yoon Sikdang, introduced in the source post as a yukgaejang restaurant.</p>
<p>The exterior could be slightly confusing because signs such as donkatsu, chicken soup, and dakgaejang were still visible. The source explains that the restaurant used to sell several dishes, but after Baek Jong-won’s solution it was operating with yukgaejang as the single main menu.</p>
<h2>Location and Visit-Time Operating Notes</h2>
<p>The source post says Yoon Sikdang is very close to Milguksu, roughly a three-minute walk. It also mentions another kimchi jjigae place on the way, making this small Moran area feel like a practical food stop for simple Korean meals.</p>
<ul>
<li><strong>Daily quantity noted in the source:</strong> 150 servings per day</li>
<li><strong>Break time noted in the source:</strong> 2 p.m. to 4 p.m.</li>
<li><strong>Waiting process:</strong> write your name on the list, use hand sanitizer, and wait for your turn</li>
</ul>
<p>These details are from the original 2021 visit, so current hours and serving limits should be checked before going.</p>
{''.join(img_html[3:5])}
<h2>Menu and Price: One Bowl of Yukgaejang</h2>
<p>The menu was simple during this visit: yukgaejang only. The writer liked that there was no need to think through multiple options or place a complicated order.</p>
<ul>
<li><strong>Yukgaejang (육개장):</strong> 6,500 won at the time of the visit</li>
<li><strong>Side dishes and water:</strong> self-service, according to the source post</li>
</ul>
<p>The review also includes a small waiting tip: the restaurant used a bell-like sound to call the next turn. The writer and his girlfriend did not immediately recognize what the sound meant, so first-time visitors should pay attention while waiting.</p>
{''.join(img_html[5:8])}
<h2>How the Yukgaejang Tasted</h2>
<p>The bowl looked appetizing with the oily surface expected from beef yukgaejang. The writer thought the bowl itself looked smaller than expected, but the actual portion inside was generous, with plenty of ingredients.</p>
<p>The final impression was more positive than expected because the writer normally does not love yukgaejang. The beef tasted good, the vegetables felt fresh, and the soup had the feeling of a same-day-cooked yukgaejang rather than something flat or old.</p>
<p>For spice level, the source compares it roughly to Shin Ramyun. That was a little spicy for the writer, who describes himself as weak with spicy food, but the bowl was still enjoyable enough to recommend.</p>
{''.join(img_html[8:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a focused Korean soup stop near Moran Market if you want beef yukgaejang.</li>
<li>The source visit found three teams waiting ahead, but the line moved quickly because the restaurant served one main dish.</li>
<li>If you are sensitive to spice, expect a noticeable but manageable heat level based on the source review.</li>
<li>The 6,500 won price, 150-serving limit, and 2–4 p.m. break time are visit-time details from 2021 and should be reconfirmed now.</li>
<li>Parking and nearest subway exit were not confirmed in the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Yoon Sikdang (윤식당) in Moran is a straightforward place for yukgaejang rather than a complicated dining destination. The original review is useful because it is honest: even someone who does not usually prefer yukgaejang found the beef, vegetables, portion, and fresh-cooked soup satisfying.</p>
<p><strong>Related reading:</strong> If you are exploring the same Moran food area, see <a href="https://hunystyload.blogspot.com/2026/06/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a> and <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a>. For another Seongnam comfort-food option, read <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
<p>#KoreaFood #SeongnamFood #MoranRestaurants #MoranMarket #Yukgaejang #KoreanSoup #KoreanRestaurant #FoodInKorea #BaekJongwon #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'beef yukgaejang'}
    if store_ko == '밀국수' and ('재방문' in title_ko or '다시' in body or post.get('logNo') == '222640665980'):
        blogger_title='Milguksu Moran Revisit Review: Hwangtae Noodles, Large Portion Option and Map'
        search_desc='Source-limited English revisit review of Milguksu (밀국수) in Moran, Seongnam, covering hwangtae noodles, the 1,000 won large-portion option, spicy Cheongyang chili notes, address and map.'
        labels=['Seongnam Restaurants','Moran Restaurants','Korean Noodles','Hwangtae Noodles','Korea Food','밀국수']
        alts=[
            'Milguksu restaurant or Moran-area visit photo from the 2022 revisit',
            'Bowl or table photo from the Milguksu hwangtae noodle revisit',
            'Milguksu source photo showing the hwangtae noodle visit in Moran'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Milguksu (밀국수)</li>
<li><strong>Area:</strong> Moran, Seongnam, based on the source title and hashtags.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Milguksu (밀국수) in Moran, Seongnam is a hwangtae noodle restaurant known from Baek Jong-won’s Alley Restaurant. This 2022 source post is a short revisit review, so this English version keeps the facts limited to what was actually written: the restaurant was revisited after some time, the menu was hwangtae noodles only, a large portion was available for 1,000 won extra, and the taste was still positive overall.</p>
{location_html}
{''.join(img_html[:1])}
<h2>Why This Was a Revisit</h2>
<p>The writer had been to Milguksu before and returned because they were curious whether the taste would still feel the same. The source describes it as a Moran restaurant made famous through Alley Restaurant, with the hashtags also pointing to Moran Station, Baek Jong-won, Milguksu, and hwangtae noodles.</p>
<h2>Menu and Visit-Time Price Note</h2>
<p>The extracted source text says the menu was a single item: hwangtae noodles (황태국수). One practical detail from this revisit is that a large portion option was available for an extra 1,000 won. The post does not provide the base price, current hours, or parking information, so this Blogger version does not invent those details.</p>
{''.join(img_html[1:2])}
<h2>Taste Notes From the 2022 Revisit</h2>
<p>The writer says the flavor was not very different from the previous visit, which is a useful sign of consistency. The bowl felt more spicy than expected, possibly because there seemed to be a lot of Cheongyang chili. For someone who is weak with spicy food, the broth felt fairly hot.</p>
<p>There was also a slight hwangtae-like fishy aroma in the broth, but the final impression was still positive. The source ends with the writer saying it was still a good restaurant and that they would likely visit again.</p>
{''.join(img_html[2:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Expect a focused menu centered on hwangtae noodles, based on the 2022 revisit post.</li>
<li>If you want more food, the source says a large portion was available for 1,000 won extra at the time.</li>
<li>If you are sensitive to spice, note the writer’s comment that the Cheongyang chili made the bowl feel quite spicy.</li>
<li>The source confirms the Moran / Seongnam context and Naver map block, but not parking, current hours, or current prices.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Milguksu (밀국수) remains a practical Moran stop for hwangtae noodles if you are looking for a simple Korean noodle bowl in Seongnam. Based on this short 2022 revisit, the taste stayed close to the earlier memory, with the main cautions being noticeable chili heat and a slight hwangtae aroma in the broth.</p>
<p><strong>Related reading:</strong> For more Seongnam-area meals, see <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html">Moran Dak Hanmari Seongnam Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
<p>#KoreaFood #SeongnamFood #MoranRestaurants #MoranStation #KoreanNoodles #HwangtaeNoodles #Milguksu #FoodInKorea #KoreaTravelFood #BaekJongwon</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'large portion was available for 1,000 won extra'}
    if store_ko == '밀국수':
        blogger_title='Milguksu Moran Market Review: Fresh Hwangtae Noodles in Seongnam'
        search_desc='English review of Milguksu (밀국수) near Moran Market in Seongnam, known from Baek Jong-won’s Alley Restaurant, covering fresh hwangtae noodles, geotjeori kimchi, waiting time, address, and visit tips.'
        labels=['Seongnam Restaurants','Moran Market','Korean Noodles','Hwangtae Noodles','Korea Food','밀국수']
        map_url='https://www.google.com/maps/search/?api=1&query=37.4315715,127.1346188'
        alts=['Milguksu restaurant exterior near Moran Market','Waiting line outside Milguksu in Moran, Seongnam','Milguksu menu board showing fresh hwangtae noodles','Fresh hwangtae noodles and geotjeori kimchi at Milguksu','Close-up of hwangtae broth and fresh noodles','Geotjeori kimchi served with noodles','Large pieces of dried pollack in the noodle soup','Adding Cheongyang chili to the hwangtae noodle soup','Milguksu dining room after the lunch rush','Milguksu restaurant sign and entrance','Moran Market area around Milguksu','Naver map card for Milguksu in Seongnam','Finished bowl after the Milguksu meal']
        img_html=make_img_html(saved, alts)
        content=f"""
<p>Milguksu (밀국수) is a small Korean noodle restaurant near Moran Market in Seongnam that became known after appearing on Baek Jong-won’s Alley Restaurant. The original visit was around 11 a.m., but there was already a line, and the review focuses on the restaurant’s fresh hwangtae noodles (생면 황태 국수), geotjeori kimchi, waiting time, and practical visit notes.</p>
<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Milguksu (밀국수)</li>
<li><strong>Address from the Naver map block:</strong> 14, Jeil-ro 53beon-gil, Jungwon-gu, Seongnam-si, Gyeonggi-do (경기도 성남시 중원구 제일로53번길 14)</li>
<li><strong>Map:</strong> <a href="{map_url}" target="_blank" rel="noopener">Open Milguksu on Google Maps</a></li>
<li><strong>Area:</strong> Moran Market / Moran, Seongnam.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>
{static_map_card(map_url, blogger_title)}
{''.join(img_html[:3])}
<h2>Why This Place Was on the List</h2>
<p>The visit happened after the Moran Market episode of Baek Jong-won’s Alley Restaurant. The writer usually had not chased restaurants from the show, but Moran was close enough to make a direct visit worthwhile.</p>
<p>Even at about 11 a.m., there was already a queue. The writer waited around 20 minutes, and more people continued lining up behind them, which shows how strong the TV effect was at the time of the visit.</p>
<h2>Menu: Fresh Hwangtae Noodles Only</h2>
<p>The menu was simpler than expected from the broadcast. At the time of this visit, the restaurant was serving only one main item: fresh hwangtae noodles with geotjeori kimchi. The source post explains that this was connected to Baek Jong-won’s solution to focus the menu on one dish.</p>
<p>That simple setup actually makes sense for a noodle shop. The meal is built around the broth, the fresh noodles, dried pollack, and the freshly seasoned kimchi rather than a long list of side dishes.</p>
{''.join(img_html[3:7])}
<h2>How the Noodles Tasted</h2>
<p>The reviewer did not describe it as an overwhelmingly famous-restaurant-level bowl, but still found it clearly tasty and easy to enjoy. The broth was rich, and the fresh noodles were especially memorable because they had a firm, springy texture.</p>
<p>The hwangtae, or dried pollack, came in larger pieces than expected, which was a pleasant surprise. The geotjeori kimchi was also described as very good and worked well with the mild noodle soup.</p>
<h2>Tip: Try It with Cheongyang Chili</h2>
<p>Midway through the meal, the reviewer followed the restaurant’s suggestion to add Cheongyang chili. The spicy chili made the bowl more stimulating, and the writer personally preferred the flavor after adding it.</p>
<p>The original conclusion was balanced: it is not an extreme “must-eat before you die” type of place, but it is a comfortable, non-overpowering noodle meal that many people can enjoy.</p>
{''.join(img_html[7:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Arriving early helped, but there was still a wait at around 11 a.m. during the original visit.</li>
<li>The source post mentions one main menu item at the time: fresh hwangtae noodles with geotjeori kimchi.</li>
<li>If you like a stronger flavor, try adding Cheongyang chili halfway through the bowl.</li>
<li>Current hours, prices, and wait times were not included in the source post, so confirm them before going.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Milguksu (밀국수) near Moran Market is a good Seongnam stop if you want a mild but satisfying Korean noodle bowl with springy fresh noodles, hwangtae broth, and tasty geotjeori kimchi. The review’s honest takeaway is that it was not exaggerated as a life-changing restaurant, but it was a pleasant and well-balanced bowl worth trying if you are nearby.</p>
<p><strong>Related reading:</strong> For another casual Korean restaurant review outside central Seoul, see <a href="https://hunystyload.blogspot.com/2026/06/yeongatsu-seongnam-city-hall-review.html">Yeongatsu Seongnam City Hall Review</a>. If you are comparing everyday Seoul meals, you may also like <a href="https://hunystyload.blogspot.com/2026/06/kapano-ilwon-dong-review-handmade.html">Kapano Ilwon-dong Handmade Burger Review</a>.</p>
<p>#KoreaFood #SeongnamFood #MoranMarket #KoreanNoodles #HwangtaeNoodles #Milguksu #KoreanRestaurant #FoodInKorea #KoreaTravelFood #BaekJongwon</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Fresh Hwangtae Noodles'}
    if store_ko == '장독대김치찌개':
        blogger_title='Jangdokdae Kimchi Jjigae Yatap Review: Kimchi Stew, Kimchi Jjim and Egg Fry'
        search_desc='English review of Jangdokdae Kimchi Jjigae (장독대김치찌개) in Yatap, Bundang, covering kimchi stew, kimchi jjim, side dishes, egg fry, address, map, and visit tips.'
        labels=['Bundang Restaurants','Yatap Restaurants','Kimchi Jjigae','Korean Stew','Korea Food','장독대김치찌개']
        map_url='https://www.google.com/maps/search/?api=1&query=37.4120446,127.1272966'
        alts=[
            'Honesty Road Naver blog banner image',
            'Decorative Naver sticker from the original post',
            'Jangdokdae Kimchi Jjigae restaurant exterior in Yatap',
            'Decorative Naver sticker from the original post',
            'Jangdokdae Kimchi Jjigae menu board in Yatap',
            'Kimchi jjigae and kimchi jjim menu details at Jangdokdae',
            'Basic side dishes served with kimchi stew',
            'Simple Korean side dishes on the table',
            'Eggs served for frying with kimchi jjigae',
            'Decorative Naver sticker from the original post',
            'Self-service egg fry station at the restaurant',
            'Decorative Naver sticker from the original post',
            'Frying an egg to eat with kimchi stew',
            'Decorative Naver sticker from the original post',
            'Kimchi jjigae pot served at the table',
            'Close-up of kimchi stew with rice and side dishes',
            'Kimchi stew meal at Jangdokdae Kimchi Jjigae in Yatap',
            'Decorative Naver sticker from the original post',
            'Finished kimchi jjigae meal table',
            'Jangdokdae Kimchi Jjigae Naver map card',
            'Decorative Naver sticker from the original post',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        content=f"""
<p>Jangdokdae Kimchi Jjigae (장독대김치찌개) is a casual kimchi stew restaurant in Yatap, Bundang. This review is based on a visit on a day when the writer suddenly wanted kimchi jjigae, and it covers the menu, side dishes, egg fry setup, location, and the overall impression from the original Naver post.</p>
<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Jangdokdae Kimchi Jjigae (장독대김치찌개)</li>
<li><strong>Address from the Naver map block:</strong> 105, 11, Seongnam-daero 925beon-gil, Bundang-gu, Seongnam-si, Gyeonggi-do (경기도 성남시 분당구 성남대로925번길 11 105호)</li>
<li><strong>Map:</strong> <a href="{map_url}" target="_blank" rel="noopener">Open Jangdokdae Kimchi Jjigae on Google Maps</a></li>
<li><strong>Area:</strong> Yatap, Bundang, Seongnam.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>
{static_map_card(map_url, blogger_title)}
{''.join(img_html[:5])}
<h2>A Casual Kimchi Stew Stop in Yatap</h2>
<p>The original post says this is not a place the writer visits all the time, but it is a familiar option when a kimchi jjigae craving hits. The tone is very practical: a simple neighborhood-style Korean meal rather than a special-occasion restaurant.</p>
<p>The restaurant name highlights two classic Korean comfort dishes: kimchi jjigae (김치찌개, kimchi stew) and kimchi jjim (김치찜, braised kimchi). The source post focuses mainly on the kimchi jjigae meal.</p>
<h2>Menu and Prices at the Time of Visit</h2>
<p>The post shows the menu board and describes the prices as moderate: not especially cheap, but not expensive either. Because the original post does not provide a full typed price list, current prices should be checked before visiting.</p>
<p>For search visitors, the important point is that this is the kind of place to consider when you want a straightforward kimchi stew meal in the Yatap area.</p>
{''.join(img_html[5:10])}
<h2>Side Dishes and Egg Fry</h2>
<p>The side dishes were described as just the right amount. The writer noted that too many side dishes can feel burdensome because they do not eat a large amount of banchan, so this simple setup felt comfortable.</p>
<p>One detail that stood out was the egg. The source post says kimchi jjigae with a fried egg is almost a rule, and the restaurant provided eggs to fry. At the time, egg refills were no longer unlimited because egg prices had risen, so the post says each person could have one egg.</p>
{''.join(img_html[10:15])}
<h2>How the Kimchi Jjigae Tasted</h2>
<p>The final impression was honest and simple: it was a normal, reliable kimchi jjigae. The writer did not exaggerate it as a destination restaurant, but described it as the kind of stew that is hard to fail with.</p>
<p>That is useful information for travelers or residents looking for everyday Korean food. If you are in Bundang or near Yatap and want a warm, familiar kimchi stew meal, this restaurant fits that craving.</p>
{''.join(img_html[15:20])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is best understood as a casual kimchi jjigae and kimchi jjim restaurant in Yatap.</li>
<li>The source post found the prices moderate at the time of the visit, but current prices were not verified here.</li>
<li>The egg fry setup was part of the experience, with one egg per person mentioned in the original post.</li>
<li>Parking, business hours, and nearest station access were not confirmed in the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Jangdokdae Kimchi Jjigae (장독대김치찌개) in Yatap is a good fit when you want a no-fuss Korean kimchi stew meal in Bundang. The original review’s takeaway was not flashy: it was a dependable, comfortable bowl of kimchi jjigae for a cold day or any day when kimchi stew suddenly sounds right.</p>
<p><strong>Related reading:</strong> If you are comparing practical Seongnam-area meals, see <a href="https://hunystyload.blogspot.com/2026/06/yeongatsu-seongnam-city-hall-review.html">Yeongatsu Seongnam City Hall Review</a> and <a href="https://hunystyload.blogspot.com/2026/06/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a>. For another casual meal review, you may also like <a href="https://hunystyload.blogspot.com/2026/06/kapano-ilwon-dong-review-handmade.html">Kapano Ilwon-dong Handmade Burger Review</a>.</p>
{''.join(img_html[20:])}
<p>#KoreaFood #BundangFood #YatapRestaurants #KimchiJjigae #KimchiStew #KoreanStew #KoreanRestaurant #FoodInKorea #SeongnamFood #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Jangdokdae Kimchi Jjigae'}
    if store_ko == '마시내탕수육':
        blogger_title='Masinai Tangsuyuk Daejeon Yuseong Review: Kimchi Pizza Tangsuyuk and Chadol Jjamppong'
        search_desc='English review of Masinai Tangsuyuk (마시내탕수육 본점) near Yuseong Oncheon in Daejeon, covering kimchi pizza tangsuyuk, kimchi chadol jjamppong, 2021 visit-time prices, address, and honest taste notes.'
        labels=['Daejeon Restaurants','Yuseong Restaurants','Korean Chinese Food','Tangsuyuk','Jjamppong','마시내탕수육']
        alts=[
            'Masinai Tangsuyuk main branch exterior near Yuseong Oncheon in Daejeon',
            'Masinai Tangsuyuk restaurant sign or entrance from the Daejeon visit',
            'Interior counter area at Masinai Tangsuyuk main branch',
            'Dining room or table setup at Masinai Tangsuyuk in Daejeon',
            'Kimchi chadol jjamppong served at Masinai Tangsuyuk',
            'Kimchi pizza tangsuyuk single portion at Masinai Tangsuyuk',
            'Close-up of kimchi pizza tangsuyuk with sauce and toppings',
            'Close-up of kimchi chadol jjamppong with beef brisket',
            'Tangsuyuk and jjamppong meal table during the Daejeon visit',
            'Additional original food photo from Masinai Tangsuyuk',
            'Naver map card for Masinai Tangsuyuk main branch',
            'Honesty Road Naver blog closing banner image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Masinai Tangsuyuk (마시내탕수육)</li>
<li><strong>Area:</strong> Yuseong Oncheon, Daejeon, based on the source title and body.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Masinai Tangsuyuk Main Branch (마시내탕수육 본점) is a Korean-Chinese restaurant in Daejeon that the original Naver review visited for gim-pi-tang, or kimchi pizza tangsuyuk. The visit happened during a one-day trip to Daejeon, with the restaurant chosen after the writer saw gim-pi-tang discussed on YouTube and realized the main branch was near Yuseong Oncheon Station.</p>
{location_html}
{''.join(img_html[:4])}
<h2>Why This Daejeon Stop Was Chosen</h2>
<p>The writer had personal business in Daejeon and searched heavily for places to eat. After watching an E-Star TV video where the hosts reviewed gim-pi-tang, Masinai Tangsuyuk immediately went onto the list.</p>
<p>The timing felt convenient because the writer also wanted to stay near Yuseong Oncheon for the hot spring area. The source post says Masinai Tangsuyuk Main Branch was also around Yuseong Oncheon Station, so the location matched the trip naturally.</p>
<h2>What Is Gim-Pi-Tang?</h2>
<p>Gim-pi-tang is short for kimchi pizza tangsuyuk (김치피자탕수육). For readers unfamiliar with Korean-Chinese food, tangsuyuk is sweet-and-sour fried pork, and this variation adds a kimchi-and-pizza-style twist.</p>
<p>The writer admits the idea sounded strange at first. It was not chosen because it looked safe or familiar, but because the YouTube review made it seem worth trying.</p>
{''.join(img_html[4:8])}
<h2>Order and 2021 Visit-Time Prices</h2>
<p>The meal was simple and rainy-day friendly: one spicy noodle soup and one single-person gim-pi-tang. These prices are from the original 2021 Naver post, so current prices may be different.</p>
<ul>
<li><strong>Kimchi chadol jjamppong (김치 차돌 짬뽕):</strong> 9,000 won at the time of the visit</li>
<li><strong>Single-person kimchi pizza tangsuyuk (1인 김치피자탕수육):</strong> 9,900 won at the time of the visit</li>
</ul>
<p>The single-person tangsuyuk option stood out to the writer. Tangsuyuk is often ordered in small, medium, or large sharing portions, so seeing a one-person gim-pi-tang felt convenient rather than awkward.</p>
<h2>Taste Notes: Better Than the Appearance</h2>
<p>The honest first impression was that gim-pi-tang is not a beautiful-looking dish. The source review says the visual was not especially appetizing, but the taste was good.</p>
<p>The writer personally likes ketchup-style flavors, so the kimchi pizza tangsuyuk was very satisfying for them. Their girlfriend was less enthusiastic, so this is a good dish to treat as preference-dependent: if sweet, tangy, fusion-style sauces sound fun, it may work; if not, it may divide opinions.</p>
<p>The kimchi chadol jjamppong had both better visuals and good flavor. The writer usually prefers jajangmyeon because they are weak with spicy food, but on this rainy day the jjamppong ended up being a good choice.</p>
{''.join(img_html[8:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Masinai Tangsuyuk Main Branch was near the Yuseong Oncheon area according to the source post and Naver map block.</li>
<li>Gim-pi-tang is a distinctive Daejeon-style Korean-Chinese fusion dish, but it may split opinions.</li>
<li>The one-person kimchi pizza tangsuyuk was useful for trying the dish without ordering a large shared portion.</li>
<li>The 2021 visit-time prices were 9,000 won for kimchi chadol jjamppong and 9,900 won for the single-person kimchi pizza tangsuyuk.</li>
<li>Parking, current hours, and updated prices were not verified from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Masinai Tangsuyuk (마시내탕수육) is worth considering in Daejeon if you specifically want to try kimchi pizza tangsuyuk. Based on this visit, the dish tasted better than it looked and was memorable enough that the writer wanted to eat it again, while the kimchi chadol jjamppong was a safer, tasty rainy-day choice.</p>
<p><strong>Related reading:</strong> If you are comparing distinctive Korean comfort foods, see <a href="https://hunystyload.blogspot.com/2026/07/cheongnyeon-dabang-moran-station-review.html">Cheongnyeon Dabang Moran Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html">Moran Dak Hanmari Seongnam Review</a>, and <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>.</p>
<p>#KoreaFood #DaejeonFood #YuseongRestaurants #MasinaiTangsuyuk #KimchiPizzaTangsuyuk #Tangsuyuk #Jjamppong #KoreanChineseFood #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'kimchi pizza tangsuyuk'}
    if store_ko == '불독돈까스':
        blogger_title='Bulldog Donkatsu Munjeong Station Review: Old-School Pork Cutlet, Cheese Donkatsu and Prices'
        search_desc='English review of Bulldog Donkatsu (불독돈까스) near Munjeong Station in Songpa, covering the M-State basement location, old-school pork cutlet, cheese donkatsu, set upgrade, 2021 prices, and honest visit tips.'
        labels=['Songpa Restaurants','Munjeong Restaurants','Korean Donkatsu','Pork Cutlet','Seoul Restaurants','불독돈까스']
        alts=[
            'Bulldog Donkatsu entrance or sign inside M-State near Munjeong Station',
            'Bulldog Donkatsu restaurant interior on a quiet weekend visit',
            'Menu board at Bulldog Donkatsu in Munjeong M-State',
            'Basic side dishes at Bulldog Donkatsu with danmuji, kkakdugi and soup',
            'Soup and bread set upgrade at Bulldog Donkatsu',
            'Bulldog donkatsu plate with sauce and black rice',
            'Cheese donkatsu plate at Bulldog Donkatsu Munjeong',
            'Close-up of cheese donkatsu and pork cutlet sauce',
            'Donkatsu meal table during the Munjeong Station visit',
            'Naver map card for Bulldog Donkatsu in Songpa',
            'Honesty Road Naver blog closing image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Bulldog Donkatsu (불독돈까스)</li>
<li><strong>Area:</strong> Munjeong Station / Munjeong-dong Legal Town, Songpa, based on the source post.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Transit:</strong> The source says M-State is directly connected to Munjeong Station, but the exact exit number was not provided.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Bulldog Donkatsu (불독돈까스) is an old-school Korean-style pork cutlet restaurant in the M-State building near Munjeong Station. This 2021 visit review covers how to find it in the basement, the Bulldog donkatsu and cheese donkatsu orders, the set upgrade with soup and bread, and the writer’s honest conclusion that it was decent but not quite a destination meal.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Finding Bulldog Donkatsu in M-State</h2>
<p>The original post says the restaurant is inside Munjeong-dong Legal Town, in the M-State building. Getting to M-State itself was easy because it is connected directly to Munjeong Station, but finding Bulldog Donkatsu inside the building was more difficult.</p>
<p>The practical tip from the source is to go down to the basement of M-State and follow the guide signs. The writer visited on a weekend, so the restaurant was quiet; because this area has many office workers, the post expects weekdays to feel busier.</p>
<h2>What We Ordered and 2021 Visit-Time Prices</h2>
<p>The writer and his girlfriend ordered two pork cutlet dishes. These are prices from the original 2021 visit, so current prices may be different.</p>
<ul>
<li><strong>Bulldog donkatsu (불독 돈까스):</strong> 7,900 won at the time of the visit</li>
<li><strong>Cheese donkatsu (치즈 돈까스):</strong> 9,900 won at the time of the visit</li>
<li><strong>Set upgrade:</strong> 2,000 won extra for soup and bread</li>
</ul>
<p>The basic sides were danmuji, kkakdugi, and a light soup, served individually. The writer also tried the 2,000-won set upgrade because old-school soup is one of the reasons they enjoy this style of donkatsu.</p>
{''.join(img_html[3:6])}
<h2>Food Review: Old-School Donkatsu With a Different Sauce</h2>
<p>The plates looked good, and the writer says the taste was good too. However, if you are expecting a very typical Korean gyeongyangsik-style pork cutlet sauce, the review warns that you may feel slightly disappointed because the sauce did not feel like the standard old-school donkatsu sauce.</p>
<p>The cheese donkatsu was also fine, with a reasonable amount of cheese inside. The pork cutlet and sauce were basically similar to the Bulldog donkatsu order. The rice served with the meal was black rice; the writer personally would have preferred plain white rice, but did not know whether black rice was the everyday default or only served that day.</p>
{''.join(img_html[6:9])}
<h2>Was the Set Upgrade Worth It?</h2>
<p>The set upgrade added soup and bread for 2,000 won. The writer tried it out of curiosity, but the honest advice is that both people in a party may not need to upgrade. If you do not care much about the soup, or if 2,000 won feels high for that add-on, skipping it is reasonable.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Use Munjeong Station and the connected M-State building as your landmark, then look for basement guide signs.</li>
<li>A weekend visit was quiet in the source review, while weekdays may be busier because of nearby offices.</li>
<li>The 2021 prices were 7,900 won for Bulldog donkatsu and 9,900 won for cheese donkatsu.</li>
<li>The soup-and-bread set upgrade cost 2,000 won at the time, but the writer did not think everyone needed to add it.</li>
<li>Parking, current hours, and updated prices were not confirmed from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Bulldog Donkatsu near Munjeong Station is a safe casual choice if you are already around M-State and want pork cutlet. The writer’s final take was balanced: it was not bad and did not feel like a failed meal, but it was also a little below the high expectations and not something they would travel far just to eat.</p>
<p><strong>Related reading:</strong> If you are comparing casual Seoul and Gyeonggi meals, see <a href="https://hunystyload.blogspot.com/2026/06/yeongatsu-seongnam-city-hall-review.html">Yeongatsu Seongnam City Hall Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/chimao-jamsil-jangmi-shopping-center.html">Chimao Jamsil Jangmi Shopping Center Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>.</p>
{''.join(img_html[9:])}
<p>#KoreaFood #SeoulFood #SongpaRestaurants #MunjeongRestaurants #Donkatsu #KoreanPorkCutlet #PorkCutlet #FoodInKorea #SeoulRestaurants #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Bulldog donkatsu'}
    if store_ko == '서현실비':
        blogger_title='Seohyeon Silbi Bundang Review: Ogyeopsal, Marinated Pork Galbi and Grilling Tips'
        search_desc='English review of Seohyeon Silbi (서현실비) in Bundang, Seongnam, covering ogyeopsal, king oyster mushrooms, gonjaengi jeotgal, marinated pork galbi, yeolmu noodles, address, and source-limited dining tips.'
        labels=['Bundang Restaurants','Seongnam Restaurants','Korean BBQ','Pork BBQ','Korea Food','서현실비']
        alts=[
            'Seohyeon Silbi restaurant exterior or sign in Bundang',
            'Naver map or location image for Seohyeon Silbi',
            'Seohyeon Silbi menu board from the original review',
            'Ogyeopsal pork belly order at Seohyeon Silbi',
            'Price sticker or butcher-style label for the pork order',
            'King oyster mushroom added to the pork barbecue meal',
            'Ogyeopsal and mushrooms grilling over charcoal at Seohyeon Silbi',
            'Gonjaengi jeotgal served with ogyeopsal at Seohyeon Silbi',
            'Grilled pork belly and side dishes during the Seohyeon meal',
            'Marinated pork galbi ordered after ogyeopsal',
            'Marinated pork galbi slowly grilling on residual charcoal heat',
            'Yeolmu noodles ordered as a finishing dish',
            'Final barbecue table photo from Seohyeon Silbi',
            'Additional source photo from the Seohyeon Silbi review',
            'Additional Korean BBQ meal photo from the original Naver post',
            'Additional restaurant visit photo from Seohyeon Silbi',
            'Original Naver source image from the Seohyeon Silbi post',
            'Honesty Road Naver blog closing image',
            'Decorative or closing source image from the original Naver review'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Seohyeon Silbi (서현실비)</li>
<li><strong>Area:</strong> Seohyeon, Bundang, Seongnam, based on the source title and body.</li>
<li><strong>Exact address:</strong> Not confirmed from the source extraction.</li>
<li><strong>Nearest subway station:</strong> The source identifies Seohyeon, but it does not confirm an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Seohyeon Silbi (서현실비) is a Korean pork barbecue restaurant in Seohyeon, Bundang, and the original 2021 review calls it one of the writer’s favorite places. This migrated English review focuses on the source meal: ogyeopsal, king oyster mushroom, gonjaengi jeotgal, yeolmu noodles, and marinated pork galbi cooked carefully over charcoal.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why Seohyeon Silbi Was a Favorite</h2>
<p>The source post does not spend much time building suspense. The writer says this is one of his favorite restaurants and, among the meat restaurants he had tried in Bundang, it was always at the top for him. That is a personal 2021 opinion from the original Naver review, not a universal ranking claim.</p>
<p>The tone is also very direct: “no long explanation needed, just come and eat.” For English readers, the practical value is in the order sequence and grilling tips rather than in a long menu analysis.</p>
<h2>Location and Source Map Details</h2>
<p>The Naver map block identifies the restaurant as Seohyeon Silbi (서현실비) at 14, Hwangsaeul-ro 311beon-gil, Bundang-gu, Seongnam-si, Gyeonggi-do, inside Seohyeon Leaders Building. The map block also included the phone number 031-8016-0624. The source did not verify current hours, parking, a subway exit number, or walking time.</p>
{''.join(img_html[3:6])}
<h2>First Order: Ogyeopsal and King Oyster Mushroom</h2>
<p>The writer started with a two-person order of ogyeopsal (오겹살), a thicker pork belly cut that includes the skin layer. The post explains that when the meat is ordered, the restaurant gives a sticker showing the gram weight and price, similar to what you might see at a butcher shop. The writer found that reassuring.</p>
<p>King oyster mushroom (새송이버섯) was added to the ogyeopsal order. The mushroom was so large that the writer could not simply slice it into round pieces as usual; he cut the rounds in half. His practical tip is to cut king oyster mushrooms round rather than lengthwise, because cutting them lengthwise lets too much moisture escape.</p>
{''.join(img_html[6:9])}
<h2>Gonjaengi Jeotgal With Pork Belly</h2>
<p>The source meal also included gonjaengi jeotgal (곤쟁이 젓갈), a fermented seafood condiment, with the ogyeopsal. The writer’s girlfriend was trying it for the first time but ended up eating it even better than he did. The post frames that as part of their tastes gradually becoming more similar through restaurant visits.</p>
<p>No exact ogyeopsal price is typed in the extracted text, so this Blogger version does not invent one. The source only confirms that the restaurant used weight-and-price stickers for the meat order.</p>
<h2>Finish With Yeolmu Noodles and Marinated Pork Galbi</h2>
<p>After the first meat order, the writer says the proper finish is yeolmu noodles (열무국수) and marinated pork galbi (양념돼지갈비). He jokes that anyone wondering why you would order more meat after eating meat simply needs to try it once.</p>
<p>The most useful cooking tip is for the marinated pork galbi. Because sweet marinades burn easily over strong fire, the writer orders the galbi after the ogyeopsal is already cooked. Then, when the charcoal still has residual heat, he does not change the fire. Instead, he lets the galbi cook gently while eating the ogyeopsal, so it is ready without burning the outside or overcooking the inside.</p>
{''.join(img_html[9:13])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Order sequence from the source: start with ogyeopsal, add king oyster mushroom, then finish with yeolmu noodles and marinated pork galbi.</li>
<li>Try gonjaengi jeotgal with the pork belly if you enjoy fermented seafood condiments.</li>
<li>For marinated pork galbi, the writer recommends using residual charcoal heat instead of a strong new fire.</li>
<li>The source says the restaurant can require waiting if you arrive a little late.</li>
<li>Current prices, business hours, parking, and exact public-transit walking details were not verified from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Seohyeon Silbi (서현실비) is presented in the original review as a favorite Bundang Korean BBQ restaurant rather than a one-time discovery. The key reasons are simple: satisfying ogyeopsal, a memorable mushroom-and-jeotgal setup, a smart marinated-galbi grilling method, and a final meal pattern that made the writer and his girlfriend keep eating even when full.</p>
<p><strong>Related reading:</strong> If you are comparing Seongnam and Bundang restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/the-picnic-pangyo-review-brown-rice.html">The Picnic Pangyo Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/barun-sushi-pangyo-review-baekhyeon.html">Barun Sushi Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html">Moran Dak Hanmari Seongnam Review</a>.</p>
{''.join(img_html[13:])}
<p>#KoreaFood #BundangRestaurants #SeongnamFood #KoreanBBQ #PorkBBQ #Ogyeopsal #SeohyeonRestaurants #FoodInKorea #KoreaTravelFood #KoreanRestaurant</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'Ogyeopsal'}
    if store_ko == '육회에꼬치다':
        blogger_title='Yukhoe-e Kkochida Songridan-gil Review: Beef Tartare, Skewers and Yukhoe Mulhoe'
        search_desc='English review of Yukhoe-e Kkochida (육회에꼬치다) near Songpa Naru Station and Songridan-gil, covering beef sashimi, salmon sashimi, chicken and heart skewers, yukhoe, yukhoe mulhoe, location, and source-limited price notes.'
        labels=['Songpa Restaurants','Songridan-gil Restaurants','Seoul Restaurants','Yukhoe','Korean Beef Tartare','육회에꼬치다']
        alts=[
            'Yukhoe-e Kkochida exterior or sign in Songridan-gil, Songpa',
            'Restaurant entrance or table setup at Yukhoe-e Kkochida',
            'Chicken scallion skewer and heart skewer at Yukhoe-e Kkochida',
            'Grilled salmon tail served as a complimentary dish',
            'Yukhoe beef tartare at Yukhoe-e Kkochida in Songpa',
            'Yukhoe mulhoe ordered on a warm day in Songpa',
            'Additional source photo from the Yukhoe-e Kkochida visit',
            'Naver map card for Yukhoe-e Kkochida in Songpa',
            'Honesty Road Naver blog closing image'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Yukhoe-e Kkochida (육회에꼬치다)</li>
<li><strong>Area:</strong> Songpa / Songridan-gil, based on the source post.</li>
<li><strong>Transit:</strong> The source says it is easy to find after coming out of Songpa Naru Station and entering Songridan-gil, but it does not give an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Yukhoe-e Kkochida (육회에꼬치다) is a Songpa / Songridan-gil spot for yukhoe, raw beef sashimi, salmon sashimi, and skewers. This review is migrated from a 2021 visit where the writer returned after finding the restaurant closed on a previous Sunday, then visited on a Saturday with his girlfriend and another couple.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Why We Went Back for Yukhoe</h2>
<p>The original post starts with a simple craving: the writer wanted yukhoe and had tried to visit the previous week. That first attempt failed because the restaurant was closed on Sunday, so the group went back on Saturday instead.</p>
<p>The sign looked polished enough to feel like a franchise, but the writer thought it seemed more like an individual shop. The source also explains the restaurant name: it is not just “hooked on yukhoe” but “kkochida,” because the place also sells skewers.</p>
<h2>Songridan-gil Access Notes</h2>
<p>The source text says to come out of Songpa Naru Station and enter Songridan-gil, where the restaurant is easy to find. The Naver map block identifies Yukhoe-e Kkochida at 52, Olympic-ro 32-gil, Songpa-gu, Seoul, 1F units 101 and 102. The exact station exit, walking time, parking, and current business hours were not verified in the source.</p>
{''.join(img_html[3:5])}
<h2>What We Ordered</h2>
<p>The first order was beef sashimi (육사시미) and salmon sashimi (연어사시미), but the writer says the photos were missed because the table was busy. After that, the group ordered chicken scallion skewers and heart skewers, partly because his girlfriend likes heart skewers and partly because chicken scallion skewers feel like a basic choice for skewer restaurants.</p>
<p>A grilled salmon tail was served as a complimentary item. As the group still needed more food, they added yukhoe. The writer jokes that with four people at the table, one menu per person is simply good manners.</p>
{''.join(img_html[5:7])}
<h2>Yukhoe Mulhoe and Price Note</h2>
<p>Because the day felt warm, the group also ordered yukhoe mulhoe (육회 물회). The source says this item was not on the main menu board but was noticed on a paper note in the corner. The writer remembered the price as possibly 25,000 won and felt it was reasonable, but this is preserved only as a 2021 source-memory note, not a confirmed current price.</p>
<h2>Honest Taste Review</h2>
<p>The writer personally preferred meat over fish, so the beef sashimi stood out more than the salmon sashimi. The beef sashimi was described as chewy and tasty, while his girlfriend preferred the salmon sashimi, making it a clear preference difference.</p>
<p>The yukhoe was the highlight. Even though it looked like yukhoe you might see at many restaurants, the seasoning had a savory pull that made it especially enjoyable. For the yukhoe mulhoe, the source conclusion was direct: on a hot summer day, just order it from the start.</p>
{''.join(img_html[7:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Check opening days before going; the writer’s first Sunday attempt failed because the restaurant was closed.</li>
<li>The source access cue is Songpa Naru Station toward Songridan-gil, but the exact exit and walking time were not provided.</li>
<li>The meal covered beef sashimi, salmon sashimi, chicken scallion skewers, heart skewers, yukhoe, and yukhoe mulhoe.</li>
<li>The yukhoe mulhoe was found from a side paper note, not the main menu board in the source post.</li>
<li>Parking, current hours, and updated prices were not confirmed from the source post.</li>
</ul>
<h2>Final Thoughts</h2>
<p>Yukhoe-e Kkochida (육회에꼬치다) worked well as a Songridan-gil group meal when the goal was raw beef, salmon, skewers, and a cool yukhoe mulhoe. The original review’s strongest recommendation is the yukhoe itself, followed by the summer-friendly yukhoe mulhoe when the weather is hot.</p>
<p><strong>Related reading:</strong> If you are exploring more Songpa and Jamsil restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/mokkodie-songpa-review-instant.html">Mokkodie Songpa Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/pizza-never-sleeps-songridan-gil-jamsil.html">Pizza Never Sleeps Songridan-gil Jamsil Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/chimao-jamsil-jangmi-shopping-center.html">Chimao Jamsil Jangmi Shopping Center Review</a>.</p>
<p>#KoreaFood #SeoulFood #SongpaRestaurants #SongridanGil #Yukhoe #KoreanBeefTartare #KoreanSkewers #FoodInKorea #SeoulRestaurants #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'yukhoe mulhoe'}
    if store_ko == '강민주의들밥':
        blogger_title='Kang Min-ju-ui Deulbap Gwangju Review: Korean Set Meal, Jeyuk, Cockles and Grilled Mackerel'
        search_desc='English review of Kang Min-ju-ui Deulbap (강민주의들밥) in Gwangju, Gyeonggi-do, based on a 2022 birthday family meal with jeyuk, cockles, grilled mackerel, parking-by-car access notes, break time, address and map.'
        labels=['Gwangju Restaurants','Gyeonggi-do Restaurants','Korean Set Meal','Korean Restaurant','Jeyuk Bokkeum','강민주의들밥','한식당']
        alts=[
            'Kang Min-ju-ui Deulbap exterior or entrance in Gwangju, Gyeonggi-do',
            'Restaurant approach or sign at Kang Min-ju-ui Deulbap',
            'Basic table setting with plates and paper cups at Kang Min-ju-ui Deulbap',
            'Korean side dishes covering the table before the grilled mackerel arrives',
            'Jeyuk spicy pork order with smoky flavor at Kang Min-ju-ui Deulbap',
            'Cockles served for mixing with rice at Kang Min-ju-ui Deulbap',
            'Grilled mackerel with generous flesh from the family meal',
            'Additional Korean meal photo from Kang Min-ju-ui Deulbap'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Kang Min-ju-ui Deulbap (강민주의들밥)</li>
<li><strong>Area:</strong> Gwangju, Gyeonggi-do, based on the source title and hashtags.</li>
<li><strong>Access:</strong> The source says the location is awkward without a car and easy to pass even by car, so using navigation was recommended.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
</ul>'''
        content=f"""
<p>Kang Min-ju-ui Deulbap (강민주의들밥) is a Korean restaurant in Gwangju, Gyeonggi-do, reviewed from a 2022 birthday family meal. The source visit focused on a generous Korean table with jeyuk spicy pork, cockles, grilled mackerel, and many side dishes, with practical notes that this is a better destination by car than by public transit.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Visit Context: A Birthday Family Meal</h2>
<p>The writer had visited Kang Min-ju-ui Deulbap once before while working outside the office. For this post, he returned for his birthday with family and “future family,” which makes the review useful as a family-meal note rather than just a quick solo lunch.</p>
<p>Because he was the only person in the group who had been there before, he had talked up the restaurant a lot before the visit. His honest question going in was whether everyone else would enjoy it as much as he had.</p>
<h2>Access and Timing Tips</h2>
<p>The original post describes the location as awkward: difficult without a car, and still easy to miss even when driving. The practical advice from the source is simple—enter the restaurant in your navigation app before going.</p>
<p>The group arrived around 4:50 p.m., close to the end of break time. The source says break time was from 4:00 p.m. to 5:00 p.m. at the time of the 2022 visit, so visitors should check current hours before making the trip.</p>
{''.join(img_html[3:4])}
<h2>What We Ordered for Four People</h2>
<ul>
<li><strong>Jeyuk spicy pork (제육):</strong> 2 portions.</li>
<li><strong>Cockles (꼬막):</strong> 1 portion, served in a style that looked good for mixing with rice.</li>
<li><strong>Grilled mackerel (고등어):</strong> 1 portion.</li>
</ul>
<p>The table started with three plates and paper cups as the basic setting. Once the side dishes came out, there were so many that the writer said they did not all fit into one camera frame.</p>
{''.join(img_html[4:])}
<h2>Taste Notes From the Source</h2>
<p>The jeyuk was the standout dish for the writer. He described it as tender pork with a smoky flavor and said it was something you should order if you visit this restaurant.</p>
<p>The cockles were also good, especially because they looked suited for mixing with rice, but the jeyuk was so strong that the cockles felt slightly overshadowed. The grilled mackerel was another clear success: it was one whole fish with plenty of meat, and the writer was very satisfied with it.</p>
<h2>Price and Value Impression</h2>
<p>The extracted source text does not include exact prices. The writer’s value impression, however, is useful: for a Korean restaurant it did not feel cheap, but it also did not feel expensive because the taste and quality were better than expected.</p>
<h2>Who This Restaurant Fits</h2>
<ul>
<li>Family meals, especially when you want a proper Korean table with multiple dishes.</li>
<li>Friends or couples who are intentionally looking for a Korean restaurant near Gwangju, Gyeonggi-do.</li>
<li>Drivers who can use navigation; the source does not recommend this as an easy car-free stop.</li>
<li>People choosing between jeyuk, cockles, and grilled fish—the source’s strongest recommendation is the jeyuk.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean comfort-food restaurants around Seongnam and Gyeonggi-do, see <a href="https://hunystyload.blogspot.com/2026/07/yoon-sikdang-moran-market-review.html">Yoon Sikdang Moran Market Yukgaejang Review</a>, <a href="https://hunystyload.blogspot.com/2026/06/jangdokdae-kimchi-jjigae-yatap-review.html">Jangdokdae Kimchi Jjigae Yatap Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/pyeonggaok-bundang-review-pyeongyang.html">Pyeonggaok Bundang Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Kang Min-ju-ui Deulbap (강민주의들밥) came across as a memorable Korean restaurant for a birthday family meal near Gwangju, Gyeonggi-do. Based only on the source visit, the key reasons to go are the smoky jeyuk, the full table of side dishes, the satisfying grilled mackerel, and the feeling that the meal quality justified the price level.</p>
<p>#KoreaFood #GyeonggiFood #GwangjuRestaurants #KoreanRestaurant #KoreanSetMeal #JeyukBokkeum #KoreanMackerel #Cockles #FoodInKorea #KoreaTravelFood #FamilyMealKorea</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'smoky jeyuk'}
    if store_ko == '도쿄스테이크':
        blogger_title='Tokyo Steak Seohyeon Station Review: Couple Set, Steak, Cream Pasta and Date Tips'
        search_desc='English review of Tokyo Steak Seohyeon Station (도쿄스테이크 서현역점) in Bundang, Seongnam, based on a 2022 dinner date covering the couple set, steak, cream pasta, shrimp tempura salad, address and map.'
        labels=['Bundang Restaurants','Seongnam Restaurants','Seohyeon Restaurants','Steak in Korea','Date Restaurants','도쿄스테이크','Tokyo Steak']
        alts=[
            'Tokyo Steak Seohyeon Station exterior or restaurant sign in Bundang',
            'Two-person set meal table at Tokyo Steak Seohyeon Station',
            'Shrimp tempura salad from the Tokyo Steak couple set',
            'Cream pasta served with wasabi at Tokyo Steak Seohyeon',
            'Steak from the couple set at Tokyo Steak Seohyeon Station'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Tokyo Steak (도쿄스테이크)</li>
<li><strong>Area:</strong> Seohyeon Station, Bundang, Seongnam, based on the source title and body.</li>
<li><strong>Floor:</strong> The source says the restaurant was on the second floor.</li>
<li><strong>Nearest subway station:</strong> The source visit started from Seohyeon Station, but it does not confirm an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Tokyo Steak Seohyeon Station (도쿄스테이크 서현역점) is a casual steak-and-pasta restaurant in Bundang, Seongnam. This English migration is based on a 2022 birthday dinner date after work, where the writer visited with his girlfriend and ordered a two-person set with steak, pasta, salad, and a cider.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: A Birthday Dinner Date After Work</h2>
<p>The original post says the writer headed to Seohyeon Station after work with his girlfriend for a birthday dinner. The restaurant was remembered as being on the second floor, around a Burger King building or a nearby building, but the reliable extracted location is the Naver map block for Tokyo Steak Seohyeon Station.</p>
<p>The source does not provide current business hours, parking, or a detailed subway-exit route, so this Blogger version keeps those details unconfirmed rather than guessing.</p>
<h2>Location and Map Details</h2>
<p>The Naver map block identifies the restaurant as Tokyo Steak Seohyeon Station (도쿄스테이크 서현역점) at 19, Bundang-ro 53beon-gil, Bundang-gu, Seongnam-si, Gyeonggi-do, Piaza Coco Building, 2F unit 202. The source map block also included the phone number 0507-1383-2828.</p>
{''.join(img_html[2:3])}
<h2>What We Ordered</h2>
<ul>
<li><strong>Two-person set:</strong> steak, pasta, and salad.</li>
<li><strong>Pasta choice:</strong> the set allowed the pasta to be selected; the writer chose a cream pasta but did not remember the exact menu name.</li>
<li><strong>Drink:</strong> cider was added to the set.</li>
</ul>
<p>The writer noted that the set price felt affordable at the time, but the extracted text does not include the exact price. To avoid inventing numbers, this review preserves only the value impression from the source.</p>
{''.join(img_html[3:])}
<h2>Food Review: Salad, Cream Pasta and Steak</h2>
<p>The shrimp tempura salad was a mixed result. The salad itself tasted fine, but the shrimp tempura felt overcooked to the writer: darker than expected, very crisp, and a little hard.</p>
<p>The cream pasta worked better. Even though the exact menu name was not remembered, the noodle texture was good and the creaminess felt properly thick without being excessive.</p>
<p>The steak also left a positive impression. The source describes the meat as cooked to a suitable doneness and soft enough to enjoy. A memorable detail was the wasabi: both the pasta and the steak came with wasabi, which the writer personally liked.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This source visit fits a casual couple/date meal near Seohyeon Station rather than a formal steakhouse dinner.</li>
<li>The two-person set included steak, pasta, and salad, with pasta selection available at the time.</li>
<li>If you like wasabi with Western-style dishes, the source visit found it on both the pasta and steak.</li>
<li>Current prices, business hours, parking, and exact station-exit walking time were not verified from the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Bundang and Seongnam date restaurants, see <a href="https://hunystyload.blogspot.com/2026/07/seohyeon-silbi-bundang-review-ogyeopsal.html">Seohyeon Silbi Bundang Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/the-picnic-pangyo-review-brown-rice.html">The Picnic Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/barun-sushi-pangyo-review-baekhyeon.html">Barun Sushi Pangyo Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Tokyo Steak Seohyeon Station (도쿄스테이크 서현역점) came across in the source post as an easy, affordable-feeling dinner-date option around Seohyeon Station. The strongest points were the soft steak, decent cream pasta, and wasabi pairing, while the shrimp tempura salad was less successful because the tempura felt overcooked.</p>
<p>#KoreaFood #BundangRestaurants #SeohyeonRestaurants #SeongnamFood #SteakInKorea #PastaInKorea #DateRestaurant #TokyoSteak #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'soft steak'}
    if store_ko == '어글리스토브':
        blogger_title='Ugly Stove Pangyo Review: Value Pasta, Steak Set and La Street Location'
        search_desc='English review of Ugly Stove Pangyo La Street (어글리스토브 판교라스트리트점), based on a 2022 after-work date visit covering the Ugly Set, ricotta salad, carbonara, hanger steak and chicken steak, address and map.'
        labels=['Pangyo Restaurants','Bundang Restaurants','Seongnam Restaurants','Pasta in Korea','Steak in Korea','Date Restaurants','어글리스토브']
        alts=[
            'Ugly Stove Pangyo La Street exterior or menu sign from the original visit',
            'Set menu board at Ugly Stove Pangyo La Street',
            'Single menu board at Ugly Stove Pangyo with pasta and steak options',
            'Ricotta salad with yuzu dressing at Ugly Stove Pangyo',
            'Bread and ricotta salad from the Ugly Set at Ugly Stove',
            'Carbonara pasta from Ugly Stove Pangyo with a creamy texture',
            'Hanger steak and chicken steak plate at Ugly Stove Pangyo',
            'Close-up of steak sauce and cheese-topped meat at Ugly Stove',
            'Open kitchen and seating view at Ugly Stove Pangyo La Street',
            'Additional restaurant interior or table photo from Ugly Stove Pangyo'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Ugly Stove (어글리스토브)</li>
<li><strong>Area:</strong> Pangyo, Bundang, Seongnam, based on the source title and hashtags.</li>
<li><strong>Floor:</strong> The source says it was on the second floor of La Street building 2.</li>
<li><strong>Nearest subway station:</strong> The source hashtags mention Pangyo Station, but no exit number or walking time was verified.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Ugly Stove Pangyo La Street (어글리스토브 판교라스트리트점) is a casual pasta-and-steak restaurant in Pangyo, Bundang. This English migration is based on a 2022 after-work date visit where the writer went with his girlfriend because he was craving thick, creamy pasta and wanted a reasonably priced steak-and-pasta meal.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Visit Context: After Work Pasta and Steak in Pangyo</h2>
<p>The writer visited after work with his girlfriend on a day when he suddenly wanted pasta. He searched for a place where he could get a creamy, thick-style pasta, found Ugly Stove in Pangyo, and decided to go.</p>
<p>The original post says the restaurant was in La Street building 2, on the second floor. The Naver map block identifies the branch as Ugly Stove Pangyo La Street at 145, Pangyoyeok-ro, Bundang-gu, Seongnam-si, Gyeonggi-do, La Street 2-dong, 2F, with phone number 031-706-8459.</p>
{''.join(img_html[3:5])}
<h2>Menu and Value Impression</h2>
<p>The writer photographed the menu boards outside: one side for set menus and another for single items. The exact menu prices were not typed in the extracted source text, so this migration does not add numbers, but the source impression was clear: for pasta and steak, the price range felt not too burdensome.</p>
<p>The table ordered the <strong>Ugly Set (어글리세트)</strong>. Based on the source post, the meal included ricotta salad, carbonara, and a hanger steak and chicken steak plate.</p>
{''.join(img_html[5:7])}
<h2>Ricotta Salad and Carbonara</h2>
<p>The meal started with ricotta salad. The writer noticed a generous amount of ricotta cheese and a yuzu-style dressing. His recommended way to eat it was simple: pour the dressing over the salad and put it on the bread.</p>
<p>The second dish was carbonara. At first glance, it looked a little thin, so the writer worried it might not have the thick texture he wanted. After tasting it, though, the impression changed: the pasta was creamier and thicker than it first appeared.</p>
{''.join(img_html[7:])}
<h2>Hanger Steak and Chicken Steak</h2>
<p>The final dish was hanger steak and chicken steak. Because the single steak item also looked affordable for steak, the writer wondered whether it would actually taste good. The answer from the source was positive: the sauce was tasty, the meat was cooked well, and the texture was soft.</p>
<p>A memorable detail was the sauce. The writer guessed there might be blueberry or another fruit note in it because it had a pleasant fruity aroma. He also liked the deeper flavor when eating the meat with cheese on top.</p>
<h2>Atmosphere and Practical Notes</h2>
<ul>
<li>The source says the restaurant had an open kitchen, so diners could see some of the cooking.</li>
<li>Water and pickles were self-service during the visit.</li>
<li>The dining space did not feel too small, and there were more seats behind the writer’s table.</li>
<li>The source does not verify current prices, opening hours, parking, or exact station-exit walking time.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Pangyo and Bundang date restaurants, see <a href="https://hunystyload.blogspot.com/2026/08/tokyo-steak-seohyeon-station-review.html">Tokyo Steak Seohyeon Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/the-picnic-pangyo-review-brown-rice.html">The Picnic Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/barun-sushi-pangyo-review-baekhyeon.html">Barun Sushi Pangyo Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Ugly Stove Pangyo La Street (어글리스토브 판교라스트리트점) comes across as a practical Pangyo option for a casual date meal when you want pasta, steak, and a set-menu format without feeling too much price pressure. Based on this source visit, the strongest points were the ricotta salad with yuzu dressing, the surprisingly thick carbonara, the soft steak, and the open-kitchen atmosphere.</p>
<p>#KoreaFood #PangyoRestaurants #BundangRestaurants #SeongnamFood #PastaInKorea #SteakInKorea #UglyStove #DateRestaurant #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'surprisingly thick carbonara'}
    if store_ko == '칭하이':
        blogger_title='Qinghai Moran Station Review: Injeolmi Tangsuyuk, Jajangmyeon and Chadol Jjamppong'
        search_desc='English review of Qinghai (칭하이), a Chinese restaurant near Moran Station in Seongnam, based on a 2022 Naver revisit covering mini injeolmi tangsuyuk, jajangmyeon, chadol jjamppong, address, phone and map.'
        labels=['Moran Restaurants','Seongnam Restaurants','Chinese Food in Korea','Tangsuyuk','Jajangmyeon','Jjamppong','칭하이']
        alts=[
            'Qinghai Chinese restaurant exterior or sign near Moran Station in Seongnam',
            'Qinghai restaurant entrance or table view from the Moran visit',
            'Basic side dishes at Qinghai Chinese restaurant in Moran',
            'Mini injeolmi tangsuyuk with sauce and soybean powder at Qinghai',
            'Crispy tangsuyuk or guobaorou-style pork served at Qinghai',
            'Jajangmyeon noodles at Qinghai Moran Station',
            'Close-up of jajangmyeon sauce and noodles from Qinghai',
            'Chadol jjamppong with beef brisket and seafood aroma at Qinghai',
            'Additional Chinese restaurant dish photo from Qinghai in Moran',
            'Qinghai menu or table photo from the original Naver visit',
            'Naver map or closing source image for Qinghai Moran Station'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Qinghai (칭하이)</li>
<li><strong>Area:</strong> Moran Station, Seongnam, based on the source title and hashtags.</li>
<li><strong>Nearest station:</strong> The source says it is easy to see when you go to Moran Station, but it does not confirm an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Qinghai (칭하이) is a Chinese restaurant near Moran Station in Seongnam. This English migration is based on a 2022 revisit with the writer’s girlfriend, focusing on mini injeolmi tangsuyuk, classic jajangmyeon, and chadol jjamppong rather than adding unverified current details.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Visit Context: Returning to a Moran Chinese Restaurant</h2>
<p>The writer visited Qinghai because he was craving Chinese food and had already eaten there once before. On the earlier visit, he tried iron-plate jajang and pork loin tangsuyuk; this time, he wanted to order different dishes.</p>
<p>The source notes that Qinghai had appeared on Korean TV programs including Running Man, Morning Wide, and Live Info Show. This Blogger version keeps that as a source note only and does not use it as a current ranking or guarantee.</p>
<h2>Location and Access Notes</h2>
<p>The Naver map block identifies Qinghai (칭하이) at 1149, Seongnam-daero, Jungwon-gu, Seongnam-si, Gyeonggi-do, on the second floor. The source also says the restaurant is easy to spot when you go to Moran Station, but it does not provide a verified station exit or walking time.</p>
{''.join(img_html[3:5])}
<h2>Mini Injeolmi Tangsuyuk</h2>
<p>The writer remembered enjoying the tangsuyuk on the previous visit, so he wanted to try the famous injeolmi tangsuyuk this time. The full dish seemed to be around 20,000 won in the writer’s memory, so he hesitated a little, then chose the mini injeolmi tangsuyuk available on the table.</p>
<p>The mini tangsuyuk arrived before the meal dishes, just as tangsuyuk often does at Korean Chinese restaurants. The sauce and injeolmi-style soybean powder worked surprisingly well together. The texture felt closer to guobaorou (꿔바로우) than to a standard Korean tangsuyuk, and the writer’s reaction was clearly positive.</p>
{''.join(img_html[5:8])}
<h2>Jajangmyeon and Chadol Jjamppong</h2>
<p>For a classic Chinese restaurant order, the writer also had jajangmyeon, one of his favorite foods. The taste was described as steady and familiar, with noodles that looked slightly starch-colored in the source note.</p>
<p>His girlfriend ordered chadol jjamppong. The writer usually likes chadol jjamppong because beef-brisket oil can make the broth taste deep and heavy, but this bowl leaned more toward a seafood jjamppong impression because the mussel aroma was strong. That made it less ideal for his personal preference, although he still concluded that nothing here tasted bad.</p>
{''.join(img_html[8:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>The source visit fits a casual date meal or Chinese-food craving near Moran Station.</li>
<li>If you are curious about injeolmi tangsuyuk but do not want the full portion, the source found a mini version during the 2022 visit.</li>
<li>The writer’s best reaction was to the injeolmi tangsuyuk, while the chadol jjamppong felt more seafood-forward than expected.</li>
<li>Current prices, opening hours, parking, and exact subway-exit walking details were not verified from the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Moran and Seongnam meals, see <a href="https://hunystyload.blogspot.com/2026/08/milguksu-moran-market-review-fresh.html">Milguksu Moran Market Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/cafe-jeongsun-moran-review-coffee-rice.html">Cafe Jeongsun Moran Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html">Moran Dak Hanmari Seongnam Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Qinghai (칭하이) comes across as a reliable Moran Station Chinese restaurant when you want familiar Korean-Chinese dishes with a memorable tangsuyuk option. Based on this source visit, the mini injeolmi tangsuyuk was the highlight, the jajangmyeon was safely satisfying, and the chadol jjamppong was decent but more seafood-leaning than the writer personally hoped.</p>
<p>#KoreaFood #SeongnamFood #MoranRestaurants #MoranStation #ChineseFoodInKorea #Tangsuyuk #Jajangmyeon #Jjamppong #KoreanChineseFood #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'injeolmi tangsuyuk'}
    if store_ko == '돈까스의집':
        blogger_title='Donkkaseuui Jip Jamsil Review: Old-School Korean Donkatsu, Set Menu Prices and Bus Access'
        search_desc='English review of Donkkaseuui Jip (돈까스의집) in Songpa/Jamsil, based on a 2023 Naver visit covering old-school Korean donkatsu, 11,000 won donkatsu, 12,000 won set menu, soup, address and map.'
        labels=['Jamsil Restaurants','Songpa Restaurants','Seoul Restaurants','Korean Donkatsu','Pork Cutlet','돈까스의집','경양식돈까스']
        alts=[
            'Donkkaseuui Jip exterior or sign in Songpa near Jamsil',
            'Operating hours sign at Donkkaseuui Jip showing 11:30 to 22:00 from the source visit',
            'Old-school Korean donkatsu restaurant table setting at Donkkaseuui Jip',
            'Pre-meal cream soup served before donkatsu at Donkkaseuui Jip',
            'Regular donkatsu plate at Donkkaseuui Jip in Songpa',
            'Close-up of thick Korean-style pork cutlet at Donkkaseuui Jip',
            'Set menu plate with donkatsu, hamburg steak and fish cutlet at Donkkaseuui Jip',
            'Fried egg on the set menu at Donkkaseuui Jip',
            'Rice served with the old-school donkatsu meal',
            'Additional original Naver source photo from Donkkaseuui Jip',
            'Naver map or closing source image for Donkkaseuui Jip in Songpa'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Donkkaseuui Jip (돈까스의집)</li>
<li><strong>Area:</strong> Jamsil / Songpa, Seoul, based on the source title and Naver map block.</li>
<li><strong>Transit:</strong> The source says the writer took a bus from Jamsil Station because the restaurant was a little far from the station. No exact route, exit, or walking time was confirmed.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Donkkaseuui Jip (돈까스의집) is an old-school Korean-style donkatsu restaurant in Songpa, near the Jamsil area. This English migration is based on a 2023 date lunch visit: the writer and his girlfriend looked for somewhere to eat around Jamsil, took a bus from Jamsil Station, and ordered the regular donkatsu plus the set menu.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Visit Context: Looking for Lunch Around Jamsil</h2>
<p>The original Naver post says the writer was spending time in Jamsil with his girlfriend and searched for a lunch spot. They chose Donkkaseuui Jip (돈까스의집), then reached it by bus from Jamsil Station.</p>
<p>The source adds an important access note: it was a little far from the station, so the writer recommends using directions rather than assuming it is right next to Jamsil Station. The extracted post does not provide a specific bus number, station exit, walking time, or parking information.</p>
<h2>Hours, Address and Map From the Source</h2>
<p>The source text lists operating hours as <strong>11:30–22:00</strong>. The Naver map block identifies Donkkaseuui Jip at <strong>100, Samjeon-ro, Songpa-gu, Seoul, 1F</strong>, with phone number <strong>02-413-5182</strong>. Current holidays, break time, parking, and updated menu prices were not independently verified here, so this post preserves only the source facts.</p>
{''.join(img_html[3:5])}
<h2>What We Ordered and Visit-Time Prices</h2>
<ul>
<li><strong>Regular donkatsu (돈가스):</strong> 11,000 won during the source visit.</li>
<li><strong>Set menu / jeongsik (정식):</strong> 12,000 won during the source visit.</li>
<li><strong>Rice or bread choice:</strong> the source says diners could choose rice or bread when ordering.</li>
</ul>
<p>The writer accidentally ordered rice for both meals. His practical lesson for next time was to ask for one rice and one bread, which would make the meal more balanced if two people are sharing.</p>
{''.join(img_html[5:8])}
<h2>Old-School Soup and Korean-Style Donkatsu</h2>
<p>Before the main plates, the restaurant served soup. The writer describes it as exactly the kind of nostalgic cream soup people remember from old Korean donkatsu restaurants, the type often served before a family-style Western meal in Korea.</p>
<p>The regular donkatsu was thicker than a thin cutlet, and the writer liked the bouncy meat texture. He clearly says that he personally prefers this old-school Korean style over Japanese-style tonkatsu, so this restaurant fit his taste well.</p>
<h2>Set Menu: Donkatsu, Hamburg Steak, Fish Cutlet and Fried Egg</h2>
<p>The set menu included a little of everything: one piece of donkatsu, one hamburg steak, one fish cutlet, and a fried egg. The fried egg was a small detail, but the writer liked it and called it a thoughtful touch.</p>
<p>He did not go in with huge expectations, but while writing the original post he found that the restaurant had appeared on <em>Omniscient Interfering View</em> (전지적 참견 시점 / 전참시). This Blogger version keeps that as a source note only and does not use it as a current ranking or guarantee.</p>
{''.join(img_html[8:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>The source visit fits an old-school Korean donkatsu lunch around Songpa/Jamsil.</li>
<li>If visiting from Jamsil Station, the source suggests using bus or map directions because the restaurant is not right beside the station.</li>
<li>Visit-time prices were 11,000 won for regular donkatsu and 12,000 won for the set menu.</li>
<li>When ordering as two people, consider choosing one rice and one bread if that option is still available.</li>
<li>The source says the restaurant filled up quickly even at an awkward time, but current wait times were not verified.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean-style pork cutlet restaurants in Seoul, see <a href="https://hunystyload.blogspot.com/2026/08/namsan-donkatsu-sopa-ro-23-review.html">Namsan Donkatsu Sopa-ro 23 Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/mullae-dong-donkatsu-yeongdeungpo.html">Mullae-dong Donkatsu Yeongdeungpo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/bulldog-donkatsu-munjeong-station.html">Bulldog Donkatsu Munjeong Station Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Donkkaseuui Jip (돈까스의집) comes across as a nostalgic Songpa donkatsu restaurant for people who like Korean-style pork cutlet with soup, rice or bread, and a mixed set plate. Based on the source visit, the strongest details are the 11,000 won regular donkatsu, the 12,000 won set menu, the old-fashioned soup, the bouncy pork texture, and the practical bus-access note from Jamsil Station.</p>
<p>#KoreaFood #SeoulFood #JamsilRestaurants #SongpaRestaurants #KoreanDonkatsu #PorkCutlet #DonkkaseuuiJip #돈까스의집 #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'old-school Korean donkatsu'}
    if store_ko == '투쿡':
        blogger_title='Two Cook Jeongja Review: Couple Set, Donkatsu and Salmon Rice Bowl in Bundang'
        search_desc='English review of Two Cook Jeongja (투쿡 정자점) in Bundang, Seongnam, based on a 2023 Naver visit covering the 25,000 won couple set, donkatsu, salmon rice bowl, salad, address, hours and map.'
        labels=['Jeongja Restaurants','Bundang Restaurants','Seongnam Restaurants','Donkatsu','Salmon Rice Bowl','Korean Japanese Food','투쿡']
        alts=[
            'Two Cook Jeongja storefront or small restaurant interior in Bundang',
            'Couple set salad with wedge potatoes at Two Cook Jeongja',
            'Donkatsu plate from the couple set at Two Cook Jeongja',
            'Salmon rice bowl from Two Cook Jeongja with soy sauce served separately'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Two Cook Jeongja (투쿡 정자점)</li>
<li><strong>Area:</strong> Jeongja-dong, Bundang, Seongnam, based on the source title.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Two Cook Jeongja (투쿡 정자점) is a small casual restaurant in Jeongja-dong, Bundang, where the original Naver writer unexpectedly found a satisfying dinner after work. This English migration is based on a 2023 visit with his girlfriend, focused on the 25,000 won couple set that paired his favorite donkatsu with her favorite salmon rice bowl.</p>
{location_html}
{''.join(img_html[:1])}
<h2>Visit Context: A Weekday Dinner in Jeongja-dong</h2>
<p>The source post says the writer was looking for somewhere to eat after work when his girlfriend suggested meeting in Jeongja-dong. They found Two Cook almost by chance, but the visit turned into a pleasant surprise.</p>
<p>The restaurant was described as a small shop with only a few tables. Rather than treating that as a drawback, the writer felt it made the place especially suitable for a couple meal.</p>
<h2>Hours, Address and Map From the Source</h2>
<p>The source text lists operating hours as <strong>11:00–21:00</strong>. The Naver map block identifies the branch as <strong>Two Cook Jeongja (투쿡 정자점)</strong> at <strong>3-13, Seongnam-daero 331beon-gil, Bundang-gu, Seongnam-si, Gyeonggi-do, Daemyeong Zest Building 1F, unit 108</strong>, with phone number <strong>0507-1433-0512</strong>. Current holidays, break time, parking, and nearest-station walking details were not verified from the source post.</p>
{''.join(img_html[1:2])}
<h2>What We Ordered: 25,000 Won Couple Set</h2>
<p>The couple set was listed at <strong>25,000 won</strong> during the source visit. The writer was happy with the combination because it included donkatsu, which he likes most, and a salmon rice bowl, which his girlfriend likes.</p>
<ul>
<li><strong>Starter salad:</strong> called an “edge salad” in the source, served with wedge potatoes.</li>
<li><strong>Donkatsu:</strong> fried well, with Himalayan salt available on the table.</li>
<li><strong>Salmon rice bowl / sake-don:</strong> served with soy sauce separately rather than already mixed into the rice.</li>
</ul>
{''.join(img_html[2:])}
<h2>Donkatsu Notes</h2>
<p>The donkatsu made a good impression because the frying tasted right. Himalayan salt was available, but the writer personally preferred eating it with wasabi from the salmon rice bowl, so he used that instead.</p>
<p>The source does not provide a long breakdown of the pork cutlet thickness, cut, or sauce, so this migrated review keeps the donkatsu section concise and limited to what was actually written.</p>
<h2>Salmon Rice Bowl: The Best Part of the Visit</h2>
<p>The strongest reaction in the original post was for the salmon rice bowl. Unlike many places where soy sauce seasoning is already mixed into the rice, Two Cook served the soy sauce separately and suggested dipping the salmon before eating it with rice.</p>
<p>The writer says that method was a little inconvenient, but the taste was excellent. His final note was that he wanted to go back soon and take more photos next time, because he expected the restaurant might become busy once more people discovered it.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a 2023 source review of Two Cook Jeongja (투쿡 정자점) in Bundang, Seongnam.</li>
<li>The source visit ordered the couple set for 25,000 won.</li>
<li>The set matched donkatsu with a salmon rice bowl, plus a salad with wedge potatoes.</li>
<li>The shop was small with only a few tables, which the writer felt suited a couple visit.</li>
<li>Current prices, business days, parking, and exact public-transit access were not verified from the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Bundang and Seongnam casual meals, see <a href="https://hunystyload.blogspot.com/2026/08/tokyo-steak-seohyeon-station-review.html">Tokyo Steak Seohyeon Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/seoho-donkatsu-pangyo-review-stone-pot.html">Seoho Donkatsu Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/cafe-jeongsun-moran-review-coffee-rice.html">Cafe Jeongsun Moran Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Two Cook Jeongja (투쿡 정자점) comes across as a small, date-friendly Bundang restaurant for a simple couple set. Based on this source visit, the most useful details are the 25,000 won set price at the time, the donkatsu-and-salmon-rice-bowl pairing, the wedge-potato salad, and the separate soy sauce style for the salmon bowl.</p>
<p>#KoreaFood #SeongnamFood #BundangRestaurants #JeongjaRestaurants #Donkatsu #SalmonRiceBowl #SakeDon #KoreanJapaneseFood #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'25,000 won couple set'}
    if store_ko == '맥켄치킨':
        blogger_title='Macken Chicken Moran Station Review: Spicy Boneless Fried Chicken, Prices and Late Hours'
        search_desc='English review of Macken Chicken Moran branch (맥켄치킨 모란점) in Seongnam, based on a 2023 after-work visit with coworkers covering spicy boneless half-and-half chicken, hot boneless chicken, prices, hours, address and map.'
        labels=['Moran Restaurants','Seongnam Restaurants','Korean Fried Chicken','Chicken in Korea','After Work Dinner','맥켄치킨','모란맛집']
        alts=[
            'Macken Chicken Moran branch exterior or storefront in Seongnam',
            'Menu board at Macken Chicken Moran with boneless chicken prices',
            'Boneless half-and-half Korean fried chicken at Macken Chicken Moran',
            'Hot fried boneless chicken from Macken Chicken Moran after-work dinner',
            'Close-up of Macken Chicken spicy fried chicken from the 2023 visit'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Macken Chicken Moran branch (맥켄치킨 모란점)</li>
<li><strong>Area:</strong> Moran Station / Seongnam, based on the source title.</li>
<li><strong>Nearest subway station:</strong> The source title identifies Moran Station, but the source does not confirm an exit number or walking time.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Macken Chicken Moran branch (맥켄치킨 모란점) is a Korean fried chicken spot near Moran Station in Seongnam. This English migration is based on a Friday after-work visit in 2023, when the writer went with coworkers, ordered two boneless chicken dishes for three people, and found the portions bigger than expected.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: Chicken After Work in Moran</h2>
<p>The source post starts with a very familiar Korean dinner idea: after work on Friday, chicken sounded right. The writer visited Macken Chicken in Moran with coworkers because they had decided to eat together after leaving the office.</p>
<p>He also remembered the place from his school days and describes it as a long-running local chicken restaurant. A sign in the photos apparently showed “since 2000,” so the review keeps that as a source observation rather than adding any current history claim beyond the original visit.</p>
<h2>Hours, Address and Map From the Source</h2>
<p>The source text lists operating hours as <strong>15:00–03:00</strong>. The Naver map block identifies the restaurant as <strong>Macken Chicken Moran branch (맥켄치킨모란점)</strong> at <strong>16-3, Dunchon-daero 101beon-gil, Jungwon-gu, Seongnam-si, Gyeonggi-do, 1F</strong>, with phone number <strong>031-758-9032</strong>. Current holidays, last order, parking, and exact subway-exit access were not verified from the source post.</p>
{''.join(img_html[2:3])}
<h2>What We Ordered and Visit-Time Prices</h2>
<ul>
<li><strong>Boneless half-and-half chicken (순살반반):</strong> 19,000 won during the source visit.</li>
<li><strong>Hot boneless chicken (핫순살치킨):</strong> 18,000 won during the source visit.</li>
</ul>
<p>There were three men at the table, and one coworker joked that they should order three chickens. The writer ignored that and ordered two, which turned out to be enough: he says they barely finished because the portions were larger than expected.</p>
{''.join(img_html[3:])}
<h2>Spicy Fried Chicken Taste Notes</h2>
<p>The key point of this visit is spice. The source says Macken Chicken is spicy by default: even the fried chicken is hot fried chicken, and the seasoned chicken felt like a very hot yangnyeom style. For the writer, who says he is not especially strong with spicy food, the hot fried chicken was just about the right level.</p>
<p>The seasoned chicken was not described as blindly painful. Instead, it had the kind of spicy flavor that made him want another bite. The basic fried chicken also made a good impression: he liked the color of the frying, the taste, and the overall mood of the meal.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a 2023 source review of Macken Chicken Moran branch in Seongnam.</li>
<li>The source visit ordered two boneless chicken dishes for three people, and the portions were enough.</li>
<li>Visit-time prices were 19,000 won for boneless half-and-half and 18,000 won for hot boneless chicken.</li>
<li>Expect a spicy baseline: even the fried chicken was described as hot fried chicken.</li>
<li>Current prices, holidays, parking, and exact public-transit details were not verified from the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing casual Seongnam and after-work meals, see <a href=\"https://hunystyload.blogspot.com/2026/08/qinghai-moran-station-review-injeolmi.html\">Qinghai Moran Station Review</a>, <a href=\"https://hunystyload.blogspot.com/2026/08/cafe-jeongsun-moran-review-coffee-rice.html\">Cafe Jeongsun Moran Review</a>, and <a href=\"https://hunystyload.blogspot.com/2026/07/moran-dak-hanmari-seongnam-review-whole.html\">Moran Dak Hanmari Seongnam Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Macken Chicken Moran branch (맥켄치킨 모란점) comes across as a practical local fried-chicken stop for an after-work meal near Moran Station. Based on the source visit, the most useful details are the late listed hours, the generous portions, the 19,000 won and 18,000 won visit-time chicken prices, and the spicy-but-addictive fried chicken style.</p>
<p>#KoreaFood #KoreanFriedChicken #MoranRestaurants #SeongnamFood #MoranStation #ChickenInKorea #KoreanChicken #AfterWorkDinner #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'19,000 won for boneless half-and-half'}
    if store_ko == '소이연남':
        blogger_title='Soi Yeonnam Seohyeon Station Review: Thai Beef Rice Noodles, Price and AK Plaza Location'
        search_desc='English review of Soi Yeonnam (소이연남) at AK Plaza Bundang near Seohyeon Station, based on a 2023 Naver visit with Thai-style beef rice noodles, price, ordering tips, address, phone and map.'
        labels=['Seohyeon Restaurants','Bundang Restaurants','Thai Food','Rice Noodles','Korea Restaurants','Soi Yeonnam','소이연남']
        alts=[
            'Soi Yeonnam AK Plaza Bundang restaurant sign or counter',
            'Thai-style beef rice noodles at Soi Yeonnam AK Plaza Bundang',
            'Close-up of beef rice noodles with garlic flakes at Soi Yeonnam'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Soi Yeonnam (소이연남)</li>
<li><strong>Area:</strong> Seohyeon / Bundang, Seongnam, based on the source title.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Soi Yeonnam (소이연남) at AK Plaza Bundang is a Seohyeon Station-area option for Thai-style beef rice noodles inside the department store food court. This English review is migrated from a July 2023 Naver post, where the writer visited because the Bundang branch was easier to reach on a weekday than the Express Bus Terminal branch he usually went to.</p>
{location_html}
{''.join(img_html[:1])}
<h2>Visit Context: A Weekday Rice-Noodle Stop in Bundang</h2>
<p>The original post says Soi Yeonnam is a place the writer and his girlfriend often choose when they crave rice noodles. Their usual branch had been the Express Bus Terminal location, but on weekdays Bundang was closer, so they went to the AK Plaza Bundang branch.</p>
<p>The restaurant was described as being on basement level 1 of AK Plaza Bundang, in the food-court area. One practical point from the source is that ordering was not done directly at the individual store counter: the writer ordered at a separate ordering area, received a vibrating pager, then sat down by the restaurant and waited.</p>
{''.join(img_html[1:2])}
<h2>Menu and Price Mentioned in the Source</h2>
<ul>
<li><strong>Beef rice noodles:</strong> 11,000 won per bowl at the time of the visit.</li>
<li><strong>Order:</strong> Two bowls of beef rice noodles.</li>
<li><strong>Soi bone noodles:</strong> 13,900 won, mentioned as another menu item the writer strongly liked and planned to post about later.</li>
<li><strong>Hours shown in the source:</strong> 10:30–20:00, last order 19:30.</li>
</ul>
<p>These are visit-time details from the source post, not a guarantee of the current menu or current operating hours.</p>
<h2>What the Beef Rice Noodles Were Like</h2>
<p>The writer distinguishes this bowl from the lighter Vietnamese-style rice noodles many people first imagine. The appeal here was a heavier, Thai-style rice-noodle mood, which is exactly why he visits Soi Yeonnam when that craving hits.</p>
<p>He ordered two beef rice noodles and specifically noted that the beef pieces were large and very tender. The garlic-flake topping on top was also called out as tasty, adding a savory accent to the bowl.</p>
{''.join(img_html[2:])}
<h2>Bean Sprout and Sauce Tip</h2>
<p>A useful ordering tip from the post: if you like bean sprouts, ask for extra. The writer says he learned from other blog posts that the restaurant would provide more, asked the staff, and received extra bean sprouts in a separate bowl.</p>
<p>The source also shares the writer’s preferred way to season the noodles: about one and a half rounds of fish sauce, one teaspoon of sugar, and one teaspoon of chili vinegar. He liked the broth enough that he kept spooning it until the end of the meal.</p>
<h2>Final Thoughts</h2>
<p>Soi Yeonnam AK Plaza Bundang (소이연남 AK플라자백화점분당점) is a convenient Seohyeon/Bundang stop if you want a fuller Thai-style beef rice noodle bowl rather than a lighter Vietnamese-style pho. The original review is clearly enthusiastic: the writer calls Soi Yeonnam a strong recommendation and says the beef rice noodles made him crave them again while writing.</p>
<p><strong>Related reading:</strong> If you are comparing Bundang and Seongnam casual meals, see <a href="https://hunystyload.blogspot.com/2026/08/tokyo-steak-seohyeon-station-review.html">Tokyo Steak Seohyeon Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/horangi-bunsik-seohyeon-station-review.html">Horangi Bunsik Seohyeon Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/two-cook-jeongja-review-couple-set.html">Two Cook Jeongja Review</a>.</p>
<p>#KoreaFood #BundangFood #SeohyeonRestaurants #ThaiFoodInKorea #RiceNoodles #SoiYeonnam #KoreanRestaurant #FoodInKorea #KoreaTravelFood #SeongnamFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'11,000 won'}
    if store_ko == '봉미당':
        blogger_title='Bomidang Migeum Station Review: Sukiyaki, Mille-Feuille Nabe, Prices and Solo Dining Tips'
        search_desc='English review of Bomidang (봉미당) near Migeum Station in Bundang, based on a July 2023 Naver visit covering sukiyaki, mille-feuille nabe, prices, hours, map and solo dining atmosphere.'
        labels=['Migeum Restaurants','Bundang Restaurants','Seongnam Restaurants','Japanese Restaurant','Sukiyaki','Mille-Feuille Nabe','봉미당']
        alts=[
            'Bomidang restaurant exterior or sign near Migeum Station in Bundang',
            'Bomidang opening hours or information from the July 2023 visit',
            'Compact seating and counter-style interior at Bomidang',
            'Simple Bomidang menu with sukiyaki, mille-feuille nabe and steak rice bowl',
            'Individual tabletop burner for a one-person hot pot at Bomidang',
            'Sukiyaki set with egg yolk and side dishes at Bomidang',
            'Sukiyaki hot pot with beef and vegetables from Bomidang',
            'Mille-feuille nabe set at Bomidang near Migeum Station',
            'Mille-feuille nabe with napa cabbage, perilla leaves and beef',
            'Finished hot pot meal at Bomidang in Bundang'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Bomidang (봉미당)</li>
<li><strong>Area:</strong> Migeum Station / Bundang, Seongnam, based on the source title and body.</li>
<li><strong>Nearest subway station:</strong> The source says it was about a 5–10 minute walk from Migeum Station, but no exit number was provided.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Bomidang (봉미당) is a small Japanese-style restaurant near Migeum Station in Bundang, Seongnam. This English review is migrated from a July 2023 Naver post, where the writer visited with his girlfriend after a coworker recommended the place for a satisfying Japanese meal.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: A Recommended Dinner Near Migeum Station</h2>
<p>The source visit happened on a weekday evening. The writer had asked his girlfriend what she wanted to eat, heard that she was in the mood for Japanese food, and chose Bomidang because a coworker had recommended it.</p>
<p>Access was described as manageable: about a 5–10 minute walk from Migeum Station. The original post does not give an exit number, and it does not mention parking, so this version keeps those details source-limited.</p>
<h2>Hours, Menu and Visit-Time Prices</h2>
<ul>
<li><strong>Hours shown in the source:</strong> 11:30–20:30.</li>
<li><strong>Break time:</strong> 14:30–17:00.</li>
<li><strong>Last order:</strong> 13:50 and 19:50.</li>
<li><strong>Main menu in the source:</strong> sukiyaki, mille-feuille nabe, and steak rice bowl.</li>
<li><strong>Sukiyaki:</strong> 13,000 won at the time of the visit.</li>
<li><strong>Mille-feuille nabe:</strong> 13,000 won at the time of the visit.</li>
</ul>
<p>The writer had heard that ramen used to be available, but it was not being sold during this visit. These are source-date details, not a guarantee of the current menu or current operating hours.</p>
{''.join(img_html[2:4])}
<h2>Small Restaurant, Good for Solo Dining or Two People</h2>
<p>The shop was described as compact, but the seating layout felt practical. There were regular tables and counter-style seats, which made the restaurant feel suitable for solo dining as well as a two-person meal.</p>
<p>The writer personally likes counter seats, but because he visited with his girlfriend, they sat at a table. The individual hot-pot setup also stood out: each order came with a small one-person burner, which made the meal feel tidy and cute rather than like a large shared stew pot.</p>
{''.join(img_html[4:5])}
<h2>Sukiyaki: Generous Beef and Egg-Yolk Dip</h2>
<p>The first order was sukiyaki. The source says the portion looked more generous than expected, with a satisfying amount of beef. The basic tray included the classic egg-yolk dip, which the writer emphasized as the right way to enjoy sukiyaki.</p>
<p>After the ingredients were mostly eaten, the remaining egg-white mixture could be enjoyed almost like a porridge-style finish. The writer also praised the owner as very kind and confident about the food, adding a practical tip: if you are new to Bomidang and are unsure how to eat the dish, just ask the owner for the best way to enjoy it.</p>
{''.join(img_html[5:7])}
<h2>Mille-Feuille Nabe: Ready to Eat and Filling</h2>
<p>The second order was mille-feuille nabe. It arrived already boiled, so the writer could start eating right away. The dish was described as very full, with more ingredients under the visible bok choy than expected.</p>
<p>The basic tray came with wasabi, but the wasabi tasted spicy to the writer, so he mainly dipped the food in soy sauce. The combination of napa cabbage, perilla leaves, and beef made the nabe filling and satisfying.</p>
<p>One note for people sensitive to heat: the writer later felt the broth became a little sharp in the throat and said that next time he might ask for less chili in the mille-feuille nabe.</p>
{''.join(img_html[7:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Good for solo dining or a two-person meal because the menu is served in individual portions.</li>
<li>The source walk estimate from Migeum Station was about 5–10 minutes.</li>
<li>During this visit, both sukiyaki and mille-feuille nabe were 13,000 won.</li>
<li>If you are not sure how to eat the sukiyaki, the source specifically recommends asking the owner.</li>
<li>The source does not verify current prices, parking, holidays, or exact subway-exit access.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Bundang and Seongnam casual meals, see <a href="https://hunystyload.blogspot.com/2026/08/two-cook-jeongja-review-couple-set.html">Two Cook Jeongja Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/soi-yeonnam-seohyeon-station-review.html">Soi Yeonnam Seohyeon Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/tokyo-steak-seohyeon-station-review.html">Tokyo Steak Seohyeon Station Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Bomidang (봉미당) comes across as a small but satisfying Migeum Station restaurant for Japanese-style one-person hot pots. Based on the source visit, the strongest reasons to go are the 13,000 won visit-time prices, generous sukiyaki beef, ready-to-eat mille-feuille nabe, and the owner’s friendly guidance for first-time visitors.</p>
<p>#KoreaFood #BundangFood #MigeumStation #SeongnamFood #JapaneseFoodInKorea #Sukiyaki #MilleFeuilleNabe #SoloDiningKorea #KoreanRestaurant #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'13,000 won'}
    if store_ko == '국가공인진갈비':
        blogger_title='Gukga Gongin Jingalbi Seongnam Review: Chef Cheon Sang-hyun Korean BBQ, C Set Price and Parking'
        search_desc='English review of Gukga Gongin Jingalbi Seongnam (천상현 국가공인진갈비 성남점), based on a 2026 Naver family visit with Korean BBQ, shabu-shabu, C set price, parking, address, phone and map.'
        labels=['Seongnam Restaurants','Korean BBQ','Galbi','Family Restaurant','Korea Food','Gukga Gongin Jingalbi','성남맛집']
        alts=[
            'Gukga Gongin Jingalbi Seongnam restaurant sign or exterior at Save Zone',
            'Interior or table setup at Gukga Gongin Jingalbi Seongnam',
            'Korean BBQ grill setup for galbi at Gukga Gongin Jingalbi',
            'Raw galbi or beef cuts served for the C set',
            'Grilled beef or pork galbi over charcoal at the Seongnam restaurant',
            'Side dishes and dipping sauces for Korean BBQ in Seongnam',
            'Shabu-shabu setup available with the Korean BBQ meal',
            'Additional table photo from the Gukga Gongin Jingalbi family visit',
            'Naver source image from the Cheon Sang-hyun Korean BBQ review'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Gukga Gongin Jingalbi Seongnam (천상현 국가공인진갈비 성남점)</li>
<li><strong>Area:</strong> Seongnam, Gyeonggi-do, based on the source title and body.</li>
<li><strong>Specific location from the source:</strong> basement level 2 of Save Zone Seongnam.</li>
<li><strong>Parking:</strong> The source states 3 hours of free parking.</li>
</ul>'''
        content=f"""
<p>Gukga Gongin Jingalbi Seongnam (천상현 국가공인진갈비 성남점) is a Korean BBQ restaurant connected in the source post with Chef Cheon Sang-hyun (천상현), described as a former Blue House chef and a <em>Culinary Class Wars</em> figure. This English migration is based on a New Year’s Day family meal with the writer, his wife, and his father, focusing on the C set, charcoal-grilled meat, shabu-shabu, parking, and the Save Zone basement location.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: A Family Meal After Watching Culinary Class Wars</h2>
<p>The writer says he and his wife had been watching <em>Culinary Class Wars</em> after work on Tuesdays, which made them curious about restaurants run by the chefs from the show. On New Year’s Day, while looking for a place to eat with his father, he happened to find this Cheon Sang-hyun Korean BBQ restaurant.</p>
<p>The source frames this as a family meal rather than a luxury tasting-menu visit. The restaurant sold both pork and beef, and the notable format was that diners could grill meat while also eating shabu-shabu.</p>
{''.join(img_html[2:4])}
<h2>Location, Parking and Scale</h2>
<p>The Naver place block identifies the restaurant as <strong>Gukga Gongin Jingalbi Seongnam (천상현 국가공인진갈비 성남점)</strong> at <strong>B2, Save Zone Seongnam, 337 Sanseong-daero, Sujeong-gu, Seongnam-si, Gyeonggi-do</strong>, with phone number <strong>031-730-1892</strong>. The original post also says the restaurant is on basement level 2 of Save Zone and has a large 150-pyeong scale.</p>
<p>Parking is one of the clearest practical details from the source: the post states that <strong>3 hours of free parking</strong> were available. Current parking rules and business hours should still be checked before visiting, because this migration only preserves what the Naver post provided.</p>
<h2>What We Ordered: C Set for Three People</h2>
<p>The table ordered the <strong>C set</strong>. The source states the visit-time price as <strong>93,700 won</strong>. It also notes that the restaurant had a wide price range, from individual items to set menus, so the writer felt it could work for couples, families, or friends.</p>
<p>The writer’s father arrived earlier than the appointment time and had already started eating some of the meat, so the source photos did not capture every item from the beginning. The remaining pieces looked to the writer like saeng wang galbi and galbisal, while he also remembered eating salchisal that had already been grilled.</p>
{''.join(img_html[4:7])}
<h2>Taste Notes: Charcoal-Grilled Galbi and Beef</h2>
<p>The strongest food note is positive: both the writer and his wife thought the salchisal tasted very good. The source says the charcoal grilling naturally made the meat delicious, and the final impression praised not only the flavor but also the meat quality and the seasoning on the marinated galbi.</p>
<p>Because the writer says he became busy eating and stopped taking photos, this review does not pretend to have a full course-by-course breakdown. It keeps the focus on the source facts: C set, charcoal-grilled meat, galbi-style cuts, salchisal, and a generally satisfying meat quality.</p>
{''.join(img_html[7:])}
<h2>Shabu-Shabu and One Small Disappointment</h2>
<p>A distinctive part of the restaurant was the option to eat shabu-shabu together with the grilled meat. The post says there was a place where shabu-shabu could be prepared, which makes the restaurant feel more flexible than a simple grill-only Korean BBQ spot.</p>
<p>The one complaint was practical rather than about taste: the writer felt the shabu-shabu ingredients were not refilled smoothly. If that part matters to you, it may be worth asking staff about the current refill system before ordering.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>The source visit was a family meal with three people and the order was the C set.</li>
<li>The visit-time C set price was 93,700 won.</li>
<li>The source states 3 hours of free parking at Save Zone Seongnam.</li>
<li>The restaurant is described as basement level 2 of Save Zone Seongnam and about 150 pyeong in scale.</li>
<li>The source liked the meat quality, charcoal-grilled flavor, and marinated galbi seasoning.</li>
<li>Current hours, holidays, and updated prices were not verified in the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean meat restaurants and family meals around Seoul and Seongnam, see <a href="https://hunystyload.blogspot.com/2026/07/seohyeon-silbi-bundang-review-ogyeopsal.html">Seohyeon Silbi Bundang Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/macken-chicken-moran-station-review.html">Macken Chicken Moran Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/kang-min-ju-ui-deulbap-gwangju-review.html">Kang Min-ju-ui Deulbap Gwangju Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Gukga Gongin Jingalbi Seongnam (천상현 국가공인진갈비 성남점) comes across as a practical Korean BBQ choice for a family meal in Seongnam, especially if you want grilled meat with a shabu-shabu option. Based on the source visit, the key points are the C set at 93,700 won, 3 hours of free parking, the Save Zone basement location, and a positive impression of the charcoal-grilled meat quality and galbi seasoning.</p>
<p>#KoreaFood #SeongnamFood #KoreanBBQ #Galbi #KoreanRestaurant #GukgaGonginJingalbi #CulinaryClassWars #FoodInKorea #KoreaTravelFood #FamilyRestaurantKorea #KoreanBeef</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'93,700 won'}
    if store_ko == '우모크':
        blogger_title='Umok Apgujeong Rodeo Review: Hanwoo Omakase Dinner, Prices and Anniversary Tips'
        search_desc='English review of Umok (한우오마카세 우모크) in Apgujeong Rodeo, based on a 2026 Naver anniversary dinner with Hanwoo omakase prices, corkage, meat pie add-on, address, phone and map.'
        labels=['Apgujeong Restaurants','Gangnam Restaurants','Seoul Restaurants','Hanwoo Omakase','Korean Beef','Anniversary Dinner','우모크']
        alts=[
            'Umok Hanwoo omakase entrance or sign near Apgujeong Rodeo in Gangnam',
            'Basement dining counter and grill setup at Umok Hanwoo omakase',
            'Hanwoo beef cuts shown before the omakase course at Umok',
            'Umok menu or price information showing lunch and dinner courses',
            'Duckhorn Merlot bottle chilled for the anniversary dinner at Umok',
            'Small bites and appetizers at the start of the Umok Hanwoo omakase',
            'Fire show for upjinsal beef during the Umok omakase dinner',
            'Grilled upjinsal beef with pasta from the Umok dinner course',
            'Second flame-grilling moment during the Hanwoo omakase at Umok',
            'Tenderloin course at Umok Hanwoo omakase in Apgujeong',
            'Added meat pie course at Umok Hanwoo omakase',
            'Palate cleanser or course transition during the Umok dinner',
            'Rice pot course presentation at Umok in Gangnam',
            'One-bowl rice course served as part of the Umok dinner set',
            'Soup served with the rice course at Umok Hanwoo omakase',
            'Anniversary cake prepared for the couple at Umok',
            'Small anniversary event or dessert moment at Umok',
            'Additional original Naver source photo from the Umok anniversary dinner',
            'Umok Hanwoo omakase final course or table photo from the visit',
            'Closing source photo from the Umok Apgujeong Rodeo review'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Umok (한우오마카세 우모크)</li>
<li><strong>Area:</strong> Apgujeong Rodeo / Gangnam, Seoul, based on the source title and body.</li>
<li><strong>Transit:</strong> The source says it felt about a 10-minute walk from Apgujeong Rodeo Station, but no exit number was provided.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Umok (한우오마카세 우모크) is a Hanwoo omakase restaurant in Gangnam that the original Naver writer visited with his wife for their wedding anniversary. This English migration is based on the January 2026 source post and focuses on the anniversary dinner experience, visit-time course prices, corkage note, meat pie add-on, and the practical Apgujeong Rodeo access details that were actually written in the source.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Visit Context: Wedding Anniversary Hanwoo Omakase</h2>
<p>The writer introduces Umok as the place he visited with his wife for their wedding anniversary. He says the visit happened a little before the post was written, but he still wanted to share it because the meal was memorable.</p>
<p>The restaurant was in the basement. The source says he initially had a little trouble finding the entrance, but once he went down, the central grilling area immediately made a strong impression.</p>
<h2>Location, Map and Access</h2>
<p>The Naver place block identifies the restaurant as <strong>Hanwoo Omakase Umok (한우오마카세 우모크)</strong> at <strong>B2, 22, Eonju-ro 170-gil, Gangnam-gu, Seoul</strong>, with phone number <strong>0507-1370-1488</strong>. The source says it felt roughly a 10-minute walk from Apgujeong Rodeo Station, but it does not confirm an exit number, parking, current holidays, or updated course times.</p>
{''.join(img_html[3:5])}
<h2>Visit-Time Prices and Corkage</h2>
<p>The source lists the course prices as follows:</p>
<ul>
<li><strong>Lunch:</strong> 70,000 won.</li>
<li><strong>Dinner counter:</strong> 100,000 won.</li>
<li><strong>Dinner:</strong> 140,000 won.</li>
<li><strong>Corkage:</strong> one bottle free, according to the source post.</li>
</ul>
<p>The couple brought Duckhorn Merlot, which the writer says his wife had recently been into. Staff chilled the wine, and drinking it slightly cool made the meal even better for him.</p>
{''.join(img_html[5:8])}
<h2>Course Flow: Beef Cuts, Small Bites and Fire Shows</h2>
<p>Before the omakase started, the restaurant showed the beef cuts that would be served that day. The writer’s reaction was simple: even at a glance, the meat looked delicious.</p>
<p>The early part of the meal included small bites and appetizers. During the course, staff performed a flame-grilling show for upjinsal, a rich beef cut. The writer enjoyed that the dinner was not only about eating; it also felt visually entertaining in a way he did not usually experience at sushi omakase.</p>
{''.join(img_html[8:12])}
<h2>Memorable Dishes: Upjinsal, Pasta, Tenderloin and Meat Pie</h2>
<p>The source specifically mentions soft, melt-in-the-mouth upjinsal served with pasta. The couple also added the meat pie, which the writer says many guests seemed to choose. He remembered the tenderloin, meat pie, and cleanser course as especially good.</p>
<p>Because this is a source-limited migration, it does not invent a full course-by-course tasting menu. The strongest preserved details are the visible beef-cut presentation, the flame shows, the upjinsal and pasta, the tenderloin, and the optional meat pie add-on.</p>
{''.join(img_html[12:17])}
<h2>Rice Course and Anniversary Event</h2>
<p>For the rice-pot course, a staff member even helped take a video while the pot was presented. The writer clarifies that guests did not eat the whole pot; instead, one bowl was served as part of a set meal. He especially remembered the soup as very tasty.</p>
<p>The anniversary detail made the night feel personal. Since the couple mentioned their wedding anniversary, the restaurant prepared a small event and the writer also photographed the anniversary cake.</p>
{''.join(img_html[17:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This source visit was a wedding-anniversary dinner for the writer and his wife.</li>
<li>The source says Apgujeong Rodeo Station was not far, roughly about a 10-minute walk, but no exit number was confirmed.</li>
<li>The restaurant is in the basement, and the entrance may take a moment to find on a first visit.</li>
<li>Visit-time prices in the source were 70,000 won for lunch, 100,000 won for dinner counter, and 140,000 won for dinner.</li>
<li>The source states one bottle of corkage was free and that the couple added the meat pie.</li>
<li>Current prices, reservation rules, parking, and opening days were not independently verified here.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean beef and special-occasion meals around Seoul and Gyeonggi-do, see <a href="https://hunystyload.blogspot.com/2026/08/gukga-gongin-jingalbi-seongnam-review.html">Gukga Gongin Jingalbi Seongnam Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/seohyeon-silbi-bundang-review-ogyeopsal.html">Seohyeon Silbi Bundang Review</a>, and <a href="https://hunystyload.blogspot.com/2026/07/pyeonggaok-pangyo-review-eobokjaengban.html">Pyeonggaok Pangyo Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Umok (한우오마카세 우모크) comes across as a satisfying Hanwoo omakase choice for an anniversary or special dinner near Apgujeong Rodeo. Based on the source visit, the strongest reasons to remember it are the basement counter atmosphere, the visually enjoyable fire shows, the upjinsal and pasta, the optional meat pie, the free one-bottle corkage note, and the small anniversary event that made the meal feel personal.</p>
<p>#KoreaFood #SeoulFood #ApgujeongRestaurants #GangnamRestaurants #HanwooOmakase #KoreanBeef #Umok #AnniversaryDinner #KoreanFineDining #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'100,000 won'}
    if store_ko == '요아정석촌호수점':
        blogger_title='Yoajung Seokchon Lake Review: Dubai Chewy Cookie Yogurt Ice Cream Set and Price'
        search_desc='English dessert review of Yoajung Seokchon Lake (요아정 석촌호수점), based on a 2026 Naver delivery order of Dubai chewy cookies, yogurt ice cream, set price, address and map.'
        labels=['Songpa Cafes','Jamsil Desserts','Korean Dessert','Yogurt Ice Cream','Dubai Chewy Cookie','Seoul Food','요아정']
        alts=[
            'Yoajung Dubai chewy cookie set packaging from the Seokchon Lake order',
            'Dubai chewy cookie and yogurt ice cream order from Yoajung Seokchon Lake',
            'Close-up of a chewy Dubai-style cookie from Yoajung',
            'Yogurt ice cream paired with Dubai chewy cookies',
            'Additional dessert photo from the Yoajung Seokchon Lake Naver review'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Dessert shop:</strong> Yoajung Seokchon Lake (요아정 석촌호수점)</li>
<li><strong>Area:</strong> Seokchon Lake / Jamsil, Songpa, Seoul, based on the source title and hashtags.</li>
<li><strong>Nearest subway station:</strong> The source hashtags mention Seokchon Station and Jamsil, but no exit number or walking time was provided.</li>
<li><strong>Parking:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Yoajung Seokchon Lake (요아정 석촌호수점) is a Yogurt Ice Cream’s Standard branch in Songpa where the writer ordered the trending Dubai chewy cookie dessert from a nearby area. This English migration is based on a 2026 Naver delivery-style review focused on the Dubai chewy cookie set, the 9,300 won set price, one extra cookie for 4,800 won, and the writer’s honest impression that Yoajung’s version was less sweet and pleasantly chewy.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: Trying Yoajung's Version of the Dubai Chewy Cookie</h2>
<p>The original post says the Dubai chewy cookie trend was moving beyond individual dessert shops and into franchise brands. After previously trying the dessert elsewhere, the writer wanted to compare Yoajung’s version.</p>
<p>There was a Yoajung branch near home, but the source says that closer branch did not sell the Dubai chewy cookie. The writer therefore ordered from the Seokchon Lake branch, which was a little farther away but still the nearest available option for this dessert.</p>
<h2>Prices From the Source Order</h2>
<ul>
<li><strong>Dubai chewy cookie set (두쫀쿠세트):</strong> 9,300 won during the February 2026 source order.</li>
<li><strong>One extra Dubai chewy cookie:</strong> 4,800 won during the source order.</li>
<li><strong>Order composition:</strong> one yogurt ice cream and two Dubai chewy cookies.</li>
</ul>
<p>The writer notes that the dessert tasted good on a previous try too, but the price was not easy to ignore. That price sensitivity is part of the honest review, so this migration keeps it as a practical buying note rather than presenting the dessert as an everyday snack.</p>
{''.join(img_html[2:4])}
<h2>How the Dessert Was Shared</h2>
<p>The order was split simply: the yogurt ice cream and one Dubai chewy cookie went to the writer’s wife, while the writer ate the other Dubai chewy cookie. The cookie felt a little small to him, but he thought it was enough for tasting the trend without making the order too heavy.</p>
<h2>Taste Notes: Less Sweet and Really Chewy</h2>
<p>The strongest positive point in the source review is that Yoajung’s version suited the writer’s taste well. He felt it was a little less sweet and had a genuinely chewy texture, which made it easier to enjoy lightly.</p>
<p>Based on this source order, the practical conclusion was that ordering the dessert from Yoajung may be one of the better ways to try the Dubai chewy cookie trend casually, especially if you want it with yogurt ice cream instead of a heavier cafe drink pairing.</p>
{''.join(img_html[4:])}
<h2>Practical Tips Before Ordering</h2>
<ul>
<li>The Naver map block identifies the shop as Yogurt Ice Cream’s Standard Seokchon Lake branch (요거트아이스크림의정석 석촌호수점) at 1F 102, 2, Baekjegobun-ro 31-gil, Songpa-gu, Seoul.</li>
<li>The source order was one Dubai chewy cookie set plus one extra cookie.</li>
<li>Visit-time prices were 9,300 won for the set and 4,800 won for an additional cookie.</li>
<li>The writer liked that Yoajung’s version was less sweet and very chewy.</li>
<li>Availability may differ by branch; the closer branch near the writer did not sell it at the time of the source order.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Songpa dessert and cafe stops, see <a href="https://hunystyload.blogspot.com/2026/08/sanchez-coffee-songpa-review-dubai.html">Sanchez Coffee Songpa Dubai Chewy Cookie Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/paul-bassett-lotte-world-mall-jamsil.html">Paul Bassett Lotte World Mall Jamsil Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/starbucks-pangyo-station-ro-review.html">Starbucks Pangyo Station-ro Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Yoajung Seokchon Lake (요아정 석촌호수점) worked well as a casual way to try the Dubai chewy cookie trend with yogurt ice cream. The key source details are the 9,300 won set, the 4,800 won extra cookie, the small-but-enough cookie size, and the less-sweet chewy texture that matched the writer’s preference.</p>
<p>#KoreaFood #SeoulDessert #SongpaDessert #JamsilDessert #Yoajung #YogurtIceCream #DubaiChewyCookie #KoreanDessert #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'9,300 won'}
    if store_ko == '타르트89송파점':
        blogger_title='Tart 89 Songpa Review: Butter Rice Cake, Fruit Tarts, Coffee and Delivery Prices'
        search_desc='English review of Tart 89 Songpa (타르트89 송파점), based on a March 2026 delivery order with butter rice cake, fruit tarts, Americano and visit-time prices.'
        labels=['Songpa Desserts','Seoul Cafes','Korean Dessert','Butter Rice Cake','Fruit Tart','Delivery Food','타르트89']
        alts=['Tart 89 Songpa delivery order with butter rice cake and tarts','Butter rice cake pieces from Tart 89 Songpa','Blueberry tart from the Tart 89 delivery order','Egg tart and coffee from Tart 89 Songpa','Cream bread included as a service item','Close-up of the chewy butter rice cake texture','Tart 89 dessert order arranged at home','Additional butter rice cake photo from the source visit','Tart and Americano delivery order from Tart 89']
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '<h2>Location</h2><p>Tart 89 Songpa (타르트89 송파점), 136 Garak-ro, Songpa-gu, Seoul. The source post was a delivery order, and nearest subway access, parking, and current hours were not confirmed.</p>'
        content=f"""
<p>Tart 89 Songpa (타르트89 송파점) is a tart shop that appeared in this March 2026 Naver review because the writer wanted to try the newly trending Korean butter rice cake, or <strong>butter tteok (버터떡)</strong>. The order also included blueberry tart, egg tart, and Americano, with the original visit-time prices preserved below.</p>
{location_html}
<h2>Order and Visit-Time Prices</h2>
<ul><li><strong>Butter rice cake:</strong> six pieces for 5,500 won</li><li><strong>Condensed milk add-on:</strong> 1,000 won</li><li><strong>Blueberry tart:</strong> 3,900 won</li><li><strong>Egg tart:</strong> 3,500 won</li><li><strong>Americano:</strong> 2,500 won</li></ul>
<p>The source says the minimum order was 15,000 won, so the writer added tarts and coffee to reach the delivery minimum. These are prices from the source order, not a guarantee of the current menu.</p>
{''.join(img_html[:3])}
<h2>Why We Ordered Butter Rice Cake</h2>
<p>The writer first saw butter rice cake discussed on a Korean entertainment broadcast and wondered what it would taste like. After earlier food trends such as Dubai chewy cookies and spring cabbage bibimbap, butter rice cake was described as the next trend to try. Tart 89 was the only nearby place available for delivery, so the order was placed through Coupang Eats.</p>
<h2>What the Butter Rice Cake Tasted Like</h2>
<p>The round pieces flattened after one bite and had a chewy center. While eating with his wife, the writer eventually connected the flavor to <strong>kkaechal-bbang</strong>, a Korean glutinous rice bread. His conclusion was honest and restrained: the butter rice cake was interesting to try, but it did not feel especially remarkable.</p>
{''.join(img_html[3:6])}
<h2>Tarts, Coffee and the Complimentary Bread</h2>
<p>The blueberry tart and egg tart were ordered because Tart 89 is a tart shop. The writer found them edible and acceptable, but did not describe them as a standout discovery. A cream bread was included as a complimentary item, and that was more enjoyable than expected.</p>
<p>The Americano completed the minimum-order total. The source writer was unsure whether he would order the coffee again, so this post keeps that as a personal reaction rather than a general judgment about the cafe.</p>
{''.join(img_html[6:])}
<h2>Practical Tips</h2>
<ul><li>The source order was delivered through Coupang Eats rather than a dine-in visit.</li><li>Butter rice cake was six pieces for 5,500 won, with condensed milk available for 1,000 won.</li><li>The source map identifies Tart 89 Songpa at 136 Garak-ro, Songpa-gu, Seoul, with phone 0507-1397-1623.</li><li>Current availability, delivery coverage, hours, parking, transit access, and prices should be checked before ordering.</li></ul>
<h2>Related Reading on Honesty Road</h2>
<p>For more Korean dessert ideas, see <a href="https://hunystyload.blogspot.com/2026/08/sanchez-coffee-songpa-review-dubai.html">Sanchez Coffee Songpa Dubai Chewy Cookie Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/mamoe-cafe-namsan-review-einspanner.html">Mamoe Cafe Namsan Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/starbucks-pangyo-station-ro-review.html">Starbucks Pangyo Station-ro Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on this source delivery order, Tart 89 Songpa is a convenient place to try butter rice cake with tarts and coffee when the trend makes you curious. The most useful details are the six-piece 5,500-won price, the 15,000-won minimum order, the kkaechal-bbang-like texture, and the complimentary cream bread that pleasantly exceeded expectations.</p>
<p>#KoreaFood #SeoulDessert #SongpaDessert #ButterRiceCake #ButterTteok #FruitTart #KoreanDessert #SeoulDeliveryFood #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'5,500 won'}
    if store_ko == '산체스커피':
        blogger_title='Sanchez Coffee Songpa Review: Dubai Chewy Cookies, Americano and Delivery Price'
        search_desc='English cafe review of Sanchez Coffee (산체스커피) in Songpa, based on a 2026 Naver delivery visit trying Dubai chewy cookies, Americano, 15,900 won order price, address and map notes.'
        labels=['Songpa Cafes','Seoul Cafes','Korea Cafes','Korean Dessert','Dubai Chocolate','Coffee in Korea','산체스커피']
        alts=[
            'Sanchez Coffee delivery package with Dubai chewy cookies and Americano',
            'Two Dubai chewy cookies and Americano order from Sanchez Coffee',
            'Dubai chewy cookie close-up with cocoa outside and pistachio cream filling',
            'Inside of the chewy Dubai-style cookie with pistachio cream and kadaif texture',
            'Coffee and Dubai chewy cookie pairing from Sanchez Coffee in Songpa'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Cafe:</strong> Sanchez Coffee (산체스커피)</li>
<li><strong>Area:</strong> Songpa / Samjeon-dong, Seoul, based on the source hashtags.</li>
<li><strong>Important source note:</strong> The Naver map block points to the main branch, but the writer says the delivery order came from a different location that did not appear on Naver Map.</li>
<li><strong>Parking / transit:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Sanchez Coffee (산체스커피) is the cafe brand behind this short Songpa dessert review, focused on the trendy Dubai chewy cookie known in Korean shorthand as <strong>dujjonku (두쫀쿠)</strong>. This English migration is based on a January 2026 Naver delivery order: two Dubai chewy cookies plus an Americano for <strong>15,900 won</strong>, ordered because nearby cafes had already sold out.</p>
{location_html}
<p><strong>Source location caution:</strong> the Naver map block identifies Sanchez Coffee main branch (산체스커피 본점) at 3, Seongnaecheon-ro 8-gil, Songpa-gu, Seoul. However, the original writer clearly says the actual Coupang Eats delivery branch seemed to be a different location that was not shown on Naver Map, so this post does not pretend the delivery came from the mapped main branch.</p>
{''.join(img_html[:2])}
<h2>How the Writer Found the Dubai Chewy Cookie</h2>
<p>The original post starts with the trend itself: Dubai chewy cookies were popular at the time, and the writer wanted to try them too. He first considered going to a nearby cafe, but after calling, found that everything was sold out.</p>
<p>Instead of giving up, he searched through Coupang Eats and found a place that could still take the order. Since Sanchez Coffee was a cafe he occasionally ordered from when he wanted coffee without going outside, he ordered immediately after seeing the Dubai chewy cookie on the menu.</p>
<h2>Order and Visit-Time Price</h2>
<ul>
<li><strong>Order:</strong> two Dubai chewy cookies (두바이쫀득쿠키 / 두쫀쿠) plus one Americano.</li>
<li><strong>Source-stated price:</strong> 15,900 won.</li>
<li><strong>Ordering method:</strong> delivery through Coupang Eats, based on the source text.</li>
<li><strong>Value impression:</strong> the writer felt it was definitely not a cheap order.</li>
</ul>
{''.join(img_html[2:])}
<h2>Taste: Better Than the Dubai Chocolate Trend?</h2>
<p>The writer had also tried Dubai chocolate when that trend was popular, and personally thought this chewy-cookie version was a little better. The reason was texture: marshmallow gave the cookie a chewy feeling that reminded him of eating chapssaltteok, a Korean glutinous rice cake.</p>
<p>His description is vivid and useful for English readers: imagine a chewy rice-cake-like bite with cocoa on the outside, then pistachio cream and kadaif inside instead of red bean paste. He adds that drinking coffee with it made the dessert taste even better.</p>
<h2>Practical Tips Before Ordering</h2>
<ul>
<li>If this dessert is trending again, nearby cafes may sell out quickly, so calling ahead can save time.</li>
<li>The source order was delivery, not an in-store cafe visit.</li>
<li>The Naver map block is for Sanchez Coffee main branch, but the writer says the actual delivery location was different and not visible on Naver Map.</li>
<li>The source does not verify current menu availability, current prices, parking, business hours, or subway access.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean cafe desserts and quick snacks, see <a href="https://hunystyload.blogspot.com/2026/08/cafe-jeongsun-moran-review-coffee-rice.html">Cafe Jeongsun Moran Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/mamoe-cafe-namsan-review-einspanner.html">Mamoe Cafe Namsan Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/starbucks-pangyo-station-ro-review.html">Starbucks Pangyo Station-ro Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Sanchez Coffee’s Dubai chewy cookie order was a small but memorable delivery dessert experience. Based on the source post, the strongest points are the chewy marshmallow texture, the pistachio cream and kadaif filling, the cocoa-coated rice-cake-like impression, and the way it paired nicely with an Americano.</p>
<p>#KoreaCafe #SeoulCafe #SongpaCafe #SanchezCoffee #DubaiChocolate #DubaiCookie #KoreanDessert #CoffeeInKorea #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'15,900 won'}
    if store_ko == '초밥에진심':
        blogger_title='Chobape Jinsim Gangnam Jagok Review: Conveyor Belt Sushi, Plate Prices, Beer and Parking'
        search_desc='English review of Chobape Jinsim (초밥에진심) Gangnam Jagok branch, based on a January 2026 Naver visit with conveyor belt sushi, 1,950 won and 3,000 won plates, beer, kiosk ordering, address, and 2-hour free parking.'
        labels=['Gangnam Restaurants','Seoul Restaurants','Sushi in Korea','Conveyor Belt Sushi','Japanese Food','Korea Food','초밥에진심']
        alts=[
            'Chobape Jinsim Gangnam Jagok branch sign or exterior from the sushi visit',
            'Conveyor belt sushi plate at Chobape Jinsim in Jagok-dong',
            'Blue plate sushi from Chobape Jinsim conveyor belt sushi restaurant',
            'Wooden plate sushi at Chobape Jinsim Gangnam Jagok branch',
            'Beer served with conveyor belt sushi at Chobape Jinsim',
            'Assorted sushi plates from the rainy-day dinner visit',
            'Additional sushi order from Chobape Jinsim in Gangnam',
            'Close-up of sushi rice and topping at the Jagok-dong sushi restaurant',
            'Conveyor belt sushi meal with beer pairing in Seoul',
            'Second round of sushi plates during the Chobape Jinsim dinner',
            'Kiosk or table ordering setup at Chobape Jinsim',
            'Restaurant information or notice from Chobape Jinsim',
            'Additional original Naver sushi photo from Chobape Jinsim',
            'Additional conveyor belt sushi plate from the source visit',
            'Additional sushi and beer dinner photo from Chobape Jinsim',
            'Final notice or source photo from the Chobape Jinsim visit'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Chobape Jinsim (초밥에진심)</li>
<li><strong>Branch:</strong> Gangnam Jagok branch, based on the source title and hashtags.</li>
<li><strong>Parking:</strong> The source post says parking was free for 2 hours.</li>
<li><strong>Nearest subway station:</strong> Not confirmed from the source post.</li>
</ul>'''
        content=f"""
<p>Chobape Jinsim Gangnam Jagok branch (초밥에진심 회전초밥 강남자곡점) is a conveyor belt sushi restaurant in Jagok-dong, Gangnam. This English migration is based on a January 2026 rainy-day dinner visit: the writer wanted beer after work, decided sushi would pair better than beer alone, and went to the conveyor belt sushi spot near home for a second visit.</p>
{location_html}
<p><strong>Source parking note:</strong> the original Naver post states that parking was free for 2 hours. Current parking validation rules may change, so this is preserved as a source-visit detail rather than a current guarantee.</p>
{''.join(img_html[:4])}
<h2>Rainy-Day Visit Context</h2>
<p>The source begins with the weather: it felt like rain or snow on the way home, and that changed the writer’s mood. He suddenly wanted beer, but beer alone felt a little empty, so sushi came to mind.</p>
<p>The restaurant was described as a neighborhood conveyor belt sushi place near the writer’s home. He had seen many customers while passing by, and this visit was already his second time there.</p>
<h2>Location and Map Details</h2>
<p>The Naver map block identifies the branch as <strong>Chobape Jinsim Conveyor Belt Sushi Gangnam Jagok Branch (초밥에진심 회전초밥 강남자곡점)</strong> at <strong>B-dong 103 and 104, 227, Bamgogae-ro, Gangnam-gu, Seoul</strong>, with phone number <strong>0507-1424-7669</strong>. The source does not confirm the nearest subway station, business hours, or exact walking route, so those details are not invented here.</p>
{''.join(img_html[4:8])}
<h2>Plate Prices and Beer From the Source Visit</h2>
<ul>
<li><strong>Blue plate:</strong> 1,950 won during the source visit.</li>
<li><strong>Wooden plate:</strong> 3,000 won during the source visit.</li>
<li><strong>Beer 300cc:</strong> 2,900 won during the source visit.</li>
<li><strong>Parking:</strong> 2 hours free, according to the source post.</li>
</ul>
<p>The original writer calls the restaurant affordable for tasty sushi. Because this is a migration of a specific January 2026 visit, the prices above should be read as visit-time prices, not as a current menu guarantee.</p>
{''.join(img_html[8:12])}
<h2>Sushi Taste Notes</h2>
<p>The review is casual but clearly positive. The writer says the sushi rice seasoning felt just right, and the rice portion seemed moderate, maybe even slightly small. That smaller-feeling rice portion made it easy to keep eating plate after plate.</p>
<p>The post also makes the beer pairing clear: “sushi goes with beer.” Some wooden-plate sushi was eaten too, but the writer says there were fewer photos because the sushi was too tasty—or because he was too hungry.</p>
<h2>Ordering Tip: Use the Seat Kiosk</h2>
<p>If the sushi you want is not moving on the conveyor belt, the source says you can order from the kiosk in front of your seat. That makes the restaurant easier to use even when the belt does not have the exact item you are craving.</p>
{''.join(img_html[12:])}
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>This is a casual conveyor belt sushi option in Jagok-dong, Gangnam.</li>
<li>The source visit lists blue plates at 1,950 won, wooden plates at 3,000 won, and 300cc beer at 2,900 won.</li>
<li>The writer found the sushi rice seasoning balanced and the portion easy to keep eating.</li>
<li>Seat kiosk ordering was available when desired sushi was not on the belt.</li>
<li>The source says parking was free for 2 hours, but current rules should be checked on site.</li>
<li>Current hours and nearest-station access were not confirmed from the source post.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing sushi and casual Japanese-style meals around Seoul and Bundang, see <a href="https://hunystyload.blogspot.com/2026/07/barun-sushi-pangyo-review-baekhyeon.html">Barun Sushi Pangyo Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/soi-yeonnam-seohyeon-station-review.html">Soi Yeonnam Seohyeon Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/two-cook-jeongja-review-couple-set.html">Two Cook Jeongja Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Chobape Jinsim Gangnam Jagok branch (초밥에진심 회전초밥 강남자곡점) comes across as a convenient neighborhood sushi stop for a rainy-day dinner with beer. Based on the source visit, the strongest practical details are the affordable plate prices, the 2-hour free parking note, the balanced sushi rice, and the ability to order from the seat kiosk when the conveyor belt does not have what you want.</p>
<p>#KoreaFood #SeoulFood #GangnamRestaurants #JagokDong #SushiInKorea #ConveyorBeltSushi #ChobapeJinsim #JapaneseFoodKorea #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'1,950 won'}
    if store_ko == '함지가든':
        blogger_title='Hamji Garden Gwacheon Review: Osam Bulgogi, Prices, Parking and Seoul Race Park View'
        search_desc='English review of Hamji Garden (함지가든) in Gwacheon, based on a January 2026 after-work group dinner with osam bulgogi, menu prices, free parking, address, phone and map.'
        labels=['Gwacheon Restaurants','Gyeonggi Restaurants','Korean Restaurant','Osam Bulgogi','Korean BBQ','Korea Food','함지가든']
        alts=[
            'Hamji Garden restaurant exterior or sign near Seoul Race Park in Gwacheon',
            'Osam bulgogi with pork and squid at Hamji Garden in Gwacheon',
            'Side dishes and ssam vegetables served with osam bulgogi',
            'Menu board or table setting from Hamji Garden Gwacheon'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Hamji Garden (함지가든)</li>
<li><strong>Area:</strong> Gwacheon, Gyeonggi-do, near the Seoul Race Park parking area based on the source post.</li>
<li><strong>Parking:</strong> The source says free parking was available at the restaurant's first-floor parking area.</li>
</ul>'''
        content=f"""
<p>Hamji Garden (함지가든) is a Korean restaurant in Gwacheon that the original Naver post visited for a sudden after-work group dinner. The useful takeaway for English readers is practical: this was a coworker-recommended local spot near the Seoul Race Park parking area, with osam bulgogi, listed menu prices, and free parking mentioned in the source.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: A Quick After-Work Group Dinner</h2>
<p>The writer says he went to Hamji Garden after work for an unplanned company dinner. What made the place more trustworthy in the source was that nearby office workers recommended it as a good local restaurant.</p>
<p>The restaurant view was described in a very concrete way: from inside, it looked directly toward the Seoul Race Park parking lot. On this weekday visit, only the second floor seemed to be open, while the writer guessed the first floor might open on weekends. This Blogger version keeps that as a source-visit observation, not a current operating rule.</p>
<h2>Menu Prices From the Source Visit</h2>
<ul>
<li><strong>Duck roast (오리로스):</strong> 45,000 won.</li>
<li><strong>Osam bulgogi (오삼불고기):</strong> 45,000 won.</li>
<li><strong>Samgyeopsal (삼겹살):</strong> 15,000 won.</li>
</ul>
<p>The source also says the menu included simpler meal-style dishes beyond the larger shared dishes. A coworker told the writer that the kimchi jjigae and sundubu were also good, but those were not ordered in this visit, so they are kept only as a next-time note.</p>
{''.join(img_html[2:])}
<h2>What We Ordered: Osam Bulgogi</h2>
<p>The table ordered <strong>osam bulgogi (오삼불고기)</strong>, a spicy Korean stir-fry usually built around squid and pork belly. The writer’s reaction was positive: there was a generous amount of meat, the squid pieces were substantial, and the portion was enough for four men.</p>
<p>The side dishes were described as simple rather than elaborate. The best way to eat the dish in the source was to wrap the osam bulgogi in ssam vegetables, which made the meal tastier and more balanced.</p>
<h2>Parking and Practical Access Notes</h2>
<p>The original post clearly marks free parking as available. The writer says visitors can park on the first floor of the restaurant building, and that it looked like more cars could fit than expected. He also notes that even if the restaurant parking is full, there seemed to be many other parking options nearby.</p>
<p>The Naver map block identifies Hamji Garden (함지가든) at <strong>39, Maldure-ro, Gwacheon-si, Gyeonggi-do</strong>, with phone number <strong>02-503-5262</strong>. The source does not verify nearest subway station, exact walking time, current hours, holidays, or updated prices, so those details are not invented here.</p>
<h2>Practical Tips Before Visiting</h2>
<ul>
<li>Good fit from the source: after-work group dinner, especially if your group wants a shared Korean spicy stir-fry dish.</li>
<li>The reviewed dish was osam bulgogi, listed at 45,000 won during the January 2026 source visit.</li>
<li>Free parking was available at the restaurant according to the source post.</li>
<li>Kimchi jjigae and sundubu were mentioned by a coworker as good options, but they were not personally reviewed in this post.</li>
<li>Check current hours and prices separately before visiting, because this migration preserves only the source facts.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean restaurants for groups, see <a href="https://hunystyload.blogspot.com/2026/08/gukga-gongin-jingalbi-seongnam-review.html">Gukga Gongin Jingalbi Seongnam Review</a>, <a href="https://hunystyload.blogspot.com/2026/07/seohyeon-silbi-bundang-review-ogyeopsal.html">Seohyeon Silbi Bundang Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/kang-min-ju-ui-deulbap-gwangju-review.html">Kang Min-ju-ui Deulbap Gwangju Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Hamji Garden (함지가든) comes across as a practical Gwacheon Korean restaurant for a casual group meal near the Seoul Race Park parking area. Based on the source visit, the strongest reasons to consider it are the hearty osam bulgogi, the coworker recommendation, the listed 45,000 won shared-dish price, and the convenient free-parking note.</p>
<p>#KoreaFood #GwacheonRestaurants #GyeonggiFood #KoreanRestaurant #OsamBulgogi #KoreanBBQ #SeoulRaceParkFood #FoodInKorea #KoreaTravelFood #WhereToEatInKorea</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'45,000 won'}
    if store_ko == '처갓집양념치킨세곡점':
        blogger_title='Cheogajip Yangnyeom Chicken Segok Review: Korean Fried Chicken Delivery and Supreme Sauce Notes'
        search_desc='Short English delivery review of Cheogajip Yangnyeom Chicken Segok (처갓집양념치킨 세곡점), based on a 2026 Naver dinner order with two chickens, Supreme sauce hashtags, Coupang Eats delivery context, address, phone and map.'
        labels=['Gangnam Restaurants','Seoul Delivery Food','Korean Fried Chicken','Chicken Delivery','Cheogajip Chicken','처갓집양념치킨']
        alts=[
            'Cheogajip Yangnyeom Chicken delivery box and Korean fried chicken order',
            'Korean fried chicken from Cheogajip Yangnyeom Chicken Segok delivery order'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul>
<li><strong>Restaurant:</strong> Cheogajip Yangnyeom Chicken Segok (처갓집양념치킨 세곡점)</li>
<li><strong>Area:</strong> Segok / Gangnam, Seoul, based on the source hashtags.</li>
<li><strong>Dining format:</strong> Delivery order from the source post.</li>
<li><strong>Parking / dine-in details:</strong> Not mentioned in the source post.</li>
</ul>'''
        content=f"""
<p>Cheogajip Yangnyeom Chicken Segok (처갓집양념치킨 세곡점) appears in this 2026 Naver post as a simple but satisfying Korean fried chicken delivery choice for dinner at home. The source is short, so this English migration keeps it practical: why the writer ordered chicken, why two chickens were ordered, and what details were actually confirmed from the original post.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Visit Context: Dinner Delivery After Work</h2>
<p>After work, the writer was thinking about what to eat for dinner. His wife suggested chicken, and the source says that in their neighborhood, Cheogajip had recently felt like the strongest delivery choice.</p>
<p>The post also explains why the order became larger than a normal couple dinner. The writer's older brother was going to stop by briefly, so they ordered two chickens instead of one.</p>
<h2>What Was Ordered</h2>
<ul>
<li><strong>Restaurant:</strong> Cheogajip Yangnyeom Chicken Segok branch (처갓집양념치킨 세곡점), from the source hashtag and Naver place map block.</li>
<li><strong>Order size:</strong> two chickens, ordered for dinner at home.</li>
<li><strong>Delivery context:</strong> the source hashtags mention Coupang Eats and delivery chicken.</li>
<li><strong>Menu clue:</strong> the hashtags include Cheogajip Supreme (처갓집슈프림), but the source text does not type a full itemized order or price.</li>
</ul>
<p>Because the original text does not show exact menu names, current prices, delivery fee, or a receipt total, this Blogger version does not invent those numbers.</p>
<h2>Honest Taste and Portion Notes</h2>
<p>The source review is more like a quick dinner note than a full restaurant breakdown. The key opinion is clear: when ordering chicken in the neighborhood, Cheogajip felt like the best option to the writer at that time.</p>
<p>When the food first arrived, the writer wondered whether it really looked like two chickens. After eating, however, the impression changed: it did feel like two chickens after all, and dinner was solved.</p>
<h2>Practical Tips for English Readers</h2>
<ul>
<li>This post is best used as a delivery-food reference, not a dine-in restaurant review.</li>
<li>The source-backed branch is Cheogajip Yangnyeom Chicken Segok in Gangnam, Seoul.</li>
<li>The source confirms a two-chicken dinner order and Cheogajip Supreme-related hashtags.</li>
<li>Current delivery area, prices, discounts, operating hours, and packaging may differ from the 2026 source visit.</li>
</ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing casual Korean chicken and delivery-style meals, see <a href="https://hunystyload.blogspot.com/2026/08/macken-chicken-moran-station-review.html">Macken Chicken Moran Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/06/lotteria-jamsil-review-awesome-burger.html">Lotteria Jamsil Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/sanchez-coffee-songpa-review-dubai.html">Sanchez Coffee Songpa Delivery Dessert Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Cheogajip Yangnyeom Chicken Segok (처갓집양념치킨 세곡점) comes across here as a reliable neighborhood chicken delivery option for a no-fuss dinner. The useful source facts are the after-work home-delivery context, the two-chicken order, the Coupang Eats delivery clue, and the writer's simple conclusion that dinner was successfully handled.</p>
<p>#KoreaFood #SeoulFood #KoreanFriedChicken #ChickenDelivery #CheogajipChicken #GangnamFood #KoreanDeliveryFood #FoodInKorea #KoreaTravelFood #SeoulDelivery</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'two chickens'}
    if store_ko == '대진도원참치':
        blogger_title='Daejin Dowon Tuna Jeongja Review: Unlimited Tuna, Price, Parking and Room Dining'
        search_desc='English review of Daejin Dowon Tuna (대진도원참치) near Jeongja Station, based on a 2026 birthday dinner with unlimited tuna, a 59,000 won course, three-hour parking, and room seating.'
        labels=['Jeongja Restaurants','Bundang Restaurants','Seongnam Restaurants','Tuna Sashimi','Unlimited Tuna','Korean Seafood','대진도원참치']
        alts=['Daejin Dowon Tuna restaurant meal from the Jeongja birthday dinner', 'Unlimited tuna sashimi course at Daejin Dowon Tuna', 'Tuna head meat and course side dishes at Daejin Dowon Tuna', 'Corn and soy-marinated crab with tuna from the course', 'Fried shrimp and sweet potato served during the tuna course', 'Tuna sashimi pieces resting before eating', 'Rice roll, rice bowl and spicy fish roe soup at the end of the meal']
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul><li><strong>Restaurant:</strong> Daejin Dowon Tuna (대진도원참치)</li><li><strong>Area:</strong> Jeongja-dong, Bundang, Seongnam, based on the source post.</li><li><strong>Nearest station:</strong> The source says Jeongja Station is nearby, but gives no exit or walking time.</li><li><strong>Parking:</strong> The source says parking was available for up to three hours.</li></ul>'''
        content=f"""
<p>Daejin Dowon Tuna (대진도원참치) is a Jeongja-dong restaurant where the writer celebrated a birthday with an unlimited tuna course. The source visit is especially useful for English readers because it records the 59,000-won Ilpum course, room seating after a reservation, nearby Jeongja Station access, and three-hour parking.</p>
{location_html}
{''.join(img_html[:2])}
<h2>Birthday Dinner in a Private Room</h2>
<p>The visit was for the writer's birthday. A reservation had been made in advance, and the group was guided to a private room. The source also mentions counter seating and table seating, although the exact availability may vary.</p>
<p>Daejin Dowon Tuna serves the meal in a course format while allowing the tuna to be refilled. The staff explained that most tuna cuts could be refilled, except for the belly cut in the standard course.</p>
<h2>Menu and Visit-Time Price</h2>
<ul><li><strong>Ilpum course:</strong> 59,000 won per person.</li><li><strong>Parking:</strong> free for three hours according to the source visit.</li><li><strong>Refills:</strong> the group refilled the tuna approximately three or four times.</li></ul>
<p>This is the price from the February 2026 Naver visit, not a guarantee of the current menu. Current hours and reservation rules were not confirmed in the source.</p>
{''.join(img_html[2:5])}
<h2>Course Dishes Alongside the Tuna</h2>
<p>The meal began with doenjang soup, black-sesame porridge, and basic side dishes. Additional course items included grilled tuna head meat, sweet corn, tuna mixed into soy-marinated crab, and fried shrimp with sweet potato.</p>
<p>The tuna presentation made a strong first impression. The writer recommends letting the tuna sit briefly instead of eating it immediately after it arrives. As it warms slightly, the texture becomes softer and the tuna flavor feels more complete.</p>
{''.join(img_html[5:])}
<h2>Final Meal and Practical Tips</h2>
<p>The meal ended with maki, a rice bowl, and spicy fish roe soup. The writer's wife, who normally does not eat fish roe soup, had two bowls, which became one of the clearest positive details in the source review.</p>
<ul><li>Reserve ahead if you want a private room, based on this visit.</li><li>Jeongja Station is described as close to the restaurant.</li><li>The Ilpum course was 59,000 won per person during the source visit.</li><li>Three-hour parking was mentioned by the writer.</li><li>Eat the tuna slowly and allow it to warm slightly for a softer texture.</li></ul>
<h2>Related Reading on Honesty Road</h2>
<p>If you are comparing Korean seafood and celebration-dinner spots, see <a href="https://hunystyload.blogspot.com/2026/08/chobape-jinsim-gangnam-jagok-review.html">Chobape Jinsim Sushi Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/seongmin-lamb-skewers-sadang-station.html">Seongmin Lamb Skewers Sadang Station Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/tokyo-steak-seohyeon-station-review.html">Tokyo Steak Seohyeon Station Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on the source visit, Daejin Dowon Tuna is a suitable Jeongja option for a special dinner when you want unlimited tuna, course-style side dishes, and room seating. The key planning details are the 59,000-won Ilpum price at the time, reservation-based room dining, nearby Jeongja Station access, and three-hour parking.</p>
<p>#KoreaFood #SeongnamFood #BundangRestaurants #JeongjaRestaurants #TunaSashimi #UnlimitedTuna #KoreanSeafood #SeoulDayTripFood #KoreanRestaurant #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'59,000 won'}
    if store_ko == '채선당송파하비오점':
        blogger_title='Chaeseondang Songpa Habaio Review: Shabu-Shabu, 17,900 Won Dinner and Free Parking'
        search_desc='English review of Chaeseondang Natural Fullness Songpa Habaio (채선당 자연한가득 송파하비오점), based on a March 2026 payday dinner with shabu-shabu, Vietnamese spring-roll ingredients, a 17,900-won dinner and two hours of free parking.'
        labels=['Songpa Restaurants','Seoul Restaurants','Shabu-Shabu','Korean Hot Pot','Garak-dong Food','Chaeseondang','채선당']
        alts=[
            'Chaeseondang Songpa Habaio restaurant food photo',
            'Shabu-shabu ingredients and vegetables at Chaeseondang',
            'Vietnamese spring-roll ingredients from the shabu-shabu meal',
            'Shabu-shabu broth and ingredients cooking at the table',
            'Vegetables and meat prepared for Korean shabu-shabu',
            'Spring rolls from the Chaeseondang dinner',
            'Noodles served after the shabu-shabu meal',
            'Chaeseondang Songpa Habaio interior or table setting',
            'Food detail from the March 2026 dinner visit',
            'Chaeseondang restaurant sign or exterior',
            'Final meal photo from the Songpa Habaio visit'
        ]
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2>
<ul><li><strong>Restaurant:</strong> Chaeseondang Natural Fullness Songpa Habaio (채선당 자연한가득 송파하비오점)</li><li><strong>Area:</strong> Songpa-gu, Seoul, near Garden Five and Songpa Habaio.</li><li><strong>Nearest subway station:</strong> Not confirmed in the source post.</li><li><strong>Parking:</strong> Two hours free according to the source visit.</li></ul>'''
        content=f"""
<p>Chaeseondang Natural Fullness Songpa Habaio (채선당 자연한가득 송파하비오점) is a casual shabu-shabu restaurant near Garden Five in Songpa. This English migration is based on a March 2026 payday dinner: the recorded dinner price was 17,900 won, and the source notes two hours of free parking.</p>
{location_html}
{''.join(img_html[:2])}
<h2>A Payday Dinner Near Garden Five</h2>
<p>The writer and his wife happened to share the same payday and decided to have a good meal after a month of work. They had originally planned to eat shabu-shabu at Garden Five, but the timing became inconvenient, so they searched for a nearby shabu-shabu restaurant instead.</p>
<p>Chaeseondang was a first visit for the writer. The restaurant was not especially large, but the compact setting also made solo dining seem possible based on this visit.</p>
<h2>Menu and Visit-Time Price</h2>
<ul><li><strong>Dinner shabu-shabu:</strong> 17,900 won during the March 2026 source visit.</li><li><strong>Parking:</strong> two hours free, according to the source post.</li></ul>
<p>The price is preserved as a visit-time fact, not a guarantee of the current menu. Current hours, reservations, and subway access were not confirmed in the source.</p>
{''.join(img_html[2:5])}
<h2>Vegetables, Spring Rolls and Noodles</h2>
<p>The meal included vegetables and ingredients for Vietnamese-style spring rolls, which the writer particularly enjoys. One small disappointment was that minced perilla leaves were not available, even though the writer likes adding them.</p>
<p>Even so, the spring rolls were enjoyed, and the group also finished the meal with kalguksu noodles. The writer prefers wrapping the spring-roll ingredients with shabu-shabu broth rather than simply using hot water, a personal eating preference from this visit.</p>
{''.join(img_html[5:])}
<h2>Practical Tips</h2>
<ul><li>The source visit records a 17,900-won dinner price.</li><li>Two hours of free parking was mentioned.</li><li>The restaurant was described as relatively compact.</li><li>The writer thought solo shabu-shabu dining could work here.</li><li>Current prices, hours, reservations, and nearest subway access were not confirmed.</li></ul>
<h2>Related Reading on Honesty Road</h2>
<p>For more Korean comfort-food ideas, see <a href="https://hunystyload.blogspot.com/2026/08/gukga-gongin-jingalbi-seongnam-review.html">Gukga Gongin Jingalbi Seongnam Review</a>, <a href="https://hunystyload.blogspot.com/2026/10/daejin-dowon-tuna-jeongja-review.html">Daejin Dowon Tuna Jeongja Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/ugly-stove-pangyo-review-value-pasta.html">Ugly Stove Pangyo Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on this source visit, Chaeseondang Songpa Habaio is a practical option for a casual shabu-shabu dinner near the Garden Five area. The useful details are the 17,900-won visit-time dinner price, two hours of free parking, spring-roll ingredients, kalguksu finish, and the possibility of solo dining in a compact restaurant.</p>
<p>#KoreaFood #SeoulFood #SongpaRestaurants #ShabuShabu #KoreanHotPot #Chaeseondang #GardenFive #KoreanRestaurant #SoloDiningSeoul #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'17,900 won'}
    if store_ko == '워커힐더뷔페':
        blogger_title='Grand Walkerhill The Buffet Seoul Review: Weekend Lunch, Snow Crab, Lobster and Parking'
        search_desc='English review of The Buffet at Vista Walkerhill Seoul (비스타 워커힐 서울 더뷔페), based on a March 2026 second-anniversary weekend lunch with snow crab, lobster, sushi, steak, parking, and a source-recorded price.'
        labels=['Seoul Hotel Buffets','Walkerhill Seoul','Gwangjin Restaurants','Seoul Restaurants','Hotel Buffet','Weekend Lunch','워커힐더뷔페']
        alts=['Grand Walkerhill The Buffet restaurant interior or entrance photo'] * len([it for it in saved if not is_decorative_image_url(it.get('source',''))])
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '''<h2>Location</h2><ul><li><strong>Restaurant:</strong> The Buffet at Vista Walkerhill Seoul (비스타 워커힐 서울 더뷔페)</li><li><strong>Area:</strong> Gwangjin-gu, Seoul.</li><li><strong>Parking:</strong> Six hours free according to the source visit.</li></ul>'''
        content=f"""
<p>The Buffet at Vista Walkerhill Seoul (비스타 워커힐 서울 더뷔페) is a hotel buffet in Seoul that the writer visited with his wife for their second wedding anniversary. This English migration preserves the practical details from the March 2026 source visit: the weekend lunch price, six-hour free parking, reservation discount, seating and view tips, and the dishes that stood out most.</p>
{location_html}
{''.join(img_html[:3])}
<h2>Anniversary Visit and Weekend Lunch</h2>
<p>The couple chose The Buffet at Grand Walkerhill for a special anniversary meal. They visited for the weekend lunch, and the source records a total of 188,100 won per person for two people. The writer also says that booking through Naver provided a 5% discount, although current prices and discount conditions should be checked before visiting.</p>
<p>Weekend lunch was divided into two sessions. Their reservation was for the first session, 11:00–13:00.</p>
<h2>Parking and Seating Tips</h2>
<p>The source says parking was free for six hours. When driving, the writer recommends parking on basement level 3 and heading toward Vista Walkerhill, because parking in the tower can involve a much longer walk.</p>
<p>Seats are not freely self-selected. The writer understood that seating was assigned in reservation order, and an early reservation resulted in a window table. The source distinguishes between a full Han River view and a partial Lotte World Tower view; this visit received the latter. The writer also heard that the Han River view may be less favorable in the evening, so lunch is the source-backed choice for guests prioritizing that view.</p>
{''.join(img_html[3:8])}
<h2>What We Ate First: Sushi, Snow Crab and Lobster</h2>
<p>The meal began with Japanese dishes. Six sushi varieties were available, and the staff asked which types the diners wanted. The writer's practical suggestion is to ask for one of each variety first, then request more of the favorites.</p>
<p>The standout of this visit was snow crab. Snow crab and lobster were available as unlimited buffet items during the source visit, and the writer found the snow crab exceptionally delicious—better than a previous snow-crab experience in Sokcho, in his personal comparison. Lobster was tried once, while snow crab was returned to repeatedly.</p>
{''.join(img_html[8:18])}
<h2>Soup, Sashimi and Meat</h2>
<p>A welcome soup and gomtang were also part of the meal experience. Gomtang could be ordered by QR code from the table, together with coffee; drinks had to be collected from a separate area near the entrance.</p>
<p>The sashimi selection included white fish, tuna, and konowada served with flounder. The writer especially liked the tuna belly and felt the sashimi came close to the experience of a specialist tuna restaurant, although some cuts were too cold for his preference.</p>
<p>For meat, the couple tried tenderloin steak, lamb chops, and grilled mero. The source gives especially strong praise to the lamb chops and mero, noting little lamb odor and recommending trying them more than once.</p>
{''.join(img_html[18:32])}
<h2>Noodles, Korean Dishes, Pizza and Dessert</h2>
<p>The buffet also had Hamheung-style naengmyeon, both bibim and mul versions, plus rice noodles. The writer found the mul-naengmyeon broth cool and clean, making it feel like a useful reset between rounds of richer food.</p>
<p>Among the Korean dishes, the rice and minari-shrimp jeon were particularly successful for the writer, while the kimchi was less impressive. The pizza was another clear favorite, and the white-truffle pasta stood out more than the tomato and olive-oil pasta.</p>
<p>Dessert included fruit, cake, bread and gelato. The couple had already reached their limit, but finished with something sweet before leaving.</p>
{''.join(img_html[32:])}
<h2>How It Compared With Flavors at Marriott</h2>
<p>The writer compared The Buffet with Flavors at the Marriott, which he had visited the previous year. His personal conclusion was that Walkerhill had better-tasting food, while Marriott had a better atmosphere. His wife shared the same general impression. The Buffet felt more crowded, so the better choice depends on whether food or atmosphere matters more to you.</p>
<h2>Practical Tips</h2>
<ul><li>Weekend lunch source price: 188,100 won per person during the March 2026 visit.</li><li>Source booking tip: Naver reservation was said to provide a 5% discount.</li><li>Parking: six hours free according to the source visit.</li><li>First lunch session: 11:00–13:00.</li><li>Reserve early if you want a window table, because assignment was described as reservation-order based.</li><li>For a Han River view, the source recommends lunch rather than dinner.</li><li>Current prices, discount terms, seating availability and buffet selections may change.</li></ul>
<h2>Related Reading on Honesty Road</h2>
<p>For more Korean buffet and special-occasion dining ideas, see <a href="https://hunystyload.blogspot.com/2026/08/vips-garden-five-songpa-review.html">VIPS Garden Five Songpa Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/gukga-gongin-jingalbi-seongnam-review.html">Gukga Gongin Jingalbi Seongnam Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/umok-apgujeong-rodeo-review-hanwoo.html">Umok Apgujeong Rodeo Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on this source visit, The Buffet at Vista Walkerhill Seoul is a strong anniversary or special-occasion buffet choice for diners who prioritize seafood, especially snow crab, along with lamb chops, mero, pizza and white-truffle pasta. The most useful planning details are the weekend lunch session, reservation-order seating, six-hour parking, and the recommendation to arrive at lunch for a better Han River view.</p>
<p>#KoreaFood #SeoulFood #SeoulHotelBuffet #WalkerhillSeoul #TheBuffet #GwangjinFood #WeekendLunch #SnowCrab #KoreanBuffet #SeoulDateFood #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'188,100 won'}
    if store_ko == '맛있는돈까스':
        blogger_title='Matinneun Donkatsu Daecheong Station Review: Green Onion Pork Cutlet, Cheese Cutlet and Prices'
        search_desc='English review of Matinneun Donkatsu (맛있는돈까스) near Daecheong Station in Seoul, based on a March 2026 dinner with green onion pork cutlet and cheese cutlet.'
        labels=['Daecheong Station Restaurants','Gangnam Restaurants','Seoul Donkatsu','Korean Pork Cutlet','Cheese Cutlet','맛있는돈까스']
        alts=['Matinneun Donkatsu restaurant meal from the Daecheong Station dinner', 'Green onion pork cutlet at Matinneun Donkatsu', 'Cheese pork cutlet served in two pieces', 'Cream soup served before the donkatsu', 'Green onion topping on the pork cutlet', 'Cheese cutlet cut open to show melted cheese', 'Shared green onion and cheese donkatsu meal', 'Final bites from the Matinneun Donkatsu dinner']
        img_html=make_img_html(saved, alts)
        location_html=location_section_from_place(place, blogger_title) or '<h2>Location</h2><p>Matinneun Donkatsu (맛있는돈까스), 638 Gaepo-ro, Gangnam-gu, Seoul. The source hashtags identify the Daecheong Station area; an exact exit and walking time were not confirmed.</p>'
        content=f"""
<p>Matinneun Donkatsu (맛있는돈까스) is a small neighborhood-style pork cutlet restaurant near Daecheong Station in Seoul. This English review is based on a March 2026 after-work dinner featuring green onion pork cutlet and cheese pork cutlet, with the visit-time prices preserved from the source.</p>
{location_html}
<h2>Order and Visit-Time Prices</h2>
<ul><li><strong>Green onion pork cutlet:</strong> 11,000 won</li><li><strong>Cheese pork cutlet:</strong> 11,500 won</li></ul>
<p>These are prices recorded in the March 2026 source post, not a guarantee of the current menu.</p>
{''.join(img_html[:2])}
<h2>A Favorite Neighborhood Donkatsu Stop</h2>
<p>After work, the writer was craving donkatsu and suggested dinner to his wife. Matinneun Donkatsu is where they usually go when they want pork cutlet; the source says that, even though they visit other places too, this restaurant is chosen roughly seven times out of ten. The shop is not presented as a luxurious or spacious restaurant. Its appeal is the familiar, satisfying neighborhood-diner feeling.</p>
<p>A cream soup came first, matching the classic Korean-style Western pork cutlet experience. For the writer, eating the soup before the main dish is part of the fun.</p>
{''.join(img_html[2:4])}
<h2>Green Onion and Cheese Cutlets</h2>
<p>The green onion pork cutlet is topped with a generous-looking pile of shredded green onion. The source writer felt that the green onion helped balance the richness of the fried cutlet while keeping the flavor straightforward and comforting.</p>
<p>The cheese cutlet arrived as two pieces. The couple ordered one of each and shared them, which the source presents as the best combination. Cutting the cheese cutlet soon after it arrived revealed melted cheese, while the green onion cutlet had a more crisp, fresh texture from the topping.</p>
{''.join(img_html[4:])}
<h2>Practical Tips</h2>
<ul><li>The source visit was an after-work dinner with the writer's wife.</li><li>The order was one green onion pork cutlet and one cheese pork cutlet for sharing.</li><li>The source records 11,000 won for the green onion cutlet and 11,500 won for the cheese cutlet.</li><li>The restaurant is described as a small neighborhood donkatsu shop.</li><li>The source hashtags identify the Daecheong Station area, but current hours, parking, reservations, and exact station access were not confirmed.</li></ul>
<h2>Related Reading on Honesty Road</h2>
<p>For more Korean pork cutlet ideas, see <a href="https://hunystyload.blogspot.com/2026/07/bulldog-donkatsu-munjeong-station.html">Bulldog Donkatsu Munjeong Station Review</a>, <a href="https://hunystyload.blogspot.com/2026/08/seoho-donkatsu-pangyo-review-cordon.html">Seoho Donkatsu Pangyo Review</a>, and <a href="https://hunystyload.blogspot.com/2026/08/namsan-donkatsu-sopa-ro-23-review.html">Namsan Donkatsu Review</a>.</p>
<h2>Final Thoughts</h2>
<p>Based on this source visit, Matinneun Donkatsu is a dependable neighborhood option for a classic Korean pork cutlet meal. The green onion and cheese combination works especially well for sharing: the green onion cuts through the richness, while the cheese cutlet adds a warm, stretchy center.</p>
<p>#KoreaFood #SeoulFood #DaecheongStation #GangnamFood #KoreanDonkatsu #PorkCutlet #CheeseCutlet #KoreanRestaurant #SeoulRestaurants #FoodInKorea #KoreaTravelFood</p>
""".strip()
        return {'title':blogger_title,'content':content,'labels':labels,'searchDescription':search_desc,'store_ko':store_ko,'store_en':store_en,'verifyPhrase':'11,000 won'}
    raise RuntimeError('No article template for this post yet: '+title_ko)


def get_token(env):
    tok=env.get('BLOGGER_ACCESS_TOKEN')
    if tok: return tok
    required=['BLOGGER_CLIENT_ID','BLOGGER_CLIENT_SECRET','BLOGGER_REFRESH_TOKEN']
    missing=[k for k in required if not env.get(k)]
    if missing: raise RuntimeError('missing Blogger OAuth env keys: '+', '.join(missing))
    r=requests.post('https://oauth2.googleapis.com/token',data={
        'client_id':env['BLOGGER_CLIENT_ID'], 'client_secret':env['BLOGGER_CLIENT_SECRET'],
        'refresh_token':env['BLOGGER_REFRESH_TOKEN'], 'grant_type':'refresh_token'},timeout=30)
    if r.status_code!=200: raise RuntimeError('OAuth refresh failed: HTTP '+str(r.status_code)+' '+r.text[:200])
    return r.json()['access_token']


def publish(article, env):
    tok=get_token(env)
    url=f'https://www.googleapis.com/blogger/v3/blogs/{BLOG_ID}/posts/?isDraft=false'
    payload={'kind':'blogger#post','blog':{'id':BLOG_ID},'title':article['title'],'content':article['content'],'labels':article['labels'],'customMetaData':article['searchDescription']}
    r=requests.post(url,headers={'Authorization':'Bearer '+tok,'Content-Type':'application/json'},json=payload,timeout=40)
    if r.status_code not in (200,201):
        raise RuntimeError('Blogger publish failed: HTTP '+str(r.status_code)+' '+r.text[:500])
    return r.json()


def verify(url,title,img_count,phrase=None):
    r=requests.get(url,headers=HEAD,timeout=40)
    text=r.text
    phrases=[phrase] if phrase else []
    return {'status':r.status_code,'ok':r.status_code==200,'hasTitle': title in text or html.escape(title) in text, 'hasImages': (img_count == 0) or (text.count('<img')>=min(1,img_count) and ('mblogthumb-phinf.pstatic.net' in text or 'blogthumb.pstatic.net' in text)), 'containsPhrase':any(p and (p in text or html.escape(p) in text) for p in phrases)}


def is_non_food_diary(post):
    """Return True for Today Diary/category spillover posts with no restaurant facts.

    Category 1 contains some 블챌/오늘일기 diary posts. Skip only when the
    extracted title/body has Today Diary markers and no food, restaurant, menu,
    price, or map-place signal; this keeps short food diary entries migratable.
    """
    title = post.get('title', '')
    body = '\n'.join(post.get('paras') or [])
    text = title + '\n' + body
    diary_markers = ['오늘 일기', '오늘일기', '블챌', '일기 챌린지']
    food_markers = ['맛집','식당','카페','떡볶이','버거','돈까스','돈가스','국수','김치','찌개','닭갈비','스시','피자','탕수육','파스타','스테이크','송어','횟집','냉면','오므라이스','샐러드','메뉴','가격','주문','먹','맛']
    has_food_signal = any(marker in text for marker in food_markers) or bool(re.search(r'\d[\d,]*\s*원', text))
    return any(marker in text for marker in diary_markers) and not post.get('places') and not has_food_signal


def is_out_of_scope_non_restaurant(post):
    """Return True for clearly non-food product posts in the category spillover."""
    title = post.get('title', '')
    body = '\n'.join(post.get('paras') or [])
    text = title + '\n' + body
    product_markers = ['베개', '필로우', '매트리스', '침대', '가전', '제품', '실사용기', '사용기', '언박싱', '텀블러', '화장품']
    food_markers = ['맛집', '식당', '카페', '메뉴', '주문', '음식', '치킨', '국수', '떡볶이', '돈까스', '고기집', '샤브샤브']
    return any(marker in text for marker in product_markers) and not any(marker in text for marker in food_markers)


def is_non_review_promo(post):
    """Return True for event/referral posts that are not first-hand restaurant reviews.

    Some posts in the Tasty Road category are brand/event announcements rather
    than restaurant/cafe visits. Do not publish these as English restaurant
    reviews when there is no place block, no ordered menu/price, and the text is
    mainly an event/referral notice.
    """
    title = post.get('title', '')
    body = '\n'.join(post.get('paras') or [])
    text = title + '\n' + body
    promo_markers = ['응모', '이벤트', '추천인', '당첨', '티켓', '회원가입', '어플', '앱']
    review_markers = ['다녀왔', '방문', '주문', '먹었', '먹고', '가격', '메뉴', '맛집', '식당', '카페']
    has_promo_signal = sum(1 for marker in promo_markers if marker in text) >= 2
    has_review_signal = any(marker in text for marker in review_markers) or bool(re.search(r'\d[\d,]*\s*원', text)) or bool(post.get('places'))
    return has_promo_signal and not has_review_signal


def skip_post(state, post, reason):
    rec={'naverLogNo':post['logNo'],'naverTitle':post['title'],'naverDate':post['date'],'reason':reason,'htmlPath':post['htmlPath'],'skippedAt':datetime.now(KST).isoformat(timespec='seconds')}
    if str(post['logNo']) not in {str(x.get('naverLogNo')) for x in state.get('skipped',[])}:
        state.setdefault('skipped',[]).append(rec)
    tmp=STATE.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(STATE)


def main():
    state=json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {'migrated':[]}
    migrated={str(x.get('naverLogNo')) for x in state.get('migrated',[])}
    skipped={str(x.get('naverLogNo')) for x in state.get('skipped',[])}
    candidates=fetch_candidates()
    chosen=None
    for it in candidates:
        if str(it['logNo']) not in migrated and str(it['logNo']) not in skipped:
            chosen=it; break
    if not chosen:
        print(json.dumps({'silent':True},ensure_ascii=False)); return
    post=parse_post(str(chosen['logNo']))
    if post['logNo']=='222374920024':
        skip_post(state, post, 'Skipped non-food Today Diary entry: no restaurant, food, menu, location, price, or map block.')
        return main()
    if is_non_food_diary(post):
        skip_post(state, post, 'Skipped non-food Today Diary/category spillover entry: no restaurant, food, menu, location, price, or map block.')
        return main()
    if is_non_review_promo(post):
        skip_post(state, post, 'Skipped promotional event/referral post in Tasty Road category: no first-hand restaurant/cafe visit, ordered menu, price, or place-map facts to migrate as an English restaurant review.')
        return main()
    if is_out_of_scope_non_restaurant(post):
        skip_post(state, post, 'Skipped clearly non-restaurant product review in Tasty Road category; migration scope is restaurant/cafe food posts only.')
        return main()
    store_ko, store_en=infer_store(post['title'],post['paras'])
    yymmdd=datetime.fromtimestamp((chosen.get('addDate') or 0)/1000, KST).strftime('%y%m%d') if chosen.get('addDate') else datetime.now(KST).strftime('%y%m%d')
    folder=PHOTO_ROOT/(yymmdd+sanitize(store_ko,20))
    saved=download_images(post['images'], folder)
    if not saved and post['images']:
        raise RuntimeError('no images saved despite images found')
    article=make_article(post,saved)
    env=load_env()
    pub=publish(article, env)
    public_url=pub.get('url')
    ver=verify(public_url, article['title'], len(saved), article.get('verifyPhrase'))
    if not (ver['ok'] and ver['hasTitle'] and ver['hasImages'] and ver['containsPhrase']):
        raise RuntimeError('verification failed: '+json.dumps(ver,ensure_ascii=False)+' url='+str(public_url))
    rec={'naverLogNo':post['logNo'],'naverTitle':post['title'],'naverDate':post['date'],'bloggerTitle':article['title'],'bloggerUrl':public_url,'bloggerPostId':pub.get('id'),'photoFolder':str(folder),'imageCount':len(saved),'migratedAt':datetime.now(KST).isoformat(timespec='seconds'),'verified':ver}
    state.setdefault('migrated',[]).append(rec)
    tmp=STATE.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(STATE)
    print(json.dumps({'record':rec,'htmlPath':post['htmlPath']},ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
