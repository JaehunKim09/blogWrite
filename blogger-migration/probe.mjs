const urls = [
'https://blog.naver.com/PostTitleListAsync.naver?blogId=kknuhet&viewdate=&currentPage=1&categoryNo=1&parentCategoryNo=1&countPerPage=30',
'https://blog.naver.com/PostTitleListAsync.naver?blogId=kknuhet&currentPage=1&categoryNo=1&countPerPage=30',
'https://m.blog.naver.com/api/blogs/kknuhet/post-list?categoryNo=1&itemCount=30&page=1',
'https://m.blog.naver.com/api/blogs/kknuhet/post-list?categoryNo=1&page=1',
'https://m.blog.naver.com/api/blogs/kknuhet/categories/1/post-list?page=1&itemCount=30'
];
for (const url of urls) {
  try {
    const r = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0', 'Referer':'https://m.blog.naver.com/kknuhet' } });
    const t = await r.text();
    console.log('\nURL', url, 'status', r.status, 'ct', r.headers.get('content-type'), 'len', t.length);
    console.log(t.slice(0,500));
  } catch(e) { console.log('ERR', url, e.message); }
}
