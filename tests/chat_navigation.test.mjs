import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
function component(file,expose,extras={}){
 const source=readFileSync(new URL('../frontend/components/'+file,import.meta.url),'utf8').split('<script setup>')[1].split('</script>')[0].replace(/^import .*$/gm,'')
 const ctx={defineProps:()=>({page:'workspace'}),defineEmits:()=>()=>{},defineExpose:()=>{},ref:value=>({value}),watch:()=>{},onMounted:()=>{},onUnmounted:()=>{},onActivated:()=>{},onDeactivated:()=>{},crypto:{randomUUID:()=> 'test-request'},nextTick:async fn=>fn?.(),document:{},window:{matchMedia:()=>({matches:true})},...extras}
 vm.createContext(ctx);vm.runInContext(source+'\nglobalThis.state={'+expose+'}',ctx);return ctx
}
test('Enter submits a question while Shift Enter and composition do not',async()=>{
 const {state:s}=component('Conversation.vue','prompt,messages,onEnter',{computed:fn=>({get value(){return fn()}}),defineProps:()=>({project:{id:'p'},api:async()=>({mode:'local',answer:'Measured dataset summary'})})})

 s.prompt.value='Explore this dataset';s.onEnter({shiftKey:true});assert.equal(s.messages.value.length,0)
 s.onEnter({isComposing:true});assert.equal(s.messages.value.length,0)
 s.onEnter({preventDefault:()=>{}});await new Promise(setImmediate);assert.equal(s.messages.value.length,1);assert.equal(s.messages.value[0].answer,'Measured dataset summary');assert.equal(s.prompt.value,'')
})
test('guide commands open workspace tools without sending the prompt to a provider',async()=>{
 const events=[]
 const {state}=component('Conversation.vue','ask,prompt,messages',{defineEmits:()=> (...args)=>events.push(args),defineProps:()=>({profile:{columns:[{name:'income',type:'numeric',unique:40,missing:2}]}})})
 for(const [text,view] of [['Show me the dataset history','History'],['Give me an overview of this dataset','Overview'],['Explain the income column','Explore'],['Show the distribution of income','Explore'],['Show cleaning tools','Clean'],['Compare models','Models'],['Show version reviews','Review'],['Export PDF','PDF']]){
  state.prompt.value=text
  await state.ask()
  assert.equal(events.at(-1)[1],view)
  if(text.includes('income'))assert.equal(events.at(-1)[2],'income')
 }
})
