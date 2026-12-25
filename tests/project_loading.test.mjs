import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
const source=readFileSync(new URL('../frontend/components/ProjectSpace.vue',import.meta.url),'utf8').split('<script setup>')[1].split('</script>')[0].replace(/^import .*$/gm,'')
function setup(api){
  const ctx={defineEmits:()=>()=>{},defineProps:()=>({api,user:{id:'u'},active:true}),ref:value=>({value}),computed:fn=>({get value(){return fn()}}),onMounted:()=>{},onUnmounted:()=>{},watch:()=>{},window:{location:{hash:""}},Date}
  vm.createContext(ctx)
  vm.runInContext(source+'\nglobalThis.state={refresh,ready,selected,members,view,error,onFocus,switchProject,search,filteredProjects,busy,openView,inbox,invite,email,sent};',ctx)
  return ctx.state
}
const overview={projects:[{id:'p',role:'owner'}],invitations:[]}
test('workspace opens with one request and stays visible during refresh',async()=>{
  let resolve;const calls=[]
  const s=setup(path=>{calls.push(path);return calls.length===1?Promise.resolve(overview):new Promise(r=>resolve=r)})
  await s.refresh();assert.equal(s.ready.value,true);assert.equal(calls.length,1)
  const pending=s.refresh();assert.equal(s.ready.value,true);assert.equal(s.selected.value.id,'p')
  resolve(overview);await pending
  s.onFocus();assert.equal(calls.length,2,'focus inside cooldown does not refetch')
})
test('settings requests run together only when settings are opened',async()=>{
  const calls=[];const finish=[]
  const s=setup(path=>{calls.push(path);return path.endsWith('overview')?Promise.resolve(overview):new Promise(r=>finish.push(r))})
  await s.refresh();assert.equal(calls.length,1)
  s.view.value='members';const pending=s.refresh()
  await new Promise(setImmediate);assert.equal(finish.length,2)
  finish.forEach(r=>r([]));await pending
})
test('temporary failure preserves workspace; loss of access clears it',async()=>{
  let failure;const s=setup(()=>failure?Promise.reject(failure):Promise.resolve(overview))
  await s.refresh();failure=new Error('Offline');await s.refresh()
  assert.equal(s.selected.value.id,'p');assert.equal(s.ready.value,true)
  failure=Object.assign(new Error('Denied'),{status:403});await s.refresh()
  assert.equal(s.selected.value,null);assert.equal(s.ready.value,false)
})


test('search filters projects and switching opens the selected workspace',async()=>{
 const s=setup(()=>Promise.resolve({projects:[{id:'one',name:'Customer insights',role:'owner'},{id:'two',name:'Sales',role:'reviewer'}],invitations:[]}))
 await s.refresh();s.search.value=' sales '
 assert.equal(s.filteredProjects.value.length,1)
 assert.equal(s.filteredProjects.value[0].id,'two')
 s.view.value='members';s.switchProject({target:{value:'two'}})
 await new Promise(setImmediate)
 assert.equal(s.selected.value.id,'two');assert.equal(s.view.value,'studio')
})

test('project switching is immediate and does not request the project list again',async()=>{
 let calls=0;const s=setup(()=>{calls++;return Promise.resolve({projects:[{id:'one',name:'One',role:'owner'},{id:'two',name:'Two',role:'data_scientist'}],invitations:[]})})
 await s.refresh();s.switchProject({target:{value:'two'}})
 assert.equal(s.selected.value.id,'two');assert.equal(calls,1);assert.equal(s.busy.value,false)
})
test('opening Invitations fetches new inbox items',async()=>{
 const s=setup(path=>Promise.resolve(path==='/projects/overview'?{projects:[],invitations:[]}:[{id:'new'}]))
 await s.refresh();s.openView('invitations');await new Promise(setImmediate)
 assert.equal(s.inbox.value[0].id,'new')
})
test('creating an invitation adds it immediately without reloading all projects',async()=>{
 const calls=[];const s=setup((path,method,body)=>{calls.push(path);return Promise.resolve(path==='/projects/overview'?overview:{id:'invite',email:body.email,role:body.role,email_status:'not_configured'})})
 await s.refresh();s.email.value=' person@example.com ';await s.invite()
 assert.equal(s.sent.value[0].email,'person@example.com');assert.equal(calls.length,2);assert.equal(s.email.value,'')
})
