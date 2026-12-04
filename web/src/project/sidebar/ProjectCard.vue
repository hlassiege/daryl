<script setup lang="ts">
/** Le projet ouvert, en tête de la barre latérale : sa vignette et son titre (le renommage se fait sur la vue d'ensemble). */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { coverUrl } from "../nav";
import { store } from "../store";
import type { Project } from "../types";

const props = defineProps<{ project: Project }>();

const { t } = useI18n();

const summary = computed(() => store.list.find((p) => p.id === props.project.id));
const cover = computed(() => (summary.value ? coverUrl(summary.value) : null));
</script>

<template>
  <RouterLink :to="`/p/${project.id}`" class="card" :title="t('nav.overview')">
    <div class="thumb">
      <img v-if="cover" :src="cover" alt="">
      <div v-else class="hatch fill" />
    </div>
    <span class="title">{{ project.title }}</span>
  </RouterLink>
</template>

<style scoped>
.card {
  display: flex; align-items: center; gap: 10px; padding: 6px 8px; border-radius: 8px;
  color: var(--ink) !important; text-decoration: none !important;
}
.card:hover { background: var(--side-hover); }
.thumb {
  width: 72px; flex-shrink: 0; aspect-ratio: 16 / 9; border-radius: 5px; overflow: hidden; background: #161616;
  box-shadow: 0 0 0 1px rgba(27, 26, 25, .08);
}
.thumb img, .thumb .fill { width: 100%; height: 100%; object-fit: cover; display: block; }
.title {
  flex: 1; min-width: 0; font-size: 13.5px; font-weight: 600; line-height: 1.3;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere;
}
</style>
