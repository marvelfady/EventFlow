// Optional developer test: node test_ux_ui.js
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const elements=new Map();let handlers={},intervals=new Map(),timer=0;
const node=id=>{if(!elements.has(id))elements.set(id,{innerHTML:'',textContent:'',value:'',dataset:{},hidden:false,disabled:false,contains:()=>false,setAttribute(){},scrollIntoView(){},querySelectorAll:()=>[],querySelector:()=>null});return elements.get(id);};
const sandbox={document:{getElementById:node,querySelectorAll:s=>handlers[s]||[],activeElement:null},window:{addEventListener(){},scrollTo(){},print(){}},location:{hash:'#overview'},setInterval(fn,ms){intervals.set(++timer,{fn,ms});return timer;},clearInterval(id){intervals.delete(id)},setTimeout(){},clearTimeout(){},confirm:()=>true,console,fetch:async()=>({ok:true,json:async()=>({})})};
vm.createContext(sandbox);vm.runInContext(fs.readFileSync(path.join(__dirname,'web/app.js'),'utf8').replace('refresh().then(render).catch(e=>{main.textContent=e.message;});',''),sandbox);const run=code=>vm.runInContext(code,sandbox);
const start=new Date(Date.now()+86400000).toISOString(),events=[{id:1,name:'Music & theatre',starts:start,venue:'Hall',image:'music.jpg',status:'Published',category:'Music',standard:45000,vip:75000},{id:2,name:'Second event',starts:start,venue:'Hall',image:'arts.jpg',status:'Published',category:'Theatre',standard:50000,vip:80000}];
const ticket={seat:'S1-1',kind:'Standard',price:45000,code:'0123456789ABCDEF',active:1,admitted:0},b={id:1,event_id:1,name:events[0].name,customer:'A < B',venue:'Hall',starts:start,created:start,total:45000,status:'Confirmed',tickets:[ticket],image:'music.jpg'},cancelled={...b,id:2,event_id:2,status:'Cancelled',tickets:[{...ticket,active:0}]};
sandbox.sample={user:{id:1,role:'admin',name:'Admin',email:'admin@example.test'},events,venues:[],bookings:[b,cancelled],notifications:[{id:1,is_read:0,message:'New order',created:start}]};run('state=sample;');
assert.match(run('eventActions(state.events[0])'),/Cancel event/);
assert.doesNotMatch(run('eventActions(state.events[0])'),/delete_event/);
assert.match(run('eventActions(state.events[1])'),/archive_event/);
assert.doesNotMatch(run('eventActions(state.events[1])'),/delete_event/);
assert.match(run('eventActions({id:3,status:"Published"})'),/delete_event/);
run('state.bookings[0].tickets[0].admitted=1');assert.doesNotMatch(run('eventActions(state.events[0])'),/cancel_event/);
run('state.bookings[0].tickets[0].admitted=0;state.bookings[0].status="Cancelled";state.bookings[0].tickets[0].active=0;state.bookings[0].cancel_reason="Event cancelled by administrator";state.bookings[0].refund_amount=45000;');
run('adminOrder(1)');assert.match(node('main').innerHTML,/Simulated refund recorded/);assert.doesNotMatch(node('main').innerHTML,/data-admit=/);
run('state.user={id:2,role:"customer"};tickets()');assert.match(node('main').innerHTML,/Event cancelled by administrator/);assert.match(node('main').innerHTML,/Simulated refund recorded/);assert.doesNotMatch(node('main').innerHTML,/api\/ticket-qr/);
console.log('PASS: safe management actions and cancelled order refund rendering.');
