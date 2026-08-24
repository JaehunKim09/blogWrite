const all=[];
for (let page=1;page<=20;page++){
 const url=`https://m.blog.naver.com/api/blogs/kknuhet/post-list?categoryNo=1&page=${page}&itemCount=30`;
 const r=await fetch(url,{headers:{'User-Agent':'Mozilla/5.0','Referer':'https://m.blog.naver.com/kknuhet'}});
 const j=await r.json();
 const items=j?.result?.items||[];
 console.log('page',page,'items',items.length);
 if(!items.length) break;
 for(const it of items){all.push({logNo:String(it.logNo), title:it.titleWithInspectMessage, addDate:it.addDate||it.postAddDate||it.postDate, url:it.postUrl});}
}
console.log('total',all.length);
for(const it of all.slice().reverse()) console.log(it.logNo, it.addDate, it.title);
