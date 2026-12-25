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
