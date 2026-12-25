<script setup>
import { ref } from 'vue'
const dark = ref(document.documentElement.dataset.theme !== 'light')
function toggle() {
  dark.value = !dark.value
  const theme = dark.value ? 'dark' : 'light'
  document.documentElement.dataset.theme = theme
  document.documentElement.style.colorScheme = theme
  try { localStorage.setItem('insightflow-theme', theme) } catch { /* Keep the current-session choice. */ }
}
</script>
<template>
  <button type="button" class="theme-toggle floating-theme" :aria-label="dark ? 'Switch to light mode' : 'Switch to dark mode'" :title="dark ? 'Switch to light mode' : 'Switch to dark mode'" @click="toggle">
    <svg v-if="dark" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M20.5 13.4A8.5 8.5 0 0 1 10.6 3.5a8.5 8.5 0 1 0 9.9 9.9Z"/></svg>
    <svg v-else width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5"/></svg>
  </button>
</template>

<style scoped>
.theme-toggle.floating-theme{position:fixed;right:max(18px,env(safe-area-inset-right));bottom:max(18px,env(safe-area-inset-bottom));z-index:60;display:grid;place-items:center;width:44px;height:44px;padding:0;border-radius:50%;border:1px solid #c8dadd;background:#f6fbfc;color:#28666e;box-shadow:0 3px 14px #0002}
.theme-toggle.floating-theme:hover{background:#e4f1f3}
[data-theme=dark] .theme-toggle.floating-theme{background:#20353e;color:#9edbe3;border-color:#3b5965}
[data-theme=dark] .theme-toggle.floating-theme:hover{background:#2b4651}
.theme-toggle.floating-theme svg{width:20px;height:20px}
</style>
