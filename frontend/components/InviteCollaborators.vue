<script setup>
defineProps({project:Object,owner:Boolean,busy:Boolean,email:String,role:String,sent:Array,emailDelivery:Boolean})
defineEmits(['update:email','update:role','invite','revoke'])
const roles={moderator:'Moderator',data_scientist:'Data Scientist',reviewer:'Reviewer'}
</script>
<template>
  <section class="settings-panel">
    <h2>Invite a collaborator</h2>
    <p class="panel-intro">Invite someone to <strong>{{ project.name }}</strong>. They join after signing in with the invited email address and accepting.</p>
    <p v-if="!emailDelivery" class="notice">Email sending is not connected yet. Invitations will appear inside the recipient's InsightFlow account.</p>
    <form @submit.prevent="$emit('invite')">
      <label>Email address<input :value="email" @input="$emit('update:email',$event.target.value)" type="email" required maxlength="254" placeholder="colleague@example.com" autocomplete="email"></label>
      <label>Project role<select :value="role" @change="$emit('update:role',$event.target.value)"><option value="data_scientist">Data Scientist</option><option value="reviewer">Reviewer</option><option v-if="owner" value="moderator">Moderator</option></select></label>
      <button :disabled="busy">{{ busy ? 'Please wait...' : emailDelivery ? 'Send invitation email' : 'Create in-app invitation' }}</button>
    </form>
    <div v-if="sent.length" class="pending-invites"><h3>Awaiting acceptance</h3><div v-for="item in sent" :key="item.id" class="invitation-row"><span>{{ item.email }}<small>{{ roles[item.role] }} · Expires {{ new Date(item.expires_at).toLocaleDateString() }}</small></span><button v-if="owner || item.role!=='moderator'" class="settings-action" :disabled="busy" @click="$emit('revoke',item)">Revoke</button></div></div>
  </section>
</template>
