// Tests the actual frontend's in-memory demo transport, no DOM rendering required.
const vm=require('node:vm'), fs=require('node:fs'), assert=require('node:assert/strict'), path=require('node:path');
const node={addEventListener(){},classList:{toggle(){},remove(){}},replaceChildren(){}};
const ctx=vm.createContext({document:{getElementById:()=>Object.create(node),querySelector:()=>Object.create(node),querySelectorAll:()=>[]},URL,Blob,structuredClone,console,assert});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../app.js'),'utf8'),ctx);
vm.runInContext(`
resetDemo();
assert.equal(demoAPI('/api/rooms','GET').rooms.length,4);
assert.equal(demoAPI('/api/messages/42?limit=2','GET').items.length,2);
assert.equal(demoAPI('/api/messages/42?limit=2','GET').next_cursor,'2');
assert.ok(demoAPI('/api/search?roomId=42&q=Go','GET').items.length);
const created=demoAPI('/api/rooms','POST',{name:'QA',description:'Test'}).room;
demoAPI('/api/rooms/'+created.id,'PUT',{name:'Updated'});
assert.equal(demoAPI('/api/rooms','GET').rooms.find(r=>r.id===created.id).name,'Updated');
demoAPI('/api/rooms/'+created.id+'/members','POST',{user_id:2});
assert.equal(demoAPI('/api/rooms','GET').rooms.find(r=>r.id===created.id).member_count,2);
demoAPI('/api/rooms/'+created.id,'DELETE');
assert.equal(demoAPI('/api/rooms','GET').rooms.length,4);
demoAPI('/api/notifications/preferences','PUT',{email_enabled:false,webhook_enabled:false});
assert.equal(demoAPI('/api/notifications/preferences','GET').email_enabled,false);
demoAPI('/api/notifications/demo-1/read','POST');assert.equal(demoAPI('/api/notifications','GET').items[0].read,true);
assert.equal(demoAPI('/api/admin/stats','GET').message_count,7);
console.log('PASS: demo room CRUD, member management, history pagination, search, settings, notifications, analytics');
`,ctx);
