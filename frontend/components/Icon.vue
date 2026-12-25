<script setup>
defineProps({name:String})
const paths={
 mail:'M3 5h18v14H3zM3 6l9 7 9-7',
 refresh:'M20 11a8 8 0 1 0-2 6M20 4v7h-7',
 folder:'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z',
 plus:'M12 5v14M5 12h14',
 help:'M4 5q4-2 8 0 4-2 8 0v15q-4-2-8 0-4-2-8 0ZM12 5v15',
 settings:'M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
 exit:'M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5',
 send:'M12 20V4m-7 7 7-7 7 7',
 file:'M5 3h10l4 4v14H5ZM14 3v5h5M8 12h8M8 16h8',
 chart:'M3 14v3m4-9v12m5-17v18m5-14v10m4-7v4',
 download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4'
}
</script>
<template><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name]"/></svg></template>
