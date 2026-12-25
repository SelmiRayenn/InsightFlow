<script setup>
import {ref, onMounted, onUnmounted} from 'vue'
const props=defineProps({api:Function,path:String})
const emit=defineEmits(['saved','changed'])
const job=ref(null), choices=ref([]), train=ref(false), error=ref(''), busy=ref(false)
let timer, disposed=false, seq=0
function show(value) {
  clearTimeout(timer)
  job.value=value
  if(value?.status==='review'){
    emit('changed')
    choices.value=value.plan.steps.map(step=>step.default || (step.operation==='remove_duplicates'?'skip':step.operation))
    train.value=Boolean(value.plan.model?.target)
  }
  if(!disposed && ['running','queued'].includes(value?.status)) timer=setTimeout(refresh,2200)
}
async function refresh(){
  const token=++seq
  try{
    const result=await props.api(props.path+'/agent')
    if(token===seq && !disposed) { error.value='';show(result.run) }
  }catch(e){ if(token===seq) error.value=e.message }
}
async function start(goal){
  if(busy.value)return
  busy.value=true;error.value='';seq++;clearTimeout(timer)
  try{show(await props.api(props.path+'/agent','POST',{goal}));return true}
  catch(e){error.value=e.message;await refresh();error.value=e.message;return false}
  finally{busy.value=false}
}
async function decide(reject){
  busy.value=true;error.value='';seq++;clearTimeout(timer)
  try{
    const result=await props.api(props.path+'/agent/'+job.value.id,'POST',{choices:choices.value,train:train.value,reject})
    job.value=null
    emit('changed')
    if(!reject && !disposed) emit('saved',result.id,train.value)
  }catch(e){error.value=e.message}
  finally{busy.value=false}
}
onMounted(refresh)
onUnmounted(()=>{disposed=true;clearTimeout(timer)})
defineExpose({show(value){seq++;show(value)}})
</script>

<template>
  <p v-if="error" role="alert">{{error}} <button @click="refresh">Refresh plan</button></p>
  <section class="data-panel plan" v-if="job && !['rejected','approved'].includes(job.status)">
    <span class="eyebrow">INSIGHTFLOW AGENT</span>
    <h2 role="status">{{job.stage}}</h2>
    <p>{{job.goal}}</p>
    <template v-if="job.status==='review'">
      <p v-for="note in job.plan.notes" :key="note">{{note}}</p>
      <div v-if="job.plan.critic" class="critic" :class="job.plan.critic.status">
        <strong>Critic · {{job.plan.critic.status}}</strong>
        <p v-for="item in job.plan.critic.blocked" :key="item">{{item}}</p>
        <p v-for="item in job.plan.critic.warnings" :key="item">{{item}}</p>
      </div>
      <article v-for="(step,i) in job.plan.steps" :key="i">
        <label>{{step.column || 'Exact duplicates'}} · {{step.count}} affected
          <select v-model="choices[i]" :disabled="busy">
            <option :value="step.operation">{{step.method ? 'Measured winner: '+step.method : step.operation.replaceAll('_',' ')}}</option>
            <option v-if="['experiment','median'].includes(step.operation)" value="mean">Mean</option>
            <option v-if="['experiment','mean'].includes(step.operation)" value="median">Median</option>
            <option value="skip">Skip</option>
          </select>
        </label>
        <small v-if="step.reason">{{step.reason}}</small>
        <details v-if="step.scores">
          <summary>Compare methods and preview proposed values</summary>
          <p>Inputs: {{step.predictors.join(', ')}}</p>
          <p>{{step.ranker || 'public-v1'}} &middot; Predicted order: {{step.ranking.join(' → ')}}</p>
          <p v-for="s in step.scores" :key="s.method">{{s.method}} · validation MAE {{s.validation_mae.toPrecision(4)}} · test MAE {{s.test_mae.toPrecision(4)}}</p>
          <p>{{step.method}} preview: {{step.preview.map(v=>'row '+(v.row+2)+' → '+v.value.toPrecision(4)).join(', ')}}</p>
        </details>
      </article>
      <label v-if="job.plan.model?.target"><input type="checkbox" v-model="train" /> Compare classifiers for {{job.plan.model.target}} using {{job.plan.model.predictors.join(', ')}}</label>
      <p>Check for future outcomes or identifiers before approving. Dismiss and rerun with “exclude column_name” to omit a column.</p>
      <button v-if="train || choices.some(c=>c!=='skip')" :disabled="busy" @click="decide(false)">Approve selected steps</button>
    </template>
    <button v-if="job.status==='failed'" :disabled="busy" @click="start(job.goal)">Retry</button>
    <button v-else :disabled="busy" @click="decide(true)">Dismiss plan</button><p v-if="job.status==='review'">Dismissing a reviewed plan counts as skipping its suggestions when learning is on.</p>
  </section>
</template>

<style scoped>
.plan{overflow-wrap:anywhere;max-width:850px;margin:16px auto;width:100%;box-sizing:border-box}
.plan article{padding:12px 0;border-top:1px solid #8799aa44}
.plan select{max-width:100%;width:auto;margin-left:12px}
.plan summary{cursor:pointer;margin-top:10px}
.plan button{margin:6px 8px 0 0}
.plan input{width:auto}
</style>
