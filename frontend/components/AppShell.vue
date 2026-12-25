<script setup>
import Icon from './Icon.vue'
import Brand from './Brand.vue'
import {ref} from 'vue'
const guide=ref(null), copied=ref(''), expanded=ref(null)
const scenarios={
  History:'Check which version came before your last cleaning step.',
  Overview:'Start here after uploading a CSV to inspect its size and columns.',
  'Column profile':'For a salary dataset, use income to investigate missing values and unusual salaries.',
  'Charts and filters':'Explore how incomes are distributed. Choose income in the chart controls.',
  'Cleaning plan':'Preview suggested fixes for missing values and duplicate records.',
  'Manual cleaning':'Open the tools to choose how to handle missing values yourself.',
  Training:'For subscription data, use renewed as the column you want to predict.',
  'Model results':'After training, compare the scores of your classifiers.',
  'Comments and decisions':'Check whether a teammate approved a version or requested changes.',
  Export:'Download a PDF report to share your analysis with a reviewer.'
}
const prompts=[
 ['History','Show me the dataset history'],
 ['Overview','Give me an overview of this dataset'],
 ['Column profile','Explain the income column'],
 ['Charts and filters','Show the distribution of income'],
 ['Cleaning plan','Prepare this dataset'],
 ['Manual cleaning','Show cleaning tools'],
 ['Training','Predict renewed'],
 ['Model results','Compare models'],
 ['Comments and decisions','Show version reviews'],
 ['Export','Export PDF']
]
async function copyExample(text){
  try{await navigator.clipboard.writeText(text);copied.value=text}
  catch{copied.value='manual';expanded.value=prompts.find(row=>row[1]===text)?.[0]}
}
defineProps({ user: Object, page: String, busy: Boolean })
defineEmits(['signout'])
</script>
<template>
  <div class="if-shell">
    <aside id="main-navigation" class="if-navigation" :aria-label="'Main navigation'">
      <div class="if-brand-row"><a href="#/workspace" aria-label="InsightFlow home"><Brand/></a></div>
      <div id="project-navigation-slot" class="if-project-slot"></div>
      <nav class="if-account-links" aria-label="Account">
        <button class="prompt-help" aria-haspopup="dialog" @click="copied='';guide.showModal()"><Icon name="help"/>Prompt examples</button>
        <a v-if="user.role === 'administrator'" href="#/team" :class="{ active: page === 'team' }">Platform accounts <span aria-hidden="true">↗</span></a>
        <a href="#/settings" :class="{ active: page === 'settings' }"><Icon name="settings"/>Account settings</a>
        <div class="if-account-row"><span class="if-avatar">{{ user.email.charAt(0).toUpperCase() }}</span><span class="if-account-email" :title="user.email">{{ user.email }}</span><button class="if-icon-button" :disabled="busy" aria-label="Sign out" title="Sign out" @click="$emit('signout')"><Icon name="exit"/></button></div>
      </nav>
    </aside>
    <dialog ref="guide" class="examples-dialog" aria-labelledby="prompt-title" @close="expanded=null;guide.scrollTop=0" @click.self="guide.close()">
      <div>
        <header><h2 id="prompt-title">Prompt examples</h2><button aria-label="Close examples" @click="guide.close()">×</button></header>
        <p>Select the arrow to preview a prompt. Copy the prompt and replace <b>income</b> or <b>renewed</b> with a column from your CSV.</p>
        <p v-if="copied==='manual'" role="status">Select the example text to copy it manually.</p>
        <div v-for="([label,text],index) in prompts" :key="label" class="prompt-row">
          <strong>{{label}}</strong>
          <button class="prompt-chevron" :aria-expanded="expanded===label" :aria-controls="'example-'+index" :aria-label="(expanded===label?'Collapse ':'Expand ')+label" @click="expanded=expanded===label?null:label"><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
          <button :aria-label="'Copy '+label" @click="copyExample(text)">{{copied===text?'Copied':'Copy'}}</button>
          <div v-show="expanded===label" :id="'example-'+index" class="prompt-preview">
            <span>{{scenarios[label]}}</span>
            <blockquote>{{text}}</blockquote>
          </div>
        </div>
      </div>
    </dialog>
    <div class="if-content">
      <header v-if="page!=='workspace'" class="if-topbar"><span>{{ page === 'settings' ? 'Account settings' : page === 'team' ? 'Platform accounts' : 'InsightFlow' }}</span><span class="if-topbar-caption">Your data, understood.</span></header>
      <slot/>
    </div>
  </div>
</template>
<style src="../chat-ui.css"></style>
<style scoped>
.if-shell .if-account-links .prompt-help{display:flex;justify-content:space-between;gap:8px;background:transparent;border:0;color:var(--secondary);padding:10px 12px;font-size:12px;border-radius:8px;cursor:pointer}
.if-shell .prompt-help:hover{background:var(--hover);color:var(--text)}
.examples-dialog{margin:auto;width:min(510px,92vw);max-height:82dvh;background:var(--surface);color:var(--text);padding:0;border:1px solid var(--border);border-radius:18px;box-shadow:0 20px 70px #0004}
.examples-dialog::backdrop{background:#050e18a8}
.examples-dialog>div{padding:22px}
.examples-dialog header,.prompt-row{display:flex;align-items:center;justify-content:space-between;gap:12px}
.examples-dialog h2{font-size:20px;margin:0}
.examples-dialog p,.prompt-row span{display:block;color:var(--secondary);font-size:13px;line-height:1.5;margin:5px 0}
.examples-dialog p{margin:12px 0 18px}
.prompt-row{padding:10px 0;border-top:1px solid var(--border);font-size:14px;display:grid;grid-template-columns:1fr auto auto;gap:8px}
.prompt-preview{grid-column:1/-1}
.prompt-preview blockquote{margin:8px 0;padding:12px;background:var(--input);border-left:3px solid var(--accent);border-radius:4px 10px 10px 4px;user-select:all}
.if-shell .examples-dialog button:is(:hover,[aria-expanded=true]){color:var(--accent);border-color:var(--accent)}
.if-shell .examples-dialog button.prompt-chevron{display:grid;place-items:center;width:32px;height:32px;padding:0;background:transparent;border-color:transparent}
.prompt-chevron svg{transition:transform .16s ease}
.prompt-chevron[aria-expanded=true] svg{transform:rotate(90deg)}
@media(prefers-reduced-motion:reduce){.prompt-chevron svg{transition:none}}
.if-shell .examples-dialog button{background:var(--hover);color:var(--text);border:1px solid var(--border);padding:7px 11px;border-radius:9px;font-size:12px;cursor:pointer}
</style>
