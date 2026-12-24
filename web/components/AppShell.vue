<script setup>
import Brand from './Brand.vue'
defineProps({ user: Object, page: String, busy: Boolean })
defineEmits(['signout'])
</script>
<template>
  <div class="if-shell">
    <aside id="main-navigation" class="if-navigation" :aria-label="'Main navigation'">
      <div class="if-brand-row"><a href="#/workspace" aria-label="InsightFlow home"><Brand/></a></div>
      <div id="project-navigation-slot" class="if-project-slot"></div>
      <nav class="if-account-links" aria-label="Account">
        <a v-if="user.role === 'administrator'" href="#/team" :class="{ active: page === 'team' }">Platform accounts <span aria-hidden="true">↗</span></a>
        <a href="#/settings" :class="{ active: page === 'settings' }">Account settings <span aria-hidden="true">⚙</span></a>
        <div class="if-account-row"><span class="if-avatar">{{ user.email.charAt(0).toUpperCase() }}</span><span class="if-account-email" :title="user.email">{{ user.email }}</span><button class="if-icon-button" :disabled="busy" aria-label="Sign out" title="Sign out" @click="$emit('signout')">↪</button></div>
      </nav>
    </aside>
    <div class="if-content">
      <header class="if-topbar"><span>{{ page === 'settings' ? 'Account settings' : page === 'team' ? 'Platform accounts' : 'InsightFlow' }}</span><span class="if-topbar-caption">Your data, understood.</span></header>
      <slot/>
    </div>
  </div>
</template>
<style src="../chat-ui.css"></style>
