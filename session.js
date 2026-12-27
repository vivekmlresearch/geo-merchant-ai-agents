export const config = fetch('/config',{cache:'no-store'}).then(r=>r.json());
export const session = config.then(async c=>{
  if(c.local) return null;
  if(!c.firebaseKey || !c.project) throw Error('Configure Firebase web sign-in on the server.');
  const root='https://www.gstatic.com/firebasejs/11.10.0/';
  const [{initializeApp}, sdk]=await Promise.all([import(root+'firebase-app.js'),import(root+'firebase-auth.js')]);
  const app=initializeApp({apiKey:c.firebaseKey,projectId:c.project,authDomain:c.project+'.firebaseapp.com'});
  const auth=sdk.getAuth(app);
  await sdk.setPersistence(auth,sdk.browserSessionPersistence);
  await auth.authStateReady();
  return {sdk,auth};
});
session.catch(()=>{});
window.getIdToken=async()=>{
  const s=await session;
  if(!s) return;
  if(!s.auth.currentUser) throw Error('Sign in from the merchant dashboard first.');
  return s.auth.currentUser.getIdToken();
};
