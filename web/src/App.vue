<script setup lang="ts">
import { useRoute } from "vue-router";
import ToastHost from "./components/ToastHost.vue";
import AppSidebar from "./project/sidebar/AppSidebar.vue";

const route = useRoute();
</script>

<template>
  <RouterView v-if="route.meta.bare" :key="route.fullPath" />
  <div v-else class="app shell">
    <AppSidebar />
    <!-- le contenu, dans une carte blanche posée sur le fond beige -->
    <main>
      <RouterView :key="route.name === 'step' ? 'step' : route.fullPath" />
    </main>
  </div>
  <ToastHost />
</template>

<style scoped>
.shell { height: 100vh; min-width: 1200px; display: flex; background: var(--bg-app); }
main {
  flex: 1; min-width: 0; min-height: 0; margin: 8px 8px 8px 0; display: flex; flex-direction: column;
  background: #fff; border-radius: 12px; overflow: hidden;
  box-shadow: 0 0 0 1px var(--card-line), 0 1px 3px rgba(27, 26, 25, .04);
}
</style>
