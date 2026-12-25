<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import Workspace from './Workspace.vue'
import InviteCollaborators from './InviteCollaborators.vue'
const mounted=ref(false), search=ref(''), creating=ref(false)
const filteredProjects=computed(()=>projects.value.filter(p=>p.name.toLowerCase().includes(search.value.trim().toLowerCase())))
const props=defineProps({api:Function,user:Object,active:{type:Boolean,default:true}})
const projects=ref([]), selected=ref(null), members=ref([]), sent=ref([]), inbox=ref([])
const view=ref('studio'), name=ref(''), email=ref(''), inviteRole=ref('data_scientist'), targetOwner=ref(''), deletion=ref(''), transferConfirmed=ref(false)
const refreshing=ref(false), detailsLoading=ref(false), inboxLoading=ref(false), workspaceEpoch=ref(0), emailDelivery=ref(false)
const busy=ref(false), error=ref(''), notice=ref(''), ready=ref(false)
const roleNames={owner:'Owner',moderator:'Moderator',data_scientist:'Data Scientist',reviewer:'Reviewer'}
const canManage=computed(()=>['owner','moderator'].includes(selected.value?.role))
const owner=computed(()=>selected.value?.role==='owner')
const projectPath=()=>'/projects/'+selected.value.id
let generation=0,lastRefresh=0,overviewRequest=null,inboxRequest=null,detailsVersion=0
const accessSignature=list=>list.map(p=>p.id+':'+p.role).sort().join('|')
async function loadDetails(){
 if(!selected.value)return
 const id=selected.value.id, version=++detailsVersion
 detailsLoading.value=true
 try{
  const [people,invites]=await Promise.all([props.api('/projects/'+id+'/members'),canManage.value?props.api('/projects/'+id+'/invitations'):Promise.resolve([])])
  if(version!==detailsVersion || selected.value?.id!==id)return
  members.value=people;sent.value=invites
 }catch(e){if(version===detailsVersion){members.value=[];sent.value=[];error.value=e.message}}
 finally{if(version===detailsVersion)detailsLoading.value=false}
}
async function loadInbox(){
 if(inboxRequest)return inboxRequest
 inboxLoading.value=true
 inboxRequest=(async()=>{try{inbox.value=await props.api('/invitations')}catch(e){error.value=e.message}finally{inboxLoading.value=false;inboxRequest=null}})()
 return inboxRequest
}
async function refresh(id=null){
 if(overviewRequest && !id)return overviewRequest
 const version=++generation;refreshing.value=true
 const work=(async()=>{
 try{
  const data=await props.api('/projects/overview')
  if(version!==generation)return
  if(accessSignature(projects.value)!==accessSignature(data.projects))workspaceEpoch.value++
  projects.value=data.projects;inbox.value=data.invitations;emailDelivery.value=!!data.email_delivery_available
  const previous=selected.value?.id
  selected.value=data.projects.find(p=>p.id===(id||previous))||data.projects[0]||null
  if(previous!==selected.value?.id){members.value=[];sent.value=[];detailsVersion++}
  ready.value=true;lastRefresh=Date.now()
  if(view.value==='members' || (view.value==='invitations' && canManage.value))await loadDetails()
 }catch(e){
  if(version!==generation)return
  if([401,403,404].includes(e.status)){selected.value=null;members.value=[];sent.value=[];projects.value=[];inbox.value=[];ready.value=false;workspaceEpoch.value++}
  error.value=e.message
 }finally{if(version===generation){refreshing.value=false;overviewRequest=null}}
 })()
 overviewRequest=work
 return work
}
function openView(next){
 if(busy.value)return
 view.value=next;error.value='';notice.value=''
 if(next==='members')loadDetails()
 if(next==='invitations'){loadInbox();if(canManage.value)loadDetails()}
}
async function run(action){if(busy.value)return;busy.value=true;error.value='';notice.value='';try{await action()}catch(e){error.value=e.message}finally{busy.value=false}}
function switchProject(event){
 if(busy.value)return
 const project=projects.value.find(p=>p.id===event.target.value)
 if(!project)return
 selected.value=project;view.value='studio';window.location.hash='/workspace'
 members.value=[];sent.value=[];detailsVersion++;detailsLoading.value=false
 deletion.value='';targetOwner.value='';transferConfirmed.value=false;inviteRole.value='data_scientist';email.value='';error.value='';notice.value=''
 if(Date.now()-lastRefresh>30000)refresh()
}
async function create(){await run(async()=>{const project=await props.api('/projects','POST',{name:name.value});name.value='';await refresh(project.id);view.value='studio';creating.value=false;window.location.hash='/workspace';notice.value='Private project created. You are its Owner.'})}
async function invite(){await run(async()=>{
 const result=await props.api(projectPath()+'/invitations','POST',{email:email.value.trim(),role:inviteRole.value})
 email.value='';sent.value=[...sent.value,result]
 notice.value=result.email_status==='sent'?'Invitation created and email accepted by the mail server.':result.email_status==='failed'?'Invitation created, but its email could not be sent. The recipient can still accept it in InsightFlow.':'Invitation created in InsightFlow. Email delivery is not configured yet.'
})}
async function respond(invitation,action){await run(async()=>{await props.api('/invitations/'+invitation.id+'/'+action,'POST');await refresh(action==='accept'?invitation.project_id:undefined);notice.value='Invitation '+(action==='accept'?'accepted.':'declined.');if(action==='accept')view.value='studio'})}
async function memberRole(member,event){const role=event.target.value;event.target.value=member.role;await run(async()=>{await props.api(projectPath()+'/members/'+member.id,'PATCH',{role});await refresh();notice.value='Project role updated.'})}
async function remove(member){if(!window.confirm(member.id===props.user.id?'Leave this project?':'Remove '+member.email+' from this project?'))return;await run(async()=>{await props.api(projectPath()+'/members/'+member.id,'DELETE');await refresh();notice.value='Membership removed.'})}
async function revoke(invitation){await run(async()=>{await props.api(projectPath()+'/invitations/'+invitation.id,'DELETE');await refresh();notice.value='Invitation revoked.'})}
async function transfer(){await run(async()=>{await props.api(projectPath()+'/transfer','POST',{profile_id:targetOwner.value});targetOwner.value='';transferConfirmed.value=false;await refresh();notice.value='Ownership transferred. You are now a Moderator.'})}
async function deleteProject(){await run(async()=>{await props.api(projectPath(),'DELETE',{confirmation:deletion.value});deletion.value='';await refresh();notice.value='Project deleted.'})}
function onFocus(){if(props.active && !busy.value && Date.now()-lastRefresh>30000)refresh()}
function readRoute(){if(window.location.hash==='#/invitations')openView('invitations');else if(window.location.hash==='#/workspace')view.value='studio'}
watch(()=>props.active,active=>{if(active)onFocus()})
onMounted(()=>{mounted.value=true;if(window.location.hash==='#/invitations')view.value='invitations';refresh();window.addEventListener('focus',onFocus);window.addEventListener('hashchange',readRoute)})
onUnmounted(()=>{generation++;detailsVersion++;window.removeEventListener('focus',onFocus);window.removeEventListener('hashchange',readRoute)})
</script>
<template>
  <div class="project-space">
    <Teleport v-if="mounted" to="#project-navigation-slot">
      <div class="if-project-nav">
        <button class="if-new-project" :aria-expanded="creating" @click="creating=!creating">+ <span>New project</span></button>
        <form v-if="creating" class="if-create-form" @submit.prevent="create"><label>Project name<input v-model="name" required maxlength="80" placeholder="e.g. Customer insights"></label><button :disabled="busy || !name.trim()">Create project</button><p v-if="error" role="alert" class="if-nav-status">{{ error }}</p></form>
        <label class="if-search"><span class="sr-only">Search projects</span><input v-model="search" type="search" placeholder="Search projects..."></label>
        <span class="if-nav-heading">Your projects</span>
        <p v-if="!ready && !error" class="if-nav-status" role="status">Loading projects...</p>
        <div v-if="error && !ready" class="if-nav-status" role="alert">{{ error }} <button :disabled="busy" @click="run(()=>refresh())">Retry</button></div>
        <button v-for="project in filteredProjects" :key="project.id" class="if-project-link" :class="{active:selected?.id===project.id}" :disabled="busy" :title="project.name" :aria-current="selected?.id===project.id ? 'true' : undefined" @click="switchProject({target:{value:project.id}})"><span class="if-folder" aria-hidden="true">&#9633;</span><span>{{ project.name }}</span><small v-if="project.role==='owner'" aria-label="Owner">&#8226;</small></button>
        <p v-if="ready && !filteredProjects.length" class="if-nav-status">{{ search ? 'No matching projects.' : 'Create your first project to begin.' }}</p>
      </div>
    </Teleport>
    <header class="project-toolbar"><div class="if-project-title"><strong>{{ selected?.name || 'Your workspace' }}</strong><span v-if="selected">{{ roleNames[selected.role] }}</span></div><div class="project-tabs"><button :class="{selected:view==='studio'}" :disabled="busy" @click="openView('studio')">Workspace</button><button :class="{selected:view==='members'}" :disabled="busy" @click="openView('members')">Project settings</button><button :class="{selected:view==='invitations'}" :disabled="busy" @click="openView('invitations')">Invitations <span v-if="inbox.length">({{ inbox.length }})</span></button></div></header>
    <p v-if="error" role="alert" class="notice error project-message">{{ error }} <button :disabled="busy" @click="run(()=>refresh())">Try again</button></p><p v-if="notice" role="status" class="notice project-message">{{ notice }}</p>
    <p v-if="!ready && !error" class="project-message">Loading your private projects…</p>
    <KeepAlive :key="workspaceEpoch" :max="5"><Workspace v-if="selected" v-show="ready && view==='studio'" :key="selected.id" :project="selected" :api="api"/></KeepAlive>
    <template v-if="ready">
      <section v-if="view==='invitations'" class="settings-content"><div class="if-invitation-actions"><h1>Invitations</h1><button :disabled="inboxLoading" @click="loadInbox">{{ inboxLoading ? 'Refreshing...' : 'Refresh inbox' }}</button></div><p class="page-intro">Invitations for your verified email address. Accept to join a shared project.</p><p v-if="inboxLoading && !inbox.length" class="empty-users" role="status">Checking for invitations...</p><p v-else-if="!inbox.length" class="empty-users">No invitations received. To invite someone to your selected project, use the form below.</p><article v-for="item in inbox" :key="item.id" class="settings-panel"><h2>{{ item.name }}</h2><p class="panel-intro">Invited as {{ roleNames[item.role] }} · Expires {{ new Date(item.expires_at).toLocaleDateString() }}</p><div class="project-actions"><button :disabled="busy" @click="respond(item,'accept')">Accept invitation</button><button class="settings-action" :disabled="busy" @click="respond(item,'decline')">Decline</button></div></article><InviteCollaborators v-if="canManage" v-model:email="email" v-model:role="inviteRole" :project="selected" :owner="owner" :busy="busy" :sent="sent" :email-delivery="emailDelivery" @invite="invite" @revoke="revoke"/></section>
      <template v-else-if="selected">
        <section v-if="view==='members'" class="settings-content"><span class="eyebrow">PRIVATE PROJECT</span><h1>{{ selected.name }}</h1><p class="page-intro">Your role: {{ roleNames[selected.role] }}. Only accepted project members have access.</p>
          <p v-if="detailsLoading" class="if-detail-loading" role="status">Updating members...</p><section class="settings-panel"><h2>Members</h2><p class="panel-intro">Owners control the project. Moderators manage Data Scientists and Reviewers.</p><div class="table-scroll role-table"><table><thead><tr><th>Member</th><th>Project role</th><th>Access</th></tr></thead><tbody><tr v-for="person in members" :key="person.id"><td>{{ person.email }} <span v-if="person.id===user.id" class="primary-badge">You</span></td><td><select v-if="canManage && person.role!=='owner' && (owner || person.role!=='moderator')" :aria-label="'Project role for '+person.email" :value="person.role" :disabled="busy" @change="memberRole(person,$event)"><option v-if="owner" value="moderator">Moderator</option><option value="data_scientist">Data Scientist</option><option value="reviewer">Reviewer</option></select><span v-else>{{ roleNames[person.role] }}</span></td><td><button v-if="person.role!=='owner' && (person.id===user.id || (canManage && (owner || person.role!=='moderator')))" class="settings-action delete-action" :disabled="busy" @click="remove(person)">{{ person.id===user.id?'Leave project':'Remove' }}</button><span v-else>—</span></td></tr></tbody></table></div></section>
          <InviteCollaborators v-if="canManage" v-model:email="email" v-model:role="inviteRole" :project="selected" :owner="owner" :busy="busy" :sent="sent" :email-delivery="emailDelivery" @invite="invite" @revoke="revoke"/>
          <section v-if="owner" class="settings-panel"><h2>Transfer ownership</h2><p class="panel-intro">Give full control to an existing member. You will remain a Moderator.</p><form @submit.prevent="transfer"><label>New Owner<select v-model="targetOwner" required><option value="" disabled>Select a project member</option><option v-for="person in members.filter(m=>m.id!==user.id)" :key="person.id" :value="person.id">{{ person.email }}</option></select></label><label class="confirm-check"><input v-model="transferConfirmed" type="checkbox" required>I understand this member will control the project.</label><button :disabled="busy || !targetOwner || !transferConfirmed">Transfer ownership</button></form></section>
          <section v-if="owner" class="settings-section danger-zone"><h2>Danger zone</h2><div class="settings-section-body"><p class="panel-intro">Delete this project, its memberships and invitations permanently. This cannot be undone.</p><form @submit.prevent="deleteProject"><label>Type {{ selected.name }} to confirm<input v-model="deletion" autocomplete="off" required></label><button class="danger" :disabled="busy || deletion!==selected.name">Delete project</button></form></div></section>
        </section>
      </template>
      <section v-else-if="view!=='invitations'" class="settings-content"><h1>A space of your own</h1><p class="page-intro">Create a private project from the sidebar, or accept an invitation to join someone else's.</p></section>

    </template>
  </div>
</template>
