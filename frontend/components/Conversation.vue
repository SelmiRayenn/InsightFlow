<script setup>
import {ref,onMounted} from 'vue'
import AgentPlan from './AgentPlan.vue'

const props=defineProps({api:Function,path:String,base:String,editable:Boolean,name:String})
const emit=defineEmits(['saved','attach'])
const messages=ref([]), prompt=ref(''), busy=ref(false), error=ref(''), plan=ref(null)
const memory=ref({enabled:false,counts:{}}), loaded=ref(false)
const examples=['What should I clean first?', 'Prepare this dataset', 'Explain the strongest correlations']
async function preferences(change=''){
  memory.value=await props.api(props.base+'/preferences/me'+change,change?'PUT':'GET')
}
const learning=ref({enabled:false,metrics:{}}), syncing=ref(false)
async function science(query=''){
  if(!props.editable || syncing.value)return
  syncing.value=true
  try{
    learning.value=await props.api(props.base+'/learning/me'+query,query?'PUT':'GET')
  }catch(e){error.value=e.message}
  finally{syncing.value=false}
}
async function load(){
  try {
    const [history]=await Promise.all([props.api(props.path+'/thread'),preferences(),science()])
    messages.value=history
    loaded.value=true
  }catch(e){error.value=e.message}
}
onMounted(load)
async function control(action){
  error.value=''
  try{
    if(action==='clear'){
      await props.api(props.path+'/thread','DELETE')
      messages.value=[]
    }else{
      await preferences('?enabled='+(action==='toggle'?!memory.value.enabled:memory.value.enabled)+'&reset='+(action==='reset'))
    }
  }catch(e){error.value=e.message}
}
async function ask(){
  const question=prompt.value.trim()
  if(!question || busy.value)return
  error.value='';busy.value=true
  const turn={question,answer:''}
  messages.value.push(turn)
  prompt.value=''
  try{
    const response=await props.api(props.path+'/assistant','POST',{question})
    messages.value[messages.value.length-1]={question,answer:response.answer,notice:response.notice}
    if(response.run)plan.value?.show(response.run)
  }catch(e){
    messages.value.pop();error.value=e.message;prompt.value=question
  }finally{busy.value=false}
}
function onEnter(event){
  if(event.isComposing || event.shiftKey)return
  event.preventDefault()
  ask()
}
</script>

<template>
<section class="conversation-workspace">
  <details class="memory">
    <summary>Personalization · {{memory.enabled?'On':'Off'}} · {{Object.keys(memory.counts).length}} learned contexts</summary>
    <p>Only your decisions in this project count. After repeated choices, I can suggest the same option for a matching column. You still approve every change.</p>
    <p v-for="(counts,key) in memory.counts" :key="key">{{key}} — {{Object.entries(counts).map(([name,n])=>name+' × '+n).join(', ')}}</p>
    <div class="conversation-actions">
      <button :disabled="busy || !loaded" @click="control('toggle')">{{memory.enabled?'Pause learning':'Enable learning'}}</button>
      <button :disabled="busy || !loaded" @click="control('reset')">Forget preferences</button>
      <button :disabled="busy || !loaded" @click="control('clear')">Clear this chat</button>
    </div>
    <small>Changes affect new plans. Existing plans and project audit records are separate.</small>
  </details>
  <details v-if="editable" class="memory">
    <summary>Experiment learning &middot; {{learning.enabled?'On':'Off'}} &middot; {{learning.active}}</summary>
    <p>Use your last 500 cleaning experiments in this project to rank methods. This saves statistical features and normalized validation errors separately from your preferences.</p>
    <p>{{learning.metrics.trials || 0}} trials across {{learning.metrics.sources || 0}} original datasets. After three originals, each is held out in turn. A private ranking is activated only if it reduces average selection error. All four methods still run.</p>
    <p v-if="learning.metrics.sources>=3">Average excess error in standard deviations &middot; public {{learning.metrics.public_regret.toFixed(4)}} / private {{learning.metrics.candidate_regret.toFixed(4)}}</p>
    <div class="conversation-actions">
      <button :disabled="busy || syncing || !loaded" @click="science('?enabled='+!learning.enabled)">{{learning.enabled?'Pause experiment learning':'Enable experiment learning'}}</button>
      <button :disabled="busy || syncing || !learning.revision" @click="science('?enabled=false&reset=true')">Forget experiment learning</button>
    </div>
    <small>Reset deletes your private ranking and training examples. Project results stay available.</small>
  </details>
  <div v-if="loaded && !messages.length" class="conversation-welcome">
    <span class="studio-mark">IF</span>
    <h2>What would you like to find out?</h2>
    <p>{{name}} · Ask a question or describe the changes you want to review.</p>
    <div class="conversation-starters">
      <button v-for="item in examples" :key="item" :disabled="busy" @click="prompt=item;ask()">{{item}} ↗</button>
    </div>
  </div>
  <div class="conversation-thread" aria-live="polite">
    <template v-for="(turn,i) in messages" :key="i">
      <article class="conversation-message from-user">{{turn.question}}</article>
      <article class="conversation-message"><strong>InsightFlow</strong><p>{{turn.answer || 'Working on your request…'}}</p><small>{{turn.notice}}</small></article>
    </template>
  </div>
  <AgentPlan v-if="editable" ref="plan" :api="api" :path="path" @changed="preferences();science()" @saved="(id,train)=>emit('saved',id,train)"/>
  <p v-if="error" role="alert" class="notice error">{{error}} <button v-if="!loaded" @click="load">Retry</button></p>
  <form class="conversation-composer" @submit.prevent="ask">
    <textarea aria-label="Question" v-model="prompt" @keydown.enter="onEnter" rows="3" maxlength="2000" placeholder="Ask about this CSV or type “Prepare this dataset and predict …”"></textarea>
    <div><button type="button" v-if="editable" @click="emit('attach')">＋ Attach CSV</button><button :disabled="!loaded || busy || !prompt.trim()">Send</button></div>
  </form>
  <p class="conversation-footnote">Your chat is private to this dataset version. The configured model can receive your request, recent messages and summaries.</p>
</section>
</template>

<style scoped>
.memory{border-bottom:1px solid #8799aa45;padding:12px 0;font-size:.9rem;overflow-wrap:anywhere}
.memory summary{cursor:pointer;font-weight:600}
.memory small{display:block;margin:10px 0}
.conversation-message{white-space:pre-wrap;overflow-wrap:anywhere}
</style>
