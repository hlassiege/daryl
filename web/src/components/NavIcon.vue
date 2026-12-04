<script setup lang="ts">
/** Les pictos de la navigation (trait 1.8, 24×24), dessinés comme ceux de la maquette. */
export type NavIconName =
  | "projects" | "new" | "library" | "settings" | "media" | "overview" | "prompter"
  | "back" | "prev" | "next" | "chevron" | "edit" | "sidebar";

withDefaults(defineProps<{ name: NavIconName; size?: number }>(), { size: 16 });
</script>

<template>
  <svg
    aria-hidden="true" :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" class="nav-icon"
  >
    <template v-if="name === 'projects'">
      <rect x="3" y="5" width="8" height="6" rx="1.5" /><rect x="13" y="5" width="8" height="6" rx="1.5" />
      <rect x="3" y="13" width="8" height="6" rx="1.5" /><rect x="13" y="13" width="8" height="6" rx="1.5" />
    </template>
    <path v-else-if="name === 'new'" d="M12 5v14M5 12h14" />
    <path v-else-if="name === 'library'" d="M4 19V5M9 19V5M14 19l4-14 3 1-4 14z" />
    <template v-else-if="name === 'settings'">
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1" />
    </template>
    <template v-else-if="name === 'media'">
      <rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="9" cy="10" r="2" /><path d="M21 16l-5-5-9 9" />
    </template>
    <template v-else-if="name === 'overview'">
      <rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="18" height="7" rx="1.5" />
    </template>
    <template v-else-if="name === 'prompter'">
      <rect x="6" y="3" width="12" height="18" rx="2" /><path d="M9 8h6M9 11h6M9 14h4" />
    </template>
    <path v-else-if="name === 'back' || name === 'prev'" d="M15 18l-6-6 6-6" stroke-width="2" />
    <path v-else-if="name === 'next' || name === 'chevron'" d="M9 6l6 6-6 6" stroke-width="2" />
    <path v-else-if="name === 'edit'" d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4" />
    <template v-else-if="name === 'sidebar'">
      <rect x="3" y="4" width="18" height="16" rx="2.5" /><path d="M9.5 4v16" />
    </template>
  </svg>
</template>

<style scoped>
.nav-icon { flex-shrink: 0; display: block; }
</style>
