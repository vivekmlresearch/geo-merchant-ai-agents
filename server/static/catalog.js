// Audit in the browser. Tokens and product records are never written to storage.
export function auditCatalog(data) {
  const items = Array.isArray(data) ? data : data?.products;
  if (!Array.isArray(items) || !items.length || items.length > 10000) {
    throw Error('Choose a Merchant API JSON export with 1 to 10,000 products.');
  }
  const counts = {checked:items.length, title:0, price:0, availability:0, issues:0};
  for (const p of items) {
    if (!p?.offerId || !p.productAttributes || typeof p.productAttributes !== 'object') {
      throw Error('Expected processed products with offerId and productAttributes.');
    }
    const a=p.productAttributes;
    if (!a.title?.trim()) counts.title++;
    const price=Number(a.price?.amountMicros);
    if (!Number.isFinite(price)||price<=0||!a.price?.currencyCode) counts.price++;
    if (!a.availability||a.availability==='AVAILABILITY_UNSPECIFIED') counts.availability++;
    if (p.productStatus?.itemLevelIssues?.length) counts.issues++;
  }
  return counts;
}
export async function fetchCatalog(clientId, account) {
  if(!/^\d{1,32}$/.test(account)) throw Error('Enter a numeric Merchant Center account ID.');
  if (!clientId || !window.google?.accounts?.oauth2) throw Error('Configure Google OAuth to read Merchant Center.');
  const token=await new Promise((ok,fail)=>window.google.accounts.oauth2.initTokenClient({
    client_id:clientId,scope:'https://www.googleapis.com/auth/content',
    callback:r=>r.access_token?ok(r.access_token):fail(Error('Google permission declined')),
    error_callback:()=>fail(Error('Authorization cancelled'))
  }).requestAccessToken());
  const url='https://merchantapi.googleapis.com/products/v1/accounts/'+account+'/products?pageSize=100';
  const r=await fetch(url,{headers:{Authorization:'Bearer '+token},cache:'no-store',redirect:'error'});
  if (!r.ok) throw Error('Check Merchant API access and account permissions.');
  return r.json();
}
