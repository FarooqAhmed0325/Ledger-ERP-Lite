import {NextRequest, NextResponse} from 'next/server';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
const MAX_BODY = 6 * 1024 * 1024;
async function handle(request: NextRequest, context: {params: Promise<{path?: string[]}>}) {
  const {path = []} = await context.params;
  if (path.some(p => !/^[a-zA-Z0-9_-]+$/.test(p))) return NextResponse.json({error:'Invalid endpoint.'},{status:400});
  const base = new URL(process.env.BACKEND_URL || 'http://127.0.0.1:8000');
  if (!['http:','https:'].includes(base.protocol) || base.username || base.password) throw new Error('Invalid BACKEND_URL');
  const target = new URL('/' + path.map(encodeURIComponent).join('/') + (path.length ? '/' : ''),base);
  target.search = request.nextUrl.search;
  const headers = new Headers();
  for (const key of ['cookie','content-type','x-csrftoken','origin','referer','accept']) {
    const value = request.headers.get(key); if(value) headers.set(key,value);
  }
  headers.set('x-erp-api','1');
  // Only enable behind the supplied private-network reverse proxy, which overwrites these headers.
  if (process.env.TRUST_PROXY === 'true' && process.env.INTERNAL_PROXY_TOKEN) {
    headers.set('x-ledger-proxy-token',process.env.INTERNAL_PROXY_TOKEN);
    headers.set('x-real-ip',request.headers.get('x-real-ip') || 'unknown');
    headers.set('x-forwarded-proto','https');
  }
  let body: Uint8Array | undefined;
  if (!['GET','HEAD'].includes(request.method)) {
    if (Number(request.headers.get('content-length') || 0)>MAX_BODY) return NextResponse.json({error:'Upload is too large.'},{status:413});
    const reader=request.body?.getReader(); const chunks:Uint8Array[]=[]; let size=0;
    if(reader) while(true) {
      const next=await reader.read(); if(next.done) break; size+=next.value.length;
      if(size>MAX_BODY){await reader.cancel();return NextResponse.json({error:'Upload is too large.'},{status:413});}
      chunks.push(next.value);
    }
    body=new Uint8Array(size); let offset=0; for(const chunk of chunks){body.set(chunk,offset);offset+=chunk.length;}
  }
  try {
    const upstream=await fetch(target,{method:request.method,headers,body:body as BodyInit|undefined,redirect:'manual',cache:'no-store',signal:AbortSignal.timeout(60000)});
    const out = new Headers({'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'});
    for(const cookie of upstream.headers.getSetCookie()) out.append('Set-Cookie',cookie);
    if(upstream.status>=300 && upstream.status<400){
      const redirect=upstream.headers.get('location') || '/';
      if(!redirect.startsWith('/') || redirect.startsWith('//') || redirect.includes('\\')) return NextResponse.json({error:'Invalid redirect.'},{status:502});
      out.set('Content-Type','application/json');
      return new NextResponse(JSON.stringify({redirect}),{headers:out});
    }
    for(const key of ['content-type','content-disposition','content-security-policy','allow','retry-after']){
      const value=upstream.headers.get(key); if(value) out.set(key,value);
    }
    return new NextResponse(upstream.body,{status:upstream.status,headers:out});
  } catch {
    return NextResponse.json({error:'The backend is unavailable. Check that both services are running.'},{status:503,headers:{'Cache-Control':'no-store'}});
  }
}
export {handle as GET, handle as POST, handle as HEAD, handle as OPTIONS};
