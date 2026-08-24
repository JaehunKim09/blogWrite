const logNo = '224157594097';
const urls = [
`https://m.blog.naver.com/PostView.naver?blogId=kknuhet&logNo=${logNo}&navType=by`,
`https://m.blog.naver.com/api/blogs/kknuhet/posts/${logNo}`,
`https://m.blog.naver.com/api/blogs/kknuhet/posts/${logNo}?withPostContent=true`,
`https://blog.naver.com/PostView.naver?blogId=kknuhet&logNo=${logNo}`
];
for (const url of urls) {
 const r = await fetch(url,{headers:{'User-Agent':'Mozilla/5.0','Referer':'https://m.blog.naver.com/kknuhet'}});
 const t = await r.text();
 console.log('\nURL',url,'status',r.status,'ct',r.headers.get('content-type'),'len',t.length);
 console.log(t.slice(0,700));
}
