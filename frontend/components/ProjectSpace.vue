<script setup>
import './collaboration.css'
import Icon from './Icon.vue'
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
const codes=ref({}), outgoing=ref(false), memberQuery=ref('')
const filteredMembers=computed(()=>members.value.filter(m=>m.email.toLowerCase().includes(memberQuery.value.trim().toLowerCase())))
watch(()=>selected.value?.id,()=>{
 memberQuery.value='';email.value='';inviteRole.value='data_scientist'
 targetOwner.value='';transferConfirmed.value=false;deletion.value=''
})
watch(canManage,allowed=>{if(!allowed)outgoing.value=false})
function showSent(){openView('invitations');outgoing.value=true}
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
 outgoing.value=false;view.value=next;error.value='';notice.value=''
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
 email.value='';sent.value=[result,...sent.value.filter(i=>i.id!==result.id)]
 notice.value=result.email_status==='sent'?'Invitation created and email accepted by the mail server.':result.email_status==='failed'?'Invitation created, but its email could not be sent. The recipient can still accept it in InsightFlow.':'Invitation created in InsightFlow. Email delivery is not configured yet.'
})}
async function respond(invitation,action){await run(async()=>{await props.api('/invitations/'+invitation.id+'/'+action,'POST',action==='accept' && props.user.local ? {code:codes.value[invitation.id]?.trim() || ''} : undefined);delete codes.value[invitation.id];await refresh(action==='accept'?invitation.project_id:undefined);notice.value='Invitation '+(action==='accept'?'accepted.':'declined.');if(action==='accept')view.value='studio'})}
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
        <button class="if-new-project" :aria-expanded="creating" @click="creating=!creating"><Icon name="plus"/><span>New project</span></button>
        <form v-if="creating" class="if-create-form" @submit.prevent="create"><label>Project name<input v-model="name" required maxlength="80" placeholder="e.g. Customer insights"></label><button :disabled="busy || !name.trim()">Create project</button><p v-if="error" role="alert" class="if-nav-status">{{ error }}</p></form>
        <label class="if-search"><span class="sr-only">Search projects</span><input v-model="search" type="search" placeholder="Search projects..."></label>
        <span class="if-nav-heading">Your projects</span>
        <p v-if="!ready && !error" class="if-nav-status" role="status">Loading projects...</p>
        <div v-if="error && !ready" class="if-nav-status" role="alert">{{ error }} <button :disabled="busy" @click="run(()=>refresh())">Retry</button></div>
        <button v-for="project in filteredProjects" :key="project.id" class="if-project-link" :class="{active:selected?.id===project.id}" :disabled="busy" :title="project.name" :aria-current="selected?.id===project.id ? 'true' : undefined" @click="switchProject({target:{value:project.id}})"><Icon name="folder"/><span>{{ project.name }}</span><small v-if="project.role==='owner'" aria-label="Owner">&#8226;</small></button>
        <p v-if="ready && !filteredProjects.length" class="if-nav-status">{{ search ? 'No matching projects.' : 'Create your first project to begin.' }}</p>
      </div>
    </Teleport>
    <header class="project-toolbar"><div class="if-project-title"><strong>{{ selected?.name || 'Your workspace' }}</strong><span v-if="selected">{{ roleNames[selected.role] }}</span></div><div class="project-tabs"><button :class="{selected:view==='studio'}" :disabled="busy" @click="openView('studio')">Workspace</button><button :class="{selected:view==='members'}" :disabled="busy" @click="openView('members')">Project settings</button><button :class="{selected:view==='invitations'}" :disabled="busy" @click="openView('invitations')">Invitations <span v-if="inbox.length">({{ inbox.length }})</span></button></div></header>
    <p v-if="error" role="alert" class="notice error project-message">{{ error }} <button :disabled="busy" @click="run(()=>refresh())">Try again</button></p><p v-if="notice" role="status" class="notice project-message">{{ notice }}</p>
    <p v-if="!ready && !error" class="project-message">Loading your private projects…</p>
    <KeepAlive :key="workspaceEpoch" :max="5"><Workspace v-if="selected" v-show="ready && view==='studio'" :key="selected.id" :project="selected" :api="api"/></KeepAlive>
    <template v-if="ready">

      <section v-if="view==='invitations'" class="collab">
        <header><h1>Invitations</h1>
          <button :disabled="busy || inboxLoading || detailsLoading" @click="outgoing ? loadDetails() : loadInbox()">
            <Icon name="refresh"/>{{ inboxLoading || detailsLoading ? 'Refreshing...' : 'Refresh' }}
          </button>
        </header>
        <nav aria-label="Invitation folders">
          <button :aria-pressed="!outgoing" @click="outgoing=false">Received <small>{{ inbox.length }}</small></button>
          <button v-if="canManage" :aria-pressed="outgoing" @click="outgoing=true">Sent <small>{{ sent.length }}</small></button>
        </nav>
        <template v-if="!outgoing">
          <p v-if="inboxLoading && !inbox.length" role="status">Checking for invitations...</p>
          <div v-else-if="!inbox.length && !error" class="empty-inbox">
            <Icon name="mail"/>
            <h2>No pending invitations</h2>
            <p>Projects you’re invited to will appear here.</p>
            <button v-if="canManage" class="primary" @click="outgoing=true"><Icon name="plus"/>Invite a collaborator</button>
          </div>
          <article v-for="item in inbox" :key="item.id">
            <div class="identity"><strong>{{ item.name }}</strong><small>{{ roleNames[item.role] }} · Expires {{ new Date(item.expires_at).toLocaleDateString() }}</small></div>
            <button :disabled="busy" @click="respond(item,'decline')">Decline</button>
            <label v-if="user.local">Code from email<input v-model="codes[item.id]" autocomplete="one-time-code" maxlength="64" placeholder="Paste invitation code"></label>
            <button class="primary" :disabled="busy || (user.local && !codes[item.id]?.trim())" @click="respond(item,'accept')">Accept invitation</button>
          </article>
        </template>
        <InviteCollaborators v-else-if="canManage" v-model:email="email" v-model:role="inviteRole" :project="selected" :owner="owner" :busy="busy || detailsLoading" :sent="sent" :local="user.local" :email-delivery="emailDelivery" @invite="invite" @revoke="revoke"/>
      </section>
      <section v-else-if="selected && view==='members'" :key="selected.id" class="collab">
        <header><h1>Project settings</h1>
          <button v-if="canManage" class="primary" :disabled="busy" @click="showSent"><Icon name="plus"/>Invite people</button>
        </header>
        <p>Only members of <strong>{{ selected.name }}</strong> can access this project.</p>
        <header><h2>Members <small>{{ members.length }}</small></h2>
          <input v-if="members.length>1" type="search" aria-label="Search members" placeholder="Search by email" v-model="memberQuery">
        </header>
        <p v-if="detailsLoading && !members.length" role="status">Loading members...</p>
        <p v-else-if="!filteredMembers.length && memberQuery">No matching members.</p>
        <article v-for="person in filteredMembers" :key="person.id">
          <b aria-hidden="true">{{ person.email[0].toUpperCase() }}</b>
          <div class="identity">{{ person.email }}<small v-if="person.id===user.id">You</small></div>
          <select v-if="canManage && person.role!=='owner' && (owner || person.role!=='moderator')" :aria-label="'Project role for '+person.email" :value="person.role" :disabled="busy" @change="memberRole(person,$event)"><option v-if="owner" value="moderator">Moderator</option><option value="data_scientist">Data Scientist</option><option value="reviewer">Reviewer</option></select><span v-else>{{ roleNames[person.role] }}</span><button v-if="person.role!=='owner' && (person.id===user.id || (canManage && (owner || person.role!=='moderator')))" class="remove" :disabled="busy" @click="remove(person)">{{ person.id===user.id?'Leave project':'Remove' }}</button>
        </article>
        <button v-if="canManage && sent.length" @click="showSent">Pending invitations ({{ sent.length }})</button>
        <details><summary>Project roles</summary>
          <p><strong>Owner</strong> · Manages all roles, transfers ownership and can delete the project.</p>
          <p><strong>Moderator</strong> · Manages data scientists and reviewers.</p>
          <p><strong>Data Scientist</strong> · Prepares and analyzes datasets.</p>
          <p><strong>Reviewer</strong> · Reviews dataset versions and provides feedback.</p>
        </details>
        <details v-if="owner"><summary>Transfer ownership</summary>
          <p v-if="members.length<2">Another member must join before you can transfer ownership.</p>
          <template v-else><p>Give full control to a member. You’ll stay on as a Moderator.</p>
          <form @submit.prevent="transfer"><label>New Owner<select v-model="targetOwner" @change="transferConfirmed=false" required><option value="" disabled>Select a project member</option><option v-for="person in members.filter(m=>m.id!==user.id)" :key="person.id" :value="person.id">{{ person.email }}</option></select></label><label class="confirm-check"><input v-model="transferConfirmed" type="checkbox" required>I understand this member will control the project.</label><button :disabled="busy || !targetOwner || !transferConfirmed">Transfer ownership</button></form>
          </template>
        </details>
        <details v-if="owner" class="destructive"><summary>Delete project</summary>
          <p>This permanently deletes the project, memberships and invitations.</p>
          <form @submit.prevent="deleteProject"><label>Type {{ selected.name }} to confirm<input v-model="deletion" autocomplete="off" required></label><button class="danger" :disabled="busy || deletion!==selected.name">Delete project</button></form>
        </details>
      </section>
      <section v-else-if="!selected && view!=='invitations'" class="settings-content"><h1>A space of your own</h1><p class="page-intro">Create a private project from the sidebar, or accept an invitation to join someone else's.</p></section>

    </template>
  </div>
</template>
