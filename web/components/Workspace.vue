<script setup>
import { computed, onMounted, onUnmounted, onActivated, onDeactivated, ref } from 'vue'
import './workbench.css'
import AgentPlan from './AgentPlan.vue'
const agent = ref(null), source = ref('iris')
async function importPublic() {
  await run(async()=>{
    const result=await props.api(base.value+'/public/'+source.value+'/import','POST',{})
    await refreshList(); await select(result.id); tab.value='Conversation'
  })
}
async function agentSaved(id,train) {
  await run(async()=>{
    await refreshList(); await select(id); tab.value=train?'Models':'Overview'
    notice.value=train?'Approved. Classification queued.':'Approved changes saved as a new version.'
  })
}
async function planGoal(){
  if(!agent.value)return
  if(await agent.value.start(prompt.value.trim() || 'Prepare this dataset for analysis')) prompt.value=''
}

const props = defineProps({ project: Object, api: Function })
const datasets = ref([]), current = ref(null), selectedId = ref(''), tab = ref('Conversation')
const busy = ref(false), error = ref(''), notice = ref(''), loading = ref(false)
const tabs = ['Conversation', 'Overview', 'Clean', 'Explore', 'Models', 'Review', 'History']
const editable = computed(() => ['owner', 'moderator', 'data_scientist'].includes(props.project.role))
const canReview = computed(() => ['owner', 'moderator', 'reviewer'].includes(props.project.role))
const columns = computed(() => current.value?.profile.columns || [])
const target = ref(''), predictors = ref([]), mode = ref('cleaning'), activeRun = ref(null)
const operation = ref('trim_text'), operationColumn = ref(''), preview = ref(null)
const chartColumn = ref(''), filterColumn = ref(''), filterText = ref(''), filteredRows = ref(null), offset = ref(0)
const comment = ref(''), decision = ref('comment'), events = ref([])
const prompt = ref(''), messages = ref([]), picker = ref(null)
const conversations = new Map()
const starters = ['What should I clean first?', 'Help me explore this dataset', 'Compare ways to fill missing values', 'How should I evaluate my model?']
let generation = 0, interval = null, polling = false, enabled = true
let transformRequest = crypto.randomUUID()
const base = computed(() => `/projects/${props.project.id}/data`)
const path = computed(() => `${base.value}/${selectedId.value}`)
const distribution = computed(() => columns.value.find(column => column.name === chartColumn.value))
const bars = computed(() => distribution.value?.histogram || distribution.value?.categories || [])
const maxBar = computed(() => Math.max(1, ...bars.value.map(bar => bar.count)))
const numericNames = computed(() => Object.keys(current.value?.profile.correlations || {}))
const currentRows = computed(() => filteredRows.value?.rows || current.value?.profile.preview || [])
function identifier(name) {
  return /(?:^|[_ .-])(id|uuid|guid|index|record|identifier|email|phone|zip|postcode)(?:$|[_ .-])/i.test(name.replace(/([a-z])([A-Z])/g, '$1_$2'))
}
function suggestInputs() {
  predictors.value = columns.value.filter(c => c.name !== target.value && !identifier(c.name)
    && c.unique > 1 && c.missing < current.value.profile.rows / 2
    && (c.type === 'numeric' || c.unique <= Math.min(30,current.value.profile.rows / 2)))
    .slice(0,10).map(c => c.name)
  notice.value = predictors.value.length
    ? 'Review the suggested inputs. Remove outcomes or data that would be unavailable at prediction time.'
    : 'No suitable inputs found automatically. Review the columns manually.'
}
const eligible = computed(() => columns.value.filter(column => !identifier(column.name) && column.type === 'numeric' && column.missing && current.value.profile.rows-column.missing >= 30))

async function run(action) {
  if (busy.value) return
  busy.value = true; error.value = ''; notice.value = ''
  try { await action() } catch (err) { error.value = err.message }
  finally { busy.value = false }
}
async function refreshList() { datasets.value = await props.api(base.value) }
async function select(id) {
  const token = ++generation
  if (selectedId.value) conversations.set(selectedId.value, messages.value)
  selectedId.value = id; loading.value = true; current.value = null; activeRun.value = null
  target.value = ''; predictors.value = []; preview.value = null; filteredRows.value = null; messages.value = conversations.get(id) || []
  error.value = ''; offset.value = 0; filterText.value = ''; filterColumn.value = ''
  try {
    const data = await props.api(`${base.value}/${id}`)
    if (token !== generation) return
    current.value = data; chartColumn.value = data.profile.columns[0]?.name || ''
    operationColumn.value = chartColumn.value
    const latest = data.experiments[0]
    if (latest) {
      const result = await props.api(`${base.value}/${id}/experiments/${latest.id}`)
      if (token === generation) activeRun.value = result
    }
  } catch (err) { if (token === generation) error.value = err.message }
  finally { if (token === generation) loading.value = false }
}
async function reload() {
  await refreshList()
  if (datasets.value.length) await select(selectedId.value || datasets.value[0].id)
}
async function upload(file) {
  if (!file) return
  await run(async () => {
    if (!file.name.toLowerCase().endsWith('.csv') || file.size > 1_000_000) throw new Error('Choose a CSV up to 1 MB.')
    const output = await props.api(base.value, 'POST', {name: file.name, csv_text: await file.text(), request_id: crypto.randomUUID()})
    await refreshList(); await select(output.id); tab.value = 'Conversation'; notice.value = 'Original CSV saved in your project.'
  })
}
function saveFile(content, name, type) {
  const url = URL.createObjectURL(new Blob([content], {type}))
  const link = document.createElement('a'); link.href = url; link.download = name; link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
async function download() {
  await run(async () => { const result = await props.api(`${path.value}/download`); saveFile(result.csv_text, result.name, 'text/csv;charset=utf-8') })
}
async function report() {
  await run(async () => {
    const result = await props.api(`${path.value}/report`)
    saveFile(Uint8Array.from(atob(result.base64), char => char.charCodeAt(0)), result.name, 'application/pdf')
  })
}
function setTab(value) {
  tab.value = value; preview.value = null; error.value = ''
  if (value === 'History') run(async () => { events.value = await props.api(`${base.value}/audit`) })
}
async function transform(apply) {
  await run(async () => {
    const result = await props.api(`${path.value}/transform`, 'POST', {operation: operation.value, column: operationColumn.value || null, apply, request_id: transformRequest})
    if (apply) { await refreshList(); await select(result.id); transformRequest = crypto.randomUUID(); notice.value = 'New version saved. Select an older version to undo or branch from it.' }
    else { preview.value = result; transformRequest = crypto.randomUUID() }
  })
}
async function start(kind) {
  await run(async () => {
    if (!target.value || predictors.value.length < 1 || predictors.value.length > 10) throw new Error('Choose a target and 1–10 predictor columns.')
    mode.value = kind
    const result = await props.api(`${path.value}/experiments`, 'POST', {target: target.value, predictors: predictors.value, kind})
    activeRun.value = {id: result.id, kind, status: 'queued', result: {}, dataset_id: selectedId.value}
    notice.value = 'Experiment queued. You can continue exploring while it runs.'
    await poll()
  })
}
async function poll() {
  if (!enabled || polling || !activeRun.value || !['queued', 'running'].includes(activeRun.value.status)) return
  const token = generation, id = activeRun.value.id, url = `${path.value}/experiments/${id}`
  polling = true
  try {
    const result = await props.api(url)
    if (token === generation && activeRun.value?.id === id) {
      activeRun.value = result
      if (result.status === 'ready') {
        notice.value = 'Experiment complete. Review the results below.'
        const updated = await props.api(`${base.value}/${result.dataset_id}`)
        if (token === generation && current.value) current.value.experiments = updated.experiments
      }
    }
  } catch (err) { if (token === generation) error.value = err.message }
  finally { polling = false }
}
async function openRun(id) { await run(async () => { activeRun.value = await props.api(`${path.value}/experiments/${id}`) }) }
async function approveCleaning() {
  await run(async () => {
    const result = await props.api(`${path.value}/experiments/${activeRun.value.id}/apply`, 'POST', {})
    await refreshList(); await select(result.id); notice.value = 'Approved fills saved as a new version.'
  })
}
async function filterRows() {
  await run(async () => { filteredRows.value = await props.api(`${path.value}/rows?column=${encodeURIComponent(filterColumn.value)}&contains=${encodeURIComponent(filterText.value)}&offset=${offset.value}`) })
}
async function submitReview() {
  await run(async () => {
    await props.api(`${path.value}/reviews`, 'POST', {message: comment.value, decision: decision.value})
    comment.value = ''; current.value = await props.api(path.value); await refreshList(); notice.value = 'Review recorded for this exact version.'
  })
}
async function ask() {
  const question = prompt.value.trim()
  if (!question) return
  if (!current.value) { error.value = 'Attach or select a dataset first so I can answer using your data.'; return }
  const id = selectedId.value, token = generation
  if (agent.value && /^(?:agent[: ,]|auto[- ]?clean|prepare (?:this|my|the) (?:data|csv)|create (?:a )?cleaning plan)/i.test(question)) {
    await planGoal()
    return
  }
  const history = messages.value.slice(-12).map(message => ({role: message.role === 'You' ? 'user' : 'assistant', content: message.text.slice(0,4000)}))
  await run(async () => {
    const thread = messages.value
    thread.push({role: 'You', text: question}); prompt.value = ''
    try {
      const result = await props.api(`${base.value}/${id}/assistant`, 'POST', {question, history})
      thread.push({role: result.mode === 'llm' ? 'InsightFlow' : 'Local data guide', text: result.answer,
        notice: result.notice, actions: result.actions || [], datasetId: id})
    } catch (err) {
      if (token === generation) prompt.value = question
      throw err
    }
  })
}
async function chatAction(action, message) {
  if (message.datasetId !== selectedId.value) return
  if (action.type === 'navigate') {
    setTab(action.tab)
    if (action.column) {
      predictors.value = []
      target.value = action.tab === 'Clean' && !eligible.value.some(c => c.name === action.column) ? '' : action.column; operationColumn.value = action.column; chartColumn.value = action.column; changeTarget()
    }
  } else if (action.type === 'report') await report()
  else if (action.type === 'transform') {
    await run(async () => {
      message.preview = await props.api(`${base.value}/${message.datasetId}/transform`, 'POST', {
        operation: action.operation, column: action.column || null, apply: false, request_id: crypto.randomUUID()
      })
      message.proposal = {...action, request_id: crypto.randomUUID()}
      message.previewHeaders = columns.value.map(column => column.name)
    })
  }
}
function editProposal(message) {
  operation.value = message.proposal.operation; operationColumn.value = message.proposal.column || columns.value[0]?.name
  setTab('Clean')
}
async function applyChatProposal(message) {
  if (message.datasetId !== selectedId.value) return
  await run(async () => {
    const proposal = message.proposal
    const result = await props.api(`${base.value}/${message.datasetId}/transform`, 'POST', {
      operation: proposal.operation, column: proposal.column || null, apply: true, request_id: proposal.request_id
    })
    message.applied = true
    conversations.set(result.id, [...messages.value, {role:'InsightFlow', text:'Saved a new version with your approved changes. What would you like to do next?'}])
    await refreshList(); await select(result.id); tab.value = 'Conversation'
  })
}
function onEnter(event) {
  if (event.shiftKey || event.isComposing) return
  event.preventDefault()
  ask()
}
function changeTarget() { predictors.value = predictors.value.filter(name => name !== target.value) }
function number(value) { return typeof value === 'number' ? value.toLocaleString(undefined, {maximumFractionDigits: 4}) : '—' }
onMounted(() => { run(reload); interval = setInterval(poll, 2500) })
onActivated(() => { enabled = true; poll() })
onDeactivated(() => { enabled = false })
onUnmounted(() => { generation++; clearInterval(interval) })
</script>

<template>
  <section class="data-studio">
    <header class="data-heading"><div><span class="eyebrow">INSIGHTFLOW</span><h1>What would you like to do with your data?</h1></div><button v-if="editable" :disabled="busy" @click="picker.click()">＋ Upload CSV</button><input ref="picker" type="file" accept=".csv" hidden @change="upload($event.target.files[0]); $event.target.value=''" /></header>
    <p v-if="error" class="notice error" role="alert">{{ error }}</p><p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <div v-if="editable && !current && !loading" class="dataset-toolbar"><label>Public datasets<select v-model="source"><option value="iris">Iris (bundled)</option><option value="wine">Wine (bundled)</option><option value="uci-wine-red">Red wine quality (UCI online)</option></select></label><button :disabled="busy" @click="importPublic">Import dataset</button></div>
    <div class="dataset-toolbar"><label>Dataset version<select :value="selectedId" :disabled="busy || loading" @change="select($event.target.value)"><option value="">Select a dataset</option><option v-for="(item,index) in datasets" :key="item.id" :value="item.id">{{ item.name }} · {{ item.parent_id ? 'Version' : 'Original' }} {{ item.id.slice(0,8) }} {{ item.review_status ? '· '+item.review_status : '' }}</option></select></label><button v-if="current" :disabled="busy" @click="download">Download CSV</button><button v-if="current" :disabled="busy" @click="report">Export PDF</button></div>
    <p v-if="loading" role="status">Loading dataset…</p>
    <div v-if="!current && !loading" class="data-empty"><span class="studio-mark">IF</span><h2>Start with a dataset</h2><p>Upload a CSV to inspect, clean, explore and review it with your project team.</p><p>UTF-8 CSV · up to 1 MB · 5,000 rows · 50 columns</p></div>
    <template v-if="current">
      <nav class="data-tabs" aria-label="Dataset tools"><button v-for="item in tabs" :key="item" :class="{selected:tab===item}" @click="setTab(item)">{{ item }}</button></nav>
      <div v-if="tab!=='Conversation'" class="data-metrics"><div><strong>{{ current.profile.rows }}</strong><span>Rows</span></div><div><strong>{{ columns.length }}</strong><span>Columns</span></div><div><strong>{{ columns.reduce((sum,column)=>sum+column.missing,0) }}</strong><span>Empty cells</span></div><div><strong>{{ current.profile.duplicate_rows }}</strong><span>Repeated rows</span></div></div>

      <section v-if="tab==='Overview'" class="data-panel"><h2>Data quality</h2><div class="table-scroll"><table><thead><tr><th>Column</th><th>Type</th><th>Missing</th><th>Distinct values</th><th>Mean</th><th>Median</th><th>Skewness</th><th>Potential outliers</th></tr></thead><tbody><tr v-for="column in columns" :key="column.name"><td>{{ column.name }}</td><td>{{ column.type }}</td><td>{{ column.missing }}</td><td>{{ column.unique }}</td><td>{{ number(column.mean) }}</td><td>{{ number(column.median) }}</td><td>{{ number(column.skewness) }}</td><td>{{ column.potential_outliers ?? '—' }}</td></tr></tbody></table></div><h3>First 20 rows</h3></section>

      <section v-if="tab==='Clean'" class="data-panel"><h2>Preview a cleaning operation</h2><p>Changes are saved as a new version after approval. Empty cells and whitespace count as missing. Review whether repeated records are accidental before removing them.</p><div v-if="editable" class="data-controls"><label>Operation<select v-model="operation" @change="preview=null"><option value="trim_text">Trim surrounding spaces</option><option value="remove_duplicates">Remove exact duplicate rows</option><option value="mean">Fill with mean</option><option value="median">Fill with median</option><option value="mode">Fill with most frequent value</option><option value="drop_missing">Remove rows with empty values</option></select></label><label v-if="operation!=='remove_duplicates'">Column<select v-model="operationColumn" @change="preview=null"><option v-for="column in columns" :key="column.name">{{ column.name }}</option></select></label><button :disabled="busy" @click="transform(false)">Preview changes</button></div><div v-if="preview"><p>{{ preview.rows_before }} rows → {{ preview.rows_after }} rows. Preview below shows up to 10 rows.</p><div class="table-scroll"><table><thead><tr><th v-for="column in columns" :key="column.name">{{ column.name }}</th></tr></thead><tbody><tr v-for="(row,index) in preview.preview" :key="index"><td v-for="(cell,i) in row" :key="i">{{ cell || '—' }}</td></tr></tbody></table></div><button :disabled="busy" @click="transform(true)">Approve and save version</button></div><h2>Compare filling methods</h2><p>Mean, median, nearest neighbors and random forest are compared on hidden known values. Validation error selects the method. A separate evaluation split measures its error.</p></section>

      <section v-if="tab==='Explore'" class="data-panel"><h2>Distributions</h2><label>Column<select v-model="chartColumn"><option v-for="column in columns" :key="column.name">{{ column.name }}</option></select></label><div class="distribution"><div v-for="bar in bars" :key="bar.label" class="distribution-row"><span>{{ bar.label || '(empty)' }}</span><div><i :style="{width:(100*bar.count/maxBar)+'%'}"></i></div><strong>{{ bar.count }}</strong></div></div><h2>Numeric correlations</h2><p>Pearson correlations describe linear relationships. They do not establish causation. Blank values indicate insufficient data or a constant column.</p><div class="table-scroll"><table><thead><tr><th></th><th v-for="name in numericNames" :key="name">{{ name }}</th></tr></thead><tbody><tr v-for="name in numericNames" :key="name"><th>{{ name }}</th><td v-for="other in numericNames" :key="other" :style="{background:current.profile.correlations[name][other] == null ? 'transparent' : `rgba(69,185,196,${Math.abs(current.profile.correlations[name][other])*.32})`}">{{ number(current.profile.correlations[name][other]) }}</td></tr></tbody></table></div><h2>Filter records</h2><form class="data-controls" @submit.prevent="offset=0; filterRows()"><label>Column<select v-model="filterColumn"><option value="">All records</option><option v-for="column in columns" :key="column.name">{{ column.name }}</option></select></label><label>Contains<input v-model="filterText" maxlength="200" /></label><button :disabled="busy">Filter</button></form><p v-if="filteredRows">{{ filteredRows.total }} matching records. Showing {{ offset+1 }}–{{ Math.min(offset+50,filteredRows.total) }}.</p><button v-if="offset>0" :disabled="busy" @click="offset=Math.max(0,offset-50);filterRows()">Previous</button><button v-if="filteredRows && offset+50<filteredRows.total" :disabled="busy" @click="offset+=50;filterRows()">Next</button></section>

      <section v-if="tab==='Models'" class="data-panel"><h2>Classification experiments</h2><p>Compare a majority baseline, logistic regression, decision tree and random forest using the same grouped holdout. Select a categorical target with 2–20 classes. Numeric identifiers are unsuitable targets.</p></section>
      <section v-if="['Clean','Models'].includes(tab)" class="data-panel">
        <div v-if="editable"><label>Target column<select aria-label="Target column" v-model="target" @change="changeTarget"><option value="">Choose a target</option><option v-for="column in (tab==='Clean'?eligible:columns)" :key="column.name">{{ column.name }}</option></select></label><fieldset><legend>Predictors (choose 1–10)</legend><label v-for="column in columns.filter(column=>column.name!==target)" :key="column.name"><input type="checkbox" v-model="predictors" :value="column.name" />{{ column.name }}</label></fieldset><p>Exclude identifiers, future outcomes and other unavailable information. Cleaning requires 30 known values. Classification requires at least five distinct records per class.</p><button :disabled="busy || !target || !predictors.length" @click="start(tab==='Clean'?'cleaning':'classification')">Run {{ tab==='Clean'?'cleaning':'classification' }} experiment</button></div>
        <h3>Saved experiments</h3><div class="experiment-list"><button v-for="item in current.experiments" :key="item.id" @click="openRun(item.id)">{{ item.kind }} · {{ item.config.target }} · {{ item.status }}</button></div>
        <div v-if="activeRun" class="experiment-result"><p v-if="['queued','running'].includes(activeRun.status)" role="status">{{ activeRun.status==='queued'?'Waiting for the experiment worker…':'Running experiment…' }} You can return later to inspect the saved result.</p><p v-if="activeRun.status==='failed'" class="notice error">{{ activeRun.error }}</p>
          <template v-if="activeRun.status==='ready' && activeRun.kind==='cleaning'"><h3>Suggested method · {{ activeRun.result.method }}</h3><p>{{ activeRun.result.count }} proposed fills in {{ activeRun.result.target }}. Errors are in the target column’s units.</p><div class="table-scroll"><table><thead><tr><th>Method</th><th>Validation MAE</th><th>Evaluation MAE</th><th>Evaluation RMSE</th></tr></thead><tbody><tr v-for="score in activeRun.result.scores" :key="score.method"><td>{{ score.method }}</td><td>{{ number(score.validation_mae) }}</td><td>{{ number(score.test_mae) }}</td><td>{{ number(score.test_rmse) }}</td></tr></tbody></table></div><h3>Proposed values</h3><ul><li v-for="fill in activeRun.result.preview" :key="fill.row">CSV row {{ fill.row+2 }} · empty → {{ number(fill.value) }}</li></ul><p>One grouped split of observed values provides limited evidence. Review domain constraints before approving.</p><button v-if="editable" :disabled="busy" @click="approveCleaning">{{ activeRun.output_id?'Open saved version':'Approve and save cleaned version' }}</button></template>
          <template v-if="activeRun.status==='ready' && activeRun.kind==='classification'"><h3>Model comparison</h3><p>{{ activeRun.result.train_rows }} training rows · {{ activeRun.result.test_rows }} evaluation rows · seed {{ activeRun.result.seed }}</p><div class="table-scroll"><table><thead><tr><th>Model</th><th>Accuracy</th><th>Macro F1</th></tr></thead><tbody><tr v-for="score in activeRun.result.scores" :key="score.method"><td>{{ score.method }}</td><td>{{ number(score.accuracy) }}</td><td>{{ number(score.macro_f1) }}</td></tr></tbody></table></div><p>Accuracy is the fraction of correct predictions. Macro F1 gives each class equal weight when balancing precision and recall.</p><details v-for="score in activeRun.result.scores" :key="score.method"><summary>{{ score.method }} · confusion matrix</summary><p>Rows are actual labels; columns are predictions.</p><div class="table-scroll"><table><thead><tr><th>Actual / predicted</th><th v-for="label in activeRun.result.labels" :key="label">{{ label }}</th></tr></thead><tbody><tr v-for="(row,index) in score.confusion_matrix" :key="index"><th>{{ activeRun.result.labels[index] }}</th><td v-for="(count,i) in row" :key="i">{{ count }}</td></tr></tbody></table></div></details><p>{{ activeRun.result.limitation }}</p></template>
        </div>
      </section>

      <section v-if="tab==='Review'" class="data-panel"><h2>Version review</h2><p>Comments and decisions are attached to this version. New versions start with their own review history.</p><form @submit.prevent="submitReview"><label>Decision<select aria-label="Decision" v-model="decision"><option value="comment">Comment</option><option v-if="canReview" value="approved">Approve</option><option v-if="canReview" value="rejected">Reject</option></select></label><label>Comment<textarea aria-label="Comment" v-model="comment" maxlength="4000" required rows="3" /></label><button :disabled="busy || !comment.trim()">Save review</button></form><article v-for="item in current.reviews" :key="item.id" class="review-item"><strong>{{ item.decision }} · {{ item.email }}</strong><small>{{ new Date(item.created_at).toLocaleString() }}</small><p>{{ item.message }}</p></article></section>

      <section v-if="tab==='History'" class="data-panel"><h2>Dataset versions</h2><p>Open an earlier version to undo a transformation. Further changes create a new branch from that version.</p><article v-for="item in datasets" :key="item.id" class="version-row"><div><strong>{{ item.name }} · {{ item.id.slice(0,8) }}</strong><small>{{ item.recipe.operation }} · {{ new Date(item.created_at).toLocaleString() }}<template v-if="item.parent_id"> · parent {{ item.parent_id.slice(0,8) }}</template></small></div><button :disabled="busy" @click="select(item.id)">Open</button></article><h2>Project audit log</h2><article v-for="event in events" :key="event.id" class="review-item"><strong>{{ event.action.replaceAll('_',' ') }}</strong><small>{{ event.email }} · {{ new Date(event.created_at).toLocaleString() }}</small><p>{{ JSON.stringify(event.details) }}</p></article></section>

      <AgentPlan v-if="editable" v-show="tab==='Conversation'" :key="selectedId" ref="agent" :api="api" :path="path" @saved="agentSaved"/>
      <section v-if="tab==='Conversation'" class="conversation-workspace">
        <div v-if="!messages.length" class="conversation-welcome"><span class="studio-mark">IF</span><h2>Let’s work through your dataset</h2><p>{{ current.name }} is ready. Try “Prepare this dataset and predict renewed” with experiment.csv, or use Plan with agent for any cleaning request. Ask a question, describe a change, or tell me what you want to predict.</p><div class="conversation-starters"><button v-for="item in starters" :key="item" :disabled="busy" @click="prompt=item; ask()">{{ item }} ↗</button></div></div>
        <div class="conversation-thread" aria-live="polite"><article v-for="(message,index) in messages" :key="index" class="conversation-message" :class="{'from-user':message.role==='You'}"><strong>{{ message.role }}</strong><p>{{ message.text }}</p><small v-if="message.notice">{{ message.notice }}</small>
          <div class="conversation-actions"><button v-for="action in message.actions" :key="action.id" :disabled="busy || message.datasetId!==selectedId || (action.type==='transform' && !editable)" @click="chatAction(action,message)">{{ action.label }}</button></div>
          <div v-if="message.preview" class="conversation-preview"><h3>{{ message.proposal.label }}</h3><p>{{ message.preview.rows_before }} rows → {{ message.preview.rows_after }} rows. Preview of up to 10 rows.</p><div class="table-scroll"><table><thead><tr><th v-for="name in message.previewHeaders" :key="name">{{ name }}</th></tr></thead><tbody><tr v-for="(row,i) in message.preview.preview" :key="i"><td v-for="(cell,j) in row" :key="j">{{ cell || '—' }}</td></tr></tbody></table></div><p v-if="message.applied">Saved as a new version.</p><div v-else class="conversation-actions"><button :disabled="busy || !editable || message.datasetId!==selectedId" @click="applyChatProposal(message)">Approve and save version</button><button :disabled="busy || message.datasetId!==selectedId" @click="editProposal(message)">Edit this change</button><button :disabled="busy" @click="message.preview=null;message.proposal=null">Dismiss</button></div></div>
        </article></div>
        <p v-if="busy" role="status">Working on your request…</p>
        <form class="conversation-composer" @submit.prevent="ask"><label class="sr-only" for="conversation-prompt">Message InsightFlow</label><textarea id="conversation-prompt" aria-label="Question" v-model="prompt" @keydown.enter="onEnter" rows="3" maxlength="2000" placeholder="Ask a question or describe a change, e.g. fill missing age values with the median…" /><div><button v-if="editable" type="button" :disabled="busy" @click="picker.click()">＋ Attach CSV</button><button type="button" v-if="editable" :disabled="busy" @click="planGoal">Plan with agent</button><button :disabled="busy || !prompt.trim()">Send</button></div></form>
        <p class="conversation-footnote">Review suggested changes before saving. An enabled LLM receives your question, recent conversation and dataset summaries.</p>
      </section>

      <div v-if="['Overview','Explore'].includes(tab)" class="data-panel table-scroll"><table><thead><tr><th v-for="column in columns" :key="column.name">{{ column.name }}</th></tr></thead><tbody><tr v-for="(row,index) in currentRows" :key="index"><td v-for="(cell,i) in row" :key="i">{{ cell || '—' }}</td></tr></tbody></table></div>
    </template>
  </section>
</template>
