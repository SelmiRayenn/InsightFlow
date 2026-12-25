<script setup>
import {ref} from 'vue'
defineProps({project:Object,owner:Boolean,busy:Boolean,email:String,role:String,sent:Array,local:Boolean,emailDelivery:Boolean})
defineEmits(['update:email','update:role','invite','revoke'])
const roles={moderator:'Moderator',data_scientist:'Data Scientist',reviewer:'Reviewer'}
const hints={moderator:'Can manage data scientists and reviewers.',data_scientist:'Can prepare and analyze project data.',reviewer:'Can review dataset versions and give feedback.'}
const confirming=ref(null)
</script>
<template>
  <section>
    <h2>Invite a collaborator</h2>
    <p>Invite someone to <strong>{{ project.name }}</strong>. They join once they accept.</p>
    <form @submit.prevent="$emit('invite')">
      <div class="invite-fields">
        <label>Email address<input :disabled="busy" :value="email" @input="$emit('update:email',$event.target.value)" type="email" required maxlength="254" placeholder="colleague@example.com" autocomplete="off"></label>
        <label>Project role<select :disabled="busy" :value="role" @change="$emit('update:role',$event.target.value)"><option value="data_scientist">Data Scientist</option><option value="reviewer">Reviewer</option><option v-if="owner" value="moderator">Moderator</option></select></label>
      </div>
      <small aria-live="polite">{{ hints[role] }}</small>
      <p v-if="local && !emailDelivery">Email is required to verify local invitations. Configure the SMTP sender and restart InsightFlow.</p>
      <p v-else-if="local">The recipient must enter the emailed code in Invitations on this computer.</p>
      <p v-else-if="!emailDelivery">In-app only. The recipient must sign in with this address and open Invitations.</p>
      <button class="primary" :disabled="busy || !email.trim() || (local && !emailDelivery)">{{ local || emailDelivery ? 'Send invitation email' : 'Create in-app invitation' }}</button>
    </form>
    <h2>Awaiting acceptance <small>{{ sent.length }}</small></h2>
    <p v-if="!sent.length && !busy">No outstanding invitations for this project.</p>
    <article v-for="item in sent" :key="item.id">
      <div class="identity">{{ item.email }}<small>{{ roles[item.role] }} &middot; Expires {{ new Date(item.expires_at).toLocaleDateString() }}</small></div>
      <template v-if="owner || item.role!=='moderator'">
        <template v-if="confirming===item.id">
          <button @click="confirming=null">Cancel</button>
          <button class="remove" :disabled="busy" @click="$emit('revoke',item);confirming=null">Confirm revocation</button>
        </template>
        <button v-else :disabled="busy" @click="confirming=item.id">Revoke</button>
      </template>
    </article>
  </section>
</template>
