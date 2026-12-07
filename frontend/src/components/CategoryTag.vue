<script setup lang="ts">
defineProps<{ name: string; color: string }>()
</script>

<template>
  <span class="tag" :style="{ background: color }">{{ name }}</span>
</template>
